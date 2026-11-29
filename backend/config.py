"""應用程式路徑與預設設定。"""

from __future__ import annotations

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "trading.db"
PROFILES_DIR = PROJECT_ROOT / "configs" / "profiles"
SOURCE_ARCHIVE_DIR = PROJECT_ROOT / "data" / "source_archive"
BACKUP_DIR = PROJECT_ROOT / "data" / "backups"
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "output"

ALGORITHM_VERSION = "fifo_v3_two_pass_same_day_reconcile"
CASH_SAME_DAY_POLICY = "prior_inventory_then_same_day_reconcile"
REPORT_SCHEMA_VERSION = "detail_aw_v1"


def resolve_db_path(cli_path: str | None = None) -> Path:
    """依 CLI 參數或環境變數解析資料庫路徑。"""
    if cli_path:
        return Path(cli_path).expanduser().resolve()
    env = os.environ.get("TRADING_DB_PATH")
    if env:
        return Path(env).expanduser().resolve()
    return DEFAULT_DB_PATH.resolve()


def resolve_source_archive_dir(cli_path: str | None = None) -> Path:
    """依 CLI 參數或 ``TRADING_SOURCE_ARCHIVE_DIR`` 解析來源歸檔目錄。

    預設為產品 ``data/source_archive``；UAT／測試應覆寫以免混入正式歸檔。
    """
    if cli_path:
        return Path(cli_path).expanduser().resolve()
    env = os.environ.get("TRADING_SOURCE_ARCHIVE_DIR")
    if env:
        return Path(env).expanduser().resolve()
    return SOURCE_ARCHIVE_DIR.resolve()
