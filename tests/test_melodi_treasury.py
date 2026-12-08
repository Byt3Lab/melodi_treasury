from __future__ import annotations

import json
import unittest
from contextlib import asynccontextmanager
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from modules.melodi_treasury.config import MODULE_NAME, PREFIX_TABLE, TreasuryTables
from modules.melodi_treasury.models import TreasuryJournalModel, TreasuryTransactionModel
from modules.melodi_treasury.module import TreasuryModule
from modules.melodi_treasury.services import TreasuryStateError, TreasuryVetoError


class _InMemoryDB:
    def __init__(self) -> None:
        self.engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
        self.session_factory = async_sessionmaker(self.engine, class_=AsyncSession, expire_on_commit=False)

    async def create_tables(self) -> None:
        tables = [TreasuryJournalModel.__table__, TreasuryTransactionModel.__table__]
        async with self.engine.begin() as conn:
            await conn.run_sync(lambda sc: TreasuryJournalModel.metadata.create_all(sc, tables=tables))

    @asynccontextmanager
    async def get_session(self):
        async with self.session_factory() as session:
            yield session

    async def close(self) -> None:
        await self.engine.dispose()


class TestMelodiTreasury(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.db = _InMemoryDB()
        await self.db.create_tables()
        self.filters: dict[str, list] = {}
        self.events: list[tuple[str, dict]] = []
        self.navigation_items: list[dict] = []

        self.app = MagicMock()
        self.app.db = self.db
        self.app.server = MagicMock()
        self.app.server.app = MagicMock()
        self.app.server.app.debug = False
        self.app.event_bus = None

        self.mod = TreasuryModule()
        self.mod.app = self.app
        self.mod.dirname = MODULE_NAME
        self.mod.api_router = MagicMock()
        self.mod.api_admin_router = MagicMock()
        self.mod.admin_router = MagicMock()
        self.mod.integration_with_module = AsyncMock()
        self.mod.register_navigation = lambda **kwargs: self.navigation_items.append(kwargs)

        async def _exec_filter(hook_name, payload=None):
            current = payload
            for fn in self.filters.get(hook_name, []):
                current = await fn(current)
            return current

        async def _notify_event(event_name, data=None):
            self.events.append((event_name, data))

        self.mod.execute_filter = _exec_filter
        self.mod.notify_event_listener = _notify_event
        await self.mod.load()

    async def asyncTearDown(self) -> None:
        await self.db.close()

    def test_manifest_and_schema_autonomy(self) -> None:
        manifest_path = Path(__file__).resolve().parent.parent / "infos.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        self.assertEqual(manifest["depends"], ["base"])
        self.assertTrue(PREFIX_TABLE.endswith("_"))
        self.assertTrue(TreasuryTables.JOURNALS.startswith(PREFIX_TABLE))
        self.assertTrue(TreasuryTables.TRANSACTIONS.startswith(PREFIX_TABLE))

        for model in (TreasuryJournalModel, TreasuryTransactionModel):
            for fk in model.__table__.foreign_keys:
                self.assertTrue(
                    fk.column.table.name.startswith(PREFIX_TABLE),
                    f"FK inter-module interdite détectée : {fk}",
                )

    def test_navigation_rbac_and_optional_integrations(self) -> None:
        self.assertEqual(len(self.navigation_items), 1)
        root_nav = self.navigation_items[0]
        self.assertEqual(root_nav.get("required_permission"), "melodi_treasury.treasury:read")
        for child in root_nav.get("children", []):
            self.assertEqual(child.get("required_permission"), "melodi_treasury.treasury:read")

        called_modules = [call.args[0] for call in self.mod.integration_with_module.call_args_list]
        self.assertIn("melodi_branches", called_modules)
        self.assertIn("melodi_payment", called_modules)

    async def test_record_inflow_outflow_transfer_and_source_module(self) -> None:
        svc = self.mod.treasury_service
        assert svc is not None

        seeded = await svc.seed_defaults()
        self.assertEqual(seeded["journals"], 3)
        journals = await svc.list_journals()
        caisse = next(j for j in journals if j["code"] == "CAISSE_MAIN")
        banque = next(j for j in journals if j["code"] == "BANQUE_MAIN")

        tx_in = await svc.record_transaction(
            {
                "journal_id": caisse["id"],
                "transaction_type": "inflow",
                "amount": "50000",
                "label": "Cotisations mensuelles",
                "source_module": "byt3lab_asso",
                "source_entity_type": "contribution_batch",
                "source_entity_id": "batch_001",
                "source_url": "/admin/byt3lab_asso/#/batches/batch_001",
            }
        )
        self.assertEqual(tx_in["source_module"], "byt3lab_asso")
        self.assertEqual(tx_in["balance_after"], 50000.0)

        trf = await svc.transfer(
            caisse["id"],
            banque["id"],
            "15000",
            label="Dépôt banque",
            source_module="byt3lab_asso",
        )
        self.assertEqual(trf["outflow"]["balance_after"], 35000.0)
        self.assertEqual(trf["inflow"]["balance_after"], 15000.0)

        asso_list = await svc.list_transactions(source_module="byt3lab_asso")
        self.assertEqual(asso_list["total"], 3)

        stats = await svc.get_stats(source_module="byt3lab_asso")
        self.assertEqual(stats["transactions"], 3)
        self.assertEqual(stats["unreconciled_count"], 3)

    async def test_reconcile_delete_reversal_and_before_delete_veto(self) -> None:
        svc = self.mod.treasury_service
        assert svc is not None

        j = await svc.create_journal({"code": "CASH_1", "name": "Caisse 1", "opening_balance": "1000"})
        tx1 = await svc.record_transaction(
            {"journal_id": j["id"], "transaction_type": "inflow", "amount": "500", "label": "Vente comptoir"}
        )
        tx2 = await svc.record_transaction(
            {"journal_id": j["id"], "transaction_type": "outflow", "amount": "200", "label": "Fournitures"}
        )

        rec = await svc.reconcile_transaction(tx1["id"])
        self.assertTrue(rec["is_reconciled"])
        with self.assertRaises(TreasuryStateError):
            await svc.delete_transaction(tx1["id"])

        async def veto_handler(payload: dict) -> dict:
            if payload.get("entity_id") == tx2["id"]:
                payload["allowed"] = False
                payload["reason"] = "Lié à une écriture comptable"
            return payload

        self.filters.setdefault("treasury_transaction.before_delete", []).append(veto_handler)
        with self.assertRaises(TreasuryVetoError):
            await svc.delete_transaction(tx2["id"])

        tx3 = await svc.record_transaction(
            {"journal_id": j["id"], "transaction_type": "inflow", "amount": "300", "label": "Test réversible"}
        )
        self.assertEqual(tx3["balance_after"], 1600.0)
        await svc.delete_transaction(tx3["id"])
        journals_after = await svc.list_journals()
        self.assertEqual(journals_after[0]["current_balance"], 1300.0)


if __name__ == "__main__":
    unittest.main()
