"""FR-12 Stage 2：workflow menu orchestration（重用 Stage 1／FIFO 服務；不重算財務）。"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Literal

from openpyxl import load_workbook
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from backend.config import ALGORITHM_VERSION
from backend.db.models import Account, Broker, OpeningLotRow, TradeRow
from backend.db.repositories import latest_allocation_run
from backend.domain.exceptions import TradingReportError
from backend.services.allocation_service import (
    compute_account_input_fingerprint,
    match_fifo_for_account,
)
from backend.services.annual_report_service import (
    generate_annual_detail_report,
    resolve_account_scope,
    resolve_annual_as_of,
)
from backend.services.fifo_matcher import ISSUE_MARGIN_EXCLUDED_FROM_FIFO
from backend.services.margin_same_day_order_presentation import (
    format_fr16_blocking_diagnosis,
    format_fr16_success_lines,
    fr16_issue_codes_from_issues,
    parse_fr16_config,
)

MatchOutcome = Literal[
    "success",
    "completed_with_issues",
    "failed",
    "skipped",
]

RunFreshness = Literal[
    "missing",
    "current",
    "stale",
    "version_mismatch",
    "has_reconciliation_issues",
]

YearBatchStopReason = Literal["none", "global_blocker"]

# 年報錯誤分類（集中；不另建 Exception Framework）
AnnualErrorKind = Literal["business_block", "global_block", "unknown"]

# A. 帳戶／報表業務條件（可續跑其他年度；Allow Partial 仍不得繞過缺 run／過期／版本不符）
_BUSINESS_BLOCK_MARKERS: tuple[str, ...] = (
    "缺少有效 AllocationRun",
    "已過期",
    "演算法版本不符",
    "blocking 例外",
    "無法判定 blocking",
    "請重新執行 match fifo",
    "請先執行",
    "數量守恆／完整性檢查失敗",
    "禁止未來報表年度",
    "禁止未來截止日",
    "截止日必須落在報表年度",
    "沒有可匯出的帳戶",
    "找不到帳戶",
    "券商下無帳戶",
    "帳戶範圍請擇一",
    "配對缺少賣出交易",
)

# B. 資料庫安全／結構損壞等真正全域阻擋
_GLOBAL_BLOCK_MARKERS: tuple[str, ...] = (
    "結構損壞",
    "無法開啟",
    "readonly",
    "permission",
    "database is locked",
    "sqlite3.",
    "OperationalError",
    "disk i/o",
    "schema",
)


@dataclass(frozen=True)
class FifoAccountPreview:
    """單一帳戶配對現況（Preview；不寫入）。"""

    account_id: str
    broker_name: str
    account_label: str
    freshness: RunFreshness
    run_id: str | None
    run_status: str | None
    detail: str


@dataclass(frozen=True)
class FifoMatchAccountResult:
    """單一帳戶配對執行結果。"""

    account_id: str
    broker_name: str
    account_label: str
    outcome: MatchOutcome
    run_id: str | None
    run_status: str | None
    blocking: bool
    issue_count: int
    margin_excluded_count: int
    error: str | None
    fr16_issue_codes: tuple[str, ...] = ()
    fr16_diagnosis_lines: tuple[str, ...] = ()
    fr16_success_lines: tuple[str, ...] = ()


@dataclass(frozen=True)
class YearCatalog:
    """交易涉及年度 vs 買入歸屬候選年度（不硬編碼）。"""

    trade_involved_years: tuple[int, ...]
    buy_attribution_years: tuple[int, ...]


@dataclass(frozen=True)
class AnnualYearExportResult:
    """單一年度匯出結果列。"""

    report_year: int
    as_of: date | None
    mode: Literal["complete", "allow_partial"]
    status: Literal["success", "blocked", "failed_global", "not_run"]
    draft: bool
    detail_rows: int | None
    exception_rows: int | None
    output_path: Path | None
    error: str | None
    error_kind: AnnualErrorKind | None = None


def resolve_stage2_accounts(
    session: Session,
    *,
    account_label: str | None = None,
    broker_name: str | None = None,
    all_accounts: bool = False,
) -> list[Account]:
    """解析 Stage 2 帳戶範圍（單一／券商／全部；互斥）。"""
    return resolve_account_scope(
        session,
        account=account_label,
        broker=broker_name,
        all_accounts=all_accounts,
    )


def inspect_account_match_status(session: Session, account: Account) -> FifoAccountPreview:
    """檢查最新 AllocationRun 是否缺失／過期／版本不符／有 reconciliation issues。"""
    broker_name = account.broker.name if account.broker is not None else ""
    run = latest_allocation_run(session, account.id)
    if run is None:
        return FifoAccountPreview(
            account_id=account.id,
            broker_name=broker_name,
            account_label=account.account_label,
            freshness="missing",
            run_id=None,
            run_status=None,
            detail="缺少配對結果；請先執行 FIFO 配對更新",
        )

    if run.algorithm_version != ALGORITHM_VERSION:
        return FifoAccountPreview(
            account_id=account.id,
            broker_name=broker_name,
            account_label=account.account_label,
            freshness="version_mismatch",
            run_id=run.id,
            run_status=run.status,
            detail=(
                f"演算法版本不符：run={run.algorithm_version} 現行={ALGORITHM_VERSION}"
            ),
        )

    expected_fp = compute_account_input_fingerprint(session, account.id)
    if run.input_fingerprint != expected_fp:
        return FifoAccountPreview(
            account_id=account.id,
            broker_name=broker_name,
            account_label=account.account_label,
            freshness="stale",
            run_id=run.id,
            run_status=run.status,
            detail="配對已過期（input_fingerprint 與目前 trades／opening lots 不一致）",
        )

    if run.status in {"completed_with_issues", "completed_with_warnings"}:
        return FifoAccountPreview(
            account_id=account.id,
            broker_name=broker_name,
            account_label=account.account_label,
            freshness="has_reconciliation_issues",
            run_id=run.id,
            run_status=run.status,
            detail=f"現有配對狀態：{run.status}（非等同配對失敗）",
        )

    return FifoAccountPreview(
        account_id=account.id,
        broker_name=broker_name,
        account_label=account.account_label,
        freshness="current",
        run_id=run.id,
        run_status=run.status,
        detail=f"現有配對狀態：{run.status or 'completed'}",
    )


def preview_fifo_match_scope(
    session: Session,
    *,
    account_label: str | None = None,
    broker_name: str | None = None,
    all_accounts: bool = False,
) -> list[FifoAccountPreview]:
    """Preview 選定範圍各帳戶配對現況（不寫入）。"""
    accounts = resolve_stage2_accounts(
        session,
        account_label=account_label,
        broker_name=broker_name,
        all_accounts=all_accounts,
    )
    return [inspect_account_match_status(session, acct) for acct in accounts]


def execute_fifo_match_for_accounts(
    session: Session,
    accounts: list[Account],
    *,
    commit_each: bool = True,
) -> list[FifoMatchAccountResult]:
    """逐帳戶呼叫 ``match_fifo_for_account``；各帳戶獨立交易邊界。

    ``completed_with_issues`` 標為 outcome=completed_with_issues，**不得**等同 failed。
    """
    results: list[FifoMatchAccountResult] = []
    for acct in accounts:
        broker_name = acct.broker.name if acct.broker is not None else ""
        try:
            run, match = match_fifo_for_account(session, acct.id)
            if commit_each:
                session.commit()
            issue_count = len(match.issues)
            margin_excluded_count = sum(
                1
                for issue in match.issues
                if issue.issue_code == ISSUE_MARGIN_EXCLUDED_FROM_FIFO
            )
            fr16_codes = fr16_issue_codes_from_issues(match.issues)
            fr16_cfg = parse_fr16_config(run.config_json)
            diagnosis = tuple(
                format_fr16_blocking_diagnosis(
                    issue_code=issue.issue_code, detail=issue.detail
                )
                for issue in match.issues
                if issue.issue_code in fr16_codes
            )
            success_lines = tuple(
                format_fr16_success_lines(fr16_cfg) if fr16_cfg else ()
            )
            # 非阻擋 Warning（含 MARGIN 略過）不得標 failed；僅 blocking／completed_with_issues。
            if match.blocking or run.status == "completed_with_issues":
                outcome: MatchOutcome = "completed_with_issues"
            else:
                outcome = "success"
            results.append(
                FifoMatchAccountResult(
                    account_id=acct.id,
                    broker_name=broker_name,
                    account_label=acct.account_label,
                    outcome=outcome,
                    run_id=run.id,
                    run_status=run.status,
                    blocking=bool(match.blocking),
                    issue_count=issue_count,
                    margin_excluded_count=margin_excluded_count,
                    error=None,
                    fr16_issue_codes=fr16_codes,
                    fr16_diagnosis_lines=diagnosis,
                    fr16_success_lines=success_lines,
                )
            )
        except Exception as exc:  # noqa: BLE001 — 批次須揭露單戶失敗，不中斷其他帳戶
            if commit_each:
                session.rollback()
            results.append(
                FifoMatchAccountResult(
                    account_id=acct.id,
                    broker_name=broker_name,
                    account_label=acct.account_label,
                    outcome="failed",
                    run_id=None,
                    run_status=None,
                    blocking=False,
                    issue_count=0,
                    margin_excluded_count=0,
                    error=str(exc),
                    fr16_issue_codes=(),
                    fr16_diagnosis_lines=(),
                    fr16_success_lines=(),
                )
            )
    return results


def format_fifo_match_account_line(row: FifoMatchAccountResult) -> str:
    """選單用單戶配對結果列（繁中；含融資排除／FR-16 摘要）。"""
    base = (
        f" · {row.broker_name}／{row.account_label}｜"
        f"結果={row.outcome}｜run_status={row.run_status or '—'}｜"
        f"issues={row.issue_count}"
    )
    if row.fr16_issue_codes:
        base += "｜融資同日順序=" + "、".join(row.fr16_issue_codes)
    elif row.fr16_success_lines:
        base += "｜融資同日順序=已依財務契約推定"
    if row.margin_excluded_count > 0:
        base += (
            f"｜歷史Stage1融資排除={row.margin_excluded_count}"
            f"（共 {row.margin_excluded_count} 筆為歷史 Stage1 略過紀錄；"
            "現行 MARGIN 應重配後參與 FIFO，非配對失敗）"
        )
    if row.error:
        base += f"｜錯誤={row.error}"
    return base


def format_fifo_match_fr16_followup_blocks(
    results: Sequence[FifoMatchAccountResult],
) -> list[str]:
    """選單配對結果後之 FR-16 詳細區塊（僅有推定或 blocking 時輸出）。"""
    blocks: list[str] = []
    for row in results:
        if row.fr16_diagnosis_lines:
            blocks.append(
                f"【{row.broker_name}／{row.account_label}｜融資同日順序診斷】"
            )
            blocks.extend(row.fr16_diagnosis_lines)
            blocks.append("")
        elif row.fr16_success_lines:
            blocks.append(
                f"【{row.broker_name}／{row.account_label}｜融資同日順序推定】"
            )
            blocks.extend(row.fr16_success_lines)
            blocks.append("")
    return blocks


def build_year_catalog(session: Session, accounts: list[Account]) -> YearCatalog:
    """自 Trade／OpeningLot 取得涉及年度（不硬編碼）。

    - trade_involved_years：任何成交日年度
    - buy_attribution_years：買進成交日＋期初庫存買入日（報表歸屬候選）
    """
    if not accounts:
        return YearCatalog(trade_involved_years=(), buy_attribution_years=())
    ids = [a.id for a in accounts]
    trade_years: set[int] = set()
    buy_years: set[int] = set()
    for row in session.scalars(select(TradeRow).where(TradeRow.account_id.in_(ids))):
        year = int(row.trade_date[0:4])
        trade_years.add(year)
        if row.side == "BUY":
            buy_years.add(year)
    for lot in session.scalars(
        select(OpeningLotRow).where(OpeningLotRow.account_id.in_(ids))
    ):
        buy_years.add(int(lot.buy_date[0:4]))
        trade_years.add(int(lot.buy_date[0:4]))
    return YearCatalog(
        trade_involved_years=tuple(sorted(trade_years)),
        buy_attribution_years=tuple(sorted(buy_years)),
    )


def classify_annual_export_error(exc: BaseException) -> AnnualErrorKind:
    """將年報例外分為業務阻擋／全域阻擋／未知（未知視同須停止）。

    演算法版本不符、AllocationRun 缺失／過期等屬業務阻擋（可續跑其他年度），
    **不得**被誤判為全域停止；亦不得因此允許無效 run 匯出。
    """
    if not isinstance(exc, TradingReportError):
        return "unknown"
    msg = str(exc)
    if any(marker in msg for marker in _BUSINESS_BLOCK_MARKERS):
        return "business_block"
    msg_l = msg.lower()
    if any(
        (marker.lower() in msg_l) if marker.isascii() else (marker in msg)
        for marker in _GLOBAL_BLOCK_MARKERS
    ):
        return "global_block"
    return "unknown"


def _is_global_blocker(message: str) -> bool:
    """相容舊呼叫；請優先使用 ``classify_annual_export_error``。"""
    return classify_annual_export_error(TradingReportError(message)) == "global_block"


def execute_annual_reports_for_years(
    session: Session,
    *,
    years: list[int],
    output_dir: Path,
    account_label: str | None = None,
    broker_name: str | None = None,
    all_accounts: bool = False,
    allow_partial: bool = False,
    as_of: date | None = None,
    today: date | None = None,
    report_version: str | None = None,
) -> tuple[list[AnnualYearExportResult], YearBatchStopReason]:
    """逐年呼叫 Stage 1 ``generate_annual_detail_report``；業務阻擋可續跑，全域／未知停止。

    FR-17：整批共用同一 ``as_of``（預設 today）；不得各年改用年底截止。
    FR-19：``report_version`` 預設 legacy；可傳 v2。
    """
    from backend.services.annual_report_service import resolve_shared_report_as_of

    results: list[AnnualYearExportResult] = []
    stop: YearBatchStopReason = "none"
    mode: Literal["complete", "allow_partial"] = (
        "allow_partial" if allow_partial else "complete"
    )
    labels = [account_label] if account_label else None
    today_d = today or date.today()
    shared_as_of = resolve_shared_report_as_of(as_of, today=today_d)
    remaining = list(years)
    # 未歸屬例外僅掛在「第一個成功匯出」的年度，避免重複計入且不得整批遺失
    pending_unattributed = True
    while remaining:
        year = remaining.pop(0)
        as_of_preview: date | None = shared_as_of
        try:
            # 仍檢查禁止未來報表年；截止日一律用已解析之共同 as_of（不再重算）
            resolve_annual_as_of(year, shared_as_of, today=today_d)
            path = generate_annual_detail_report(
                session,
                report_year=year,
                output_dir=output_dir,
                as_of=shared_as_of,
                today=today_d,
                account_labels=labels,
                broker_name=broker_name,
                all_accounts=all_accounts,
                allow_partial=allow_partial,
                include_unattributed_exceptions=pending_unattributed,
                report_version=report_version,
            )
            session.rollback()  # Stage 1 契約：強制零寫入
            draft = "DRAFT" in path.name.upper()
            detail_rows = 0
            exception_rows = 0
            wb = load_workbook(path, read_only=True, data_only=False)
            try:
                if "交易明細" in wb.sheetnames:
                    detail_rows = max((wb["交易明細"].max_row or 1) - 1, 0)
                if "FIFO例外明細" in wb.sheetnames:
                    exception_rows = max((wb["FIFO例外明細"].max_row or 1) - 1, 0)
            finally:
                wb.close()
            results.append(
                AnnualYearExportResult(
                    report_year=year,
                    as_of=as_of_preview,
                    mode=mode,
                    status="success",
                    draft=draft,
                    detail_rows=detail_rows,
                    exception_rows=exception_rows,
                    output_path=path,
                    error=None,
                    error_kind=None,
                )
            )
            pending_unattributed = False
        except Exception as exc:  # noqa: BLE001 — 需分類未知錯誤
            session.rollback()
            kind = classify_annual_export_error(exc)
            msg = str(exc)
            if kind == "business_block":
                results.append(
                    AnnualYearExportResult(
                        report_year=year,
                        as_of=as_of_preview,
                        mode=mode,
                        status="blocked",
                        draft=False,
                        detail_rows=None,
                        exception_rows=None,
                        output_path=None,
                        error=msg,
                        error_kind=kind,
                    )
                )
                continue
            # global_block 或 unknown → 停止；後續年度標 not_run
            results.append(
                AnnualYearExportResult(
                    report_year=year,
                    as_of=as_of_preview,
                    mode=mode,
                    status="failed_global",
                    draft=False,
                    detail_rows=None,
                    exception_rows=None,
                    output_path=None,
                    error=msg,
                    error_kind=kind,
                )
            )
            stop = "global_blocker"
            for skipped_year in remaining:
                results.append(
                    AnnualYearExportResult(
                        report_year=skipped_year,
                        as_of=None,
                        mode=mode,
                        status="not_run",
                        draft=False,
                        detail_rows=None,
                        exception_rows=None,
                        output_path=None,
                        error="先前年度發生全域／未知阻擋，未執行",
                        error_kind=kind,
                    )
                )
            remaining.clear()
            break
    return results, stop


def summarize_fifo_batch(results: list[FifoMatchAccountResult]) -> dict[str, int]:
    """彙總配對批次結果計數（不得把 completed_with_issues 併入 failed）。"""
    counts = {
        "success": 0,
        "completed_with_issues": 0,
        "failed": 0,
        "skipped": 0,
    }
    for row in results:
        counts[row.outcome] = counts.get(row.outcome, 0) + 1
    return counts


def list_brokers_and_accounts(
    session: Session,
) -> tuple[list[Broker], list[Account]]:
    """選單列舉用。"""
    brokers = list(session.scalars(select(Broker).order_by(Broker.name)).all())
    accounts = list(
        session.scalars(
            select(Account)
            .join(Broker)
            .options(joinedload(Account.broker))
            .order_by(Broker.name, Account.account_label)
        ).all()
    )
    return brokers, accounts
