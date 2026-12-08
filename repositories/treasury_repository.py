from __future__ import annotations

from typing import Any

from sqlalchemy import delete as sqla_delete, func, or_, select

from modules.melodi_treasury.config import TreasuryConfig
from modules.melodi_treasury.models.treasury_model import (
    TreasuryJournalModel,
    TreasuryTransactionModel,
)


class TreasuryRepository:
    def __init__(self, module: Any) -> None:
        self.module = module

    def _clamp_pagination(self, limit: int | None, offset: int | None) -> tuple[int, int]:
        lim = TreasuryConfig.DEFAULT_LIMIT if limit is None else max(1, min(int(limit), TreasuryConfig.MAX_LIMIT))
        off = 0 if offset is None else max(0, int(offset))
        return lim, off

    async def get_stats(self, *, source_module: str | None = None) -> dict[str, Any]:
        async with self.module.app.db.get_session() as session:
            journals_count = int((await session.execute(select(func.count(TreasuryJournalModel.id)))).scalar() or 0)
            total_balance = float(
                (await session.execute(select(func.coalesce(func.sum(TreasuryJournalModel.current_balance), 0)).where(TreasuryJournalModel.is_active.is_(True)))).scalar()
                or 0
            )
            tx_base = select(TreasuryTransactionModel)
            if source_module:
                tx_base = tx_base.where(TreasuryTransactionModel.source_module == source_module.strip())
            sub = tx_base.subquery()
            total_in = float((await session.execute(select(func.coalesce(func.sum(sub.c.amount), 0)).where(sub.c.transaction_type == "inflow"))).scalar() or 0)
            total_out = float((await session.execute(select(func.coalesce(func.sum(sub.c.amount), 0)).where(sub.c.transaction_type == "outflow"))).scalar() or 0)
            tx_count = int((await session.execute(select(func.count()).select_from(sub))).scalar() or 0)
            unreconciled = int(
                (await session.execute(select(func.count()).select_from(sub).where(sub.c.is_reconciled.is_(False)))).scalar() or 0
            )
            return {
                "journals": journals_count,
                "transactions": tx_count,
                "total_balance": round(total_balance, 2),
                "total_inflow": round(total_in, 2),
                "total_outflow": round(total_out, 2),
                "unreconciled_count": unreconciled,
            }

    async def count_tx_by_prefix(self, prefix: str, session: Any = None) -> int:
        stmt = select(func.count(TreasuryTransactionModel.id)).where(TreasuryTransactionModel.reference.like(f"{prefix}%"))
        if session is not None:
            return int((await session.execute(stmt)).scalar() or 0)
        async with self.module.app.db.get_session() as own:
            return int((await own.execute(stmt)).scalar() or 0)

    # ─── Journals ──────────────────────────────────────────────────────────────

    async def list_journals(self, *, active_only: bool = False) -> list[TreasuryJournalModel]:
        async with self.module.app.db.get_session() as session:
            stmt = select(TreasuryJournalModel)
            if active_only:
                stmt = stmt.where(TreasuryJournalModel.is_active.is_(True))
            rows = (await session.execute(stmt.order_by(TreasuryJournalModel.name.asc()))).scalars().all()
            return list(rows)

    async def get_journal(self, journal_id: str, session: Any = None) -> TreasuryJournalModel | None:
        if session is not None:
            return (await session.execute(select(TreasuryJournalModel).where(TreasuryJournalModel.id == journal_id))).scalar_one_or_none()
        async with self.module.app.db.get_session() as own:
            return (await own.execute(select(TreasuryJournalModel).where(TreasuryJournalModel.id == journal_id))).scalar_one_or_none()

    async def get_journal_by_code(self, code: str, session: Any = None) -> TreasuryJournalModel | None:
        norm = code.strip().upper()
        if session is not None:
            return (await session.execute(select(TreasuryJournalModel).where(TreasuryJournalModel.code == norm))).scalar_one_or_none()
        async with self.module.app.db.get_session() as own:
            return (await own.execute(select(TreasuryJournalModel).where(TreasuryJournalModel.code == norm))).scalar_one_or_none()

    async def create_journal(self, data: dict[str, Any]) -> TreasuryJournalModel:
        async with self.module.app.db.get_session() as session:
            obj = TreasuryJournalModel(**data)
            session.add(obj)
            await session.commit()
            await session.refresh(obj)
            return obj

    async def count_journal_transactions(self, journal_id: str, session: Any) -> int:
        return int(
            (await session.execute(select(func.count(TreasuryTransactionModel.id)).where(TreasuryTransactionModel.journal_id == journal_id))).scalar()
            or 0
        )

    async def delete_journal(self, journal_id: str, session: Any) -> None:
        await session.execute(sqla_delete(TreasuryJournalModel).where(TreasuryJournalModel.id == journal_id))

    # ─── Transactions ──────────────────────────────────────────────────────────

    async def list_transactions(
        self,
        *,
        search: str | None = None,
        journal_id: str | None = None,
        transaction_type: str | None = None,
        source_module: str | None = None,
        limit: int | None = None,
        offset: int | None = None,
    ) -> tuple[list[TreasuryTransactionModel], int]:
        lim, off = self._clamp_pagination(limit, offset)
        async with self.module.app.db.get_session() as session:
            stmt = select(TreasuryTransactionModel)
            if journal_id:
                stmt = stmt.where(TreasuryTransactionModel.journal_id == journal_id.strip())
            if transaction_type in TreasuryConfig.VALID_TX_TYPES:
                stmt = stmt.where(TreasuryTransactionModel.transaction_type == transaction_type)
            if source_module:
                stmt = stmt.where(TreasuryTransactionModel.source_module == source_module.strip())
            if search:
                q = search.strip().lower()
                stmt = stmt.where(
                    or_(
                        func.lower(TreasuryTransactionModel.reference).contains(q),
                        func.lower(TreasuryTransactionModel.label).contains(q),
                        func.lower(func.coalesce(TreasuryTransactionModel.partner_name, "")).contains(q),
                        func.lower(func.coalesce(TreasuryTransactionModel.source_reference, "")).contains(q),
                        func.lower(TreasuryTransactionModel.source_module).contains(q),
                    )
                )
            total = int((await session.execute(select(func.count()).select_from(stmt.subquery()))).scalar() or 0)
            rows = (
                await session.execute(
                    stmt.order_by(TreasuryTransactionModel.transaction_date.desc(), TreasuryTransactionModel.created_at.desc())
                    .limit(lim)
                    .offset(off)
                )
            ).scalars().all()
            return list(rows), total

    async def get_transaction(self, tx_id: str, session: Any = None) -> TreasuryTransactionModel | None:
        if session is not None:
            return (await session.execute(select(TreasuryTransactionModel).where(TreasuryTransactionModel.id == tx_id))).scalar_one_or_none()
        async with self.module.app.db.get_session() as own:
            return (await own.execute(select(TreasuryTransactionModel).where(TreasuryTransactionModel.id == tx_id))).scalar_one_or_none()

    async def create_transaction(self, data: dict[str, Any], session: Any) -> TreasuryTransactionModel:
        obj = TreasuryTransactionModel(**data)
        session.add(obj)
        await session.flush()
        await session.refresh(obj)
        return obj

    async def delete_transaction(self, tx_id: str, session: Any) -> None:
        await session.execute(sqla_delete(TreasuryTransactionModel).where(TreasuryTransactionModel.id == tx_id))
