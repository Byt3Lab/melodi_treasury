from __future__ import annotations

from typing import Any

from core.module import ApplicationModule, Permission
from modules.melodi_treasury.config import TreasuryTables
from modules.melodi_treasury.controllers.api import TreasuryAPIController
from modules.melodi_treasury.controllers.web import TreasuryWebController
from modules.melodi_treasury.services import TreasuryService


class TreasuryModule(ApplicationModule):
    """Module de base autonome de gestion de trésorerie (caisses, banques, flux)."""

    def __init__(self) -> None:
        super().__init__(name="melodi_treasury", router_name="melodi_treasury")
        self.treasury_service: TreasuryService | None = None

    def _get_permissions(self) -> list[Permission]:
        return [
            Permission(self, "treasury:read", description="Consulter les comptes de trésorerie, soldes et mouvements"),
            Permission(self, "treasury:write", description="Créer des comptes, enregistrer des flux, virements et rapprochements"),
        ]

    async def run_dev_migrations(self) -> None:
        from modules.melodi_treasury.models import TreasuryJournalModel, TreasuryTransactionModel

        await self.app.db.create_all([TreasuryJournalModel, TreasuryTransactionModel])

    def _register_actions(self) -> None:
        self.add_action("treasury.journals.list", self.action_list_journals)
        self.add_action("treasury.journal.save", self.action_create_journal)
        self.add_action("treasury.transactions.list", self.action_list_transactions)
        self.add_action("treasury.transaction.record", self.action_record_transaction)
        self.add_action("treasury.transfer", self.action_transfer)
        self.add_action("treasury.reconcile", self.action_reconcile)
        self.add_action("treasury.stats", self.action_stats)
        self.add_action("treasury.seed", self.action_seed)

    def _register_routes(self) -> None:
        for router in (self.api_router, self.api_admin_router):
            router.add_route("/stats", TreasuryAPIController.stats, methods=["GET"])
            router.add_route("/journals", TreasuryAPIController.list_journals, methods=["GET"])
            router.add_route("/journals", TreasuryAPIController.create_journal, methods=["POST"])
            router.add_route("/journals/<journal_id>", TreasuryAPIController.delete_journal, methods=["DELETE"])

            router.add_route("/transactions", TreasuryAPIController.list_transactions, methods=["GET"])
            router.add_route("/transactions", TreasuryAPIController.record_transaction, methods=["POST"])
            router.add_route("/transactions/transfer", TreasuryAPIController.transfer, methods=["POST"])
            router.add_route("/transactions/reconcile", TreasuryAPIController.reconcile, methods=["POST"])
            router.add_route("/transactions/<tx_id>", TreasuryAPIController.delete_transaction, methods=["DELETE"])
            router.add_route("/seed", TreasuryAPIController.seed_defaults, methods=["POST"])

        self.admin_router.add_route("", TreasuryWebController.index, methods=["GET"])
        self.admin_router.add_route("/", TreasuryWebController.index, methods=["GET"])

    def _register_navigation(self) -> None:
        perm_read = "melodi_treasury.treasury:read"
        self.register_navigation(
            id="melodi_treasury_root",
            label="Trésorerie",
            icon="name=account_balance&fill=white",
            url="/admin/melodi_treasury/#/transactions",
            priority=46,
            required_permission=perm_read,
            children=[
                {
                    "id": "melodi_treasury_tx",
                    "label": "Mouvements",
                    "icon": "name=swap_horiz&fill=white",
                    "url": "/admin/melodi_treasury/#/transactions",
                    "required_permission": perm_read,
                },
                {
                    "id": "melodi_treasury_journals",
                    "label": "Caisses & Banques",
                    "icon": "name=account_balance_wallet&fill=white",
                    "url": "/admin/melodi_treasury/#/journals",
                    "required_permission": perm_read,
                },
            ],
        )

    async def _integrate_with_branches(self) -> None:
        await self.register_virtual_fk(
            target_module="melodi_branches",
            hook_name="branch.before_delete",
            source_table=TreasuryTables.JOURNALS,
            source_column="branch_id",
            target_table="ml_melodi_branches_branches",
            target_column="id",
            on_delete="SET_NULL",
            description="Détache branch_id sur les comptes de trésorerie si l'agence est supprimée.",
        )

    async def _integrate_with_payment(self) -> None:
        await self.register_virtual_fk(
            target_module="melodi_payment",
            hook_name="payment.before_delete",
            source_table=TreasuryTables.TRANSACTIONS,
            source_column="payment_id",
            target_table="ml_payment_payments",
            target_column="id",
            on_delete="SET_NULL",
            description="Détache payment_id sur les mouvements de trésorerie si le paiement est supprimé.",
        )

    async def load(self) -> None:
        self.permissions = self._get_permissions()
        self.treasury_service = TreasuryService(self)

        if getattr(getattr(self.app, "server", None), "app", None) and self.app.server.app.debug:
            await self.run_dev_migrations()

        self._register_actions()
        self._register_routes()
        self._register_navigation()

        await self.integration_with_module("melodi_branches", self._integrate_with_branches)
        await self.integration_with_module("melodi_payment", self._integrate_with_payment)

    # ─── Handlers d'Actions Inter-Modules ──────────────────────────────────────

    async def action_list_journals(self, payload: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        assert self.treasury_service is not None
        return await self.treasury_service.list_journals()

    async def action_create_journal(self, payload: dict[str, Any]) -> dict[str, Any]:
        assert self.treasury_service is not None
        return await self.treasury_service.create_journal(payload or {})

    async def action_list_transactions(self, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        p = payload or {}
        assert self.treasury_service is not None
        return await self.treasury_service.list_transactions(
            search=p.get("search"),
            journal_id=p.get("journal_id"),
            transaction_type=p.get("transaction_type"),
            source_module=p.get("source_module"),
            limit=p.get("limit"),
            offset=p.get("offset"),
        )

    async def action_record_transaction(self, payload: dict[str, Any]) -> dict[str, Any]:
        assert self.treasury_service is not None
        return await self.treasury_service.record_transaction(payload or {})

    async def action_transfer(self, payload: dict[str, Any]) -> dict[str, Any]:
        p = payload or {}
        assert self.treasury_service is not None
        return await self.treasury_service.transfer(
            str(p.get("from_journal_id") or ""),
            str(p.get("to_journal_id") or ""),
            p.get("amount", 0),
            label=str(p.get("label") or "Virement interne"),
            source_module=p.get("source_module"),
            source_reference=p.get("source_reference"),
        )

    async def action_reconcile(self, payload: dict[str, Any]) -> dict[str, Any]:
        p = payload or {}
        assert self.treasury_service is not None
        return await self.treasury_service.reconcile_transaction(str(p.get("transaction_id") or p.get("id") or ""))

    async def action_stats(self, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        p = payload or {}
        assert self.treasury_service is not None
        return await self.treasury_service.get_stats(source_module=p.get("source_module"))

    async def action_seed(self, payload: dict[str, Any] | None = None) -> dict[str, int]:
        assert self.treasury_service is not None
        return await self.treasury_service.seed_defaults()


module = TreasuryModule()
