from __future__ import annotations

import json
import re
import uuid
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any

from modules.melodi_treasury.config import TreasuryConfig
from modules.melodi_treasury.repositories.treasury_repository import TreasuryRepository


DEFAULT_JOURNALS: list[dict[str, str]] = [
    {"code": "CAISSE_MAIN", "name": "Caisse Principale", "journal_type": "cash", "currency_code": "XAF"},
    {"code": "BANQUE_MAIN", "name": "Compte Bancaire Principal", "journal_type": "bank", "currency_code": "XAF"},
    {"code": "MOMO_MAIN", "name": "Compte Mobile Money", "journal_type": "mobile_money", "currency_code": "XAF"},
]


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class TreasuryError(Exception):
    status_code = 400
    code = "TREASURY_ERROR"

    def __init__(self, message: str, *, code: str | None = None, status_code: int | None = None, details: dict | None = None):
        super().__init__(message)
        self.message = message
        if code:
            self.code = code
        if status_code:
            self.status_code = status_code
        self.details = details or {}


class TreasuryValidationError(TreasuryError):
    status_code = 400
    code = "VALIDATION_FAILED"


class TreasuryNotFoundError(TreasuryError):
    status_code = 404
    code = "NOT_FOUND"


class TreasuryStateError(TreasuryError):
    status_code = 409
    code = "INVALID_STATE"


class TreasuryVetoError(TreasuryError):
    status_code = 409
    code = "DELETE_RESTRICTED"


class TreasuryService:
    def __init__(self, module: Any) -> None:
        self.module = module
        self.repo = TreasuryRepository(module)

    async def _emit_event(self, event_name: str, payload: dict[str, Any]) -> None:
        try:
            await self.module.notify_event_listener(event_name, payload)
        except Exception:
            pass
        event_bus = getattr(getattr(self.module, "app", None), "event_bus", None)
        if event_bus and hasattr(event_bus, "publish"):
            try:
                await event_bus.publish(self.module.dirname, event_name, payload)
            except Exception:
                pass

    async def _run_before_delete(self, hook_name: str, entity: Any, entity_id: str, session: Any) -> None:
        payload = {"entity": entity, "entity_id": entity_id, "session": session, "allowed": True, "reason": None}
        result = await self.module.execute_filter(hook_name, payload)
        if isinstance(result, dict) and result.get("allowed", True) is False:
            raise TreasuryVetoError(result.get("reason") or "Suppression refusée par un module dépendant.")

    def _dec(self, value: Any, default: str = "0") -> Decimal:
        try:
            return Decimal(str(default if value in (None, "") else value))
        except (InvalidOperation, TypeError, ValueError):
            raise TreasuryValidationError(f"Montant invalide : {value}")

    async def get_stats(self, *, source_module: str | None = None) -> dict[str, Any]:
        return await self.repo.get_stats(source_module=source_module)

    # ─── Journals ──────────────────────────────────────────────────────────────

    async def list_journals(self, *, active_only: bool = False) -> list[dict[str, Any]]:
        return [j.to_dict() for j in await self.repo.list_journals(active_only=active_only)]

    async def create_journal(self, payload: dict[str, Any]) -> dict[str, Any]:
        name = str(payload.get("name") or "").strip()
        if not name:
            raise TreasuryValidationError("Le nom du compte/journal est requis.")
        code = str(payload.get("code") or re.sub(r"[^A-Za-z0-9]+", "_", name).strip("_")).strip().upper()
        jtype = str(payload.get("journal_type") or "cash").strip().lower()
        if jtype not in TreasuryConfig.VALID_JOURNAL_TYPES:
            raise TreasuryValidationError(f"journal_type invalide ({TreasuryConfig.VALID_JOURNAL_TYPES}).")

        opening = self._dec(payload.get("opening_balance"), "0").quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        created = await self.repo.create_journal(
            {
                "id": f"trj_{uuid.uuid4().hex[:12]}",
                "code": code,
                "name": name,
                "journal_type": jtype,
                "currency_code": str(payload.get("currency_code") or TreasuryConfig.DEFAULT_CURRENCY).strip().upper(),
                "opening_balance": opening,
                "current_balance": opening,
                "account_number": str(payload.get("account_number") or "").strip() or None,
                "bank_name": str(payload.get("bank_name") or "").strip() or None,
                "branch_id": str(payload.get("branch_id") or "").strip() or None,
                "is_active": bool(payload.get("is_active", True)),
                "source_module": str(payload.get("source_module") or TreasuryConfig.DEFAULT_SOURCE_MODULE).strip(),
                "source_reference": str(payload.get("source_reference") or "").strip() or None,
            }
        )
        return created.to_dict()

    async def delete_journal(self, journal_id: str) -> dict[str, Any]:
        jid = str(journal_id or "").strip()
        async with self.module.app.db.get_session() as session:
            async with session.begin():
                entity = await self.repo.get_journal(jid, session=session)
                if not entity:
                    raise TreasuryNotFoundError(f"Journal introuvable : {jid}")
                if await self.repo.count_journal_transactions(jid, session) > 0:
                    raise TreasuryStateError("Impossible de supprimer un journal contenant des mouvements.")
                await self._run_before_delete("treasury_journal.before_delete", entity, jid, session)
                await self.repo.delete_journal(jid, session=session)
        return {"id": jid, "deleted": True}

    # ─── Transactions & Transfers ──────────────────────────────────────────────

    async def list_transactions(self, **kwargs: Any) -> dict[str, Any]:
        items, total = await self.repo.list_transactions(**kwargs)
        return {"items": [t.to_dict() for t in items], "total": total}

    async def record_transaction(self, payload: dict[str, Any], *, created_by: str | None = None) -> dict[str, Any]:
        journal_ref = str(payload.get("journal_id") or payload.get("journal_code") or "").strip()
        if not journal_ref:
            raise TreasuryValidationError("journal_id (ou journal_code) est requis.")
        tx_type = str(payload.get("transaction_type") or "inflow").strip().lower()
        if tx_type not in TreasuryConfig.VALID_TX_TYPES:
            raise TreasuryValidationError("transaction_type doit être 'inflow' ou 'outflow'.")
        amount = self._dec(payload.get("amount"), "0").quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if amount <= 0:
            raise TreasuryValidationError("amount doit être > 0.")
        label = str(payload.get("label") or "").strip()
        if not label:
            raise TreasuryValidationError("label est requis.")

        metadata = payload.get("metadata")

        async with self.module.app.db.get_session() as session:
            async with session.begin():
                journal = await self.repo.get_journal(journal_ref, session=session) or await self.repo.get_journal_by_code(journal_ref, session=session)
                if not journal:
                    raise TreasuryNotFoundError(f"Compte de trésorerie introuvable : {journal_ref}")

                cur_bal = Decimal(str(journal.current_balance))
                new_bal = (cur_bal + amount if tx_type == "inflow" else cur_bal - amount).quantize(Decimal("0.01"))
                journal.current_balance = new_bal

                prefix = f"TRX-{_utcnow().year}-"
                seq = await self.repo.count_tx_by_prefix(prefix, session=session) + 1
                ref = str(payload.get("reference") or "").strip().upper() or f"{prefix}{seq:05d}-{uuid.uuid4().hex[:4].upper()}"

                tx = await self.repo.create_transaction(
                    {
                        "id": f"trx_{uuid.uuid4().hex[:12]}",
                        "reference": ref,
                        "journal_id": journal.id,
                        "transaction_type": tx_type,
                        "amount": amount,
                        "balance_after": new_bal,
                        "currency_code": journal.currency_code,
                        "label": label,
                        "partner_name": str(payload.get("partner_name") or "").strip() or None,
                        "transaction_date": _utcnow(),
                        "payment_id": str(payload.get("payment_id") or "").strip() or None,
                        "invoice_id": str(payload.get("invoice_id") or "").strip() or None,
                        "branch_id": str(payload.get("branch_id") or journal.branch_id or "").strip() or None,
                        "source_module": str(payload.get("source_module") or TreasuryConfig.DEFAULT_SOURCE_MODULE).strip(),
                        "source_entity_type": str(payload.get("source_entity_type") or "").strip() or None,
                        "source_entity_id": str(payload.get("source_entity_id") or "").strip() or None,
                        "source_reference": str(payload.get("source_reference") or "").strip() or None,
                        "source_url": str(payload.get("source_url") or "").strip() or None,
                        "metadata_json": json.dumps(metadata, ensure_ascii=False) if isinstance(metadata, (dict, list)) else None,
                        "created_by": str(created_by).strip() if created_by else None,
                    },
                    session=session,
                )
                result = tx.to_dict()

        await self._emit_event("treasury.transaction.recorded", result)
        return result

    async def transfer(
        self,
        from_journal_id: str,
        to_journal_id: str,
        amount: float | str | Decimal,
        *,
        label: str = "Virement interne",
        source_module: str | None = None,
        source_reference: str | None = None,
    ) -> dict[str, Any]:
        if from_journal_id == to_journal_id:
            raise TreasuryValidationError("Les comptes source et destination doivent être différents.")
        amt = self._dec(amount, "0").quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if amt <= 0:
            raise TreasuryValidationError("amount doit être > 0.")

        src_mod = str(source_module or TreasuryConfig.DEFAULT_SOURCE_MODULE).strip()
        async with self.module.app.db.get_session() as session:
            async with session.begin():
                src = await self.repo.get_journal(from_journal_id, session=session)
                dst = await self.repo.get_journal(to_journal_id, session=session)
                if not src or not dst:
                    raise TreasuryNotFoundError("Compte source ou destination introuvable.")

                src.current_balance = (Decimal(str(src.current_balance)) - amt).quantize(Decimal("0.01"))
                dst.current_balance = (Decimal(str(dst.current_balance)) + amt).quantize(Decimal("0.01"))

                tag = uuid.uuid4().hex[:6].upper()
                out_tx = await self.repo.create_transaction(
                    {
                        "id": f"trx_{uuid.uuid4().hex[:12]}",
                        "reference": f"TRF-OUT-{tag}",
                        "journal_id": src.id,
                        "transaction_type": "outflow",
                        "amount": amt,
                        "balance_after": src.current_balance,
                        "currency_code": src.currency_code,
                        "label": f"{label} → {dst.name}",
                        "transaction_date": _utcnow(),
                        "source_module": src_mod,
                        "source_reference": source_reference or f"TRF-{tag}",
                    },
                    session=session,
                )
                in_tx = await self.repo.create_transaction(
                    {
                        "id": f"trx_{uuid.uuid4().hex[:12]}",
                        "reference": f"TRF-IN-{tag}",
                        "journal_id": dst.id,
                        "transaction_type": "inflow",
                        "amount": amt,
                        "balance_after": dst.current_balance,
                        "currency_code": dst.currency_code,
                        "label": f"{label} ← {src.name}",
                        "transaction_date": _utcnow(),
                        "source_module": src_mod,
                        "source_reference": source_reference or f"TRF-{tag}",
                    },
                    session=session,
                )
                res = {"outflow": out_tx.to_dict(), "inflow": in_tx.to_dict()}

        await self._emit_event("treasury.transfer.completed", res)
        return res

    async def reconcile_transaction(self, tx_id: str) -> dict[str, Any]:
        async with self.module.app.db.get_session() as session:
            async with session.begin():
                tx = await self.repo.get_transaction(str(tx_id or "").strip(), session=session)
                if not tx:
                    raise TreasuryNotFoundError(f"Mouvement introuvable : {tx_id}")
                tx.is_reconciled = True
                tx.reconciled_at = _utcnow()
                await session.flush()
                result = tx.to_dict()
        return result

    async def delete_transaction(self, tx_id: str) -> dict[str, Any]:
        tid = str(tx_id or "").strip()
        async with self.module.app.db.get_session() as session:
            async with session.begin():
                tx = await self.repo.get_transaction(tid, session=session)
                if not tx:
                    raise TreasuryNotFoundError(f"Mouvement introuvable : {tid}")
                if tx.is_reconciled:
                    raise TreasuryStateError("Impossible de supprimer un mouvement déjà rapproché.")
                await self._run_before_delete("treasury_transaction.before_delete", tx, tid, session)
                journal = await self.repo.get_journal(tx.journal_id, session=session)
                if journal:
                    amt = Decimal(str(tx.amount))
                    cur = Decimal(str(journal.current_balance))
                    journal.current_balance = (cur - amt if tx.transaction_type == "inflow" else cur + amt).quantize(Decimal("0.01"))
                await self.repo.delete_transaction(tid, session=session)
        return {"id": tid, "deleted": True}

    async def seed_defaults(self) -> dict[str, int]:
        created = {"journals": 0}
        for item in DEFAULT_JOURNALS:
            if not await self.repo.get_journal_by_code(item["code"]):
                await self.create_journal({**item, "opening_balance": 0})
                created["journals"] += 1
        return created
