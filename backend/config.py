"""應用程式路徑與預設設定。"""

from __future__ import annotations

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
# 正式台股路徑（外部根未設定時之 repo 相對 reserved）；僅 ``--production`` 明示時允許寫入。
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "trading.db"
# 開發／測試期 CLI 預設（隔離 uat；可持續重用；不覆寫既有 DB）
DEFAULT_DEV_TW_DB_PATH = PROJECT_ROOT / "data" / "uat" / "tw_dev.db"
PROFILES_DIR = PROJECT_ROOT / "configs" / "profiles"
SOURCE_ARCHIVE_DIR = PROJECT_ROOT / "data" / "source_archive"
BACKUP_DIR = PROJECT_ROOT / "data" / "backups"
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "output"
DEFAULT_INPUT_DIR = PROJECT_ROOT / "input"

ALGORITHM_VERSION = "fifo_v3_two_pass_same_day_reconcile"
CASH_SAME_DAY_POLICY = "prior_inventory_then_same_day_reconcile"
REPORT_SCHEMA_VERSION = "detail_aw_v1"

PRIVATE_ROOT_ENV = "TRADING_REPORT_PRIVATE_ROOT"


def resolve_private_root(*, required: bool = False) -> Path | None:
    """解析正式資料外部根 ``TRADING_REPORT_PRIVATE_ROOT``。

    Args:
        required: True 時未設定即失敗（正式模式用）。

    Returns:
        可用的絕對目錄路徑；未設定且 ``required=False`` 時回傳 ``None``。

    Raises:
        TradingReportError: 未設定（且 required）、路徑無效、非目錄或不可用。
            設定了但不可用時**禁止**靜默回退開發工作區。
    """
    from backend.domain.exceptions import TradingReportError

    raw = os.environ.get(PRIVATE_ROOT_ENV)
    if raw is None or not str(raw).strip():
        if required:
            raise TradingReportError(
                "正式模式須設定環境變數 TRADING_REPORT_PRIVATE_ROOT 為可用的"
                "正式資料外部根目錄；禁止回退至開發工作區"
            )
        return None
    try:
        root = Path(raw).expanduser().resolve()
    except OSError as exc:
        raise TradingReportError(
            f"TRADING_REPORT_PRIVATE_ROOT 無效或不可用：{raw}"
        ) from exc
    if not root.exists():
        raise TradingReportError(
            f"TRADING_REPORT_PRIVATE_ROOT 不存在或不可用：{root}"
        )
    if not root.is_dir():
        raise TradingReportError(
            f"TRADING_REPORT_PRIVATE_ROOT 須為目錄：{root}"
        )
    if not os.access(root, os.R_OK):
        raise TradingReportError(
            f"TRADING_REPORT_PRIVATE_ROOT 不可用（無法讀取）：{root}"
        )
    return root


def formal_tw_db_path(*, production: bool = False) -> Path:
    """正式台股 DB 路徑（相對布局根之 ``data/trading.db``）。"""
    private = resolve_private_root(required=production)
    if private is not None:
        return (private / "data" / "trading.db").resolve()
    return DEFAULT_DB_PATH.expanduser().resolve()


def formal_cb_db_path(*, production: bool = False) -> Path:
    """正式複委託 DB 路徑（相對布局根之 ``data/complex_brokerage.db``）。"""
    private = resolve_private_root(required=production)
    if private is not None:
        return (private / "data" / "complex_brokerage.db").resolve()
    from backend.complex_brokerage.config import DEFAULT_CB_DB_PATH

    return DEFAULT_CB_DB_PATH.expanduser().resolve()


def formal_backup_dir(*, production: bool = False) -> Path:
    """正式產品備份目錄（``data/backups``）。"""
    private = resolve_private_root(required=production)
    if private is not None:
        return (private / "data" / "backups").resolve()
    return BACKUP_DIR.expanduser().resolve()


def formal_input_dir(*, production: bool = False) -> Path:
    """正式／預設匯入根（``input``）。"""
    private = resolve_private_root(required=production)
    if private is not None:
        return (private / "input").resolve()
    return DEFAULT_INPUT_DIR.expanduser().resolve()


def formal_output_dir(*, production: bool = False) -> Path:
    """正式／預設輸出根（``output``）。"""
    private = resolve_private_root(required=production)
    if private is not None:
        return (private / "output").resolve()
    return DEFAULT_OUTPUT_DIR.expanduser().resolve()


def formal_source_archive_dir(*, production: bool = False) -> Path:
    """台股來源歸檔目錄預設。"""
    private = resolve_private_root(required=production)
    if private is not None:
        return (private / "data" / "source_archive").resolve()
    return SOURCE_ARCHIVE_DIR.expanduser().resolve()


def formal_settings_path(*, production: bool = False) -> Path:
    """私人 workflow 設定檔預設路徑。"""
    private = resolve_private_root(required=production)
    if private is not None:
        return (private / "data" / "user_workflow_settings.json").resolve()
    return (PROJECT_ROOT / "data" / "user_workflow_settings.json").resolve()


def resolve_cli_output_dir(
    cli_path: str | None,
    *,
    production: bool = False,
) -> Path:
    """解析 CLI ``--output-dir``。

    正式模式若未覆寫（``None`` 或仍為專案預設 ``output``），改用外部根下 ``output``，
    避免正式報表靜默寫入開發工作區。
    """
    if cli_path is None or not str(cli_path).strip():
        return formal_output_dir(production=production)
    resolved = Path(cli_path).expanduser().resolve()
    if production and resolved == DEFAULT_OUTPUT_DIR.resolve():
        return formal_output_dir(production=True)
    return resolved


def resolve_cli_input_dir(
    cli_path: str | None,
    *,
    production: bool = False,
) -> Path:
    """解析 CLI ``--input-dir``；正式模式專案預設 ``input`` 改映至外部根。"""
    if cli_path is None or not str(cli_path).strip():
        return formal_input_dir(production=production)
    resolved = Path(cli_path).expanduser().resolve()
    if production and resolved == DEFAULT_INPUT_DIR.resolve():
        return formal_input_dir(production=True)
    return resolved


def resolve_db_path(cli_path: str | None = None, *, production: bool = False) -> Path:
    """依 CLI 參數或環境變數解析資料庫路徑。

    未指定且非正式模式時使用開發預設 ``DEFAULT_DEV_TW_DB_PATH``。
    ``production=True`` 時預設正式路徑（須有效 ``TRADING_REPORT_PRIVATE_ROOT``），
    且拒絕其他路徑；**禁止**回退開發工作區。
    非正式模式下正式路徑仍可經 ``--db``／``TRADING_DB_PATH`` 明示，
    但寫入閘門會拒絕。
    """
    if production:
        from backend.domain.exceptions import TradingReportError

        formal = formal_tw_db_path(production=True)
        if cli_path:
            resolved = Path(cli_path).expanduser().resolve()
            if resolved != formal:
                raise TradingReportError(
                    "正式模式僅允許外部根下的 data/trading.db；"
                    "請勿以 --production 指向開發／測試庫或開發工作區路徑"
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
        db_path: 目標路徑；預設為 ``formal_tw_db_path(production=True)``。

    Returns:
        解析後的絕對路徑。

    Raises:
        TradingReportError: 非正式路徑、檔案不存在或 schema 不相容。
    """
    from backend.db.schema_compat import assert_tw_db_schema_compatible
    from backend.domain.exceptions import TradingReportError
    from backend.services.batch_workflow_service import assert_cli_db_access

    target = (db_path or formal_tw_db_path(production=True)).expanduser().resolve()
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

    未覆寫時：若已設定外部根則用外部根下 ``data/source_archive``，
    否則為專案 ``data/source_archive``。
    """
    if cli_path:
        return Path(cli_path).expanduser().resolve()
    env = os.environ.get("TRADING_SOURCE_ARCHIVE_DIR")
    if env:
        return Path(env).expanduser().resolve()
    return formal_source_archive_dir(production=False)
