"""B1-A 批次掃描、自動辨識與匯入後檔案歸檔輔助。"""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.config import (
    DEFAULT_DB_PATH,
    PROFILES_DIR,
    PROJECT_ROOT,
    formal_cb_db_path,
    formal_input_dir,
    formal_output_dir,
    formal_settings_path,
    formal_tw_db_path,
    guard_dev_away_from_private,
    reserved_cb_db_path,
    reserved_tw_db_path,
)
from backend.db.models import ImportBatch, RawRow
from backend.domain.exceptions import TradingReportError
from backend.ingest.detector import FileKind, detect_file
from backend.ingest.mapping import load_profile
from backend.services.import_service import preview_import, sha256_file

DEFAULT_EXCLUDED_DIRS = frozenset({"imported", "review", "failed", "TEST_ONLY"})
DEFAULT_SCAN_EXTS = frozenset({".csv", ".xls", ".xlsx", ".html", ".htm"})
DEFAULT_SETTINGS_PATH = PROJECT_ROOT / "data" / "user_workflow_settings.json"

# Profile → 建議券商（依 Profile 契約提示；非檔名關鍵字；不寫入 Schema）
PROFILE_BROKER_HINTS: dict[str, str] = {
    "statement_html_v1": "群益",
    "capital_csv_v1": "群益",
    "esun_xlsx_v1": "玉山",
    "fubon_csv_v1": "富邦",
    "sinopac_xlsx_v1": "永豐",
    "standard_trade_csv_v1": "人工",
}

# 未在 default_accounts 設定時，各券商獨立使用此帳戶標籤（不寫回 settings）
FALLBACK_DEFAULT_ACCOUNT = "default"

# 複委託產品 Profile（不得作為台股偵測候選或寫入台股 DB）
COMPLEX_BROKERAGE_PROFILE_IDS: frozenset[str] = frozenset(
    {"sinopac_complex_brokerage_xlsx_v1"}
)


@dataclass(frozen=True)
class ImportArchiveConfig:
    """使用者操作層檔案分類設定（不取代 Source Archive）。"""

    auto_move_success: bool = True
    classify_by_broker: bool = True
    classify_by_year_month: bool = False  # Owner：預設關閉
    route_partial_to_review: bool = True
    route_all_error_to_failed: bool = True
    imported_dir_name: str = "imported"
    review_dir_name: str = "review"
    failed_dir_name: str = "failed"


_KNOWN_SETTINGS_KEYS = frozenset(
    {"input_dir", "output_dir", "default_accounts", "archive"}
)
_CB_SETTINGS_PREFIX = "cb."


@dataclass
class WorkflowUserSettings:
    """私人本機預設（不得提交 Git）。

    CB 專屬鍵以 ``cb.`` 前綴存於同一檔（D-09）；未知鍵寫回時原樣保留。
    """

    input_dir: str = ""
    output_dir: str = ""
    default_accounts: dict[str, str] = field(default_factory=dict)
    archive: ImportArchiveConfig = field(default_factory=ImportArchiveConfig)
    cb_keys: dict[str, Any] = field(default_factory=dict)
    unknown_keys: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.input_dir:
            self.input_dir = str(formal_input_dir(production=False))
        if not self.output_dir:
            self.output_dir = str(formal_output_dir(production=False))

    def cb_get(self, key: str) -> Any | None:
        """讀取 CB 專屬鍵（不含 ``cb.`` 前綴）。"""
        return self.cb_keys.get(key)

    def cb_set(self, key: str, value: Any) -> None:
        """寫入 CB 專屬鍵（不含 ``cb.`` 前綴；存檔時加前綴）。"""
        self.cb_keys[str(key)] = value


@dataclass(frozen=True)
class ProfileDetectionResult:
    file: Path
    file_kind: str
    profile_candidates: list[str]
    selected_profile: str | None
    reason: str
    suggested_broker: str | None = None


def _profile_ids(*, product_line: str = "tw") -> list[str]:
    """列出 Profile；台股偵測排除複委託產品 Profile。"""
    ids = sorted(p.stem for p in PROFILES_DIR.glob("*.json"))
    if product_line == "tw":
        return [pid for pid in ids if pid not in COMPLEX_BROKERAGE_PROFILE_IDS]
    if product_line == "cb":
        return [pid for pid in ids if pid in COMPLEX_BROKERAGE_PROFILE_IDS]
    return ids


def _source_format_matches(kind: FileKind, source_format: str) -> bool:
    if kind == FileKind.CSV:
        return source_format == "csv"
    if kind == FileKind.HTML_TABLE:
        return source_format == "html_table"
    if kind in (FileKind.XLSX, FileKind.OLE_XLS):
        return source_format in ("xlsx", "esun_xlsx")
    return False


def suggested_broker_for_profile(profile_id: str) -> str | None:
    return PROFILE_BROKER_HINTS.get(profile_id)


def resolve_settings_path(path: Path | None = None) -> Path:
    from backend.config import guard_operational_path

    production = production_cli_mode()
    if path is not None:
        return guard_operational_path(path, production=production, label="settings")
    env = os.environ.get("TRADING_WORKFLOW_SETTINGS_PATH")
    if env:
        return guard_operational_path(
            Path(env).expanduser().resolve(),
            production=production,
            label="settings",
        )
    if production:
        return formal_settings_path(production=True)
    # 開發模式固定專案設定路徑（可 monkeypatch DEFAULT_SETTINGS_PATH）；
    # resolve 後檢查，避免 Junction 指向正式根。
    return guard_operational_path(
        DEFAULT_SETTINGS_PATH, production=False, label="settings"
    )


def load_workflow_settings(path: Path | None = None) -> WorkflowUserSettings:
    production = production_cli_mode()
    settings_path = resolve_settings_path(path)
    if not settings_path.is_file():
        return WorkflowUserSettings(
            input_dir=str(formal_input_dir(production=production)),
            output_dir=str(formal_output_dir(production=production)),
        )
    data = json.loads(settings_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        data = {}
    archive_raw = data.get("archive") or {}
    archive = ImportArchiveConfig(
        auto_move_success=bool(archive_raw.get("auto_move_success", True)),
        classify_by_broker=bool(archive_raw.get("classify_by_broker", True)),
        classify_by_year_month=bool(archive_raw.get("classify_by_year_month", False)),
        route_partial_to_review=bool(archive_raw.get("route_partial_to_review", True)),
        route_all_error_to_failed=bool(archive_raw.get("route_all_error_to_failed", True)),
        imported_dir_name=str(archive_raw.get("imported_dir_name", "imported")),
        review_dir_name=str(archive_raw.get("review_dir_name", "review")),
        failed_dir_name=str(archive_raw.get("failed_dir_name", "failed")),
    )
    accounts = data.get("default_accounts") or {}
    if not isinstance(accounts, dict):
        accounts = {}
    from backend.config import guard_operational_path

    raw_in = data.get("input_dir") or formal_input_dir(production=production)
    raw_out = data.get("output_dir") or formal_output_dir(production=production)
    cb_keys: dict[str, Any] = {}
    unknown_keys: dict[str, Any] = {}
    for key, value in data.items():
        if key in _KNOWN_SETTINGS_KEYS:
            continue
        if isinstance(key, str) and key.startswith(_CB_SETTINGS_PREFIX):
            cb_keys[key[len(_CB_SETTINGS_PREFIX) :]] = value
        else:
            unknown_keys[str(key)] = value
    return WorkflowUserSettings(
        input_dir=str(
            guard_operational_path(
                Path(str(raw_in)), production=production, label="settings.input_dir"
            )
        ),
        output_dir=str(
            guard_operational_path(
                Path(str(raw_out)), production=production, label="settings.output_dir"
            )
        ),
        default_accounts={str(k): str(v) for k, v in accounts.items()},
        archive=archive,
        cb_keys=cb_keys,
        unknown_keys=unknown_keys,
    )


def save_workflow_settings(
    settings: WorkflowUserSettings,
    path: Path | None = None,
) -> Path:
    from backend.config import guard_operational_path

    production = production_cli_mode()
    settings_path = resolve_settings_path(path)
    # 開發拒正式根；正式拒開發工作區
    guard_operational_path(
        Path(settings.input_dir), production=production, label="settings.input_dir"
    )
    guard_operational_path(
        Path(settings.output_dir), production=production, label="settings.output_dir"
    )
    guard_operational_path(settings_path, production=production, label="settings")
    settings_path.parent.mkdir(parents=True, exist_ok=True)
    payload: dict[str, Any] = {
        "input_dir": settings.input_dir,
        "output_dir": settings.output_dir,
        "default_accounts": settings.default_accounts,
        "archive": asdict(settings.archive),
    }
    for key, value in settings.cb_keys.items():
        payload[f"{_CB_SETTINGS_PREFIX}{key}"] = value
    for key, value in settings.unknown_keys.items():
        if key in _KNOWN_SETTINGS_KEYS or key.startswith(_CB_SETTINGS_PREFIX):
            continue
        payload[key] = value
    settings_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return settings_path


_PRODUCTION_CLI_MODE = False


def set_production_cli_mode(enabled: bool) -> None:
    """設定目前 CLI 呼叫是否為明示正式模式。"""
    global _PRODUCTION_CLI_MODE
    _PRODUCTION_CLI_MODE = bool(enabled)


def production_cli_mode() -> bool:
    """回傳目前是否為明示正式 CLI 模式。"""
    return _PRODUCTION_CLI_MODE


def assert_cli_db_access(db_path: Path, *, production: bool) -> None:
    """依正式／開發模式檢查資料庫路徑。

    Args:
        db_path: 目標 SQLite 路徑。
        production: True 時僅允許正式 ``data/trading.db``（須外部根）。

    Raises:
        TradingReportError: 路徑不符合目前模式。
    """
    from backend.complex_brokerage.config import DEFAULT_CB_DB_PATH

    resolved = db_path.expanduser().resolve()
    if not production:
        guard_dev_away_from_private(resolved, production=False)
    if (
        resolved == reserved_cb_db_path()
        or resolved == DEFAULT_CB_DB_PATH.resolve()
        or (production and resolved == formal_cb_db_path(production=True))
    ):
        raise TradingReportError(
            "拒絕使用複委託正式 reserved 路徑 data/complex_brokerage.db；"
            "台股 CLI 不得指向複委託正式庫"
        )
    if production:
        formal = formal_tw_db_path(production=True)
        if resolved != formal:
            raise TradingReportError(
                "正式模式僅允許外部根下的 data/trading.db；"
                "請勿以 --production 指向開發／測試庫"
            )
        return
    if resolved == reserved_tw_db_path() or resolved == DEFAULT_DB_PATH.resolve():
        raise TradingReportError(
            "拒絕使用正式 data/trading.db；請指定安全隔離 UAT DB（--db 或設定），"
            "或明示 --production"
        )


def assert_isolated_db_path(db_path: Path) -> None:
    """拒絕正式 trading.db 作為互動／批次寫入目標。

    明示 ``--production`` 且目標為正式路徑時放行。
    開發模式一律拒絕正式外部根內任何 DB（含 UAT 命名）。
    """
    resolved = db_path.expanduser().resolve()
    if production_cli_mode() and resolved == formal_tw_db_path(production=True):
        return
    if not production_cli_mode():
        guard_dev_away_from_private(resolved, production=False)
    if resolved == reserved_tw_db_path() or resolved == DEFAULT_DB_PATH.resolve():
        raise TradingReportError(
            "拒絕使用正式 data/trading.db；請指定安全隔離 UAT DB（--db 或設定）"
        )
    if resolved.name.lower() == "trading.db" and "uat" not in str(resolved).lower():
        raise TradingReportError(
            f"資料庫路徑疑似正式庫：{resolved}；請改用含 uat 的隔離路徑"
        )


def scan_input_files(
    input_dir: Path,
    *,
    recursive: bool = False,
    excluded_dirs: set[str] | None = None,
) -> list[Path]:
    """掃描待處理來源檔案（預設不遞迴、排除系統子資料夾）。"""
    root = input_dir.expanduser().resolve()
    if not root.is_dir():
        return []
    names = DEFAULT_EXCLUDED_DIRS if excluded_dirs is None else frozenset(excluded_dirs)
    out: list[Path] = []
    if recursive:
        for item in root.rglob("*"):
            if not item.is_file():
                continue
            if item.suffix.lower() not in DEFAULT_SCAN_EXTS:
                continue
            rel_parts = item.relative_to(root).parts
            if any(part in names for part in rel_parts[:-1]):
                continue
            out.append(item)
    else:
        for item in root.iterdir():
            if item.is_file() and item.suffix.lower() in DEFAULT_SCAN_EXTS:
                out.append(item)
    return sorted(out, key=lambda p: p.name.lower())


def peek_standard_trade_broker_account(path: Path) -> tuple[str | None, str | None]:
    """自標準模板內容讀取第一筆 ADD 的 broker／account（內容為準，非檔名）。"""
    import csv

    from backend.services.standard_trade_csv import (
        ROW_ACTION_ADD,
        STANDARD_TRADE_HEADERS,
        STANDARD_TRADE_PROFILE_ID,
    )

    _ = STANDARD_TRADE_PROFILE_ID
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as fh:
            reader = csv.DictReader(fh)
            if not reader.fieldnames:
                return None, None
            for row in reader:
                action = str(row.get("row_action", "")).strip().upper()
                if action != ROW_ACTION_ADD:
                    continue
                broker = str(row.get("broker", "")).strip() or None
                account = str(row.get("account", "")).strip() or None
                return broker, account
    except OSError:
        return None, None
    _ = STANDARD_TRADE_HEADERS
    return None, None


def _preview_matches_profile(path: Path, profile_id: str) -> bool:
    """內容可否以指定 Profile 預覽（拋錯＝不相容）。"""
    try:
        if profile_id in COMPLEX_BROKERAGE_PROFILE_IDS:
            from backend.complex_brokerage.services.import_service import preview_cb_import

            preview_cb_import(path, profile_id=profile_id)
        else:
            preview_import(path, profile_id)
        return True
    except Exception:  # noqa: BLE001 — 偵測層：任何解析失敗視為不相容
        return False


def detect_profile_candidates(path: Path) -> ProfileDetectionResult:
    """依檔案**內容**與 Profile 契約辨識（台股產品線）。

    不以檔名關鍵字判定券商／產品。複委託內容標 ``incompatible_complex_brokerage``，
    不得選為台股 Profile。
    """
    detected = detect_file(path)
    candidates: list[str] = []
    for profile_id in _profile_ids(product_line="tw"):
        profile = load_profile(profile_id)
        if not _source_format_matches(detected.kind, profile.source_format):
            continue
        if not _preview_matches_profile(path, profile_id):
            continue
        candidates.append(profile_id)

    if len(candidates) == 1:
        selected = candidates[0]
        broker = suggested_broker_for_profile(selected)
        if selected == "standard_trade_csv_v1":
            peeked_broker, _peeked_account = peek_standard_trade_broker_account(path)
            if peeked_broker:
                broker = peeked_broker
        return ProfileDetectionResult(
            file=path,
            file_kind=detected.kind.value,
            profile_candidates=candidates,
            selected_profile=selected,
            reason="single_match",
            suggested_broker=broker,
        )
    if len(candidates) > 1:
        return ProfileDetectionResult(
            file=path,
            file_kind=detected.kind.value,
            profile_candidates=candidates,
            selected_profile=None,
            reason="ambiguous_profile",
            suggested_broker=None,
        )

    # 台股無匹配：若內容符合複委託 Profile，明確標不相容（勿猜測為台股）
    cb_hits = [
        pid
        for pid in _profile_ids(product_line="cb")
        if _source_format_matches(detected.kind, load_profile(pid).source_format)
        and _preview_matches_profile(path, pid)
    ]
    if cb_hits:
        return ProfileDetectionResult(
            file=path,
            file_kind=detected.kind.value,
            profile_candidates=[],
            selected_profile=None,
            reason="incompatible_complex_brokerage",
            suggested_broker=None,
        )
    return ProfileDetectionResult(
        file=path,
        file_kind=detected.kind.value,
        profile_candidates=[],
        selected_profile=None,
        reason="no_profile_match",
        suggested_broker=None,
    )


def assert_tw_import_profile_allowed(profile_id: str) -> None:
    """拒絕將複委託 Profile 寫入台股流程／DB。"""
    if profile_id in COMPLEX_BROKERAGE_PROFILE_IDS:
        raise TradingReportError(
            f"Profile {profile_id} 屬複委託產品，不得寫入台股資料庫；"
            "請改用「複委託交易管理」"
        )


def classify_file_for_cb_import(path: Path) -> str:
    """複委託匯入前內容相容性：``ok``／``incompatible_taiwan_equity``／``unrecognized``。"""
    for pid in _profile_ids(product_line="cb"):
        if _preview_matches_profile(path, pid):
            return "ok"
    # 若台股 Profile 可匹配 → 明確不相容，勿猜測為複委託
    try:
        detected = detect_file(path)
    except Exception:  # noqa: BLE001
        return "unrecognized"
    for pid in _profile_ids(product_line="tw"):
        profile = load_profile(pid)
        if not _source_format_matches(detected.kind, profile.source_format):
            continue
        if _preview_matches_profile(path, pid):
            return "incompatible_taiwan_equity"
    return "unrecognized"


def classify_archive_bucket(*, already_imported: bool, trade_count: int, error_count: int) -> str:
    """依匯入結果分類使用者檔案去向。

    ``already_imported`` 僅供呼叫端語意標記；不得單獨宣告完整成功。
    """
    _ = already_imported
    if trade_count > 0 and error_count == 0:
        return "imported"
    if trade_count > 0 and error_count > 0:
        return "review"
    if trade_count == 0 and error_count > 0:
        return "failed"
    return "review"


def ensure_non_conflict_path(path: Path, config: ImportArchiveConfig | None = None) -> Path:
    """避免覆寫同名檔案；若衝突則加上時間戳後綴。"""
    if not path.exists():
        return path
    _ = config
    stamp = datetime.now().strftime("%Y%m%d%H%M%S")
    return path.with_name(f"{path.stem}_{stamp}{path.suffix}")


def resolve_archive_destination(
    input_root: Path,
    source_file: Path,
    bucket: str,
    *,
    broker_name: str | None,
    trade_date: str | None,
    config: ImportArchiveConfig | None = None,
) -> Path:
    cfg = config or ImportArchiveConfig()
    if bucket == "imported":
        base = input_root / cfg.imported_dir_name
    elif bucket == "review":
        base = input_root / cfg.review_dir_name
    elif bucket == "failed":
        base = input_root / cfg.failed_dir_name
    else:
        raise TradingReportError(f"未知歸檔分類：{bucket}")

    parts: list[str] = []
    if cfg.classify_by_broker and broker_name:
        parts.append(broker_name.strip())
    if cfg.classify_by_year_month and trade_date:
        parts.append(trade_date[:7])
    dest_dir = base.joinpath(*parts) if parts else base
    dest = dest_dir / source_file.name
    return ensure_non_conflict_path(dest, cfg)


def verify_archive_file(source_file: Path, archive_file: Path) -> bool:
    if not archive_file.exists():
        return False
    return sha256_file(source_file) == sha256_file(archive_file)


def classify_from_apply_payload(payload: dict[str, Any]) -> str:
    return classify_archive_bucket(
        already_imported=bool(payload.get("already_imported")),
        trade_count=int(payload.get("trade_count", 0)),
        error_count=int(payload.get("error_count", 0)),
    )


def classify_existing_batch(session: Session, batch_id: str) -> str:
    """already_imported 批次沿用原始實際狀態分類。"""
    ok_count = session.scalar(
        select(func.count()).select_from(RawRow).where(
            RawRow.batch_id == batch_id, RawRow.parse_status == "ok"
        )
    ) or 0
    err_count = session.scalar(
        select(func.count()).select_from(RawRow).where(
            RawRow.batch_id == batch_id, RawRow.parse_status == "error"
        )
    ) or 0
    return classify_archive_bucket(
        already_imported=False,
        trade_count=int(ok_count),
        error_count=int(err_count),
    )


def move_source_file_to_bucket(
    *,
    input_root: Path,
    source_file: Path,
    bucket: str,
    broker_name: str | None,
    trade_date: str | None,
    config: ImportArchiveConfig | None = None,
) -> Path:
    """將來源檔移至 imported/review/failed（不覆寫同名）。"""
    dest = resolve_archive_destination(
        input_root=input_root,
        source_file=source_file,
        bucket=bucket,
        broker_name=broker_name,
        trade_date=trade_date,
        config=config,
    )
    dest.parent.mkdir(parents=True, exist_ok=True)
    source_file.replace(dest)
    return dest


def get_batch_archive_path(session: Session, batch_id: str) -> Path | None:
    batch = session.get(ImportBatch, batch_id)
    if batch is None or not batch.archive_path:
        return None
    return Path(batch.archive_path)


def list_import_batch_summaries(session: Session, *, limit: int = 50) -> list[dict[str, Any]]:
    """歷史匯入批次摘要（供 Trace 選單；不改 Schema）。"""
    from backend.db.models import Account, Broker

    stmt = (
        select(ImportBatch, Account, Broker)
        .join(Account, ImportBatch.account_id == Account.id)
        .join(Broker, Account.broker_id == Broker.id)
        .order_by(ImportBatch.imported_at_utc.desc())
        .limit(limit)
    )
    out: list[dict[str, Any]] = []
    for batch, account, broker in session.execute(stmt).all():
        ok_count = session.scalar(
            select(func.count()).select_from(RawRow).where(
                RawRow.batch_id == batch.id, RawRow.parse_status == "ok"
            )
        ) or 0
        err_count = session.scalar(
            select(func.count()).select_from(RawRow).where(
                RawRow.batch_id == batch.id, RawRow.parse_status == "error"
            )
        ) or 0
        bucket = classify_archive_bucket(
            already_imported=False,
            trade_count=int(ok_count),
            error_count=int(err_count),
        )
        out.append(
            {
                "batch_id": batch.id,
                "imported_at_utc": str(batch.imported_at_utc),
                "filename": batch.filename,
                "broker": broker.name,
                "account": account.account_label,
                "profile_id": batch.profile_id,
                "trade_count": int(ok_count),
                "error_count": int(err_count),
                "result": bucket,
            }
        )
    return out


MOVE_SKIPPED_BY_SETTING = "SKIPPED_BY_SETTING"


def evaluate_batch_exit_code(
    *,
    cancelled: bool,
    applied: list[dict[str, Any]],
    skipped: list[dict[str, Any]],
) -> int:
    """整體命令 Exit Code：取消=0；任一歸檔／部分失敗／跳過=1。"""
    if cancelled:
        return 0
    if skipped:
        return 1
    if not applied:
        return 1
    for row in applied:
        if row.get("move_error"):
            return 1
        if int(row.get("error_count") or 0) > 0:
            return 1
    return 0


def assert_account_cli_safe_for_batch(
    *,
    batch_brokers: set[str],
    cli_broker: str | None,
    cli_account: str | None,
) -> None:
    """混合券商批次禁止無範圍的全域 --account。"""
    if not cli_account:
        return
    if cli_broker:
        return
    brokers = {b for b in batch_brokers if b}
    if len(brokers) > 1:
        raise TradingReportError(
            "混合券商批次不得使用無券商範圍的全域 --account；"
            "請改用各券商 default_accounts，或同時指定 --broker 與 --account"
        )


def resolve_account_for_broker(
    broker_name: str,
    settings: WorkflowUserSettings,
    *,
    cli_broker: str | None = None,
    cli_account: str | None = None,
    profile_id: str | None = None,
    content_account: str | None = None,
) -> str | None:
    """逐檔帳戶解析（掃描／預覽／Apply 共用）。

    優先序：
    1. ``--broker`` + ``--account`` 僅覆寫該券商；僅 ``--account`` 由呼叫端保證單券商。
    2. 已存在之 ``default_accounts[broker]``（明確設定不得被 default／內容帳戶覆寫）。
    3. 標準交易 CSV 等內容帳戶（``content_account``）。
    4. 字面 fallback ``default``（不寫回 settings）。
    """
    _ = profile_id
    if cli_account and cli_broker:
        if broker_name == cli_broker:
            return cli_account
        if broker_name in settings.default_accounts:
            return settings.default_accounts[broker_name]
        if content_account:
            return content_account
        return FALLBACK_DEFAULT_ACCOUNT
    if cli_account and not cli_broker:
        return cli_account
    if broker_name in settings.default_accounts:
        return settings.default_accounts[broker_name]
    if content_account:
        return content_account
    return FALLBACK_DEFAULT_ACCOUNT
