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


def _is_under(path: Path, root: Path) -> bool:
    """判斷 ``path``（已 resolve 為佳）是否位於 ``root`` 之內（含相等）。"""
    try:
        return path == root or path.is_relative_to(root)
    except (OSError, ValueError):
        return False


def assert_path_contained(path: Path, root: Path, *, label: str) -> Path:
    """確保路徑解析後仍位於外部根內（防 Junction／Symlink 越界）。"""
    from backend.domain.exceptions import TradingReportError

    resolved = path.expanduser().resolve()
    root_res = root.expanduser().resolve()
    if not _is_under(resolved, root_res):
        raise TradingReportError(
            f"{label}解析後越出正式資料外部根：{resolved}（根：{root_res}）"
        )
    return resolved


def guard_dev_away_from_private(path: Path, *, production: bool) -> Path:
    """開發模式禁止操作落在正式外部根內的路徑。"""
    from backend.domain.exceptions import TradingReportError

    resolved = path.expanduser().resolve()
    if production:
        return resolved
    private = resolve_private_root(required=False)
    if private is None:
        return resolved
    priv = private.resolve()
    if _is_under(resolved, priv):
        raise TradingReportError(
            "開發模式不得讀寫正式資料外部根（TRADING_REPORT_PRIVATE_ROOT）內的路徑；"
            "請使用專案內隔離路徑，或明示 --production"
        )
    return resolved


def guard_production_away_from_dev_workspace(
    path: Path, *, production: bool, label: str = "路徑"
) -> Path:
    """正式模式禁止將敏感操作路徑指向開發 Repository 工作區。

    Owner 仍可明示外部根外的合法匯入／匯出／備份目的地；不得把正式敏感資料
    落到受限制開發身分可任意存取的專案工作區。管理環境完整隔離見 VP-TR-010。
    """
    from backend.domain.exceptions import TradingReportError

    resolved = path.expanduser().resolve()
    if not production:
        return resolved
    proj = PROJECT_ROOT.resolve()
    if _is_under(resolved, proj):
        raise TradingReportError(
            f"正式模式不得將{label}指向開發工作區（受限制開發身分可存取）："
            f"{resolved}"
        )
    return resolved


def guard_operational_path(
    path: Path, *, production: bool, label: str = "路徑"
) -> Path:
    """各入口共用：開發拒正式根；正式拒開發工作區。"""
    resolved = guard_dev_away_from_private(path, production=production)
    return guard_production_away_from_dev_workspace(
        resolved, production=production, label=label
    )


def resolve_private_root(*, required: bool = False) -> Path | None:
    """解析正式資料外部根 ``TRADING_REPORT_PRIVATE_ROOT``。

    Args:
        required: True 時未設定即失敗（正式模式用）。

    Returns:
        可用的**絕對**目錄路徑（已 resolve）；未設定且 ``required=False`` 時回傳 ``None``。

    Raises:
        TradingReportError: 未設定（且 required）、非絕對路徑、無效、與開發工作區重疊、
            非目錄或不可用。設定了但不可用時**禁止**靜默回退開發工作區。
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
    candidate = Path(raw).expanduser()
    if not candidate.is_absolute():
        raise TradingReportError(
            "TRADING_REPORT_PRIVATE_ROOT 須為絕對路徑（不得使用相對路徑）"
        )
    try:
        root = candidate.resolve()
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
    proj = PROJECT_ROOT.resolve()
    if root == proj or _is_under(root, proj) or _is_under(proj, root):
        raise TradingReportError(
            "TRADING_REPORT_PRIVATE_ROOT 不得與開發 Repository／工作區重疊"
        )
    return root


def reserved_tw_db_path() -> Path:
    """台股正式 reserved **身分**（閘門比對用）。

    已設定外部根時指向外部根 ``data/trading.db``；否則為專案相對 reserved。
    **不是**開發模式操作預設路徑。
    """
    private = resolve_private_root(required=False)
    if private is not None:
        return assert_path_contained(
            private / "data" / "trading.db", private, label="台股正式 DB"
        )
    return DEFAULT_DB_PATH.expanduser().resolve()


def reserved_cb_db_path() -> Path:
    """複委託正式 reserved **身分**（閘門比對用）。"""
    private = resolve_private_root(required=False)
    if private is not None:
        return assert_path_contained(
            private / "data" / "complex_brokerage.db", private, label="複委託正式 DB"
        )
    from backend.complex_brokerage.config import DEFAULT_CB_DB_PATH

    return DEFAULT_CB_DB_PATH.expanduser().resolve()


def formal_tw_db_path(*, production: bool = False) -> Path:
    """台股正式 DB **操作**路徑。

    ``production=True``：外部根下路徑（須有效外部根）。
    ``production=False``：專案相對 reserved（開發操作／文件預設）；閘門比對請用
    ``reserved_tw_db_path()``。開發預設於 resolve 後套用外部根拒絕（防 Junction）。
    """
    if production:
        private = resolve_private_root(required=True)
        assert private is not None
        return assert_path_contained(
            private / "data" / "trading.db", private, label="台股正式 DB"
        )
    return guard_dev_away_from_private(
        DEFAULT_DB_PATH.expanduser().resolve(), production=False
    )


def formal_cb_db_path(*, production: bool = False) -> Path:
    """複委託正式 DB **操作**路徑（語意同 ``formal_tw_db_path``）。"""
    if production:
        private = resolve_private_root(required=True)
        assert private is not None
        return assert_path_contained(
            private / "data" / "complex_brokerage.db", private, label="複委託正式 DB"
        )
    from backend.complex_brokerage.config import DEFAULT_CB_DB_PATH

    return guard_dev_away_from_private(
        DEFAULT_CB_DB_PATH.expanduser().resolve(), production=False
    )


def formal_backup_dir(*, production: bool = False) -> Path:
    """備份目錄：正式模式用外部根；開發模式固定專案 ``data/backups``。"""
    if production:
        private = resolve_private_root(required=True)
        assert private is not None
        return assert_path_contained(
            private / "data" / "backups", private, label="正式備份目錄"
        )
    return guard_dev_away_from_private(
        BACKUP_DIR.expanduser().resolve(), production=False
    )


def formal_input_dir(*, production: bool = False) -> Path:
    """匯入根：正式模式用外部根；開發模式固定專案 ``input``。"""
    if production:
        private = resolve_private_root(required=True)
        assert private is not None
        return assert_path_contained(private / "input", private, label="正式 input")
    return guard_dev_away_from_private(
        DEFAULT_INPUT_DIR.expanduser().resolve(), production=False
    )


def formal_output_dir(*, production: bool = False) -> Path:
    """輸出根：正式模式用外部根；開發模式固定專案 ``output``。"""
    if production:
        private = resolve_private_root(required=True)
        assert private is not None
        return assert_path_contained(private / "output", private, label="正式 output")
    return guard_dev_away_from_private(
        DEFAULT_OUTPUT_DIR.expanduser().resolve(), production=False
    )


def formal_source_archive_dir(*, production: bool = False) -> Path:
    """台股來源歸檔預設：正式→外部根；開發→專案。"""
    if production:
        private = resolve_private_root(required=True)
        assert private is not None
        return assert_path_contained(
            private / "data" / "source_archive", private, label="正式來源歸檔"
        )
    return guard_dev_away_from_private(
        SOURCE_ARCHIVE_DIR.expanduser().resolve(), production=False
    )


def formal_settings_path(*, production: bool = False) -> Path:
    """workflow 設定檔預設：正式→外部根；開發→專案。"""
    if production:
        private = resolve_private_root(required=True)
        assert private is not None
        return assert_path_contained(
            private / "data" / "user_workflow_settings.json",
            private,
            label="正式 workflow settings",
        )
    return guard_dev_away_from_private(
        (PROJECT_ROOT / "data" / "user_workflow_settings.json").resolve(),
        production=False,
    )


def resolve_cli_output_dir(
    cli_path: str | None,
    *,
    production: bool = False,
) -> Path:
    """解析 CLI ``--output-dir``。

    正式模式若未覆寫（``None`` 或仍為專案預設 ``output``），改用外部根下 ``output``。
    開發模式預設為專案 ``output``；明示路徑若落在外部根內則拒絕。
    正式模式明示路徑可在外部根外（保留既有匯出彈性；F-04 契約另裁）。
    """
    if cli_path is None or not str(cli_path).strip():
        return formal_output_dir(production=production)
    resolved = Path(cli_path).expanduser().resolve()
    if production and resolved == DEFAULT_OUTPUT_DIR.resolve():
        return formal_output_dir(production=True)
    return guard_operational_path(resolved, production=production, label="output")


def resolve_cli_input_dir(
    cli_path: str | None,
    *,
    production: bool = False,
) -> Path:
    """解析 CLI ``--input-dir``；語意對齊 ``resolve_cli_output_dir``。"""
    if cli_path is None or not str(cli_path).strip():
        return formal_input_dir(production=production)
    resolved = Path(cli_path).expanduser().resolve()
    if production and resolved == DEFAULT_INPUT_DIR.resolve():
        return formal_input_dir(production=True)
    return guard_operational_path(resolved, production=production, label="input")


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
        return guard_dev_away_from_private(
            Path(cli_path).expanduser().resolve(), production=False
        )
    env = os.environ.get("TRADING_DB_PATH")
    if env:
        return guard_dev_away_from_private(
            Path(env).expanduser().resolve(), production=False
        )
    return guard_dev_away_from_private(
        DEFAULT_DEV_TW_DB_PATH.expanduser().resolve(), production=False
    )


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

    未覆寫時：正式 CLI 模式用外部根；開發模式用專案 ``data/source_archive``。
    開發模式明示／環境路徑若落在外部根內則拒絕。
    """
    from backend.services.batch_workflow_service import production_cli_mode

    production = production_cli_mode()
    if cli_path:
        return guard_operational_path(
            Path(cli_path).expanduser().resolve(),
            production=production,
            label="來源歸檔",
        )
    env = os.environ.get("TRADING_SOURCE_ARCHIVE_DIR")
    if env:
        return guard_operational_path(
            Path(env).expanduser().resolve(),
            production=production,
            label="來源歸檔",
        )
    return formal_source_archive_dir(production=production)
