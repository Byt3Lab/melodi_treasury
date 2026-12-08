from __future__ import annotations

from core import get_prefix_table
from core.db.base_module_tables import BaseModuleTables

MODULE_NAME = "melodi_treasury"
PREFIX_TABLE = get_prefix_table(MODULE_NAME)


class TreasuryTables(BaseModuleTables):
    """Tables SQL dynamiquement préfixées pour melodi_treasury."""

    JOURNALS = f"{PREFIX_TABLE}journals"
    TRANSACTIONS = f"{PREFIX_TABLE}transactions"


class TreasuryConfig:
    DEFAULT_LIMIT = 50
    MAX_LIMIT = 500
    DEFAULT_CURRENCY = "XAF"
    DEFAULT_SOURCE_MODULE = "melodi_treasury"
    VALID_JOURNAL_TYPES = ("cash", "bank", "mobile_money", "other")
    VALID_TX_TYPES = ("inflow", "outflow")
