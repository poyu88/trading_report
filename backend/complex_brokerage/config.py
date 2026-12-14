"""複委託產品路徑與隔離閘門。"""

from __future__ import annotations

import os
from pathlib import Path

from backend.config import (
    DEFAULT_DB_PATH,
    PROJECT_ROOT,
    assert_path_contained,
    formal_cb_db_path,
    guard_dev_away_from_private,
    guard_operational_path,
    reserved_cb_db_path,
    reserved_tw_db_path,
)
from backend.domain.exceptions import TradingReportError

# 正式 reserved 路徑（外部根未設定時之 repo 相對）；開發模式寫入閘門拒絕。
DEFAULT_CB_DB_PATH = PROJECT_ROOT / "data" / "complex_brokerage.db"
# 開發／測試期 CLI／選單預設（隔離 uat；可持續重用）
DEFAULT_DEV_CB_DB_PATH = (
    PROJECT_ROOT / "data" / "uat" / "complex_brokerage" / "cb_dev.db"
)
CB_PROFILES_DIR = PROJECT_ROOT / "configs" / "profiles"
CB_SOURCE_ARCHIVE_DIR = PROJECT_ROOT / "data" / "cb_source_archive"


def resolve_cb_db_path(cli_path: str | None = None) -> Path:
    """解析複委託 DB 路徑（CLI 或 ``COMPLEX_BROKERAGE_DB_PATH``）。

    未指定時使用開發預設 ``DEFAULT_DEV_CB_DB_PATH``（非正式
    ``DEFAULT_CB_DB_PATH``）。開發模式不得解析至正式外部根內路徑。
    """
    if cli_path:
        return guard_dev_away_from_private(
            Path(cli_path).expanduser().resolve(), production=False
        )
    env = os.environ.get("COMPLEX_BROKERAGE_DB_PATH")
    if env:
        return guard_dev_away_from_private(
            Path(env).expanduser().resolve(), production=False
        )
    return guard_dev_away_from_private(
        DEFAULT_DEV_CB_DB_PATH.expanduser().resolve(), production=False
    )


def resolve_cb_production_db_path(cli_path: str | None = None) -> Path:
    """正式複委託模式僅允許外部根下 ``data/complex_brokerage.db``。

    須有效 ``TRADING_REPORT_PRIVATE_ROOT``；禁止回退開發工作區。
    """
    formal = formal_cb_db_path(production=True)
    if cli_path:
        resolved = Path(cli_path).expanduser().resolve()
        if resolved != formal:
            raise TradingReportError(
                "正式複委託模式僅允許外部根下的 data/complex_brokerage.db；"
                "請勿以 --production 指向開發／測試庫或其他產品庫"
            )
        return resolved
    return formal


def ensure_dev_cb_db(db_path: Path | None = None) -> Path:
    """確保複委託開發／隔離 DB 存在 schema；不覆寫、不刪除既有檔。

    Args:
        db_path: 目標路徑；預設 ``DEFAULT_DEV_CB_DB_PATH``。

    Returns:
        解析後且通過隔離閘門的絕對路徑。

    Raises:
        TradingReportError: 路徑未通過隔離閘門。
    """
    from backend.complex_brokerage.db.session import init_cb_db

    target = (db_path or DEFAULT_DEV_CB_DB_PATH).expanduser().resolve()
    assert_cb_isolated_db_path(target)
    if not target.exists():
        init_cb_db(target, use_alembic=True)
    return target


def resolve_cb_source_archive_dir(cli_path: str | None = None) -> Path:
    """複委託來源歸檔目錄。

    正式 CLI 模式預設外部根；開發模式預設專案路徑，且不得指向外部根。
    """
    from backend.config import resolve_private_root
    from backend.services.batch_workflow_service import production_cli_mode

    production = production_cli_mode()
    if cli_path:
        return guard_operational_path(
            Path(cli_path).expanduser().resolve(),
            production=production,
            label="複委託來源歸檔",
        )
    env = os.environ.get("COMPLEX_BROKERAGE_SOURCE_ARCHIVE_DIR")
    if env:
        return guard_operational_path(
            Path(env).expanduser().resolve(),
            production=production,
            label="複委託來源歸檔",
        )
    if production:
        private = resolve_private_root(required=True)
        assert private is not None
        return assert_path_contained(
            private / "data" / "cb_source_archive",
            private,
            label="正式複委託來源歸檔",
        )
    return guard_dev_away_from_private(
        CB_SOURCE_ARCHIVE_DIR.expanduser().resolve(), production=False
    )


def _has_exact_uat_path_segment(resolved: Path) -> bool:
    """路徑分段精確等於 ``uat``（非 ``non_uat``／``evaluation`` 等子字串）。"""
    return any(part.lower() == "uat" for part in resolved.parts)


def _is_uat_prefixed_db_filename(resolved: Path) -> bool:
    """Workflow §2.8：``data/uat_<主題>.db`` 檔名型。"""
    name = resolved.name.lower()
    return name.startswith("uat_") and name.endswith(".db")


def is_cb_allowed_isolation_location(resolved: Path) -> bool:
    """合法隔離範圍：精確 ``uat`` 路徑分段，或 ``uat_*.db`` 檔名。"""
    return _has_exact_uat_path_segment(resolved) or _is_uat_prefixed_db_filename(
        resolved
    )


def assert_cb_isolated_db_path(db_path: Path) -> Path:
    """拒絕正式庫與非合法隔離路徑；不以裸 ``uat`` 子字串判定。

    明示正式 CLI 模式時，僅放行複委託正式路徑（外部根或 repo 相對 reserved）。
    開發模式一律拒絕正式外部根內任何 DB（含 UAT 命名）。
    """
    from backend.services.batch_workflow_service import production_cli_mode

    resolved = db_path.expanduser().resolve()
    if production_cli_mode():
        prod_cb = formal_cb_db_path(production=True)
        if resolved == prod_cb:
            return resolved
    else:
        guard_dev_away_from_private(resolved, production=False)
    if resolved == reserved_tw_db_path() or resolved == DEFAULT_DB_PATH.resolve():
        raise TradingReportError(
            "拒絕使用台股正式 data/trading.db；複委託請使用隔離產品 DB"
        )
    if resolved == reserved_cb_db_path() or resolved == DEFAULT_CB_DB_PATH.resolve():
        raise TradingReportError(
            "拒絕使用正式 data/complex_brokerage.db；開發模式僅允許 disposable／UAT DB"
        )
    # 複委託產品永不寫入檔名 trading.db（即使位於 uat 分段下）
    if resolved.name.lower() == "trading.db":
        raise TradingReportError(
            f"複委託拒絕目標檔名 trading.db：{resolved}；請改用隔離複委託 DB 檔名"
        )
    if (
        resolved.name.lower() == "complex_brokerage.db"
        and not is_cb_allowed_isolation_location(resolved)
    ):
        raise TradingReportError(
            f"資料庫路徑疑似複委託正式庫：{resolved}；"
            "請改用含路徑分段 uat 或檔名 uat_*.db 的隔離路徑"
        )
    if not is_cb_allowed_isolation_location(resolved):
        raise TradingReportError(
            f"資料庫路徑不在合法隔離範圍（須含路徑分段 uat 或檔名 uat_*.db）："
            f"{resolved}"
        )
    return resolved
