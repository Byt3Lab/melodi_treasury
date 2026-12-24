from __future__ import annotations

from core.db.partitioning import ensure_partitioned_table_pg, is_postgresql_session
from modules.melodi_treasury.config import TreasuryTables


def build_treasury_transactions_pg_ddl() -> str:
    journals_table = TreasuryTables.JOURNALS
    return f"""
CREATE TABLE IF NOT EXISTS {{schema}}.{{table}} (
    id VARCHAR(64) NOT NULL,
    reference VARCHAR(60) NOT NULL,
    journal_id VARCHAR(64) NOT NULL REFERENCES {{schema}}.{journals_table}(id) ON DELETE RESTRICT,
    transaction_type VARCHAR(16) NOT NULL DEFAULT 'inflow',
    amount NUMERIC(15, 2) NOT NULL CHECK (amount > 0),
    balance_after NUMERIC(15, 2) NOT NULL DEFAULT 0.00,
    currency_code VARCHAR(3) NOT NULL DEFAULT 'XAF',
    label VARCHAR(220) NOT NULL,
    partner_name VARCHAR(180),
    transaction_date TIMESTAMP NOT NULL DEFAULT NOW(),
    is_reconciled BOOLEAN NOT NULL DEFAULT FALSE,
    reconciled_at TIMESTAMP,
    payment_id VARCHAR(64),
    invoice_id VARCHAR(64),
    branch_id VARCHAR(64),
    source_module VARCHAR(80) NOT NULL DEFAULT 'melodi_treasury',
    source_entity_type VARCHAR(80),
    source_entity_id VARCHAR(120),
    source_reference VARCHAR(120),
    source_url VARCHAR(255),
    metadata_json TEXT,
    created_by VARCHAR(64),
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    PRIMARY KEY (id, created_at),
    UNIQUE (reference, created_at)
) PARTITION BY RANGE (created_at)
"""


TREASURY_TRANSACTIONS_PG_INDEXES = [
    "CREATE INDEX IF NOT EXISTS ix_{table}_journal_date ON {schema}.{table} (journal_id, transaction_date)",
    "CREATE INDEX IF NOT EXISTS ix_{table}_source_module ON {schema}.{table} (source_module)",
    "CREATE INDEX IF NOT EXISTS ix_{table}_source_entity ON {schema}.{table} (source_module, source_entity_type, source_entity_id)",
    "CREATE INDEX IF NOT EXISTS ix_{table}_created_at ON {schema}.{table} (created_at)",
]


async def migrate(options: dict) -> bool:
    migration = options.get("migration")
    session = getattr(migration, "current_session", None)
    if not is_postgresql_session(session):
        return True
    await ensure_partitioned_table_pg(
        session,
        TreasuryTables.TRANSACTIONS,
        build_treasury_transactions_pg_ddl(),
        index_sqls=TREASURY_TRANSACTIONS_PG_INDEXES,
    )
    return True
