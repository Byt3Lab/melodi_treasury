"""
modules/melodi_treasury/models/treasury_model.py
================================================
Modèles autonomes de trésorerie (Journaux/Comptes de liquidités & Transactions).
- Zéro FK SQL physique inter-modules (`branch_id`, `payment_id`, `invoice_id`, `created_by` sont logiques).
- Traçabilité d'origine complète (`source_module`, `source_entity_type`, `source_entity_id`, `source_reference`, `source_url`, `metadata_json`).
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Optional

from sqlalchemy import CheckConstraint, ForeignKey, Index, Numeric, UniqueConstraint
from core.orm.model import (
    BaseModel,
    Boolean,
    DateTime,
    Mapped,
    String,
    Text,
    mapped_column,
    relationship,
)
from modules.melodi_treasury.config import TreasuryConfig, TreasuryTables


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _loads_json(raw: str | None, fallback: Any) -> Any:
    if not raw:
        return fallback
    try:
        return json.loads(raw)
    except Exception:
        return fallback


class TreasuryJournalModel(BaseModel):
    """Compte de trésorerie : Caisse physique, Compte bancaire ou Compte Mobile Money."""

    __tablename__ = TreasuryTables.JOURNALS
    __table_args__ = (
        UniqueConstraint("code", name=f"uq_{TreasuryTables.JOURNALS}_code"),
        Index(f"ix_{TreasuryTables.JOURNALS}_type_active", "journal_type", "is_active"),
        Index(f"ix_{TreasuryTables.JOURNALS}_source_module", "source_module"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    code: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    journal_type: Mapped[str] = mapped_column(String(24), default="cash", nullable=False)
    currency_code: Mapped[str] = mapped_column(String(3), default=TreasuryConfig.DEFAULT_CURRENCY, nullable=False)

    opening_balance: Mapped[Decimal] = mapped_column(Numeric(15, 2), default=Decimal("0.00"), nullable=False)
    current_balance: Mapped[Decimal] = mapped_column(Numeric(15, 2), default=Decimal("0.00"), nullable=False)

    account_number: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    bank_name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    branch_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    source_module: Mapped[str] = mapped_column(
        String(80), default=TreasuryConfig.DEFAULT_SOURCE_MODULE, nullable=False
    )
    source_reference: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=_utcnow, onupdate=_utcnow, nullable=False
    )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "code": self.code,
            "name": self.name,
            "journal_type": self.journal_type,
            "currency_code": self.currency_code,
            "opening_balance": float(self.opening_balance),
            "current_balance": float(self.current_balance),
            "account_number": self.account_number,
            "bank_name": self.bank_name,
            "branch_id": self.branch_id,
            "is_active": bool(self.is_active),
            "source_module": self.source_module,
            "source_reference": self.source_reference,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class TreasuryTransactionModel(BaseModel):
    """Mouvement de trésorerie (encaissement `inflow` ou décaissement `outflow`)."""

    __tablename__ = TreasuryTables.TRANSACTIONS
    __table_args__ = (
        UniqueConstraint("reference", name=f"uq_{TreasuryTables.TRANSACTIONS}_reference"),
        CheckConstraint("amount > 0", name=f"ck_{TreasuryTables.TRANSACTIONS}_amount_pos"),
        Index(f"ix_{TreasuryTables.TRANSACTIONS}_journal_date", "journal_id", "transaction_date"),
        Index(f"ix_{TreasuryTables.TRANSACTIONS}_source_module", "source_module"),
        Index(
            f"ix_{TreasuryTables.TRANSACTIONS}_source_entity",
            "source_module",
            "source_entity_type",
            "source_entity_id",
        ),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    reference: Mapped[str] = mapped_column(String(60), nullable=False)
    journal_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey(
            f"{TreasuryTables.JOURNALS}.id",
            name=f"fk_{TreasuryTables.TRANSACTIONS}_journal_id",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )
    transaction_type: Mapped[str] = mapped_column(String(16), default="inflow", nullable=False)  # inflow | outflow
    amount: Mapped[Decimal] = mapped_column(Numeric(15, 2), nullable=False)
    balance_after: Mapped[Decimal] = mapped_column(Numeric(15, 2), default=Decimal("0.00"), nullable=False)
    currency_code: Mapped[str] = mapped_column(String(3), default=TreasuryConfig.DEFAULT_CURRENCY, nullable=False)

    label: Mapped[str] = mapped_column(String(220), nullable=False)
    partner_name: Mapped[Optional[str]] = mapped_column(String(180), nullable=True)
    transaction_date: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, nullable=False)

    is_reconciled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    reconciled_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    # Identifiants logiques optionnels inter-modules
    payment_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    invoice_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    branch_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)

    # Traçabilité d'origine inter-modules
    source_module: Mapped[str] = mapped_column(
        String(80), default=TreasuryConfig.DEFAULT_SOURCE_MODULE, nullable=False
    )
    source_entity_type: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    source_entity_id: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    source_reference: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    source_url: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    metadata_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    created_by: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, nullable=False)

    journal: Mapped["TreasuryJournalModel"] = relationship("TreasuryJournalModel", lazy="selectin")

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "reference": self.reference,
            "journal_id": self.journal_id,
            "journal_name": self.journal.name if getattr(self, "journal", None) else None,
            "journal_code": self.journal.code if getattr(self, "journal", None) else None,
            "transaction_type": self.transaction_type,
            "amount": float(self.amount),
            "balance_after": float(self.balance_after),
            "currency_code": self.currency_code,
            "label": self.label,
            "partner_name": self.partner_name,
            "transaction_date": self.transaction_date.isoformat() if self.transaction_date else None,
            "is_reconciled": bool(self.is_reconciled),
            "reconciled_at": self.reconciled_at.isoformat() if self.reconciled_at else None,
            "payment_id": self.payment_id,
            "invoice_id": self.invoice_id,
            "branch_id": self.branch_id,
            "source_module": self.source_module,
            "source_entity_type": self.source_entity_type,
            "source_entity_id": self.source_entity_id,
            "source_reference": self.source_reference,
            "source_url": self.source_url,
            "metadata": _loads_json(self.metadata_json, {}),
            "created_by": self.created_by,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
