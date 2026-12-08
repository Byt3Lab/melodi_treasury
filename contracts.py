from __future__ import annotations

from typing import Any, Optional, TypedDict


class RecordTransactionPayload(TypedDict, total=False):
    journal_id: str
    transaction_type: str
    amount: float | str
    label: str
    partner_name: str
    transaction_date: str
    payment_id: str
    invoice_id: str
    branch_id: str
    source_module: str
    source_entity_type: str
    source_entity_id: str
    source_reference: str
    source_url: str
    metadata: dict[str, Any]


class TransferPayload(TypedDict, total=False):
    from_journal_id: str
    to_journal_id: str
    amount: float | str
    label: str
    source_module: str
    source_reference: str
