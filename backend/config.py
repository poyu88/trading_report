"""應用程式路徑與預設設定。"""

from __future__ import annotations

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
# 正式 reserved 路徑（產品日後建立全新正式庫時使用；寫入閘門仍拒絕）
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "trading.db"
# 開發／測試期 CLI 預設（隔離 uat；可持續重用；不覆寫既有 DB）
DEFAULT_DEV_TW_DB_PATH = PROJECT_ROOT / "data" / "uat" / "tw_dev.db"
PROFILES_DIR = PROJECT_ROOT / "configs" / "profiles"
SOURCE_ARCHIVE_DIR = PROJECT_ROOT / "data" / "source_archive"
BACKUP_DIR = PROJECT_ROOT / "data" / "backups"
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "output"

ALGORITHM_VERSION = "fifo_v3_two_pass_same_day_reconcile"
CASH_SAME_DAY_POLICY = "prior_inventory_then_same_day_reconcile"
REPORT_SCHEMA_VERSION = "detail_aw_v1"


def resolve_db_path(cli_path: str | None = None) -> Path:
    """依 CLI 參數或環境變數解析資料庫路徑。

    未指定時使用開發預設 ``DEFAULT_DEV_TW_DB_PATH``（非正式 reserved
    ``DEFAULT_DB_PATH``）。正式路徑仍可經 ``--db``／``TRADING_DB_PATH`` 明示，
    但 workflow 寫入閘門會拒絕。
    """
    if cli_path:
        return Path(cli_path).expanduser().resolve()
    env = os.environ.get("TRADING_DB_PATH")
    if env:
        return Path(env).expanduser().resolve()
    return DEFAULT_DEV_TW_DB_PATH.resolve()


def ensure_dev_tw_db(db_path: Path | None = None) -> Path:
    """確保台股開發／隔離 DB 存在 schema；不覆寫、不刪除既有檔。

    Args:
        db_path: 目標路徑；預設 ``DEFAULT_DEV_TW_DB_PATH``。

    Returns:
        解析後的絕對路徑。

    Raises:
        TradingReportError: 路徑未通過隔離閘門。
    """
    from backend.db.session import init_db
    from backend.services.batch_workflow_service import assert_isolated_db_path

    target = (db_path or DEFAULT_DEV_TW_DB_PATH).expanduser().resolve()
    assert_isolated_db_path(target)
    if not target.exists():
        init_db(target)
    else:
        from backend.db.schema_compat import assert_tw_db_schema_compatible

        assert_tw_db_schema_compatible(target)
    return target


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
