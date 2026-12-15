"""FR-18 Stage 2：複委託批次匯入／原件移置／FIFO freshness／追溯輔助。

重用既有 ``scan_input_files``／``move_source_file_to_bucket``／CB import／match；
不另建平行引擎；不改財務／FIFO 核心。
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.complex_brokerage import PROFILE_SINOPAC_CB_XLSX_V1
from backend.complex_brokerage.db.models import (
    CbAccount,
    CbBroker,
    CbImportBatch,
    CbRawRow,
    CbTradeRow,
)
from backend.complex_brokerage.services.import_service import (
    CbImportPreview,
    CbImportResult,
    apply_cb_import,
    preview_cb_import,
)
from backend.complex_brokerage.services.match_service import (
    cb_allocation_run_is_current,
    latest_cb_allocation_run,
    match_cb_fifo_for_account,
)
from backend.domain.exceptions import TradingReportError
from backend.services.batch_workflow_service import (
    ImportArchiveConfig,
    classify_archive_bucket,
    classify_file_for_cb_import,
    move_source_file_to_bucket,
    scan_input_files,
)

CbFreshness = Literal["current", "stale", "missing"]


@dataclass(frozen=True, slots=True)
class CbScanRow:
    """批次掃描列（供選單呈現）。"""

    path: Path
    file_name: str
    compatibility: str
    """ok／incompatible_taiwan_equity／unrecognized"""


@dataclass(frozen=True, slots=True)
class CbBatchFileOutcome:
    """單檔批次結果（入帳與原件移置分開記錄）。"""

    path: Path
    file_name: str
    broker_name: str
    account_label: str
    import_ok: bool
    already_imported: bool
    trade_count: int
    error_count: int
    message: str
    internal_archive_path: str | None
    relocate_ok: bool | None
    relocate_path: str | None
    relocate_error: str | None
    batch_id: str | None


@dataclass(frozen=True, slots=True)
class CbFifoFreshnessRow:
    """多帳戶 FIFO Preview 列。"""

    account_id: str
    broker_name: str
    account_label: str
    freshness: CbFreshness
    run_id: str | None
    run_status: str | None
    detail: str


def scan_cb_candidate_files(
    input_dir: Path,
    *,
    recursive: bool = False,
) -> list[CbScanRow]:
    """掃描待匯入檔並標示複委託相容性（排除 imported／review／failed／TEST_ONLY）。"""
    files = scan_input_files(input_dir, recursive=recursive)
    rows: list[CbScanRow] = []
    for path in files:
        compat = classify_file_for_cb_import(path)
        rows.append(
            CbScanRow(
                path=path,
                file_name=path.name,
                compatibility=compat,
            )
        )
    return rows


def preview_cb_file(path: Path) -> CbImportPreview:
    """單一檔案預覽（零寫入）。"""
    return preview_cb_import(path, profile_id=PROFILE_SINOPAC_CB_XLSX_V1)


def apply_cb_batch_with_relocate(
    session: Session,
    *,
    files: list[Path],
    input_root: Path,
    broker_name: str,
    account_label: str,
    archive_config: ImportArchiveConfig | None = None,
    relocate: bool = True,
) -> list[CbBatchFileOutcome]:
    """逐檔 Preview 後入帳，並可選移置原件至 ``imported/<券商>/``。

    內部 source archive（copy2）由 ``apply_cb_import`` 處理；
    原件移置失敗**不**回滾已入帳交易。
    """
    cfg = archive_config or ImportArchiveConfig()
    root = input_root.expanduser().resolve()
    outcomes: list[CbBatchFileOutcome] = []

    for path in files:
        path = path.expanduser().resolve()
        compat = classify_file_for_cb_import(path)
        if compat != "ok":
            outcomes.append(
                CbBatchFileOutcome(
                    path=path,
                    file_name=path.name,
                    broker_name=broker_name,
                    account_label=account_label,
                    import_ok=False,
                    already_imported=False,
                    trade_count=0,
                    error_count=0,
                    message=(
                        "台股格式，與複委託不相容"
                        if compat == "incompatible_taiwan_equity"
                        else "無法辨識為複委託 Excel"
                    ),
                    internal_archive_path=None,
                    relocate_ok=None,
                    relocate_path=None,
                    relocate_error=None,
                    batch_id=None,
                )
            )
            continue

        try:
            result: CbImportResult = apply_cb_import(
                session,
                path,
                broker_name=broker_name,
                account_label=account_label,
                profile_id=PROFILE_SINOPAC_CB_XLSX_V1,
            )
            session.flush()
        except TradingReportError as exc:
            outcomes.append(
                CbBatchFileOutcome(
                    path=path,
                    file_name=path.name,
                    broker_name=broker_name,
                    account_label=account_label,
                    import_ok=False,
                    already_imported=False,
                    trade_count=0,
                    error_count=1,
                    message=str(exc),
                    internal_archive_path=None,
                    relocate_ok=None,
                    relocate_path=None,
                    relocate_error=None,
                    batch_id=None,
                )
            )
            continue

        batch = session.get(CbImportBatch, result.batch_id)
        internal_archive = batch.archive_path if batch is not None else None

        relocate_ok: bool | None = None
        relocate_path: str | None = None
        relocate_error: str | None = None
        if relocate and cfg.auto_move_success and path.exists():
            bucket = classify_archive_bucket(
                already_imported=result.already_imported,
                trade_count=result.trade_count,
                error_count=result.error_count,
            )
            try:
                dest = move_source_file_to_bucket(
                    input_root=root,
                    source_file=path,
                    bucket=bucket,
                    broker_name=broker_name,
                    trade_date=None,
                    config=cfg,
                )
                relocate_ok = True
                relocate_path = str(dest)
            except OSError as exc:
                relocate_ok = False
                relocate_error = str(exc)

        outcomes.append(
            CbBatchFileOutcome(
                path=path,
                file_name=path.name,
                broker_name=broker_name,
                account_label=account_label,
                import_ok=True,
                already_imported=result.already_imported,
                trade_count=result.trade_count,
                error_count=result.error_count,
                message=result.message,
                internal_archive_path=internal_archive,
                relocate_ok=relocate_ok,
                relocate_path=relocate_path,
                relocate_error=relocate_error,
                batch_id=result.batch_id,
            )
        )
    return outcomes


def list_cb_import_batch_summaries(
    session: Session, *, limit: int = 50
) -> list[dict[str, Any]]:
    """歷史匯入批次摘要（Trace；不改 Schema）。"""
    stmt = (
        select(CbImportBatch, CbAccount, CbBroker)
        .join(CbAccount, CbImportBatch.account_id == CbAccount.id)
        .join(CbBroker, CbAccount.broker_id == CbBroker.id)
        .order_by(CbImportBatch.imported_at_utc.desc())
        .limit(limit)
    )
    out: list[dict[str, Any]] = []
    for batch, account, broker in session.execute(stmt).all():
        trade_count = session.scalar(
            select(func.count())
            .select_from(CbTradeRow)
            .join(CbRawRow, CbTradeRow.raw_row_id == CbRawRow.id)
            .where(CbRawRow.batch_id == batch.id)
        ) or 0
        error_count = session.scalar(
            select(func.count())
            .select_from(CbRawRow)
            .where(CbRawRow.batch_id == batch.id, CbRawRow.parse_status == "error")
        ) or 0
        out.append(
            {
                "batch_id": batch.id,
                "filename": batch.filename,
                "imported_at_utc": batch.imported_at_utc,
                "broker": broker.name,
                "account": account.account_label,
                "trade_count": int(trade_count),
                "error_count": int(error_count),
                "profile_id": batch.profile_id,
                "file_sha256": batch.file_sha256,
                "archive_path": batch.archive_path,
                "result": "已存在" if trade_count == 0 and error_count == 0 else "完成",
            }
        )
    return out


def list_cb_row_provenance(
    session: Session, batch_id: str, *, limit: int = 50
) -> list[dict[str, Any]]:
    """批次列級追溯（精簡）。"""
    rows = list(
        session.scalars(
            select(CbRawRow)
            .where(CbRawRow.batch_id == batch_id)
            .order_by(CbRawRow.row_index)
            .limit(limit)
        )
    )
    out: list[dict[str, Any]] = []
    for raw in rows:
        trade = session.scalar(
            select(CbTradeRow).where(CbTradeRow.raw_row_id == raw.id).limit(1)
        )
        out.append(
            {
                "row_index": raw.row_index,
                "parse_status": raw.parse_status,
                "symbol": trade.symbol if trade else None,
                "side": trade.side if trade else None,
                "trade_id": trade.id if trade else None,
            }
        )
    return out


def preview_cb_fifo_freshness(
    session: Session,
    *,
    account_ids: list[str] | None = None,
) -> list[CbFifoFreshnessRow]:
    """多帳戶 FIFO freshness：current／stale／missing。"""
    refs_stmt = (
        select(CbAccount, CbBroker)
        .join(CbBroker, CbAccount.broker_id == CbBroker.id)
        .order_by(CbBroker.name, CbAccount.account_label)
    )
    rows: list[CbFifoFreshnessRow] = []
    for account, broker in session.execute(refs_stmt).all():
        if account_ids is not None and account.id not in account_ids:
            continue
        run = latest_cb_allocation_run(session, account.id)
        if run is None:
            freshness: CbFreshness = "missing"
            detail = "尚無 FIFO Run"
            run_status = None
            run_id = None
        elif cb_allocation_run_is_current(session, account.id, run):
            freshness = "current"
            detail = "與目前交易一致"
            run_status = run.status
            run_id = run.id
        else:
            freshness = "stale"
            detail = "交易已變更或演算法版本不符，需重新配對"
            run_status = run.status
            run_id = run.id
        rows.append(
            CbFifoFreshnessRow(
                account_id=account.id,
                broker_name=broker.name,
                account_label=account.account_label,
                freshness=freshness,
                run_id=run_id,
                run_status=run_status,
                detail=detail,
            )
        )
    return rows


def execute_cb_fifo_for_accounts(
    session: Session, account_ids: list[str]
) -> list[dict[str, Any]]:
    """對指定帳戶逐一執行 FIFO（不跨戶）；呼叫端 commit。"""
    results: list[dict[str, Any]] = []
    for account_id in account_ids:
        acct = session.get(CbAccount, account_id)
        broker = session.get(CbBroker, acct.broker_id) if acct else None
        label = (
            f"{broker.name if broker else '?'}／"
            f"{acct.account_label if acct else account_id}"
        )
        try:
            run, match = match_cb_fifo_for_account(session, account_id)
            results.append(
                {
                    "account_id": account_id,
                    "label": label,
                    "ok": True,
                    "run_id": run.id,
                    "status": run.status,
                    "matched": len(match.allocations),
                    "issues": len(match.issues),
                    "error": None,
                }
            )
        except TradingReportError as exc:
            results.append(
                {
                    "account_id": account_id,
                    "label": label,
                    "ok": False,
                    "run_id": None,
                    "status": None,
                    "matched": 0,
                    "issues": 0,
                    "error": str(exc),
                }
            )
    return results


def list_cb_buy_years(session: Session, account_id: str) -> list[int]:
    """帳戶內買入年度清單（供多年報表選取）。"""
    dates = list(
        session.scalars(
            select(CbTradeRow.trade_date)
            .where(CbTradeRow.account_id == account_id, CbTradeRow.side == "BUY")
            .order_by(CbTradeRow.trade_date)
        )
    )
    years: list[int] = []
    seen: set[int] = set()
    for d in dates:
        try:
            y = int(str(d)[:4])
        except ValueError:
            continue
        if y not in seen:
            seen.add(y)
            years.append(y)
    return years


def list_cb_symbols(session: Session, account_id: str) -> list[tuple[str, str | None]]:
    """帳戶內標的代號／名稱（供個股選股）。"""
    rows = session.execute(
        select(CbTradeRow.symbol, CbTradeRow.name)
        .where(CbTradeRow.account_id == account_id)
        .order_by(CbTradeRow.symbol)
    ).all()
    out: list[tuple[str, str | None]] = []
    seen: set[str] = set()
    for symbol, name in rows:
        if symbol in seen:
            continue
        seen.add(symbol)
        out.append((symbol, name))
    return out
