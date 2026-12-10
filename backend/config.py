"""應用程式路徑與預設設定。"""

from __future__ import annotations

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
# 正式台股路徑；預設 CLI 仍拒絕寫入，僅 ``--production`` 明示時允許。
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


def resolve_db_path(cli_path: str | None = None, *, production: bool = False) -> Path:
    """依 CLI 參數或環境變數解析資料庫路徑。

    未指定且非正式模式時使用開發預設 ``DEFAULT_DEV_TW_DB_PATH``。
    ``production=True`` 時預設正式 ``DEFAULT_DB_PATH``，且拒絕其他路徑。
    非正式模式下正式路徑仍可經 ``--db``／``TRADING_DB_PATH`` 明示，
    但寫入閘門會拒絕。
    """
    if production:
        from backend.domain.exceptions import TradingReportError

        formal = DEFAULT_DB_PATH.resolve()
        if cli_path:
            resolved = Path(cli_path).expanduser().resolve()
            if resolved != formal:
                raise TradingReportError(
                    "正式模式僅允許 data/trading.db；請勿以 --production 指向開發／測試庫"
                )
            return resolved
        return formal
    if cli_path:
        return Path(cli_path).expanduser().resolve()
    env = os.environ.get("TRADING_DB_PATH")
    if env:
        return Path(env).expanduser().resolve()
    return DEFAULT_DEV_TW_DB_PATH.resolve()


def ensure_production_tw_db(db_path: Path | None = None) -> Path:
    """確認正式台股 DB 已存在且 schema 相容；不自動以測試路徑建立。

    Args:
        db_path: 目標路徑；預設 ``DEFAULT_DB_PATH``。

    Returns:
        解析後的絕對路徑。

    Raises:
        TradingReportError: 非正式路徑、檔案不存在或 schema 不相容。
    """
    from backend.db.schema_compat import assert_tw_db_schema_compatible
    from backend.domain.exceptions import TradingReportError
    from backend.services.batch_workflow_service import assert_cli_db_access

    target = (db_path or DEFAULT_DB_PATH).expanduser().resolve()
    assert_cli_db_access(target, production=True)
    if not target.exists():
        raise TradingReportError(
            f"正式資料庫不存在：{target}。請先執行："
            " uv run python -m backend.cli --production db init"
        )
    assert_tw_db_schema_compatible(target)
    return target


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
