"""複委託產品路徑與隔離閘門。"""

from __future__ import annotations

import os
from pathlib import Path

from backend.config import DEFAULT_DB_PATH, PROJECT_ROOT
from backend.domain.exceptions import TradingReportError

DEFAULT_CB_DB_PATH = PROJECT_ROOT / "data" / "complex_brokerage.db"
CB_PROFILES_DIR = PROJECT_ROOT / "configs" / "profiles"
CB_SOURCE_ARCHIVE_DIR = PROJECT_ROOT / "data" / "cb_source_archive"


def resolve_cb_db_path(cli_path: str | None = None) -> Path:
    """解析複委託 DB 路徑（CLI 或 ``COMPLEX_BROKERAGE_DB_PATH``）。"""
    if cli_path:
        return Path(cli_path).expanduser().resolve()
    env = os.environ.get("COMPLEX_BROKERAGE_DB_PATH")
    if env:
        return Path(env).expanduser().resolve()
    return DEFAULT_CB_DB_PATH.resolve()


def resolve_cb_source_archive_dir(cli_path: str | None = None) -> Path:
    """複委託來源歸檔目錄。"""
    if cli_path:
        return Path(cli_path).expanduser().resolve()
    env = os.environ.get("COMPLEX_BROKERAGE_SOURCE_ARCHIVE_DIR")
    if env:
        return Path(env).expanduser().resolve()
    return CB_SOURCE_ARCHIVE_DIR.resolve()


def assert_cb_isolated_db_path(db_path: Path) -> Path:
    """拒絕台股正式庫與非 UAT 之複委託正式庫路徑。"""
    resolved = db_path.expanduser().resolve()
    if resolved == DEFAULT_DB_PATH.resolve():
        raise TradingReportError(
            "拒絕使用台股正式 data/trading.db；複委託請使用隔離產品 DB（含 uat）"
        )
    if resolved.name.lower() == "trading.db" and "uat" not in str(resolved).lower():
        raise TradingReportError(
            f"資料庫路徑疑似台股正式庫：{resolved}；請改用含 uat 的隔離路徑"
        )
    if resolved == DEFAULT_CB_DB_PATH.resolve():
        raise TradingReportError(
            "拒絕使用正式 data/complex_brokerage.db；Stage 2 僅允許 disposable／UAT DB"
        )
    if (
        resolved.name.lower() == "complex_brokerage.db"
        and "uat" not in str(resolved).lower()
    ):
        raise TradingReportError(
            f"資料庫路徑疑似複委託正式庫：{resolved}；請改用含 uat 的隔離路徑"
        )
    return resolved
