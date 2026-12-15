"""FR-12 年度 FIFO 明細報表：歸檔 Allocation 截止日投影（零 DB 寫入；不執行 FIFO）。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from backend.config import ALGORITHM_VERSION
from backend.db.models import (
    Account,
    AllocationRun,
    Broker,
    FifoAllocation,
    OpeningLotRow,
    RawRow,
    ReconciliationIssueRow,
    TradeRow,
)
from backend.domain.exceptions import TradingReportError
from backend.domain.models import DetailRow, OpeningLot, txt_to_decimal
from backend.reports.annual_writer import write_annual_xlsx
from backend.reports.detail_projector import (
    AllocationView,
    OpeningLotView,
    TradeView,
    project_detail_rows,
)
from backend.services.allocation_service import quantity_conservation
from backend.services.report_service import _compute_unsold

ScopeMode = Literal["accounts", "broker", "all"]

# 與 report detail --allow-partial 對齊：認可之交易缺漏／reconciliation blocking 可改產 DRAFT
_PARTIAL_ALLOWED_ISSUE_CODES = frozenset({"INSUFFICIENT_PRIOR_BUYS"})

_ISSUE_MESSAGE_ZH: dict[str, str] = {
    "INSUFFICIENT_PRIOR_BUYS": (
        "截止日前可用買進或期初庫存不足，賣出尚有未配對數量；"
        "主明細僅含已配對／未售買進，未配對賣出不虛構買入成本或損益"
    ),
}


def _ensure_consistent_read_snapshot(session: Session) -> None:
    """確保進入 DB transaction，使同一快照內多次 SELECT 共享一致讀取視角（§9.1.2）。"""
    session.connection()


@dataclass(frozen=True)
class AnnualLine:
    """明細列＋帳戶追溯／幣別／結清狀態（摘要用；不寫入 A～W）。"""

    row: DetailRow
    account_label: str
    broker_name: str
    currency: str
    settled: bool
    run_id: str


@dataclass(frozen=True)
class AnnualExceptionRow:
    """FIFO 例外明細（未配對賣出等）；不進入 A～W，不虛構買入年。"""

    account_label: str
    broker_name: str
    trade_date: date | None
    symbol: str | None
    side: str
    unmatched_quantity: int | None
    matched_quantity: int | None
    issue_code: str
    severity: str
    message_zh: str
    trade_id: str | None
    run_id: str
    detail_json: str
    attribution_year: int | None = None
    unattributed: bool = False


@dataclass(frozen=True)
class AccountAnnualProjection:
    account_id: str
    account_label: str
    broker_name: str
    run_id: str
    algorithm_version: str
    rows: list[DetailRow]
    lines: list[AnnualLine]
    exception_rows: list[AnnualExceptionRow]
    draft: bool


def resolve_shared_report_as_of(
    as_of: date | None,
    *,
    today: date,
) -> date:
    """FR-17：共同報表截止日（預設 today；含當日；禁止未來）。"""
    chosen = today if as_of is None else as_of
    if chosen > today:
        raise TradingReportError(f"禁止未來截止日：{chosen.isoformat()}")
    return chosen


def resolve_annual_as_of(
    report_year: int,
    as_of: date | None,
    *,
    today: date,
) -> date:
    """解析年度報表截止日（FR-17：共同 as_of；不再綁定買入年年底）。

    ``report_year`` 僅作歸屬／禁止未來報表年檢查；截止日與報表年可跨年。
    若呼叫端已傳入明確 ``as_of``，只做合法性檢查，不再重算預設 today。
    """
    if report_year > today.year:
        raise TradingReportError(f"禁止未來報表年度：{report_year}")
    if as_of is not None:
        if as_of > today:
            raise TradingReportError(f"禁止未來截止日：{as_of.isoformat()}")
        return as_of
    return resolve_shared_report_as_of(None, today=today)


def _load_trade_rows_ordered(session: Session, account_id: str) -> list[tuple[TradeRow, int]]:
    return list(
        session.execute(
            select(TradeRow, RawRow.row_index)
            .join(RawRow, TradeRow.raw_row_id == RawRow.id)
            .where(TradeRow.account_id == account_id)
            .order_by(TradeRow.trade_date, RawRow.row_index, TradeRow.id)
        ).all()
    )


def _opening_lot_rows(session: Session, account_id: str) -> list[OpeningLotRow]:
    return list(
        session.scalars(
            select(OpeningLotRow).where(
                OpeningLotRow.account_id == account_id,
                OpeningLotRow.status == "approved",
            )
        )
    )


def _fingerprint_inputs(
    session: Session,
    account_id: str,
) -> str:
    """與 ``match_fifo_for_account`` 相同指紋（含 FR-16 extra）。"""
    from backend.services.allocation_service import compute_account_input_fingerprint

    return compute_account_input_fingerprint(session, account_id)


def _issue_applies_to_asof(
    issue: ReconciliationIssueRow,
    *,
    trades_by_id: dict[str, TradeRow],
    as_of: date,
) -> bool | None:
    """True＝適用阻擋；False＝截止日後可忽略；None＝無法判定→保守阻擋。"""
    if issue.severity != "blocking":
        return False
    tid = issue.trade_id
    if not tid:
        return None
    trade = trades_by_id.get(tid)
    if trade is None:
        return None
    try:
        td = date.fromisoformat(trade.trade_date)
    except ValueError:
        return None
    return td <= as_of


def load_valid_allocation_snapshot(
    session: Session,
    *,
    account_id: str,
    as_of: date,
    allow_partial: bool = False,
) -> tuple[
    Account,
    AllocationRun,
    list[TradeRow],
    list[FifoAllocation],
    list[OpeningLotRow],
    list[ReconciliationIssueRow],
    list[ReconciliationIssueRow],
]:
    """同一快照載入最新 run 並驗證有效性（不回退舊 run；不執行 FIFO）。

    Returns:
        末項為截止日適用之 blocking issues（完整模式為空；部分模式供例外 sheet）。
    """
    _ensure_consistent_read_snapshot(session)
    account = session.scalar(
        select(Account)
        .options(joinedload(Account.broker))
        .where(Account.id == account_id)
    )
    if account is None:
        raise TradingReportError(f"找不到帳戶：{account_id}")

    run = session.scalar(
        select(AllocationRun)
        .where(AllocationRun.account_id == account_id)
        .order_by(AllocationRun.started_at_utc.desc(), AllocationRun.id.desc())
        .limit(1)
    )
    if run is None:
        raise TradingReportError(
            "缺少有效 AllocationRun（配對結果）；請先執行：uv run python -m backend.cli match fifo --account <帳戶>"
        )

    trade_pairs = _load_trade_rows_ordered(session, account_id)
    trades = [t for t, _ in trade_pairs]
    opening_rows = _opening_lot_rows(session, account_id)
    allocations = list(
        session.scalars(select(FifoAllocation).where(FifoAllocation.run_id == run.id))
    )
    issues = list(
        session.scalars(
            select(ReconciliationIssueRow).where(ReconciliationIssueRow.run_id == run.id)
        )
    )

    if run.algorithm_version != ALGORITHM_VERSION:
        raise TradingReportError(
            f"AllocationRun 演算法版本不符：run={run.algorithm_version} 現行={ALGORITHM_VERSION}；"
            "請重新執行 match fifo"
        )

    expected_fp = _fingerprint_inputs(session, account_id)
    if run.input_fingerprint != expected_fp:
        raise TradingReportError(
            "AllocationRun 已過期（input_fingerprint 與目前 trades／opening lots 不一致）；"
            "請重新執行 match fifo（報表不會自動配對或回退舊 run）"
        )

    openings_domain = [
        OpeningLot(
            lot_id=r.id,
            account_id=r.account_id,
            symbol=r.symbol,
            currency=r.currency,
            buy_date=date.fromisoformat(r.buy_date),
            quantity=r.quantity,
            unit_cost=txt_to_decimal(r.unit_cost_txt),
            approval_note=r.approval_note,
            source_reference=r.source_reference,
        )
        for r in opening_rows
    ]
    cons = quantity_conservation(trades, allocations, opening_lots=openings_domain)
    if not cons["ok"]:
        raise TradingReportError(
            "AllocationRun 數量守恆／完整性檢查失敗；請檢查配對結果後重新 match fifo"
        )

    trades_by_id = {t.id: t for t in trades}
    deferred_blocking: list[ReconciliationIssueRow] = []
    for issue in issues:
        applies = _issue_applies_to_asof(issue, trades_by_id=trades_by_id, as_of=as_of)
        if applies is None:
            raise TradingReportError(
                f"無法判定 blocking 例外（{issue.issue_code}）是否適用於截止日"
                f" {as_of.isoformat()}；為避免冒充完整報表已阻擋。請檢查後重新 match fifo"
            )
        if applies is True:
            # 與 report detail 對齊：allow-partial 可改產 DRAFT；否則正式模式阻擋
            if allow_partial and (
                issue.issue_code in _PARTIAL_ALLOWED_ISSUE_CODES
                or issue.severity == "blocking"
            ):
                deferred_blocking.append(issue)
                continue
            raise TradingReportError(
                f"存在適用於截止日 {as_of.isoformat()} 的 blocking 例外"
                f"（{issue.issue_code}）；請處理後重新 match fifo，"
                "或使用 report annual --allow-partial 產生 DRAFT"
            )

    return account, run, trades, allocations, opening_rows, issues, deferred_blocking


def _exception_buy_attribution(
    *,
    trade: TradeRow | None,
    trades_by_id: dict[str, TradeRow],
    allocations: list[FifoAllocation],
    opening_rows: list[OpeningLotRow],
) -> tuple[int | None, bool]:
    """FR-17：例外列買入年歸屬；無法唯一判定則未歸屬。"""
    if trade is None:
        return None, True
    if trade.side == "BUY":
        return date.fromisoformat(trade.trade_date).year, False

    opening_by_id = {o.id: o for o in opening_rows}
    years: set[int] = set()
    for a in allocations:
        if a.sell_trade_id != trade.id:
            continue
        if a.buy_trade_id and a.buy_trade_id in trades_by_id:
            years.add(date.fromisoformat(trades_by_id[a.buy_trade_id].trade_date).year)
        elif a.opening_lot_id and a.opening_lot_id in opening_by_id:
            years.add(date.fromisoformat(opening_by_id[a.opening_lot_id].buy_date).year)
    if len(years) == 1:
        return next(iter(years)), False
    # 未配對賣出餘額／多買入年／無買入對照 → 未歸屬（不得虛構買入年）
    return None, True


def _build_exception_rows(
    *,
    account: Account,
    broker_name: str,
    run: AllocationRun,
    trades: list[TradeRow],
    allocations: list[FifoAllocation],
    opening_rows: list[OpeningLotRow],
    deferred: list[ReconciliationIssueRow],
) -> list[AnnualExceptionRow]:
    """將截止日適用之 reconciliation issues 轉成例外明細（重用 detail 財務補強語意）。"""
    import json

    from backend.services.report_finance import enrich_sell_issue_finance

    trades_by_id = {t.id: t for t in trades}
    alloc_by_sell: dict[str, list[AllocationView]] = {}
    for a in allocations:
        alloc_by_sell.setdefault(a.sell_trade_id, []).append(
            AllocationView(
                allocation_id=a.id,
                buy_trade_id=a.buy_trade_id,
                opening_lot_id=a.opening_lot_id,
                sell_trade_id=a.sell_trade_id,
                quantity=a.allocated_quantity,
                sequence_no=a.sequence_no,
                match_type=getattr(a, "match_type", None) or "STANDARD_FIFO",
            )
        )

    out: list[AnnualExceptionRow] = []
    for issue in deferred:
        trade = trades_by_id.get(issue.trade_id) if issue.trade_id else None
        detail: dict[str, object]
        try:
            detail = json.loads(issue.detail_json) if issue.detail_json else {}
            if not isinstance(detail, dict):
                detail = {"raw": detail}
        except json.JSONDecodeError:
            detail = {"raw": issue.detail_json}

        matched_qty: int | None = None
        unmatched_qty: int | None = None
        if (
            issue.issue_code == "INSUFFICIENT_PRIOR_BUYS"
            and trade is not None
            and trade.side == "SELL"
        ):
            sell_view = TradeView(
                trade_id=trade.id,
                symbol=trade.symbol,
                name=trade.name,
                trade_date=date.fromisoformat(trade.trade_date),
                side=trade.side,
                quantity=trade.quantity,
                unit_price=txt_to_decimal(trade.unit_price_txt),
                gross_amount=txt_to_decimal(trade.gross_amount_txt),
                commission=txt_to_decimal(trade.commission_txt),
                tax=txt_to_decimal(trade.tax_txt),
                interest=txt_to_decimal(trade.interest_txt),
                broker_name=broker_name,
                trade_type=trade.trade_type,
            )
            detail = enrich_sell_issue_finance(
                sell_trade=sell_view,
                allocations=alloc_by_sell.get(trade.id, []),
                base_detail=detail,
            )
            matched_qty = int(detail.get("matched_quantity") or 0)
            unmatched_qty = int(detail.get("unmatched_quantity") or 0)

        attribution_year, unattributed = _exception_buy_attribution(
            trade=trade,
            trades_by_id=trades_by_id,
            allocations=allocations,
            opening_rows=opening_rows,
        )
        # 未配對賣出餘額本質無買入年 → 強制未歸屬（即使有部分配對買入年）
        if issue.issue_code == "INSUFFICIENT_PRIOR_BUYS" and (
            unmatched_qty is None or unmatched_qty > 0
        ):
            attribution_year, unattributed = None, True

        msg = _ISSUE_MESSAGE_ZH.get(
            issue.issue_code,
            f"配對例外：{issue.issue_code}（詳見 detail）",
        )
        if unattributed:
            msg = f"【未歸屬買入年度】{msg}"
        out.append(
            AnnualExceptionRow(
                account_label=account.account_label,
                broker_name=broker_name,
                trade_date=(
                    date.fromisoformat(trade.trade_date) if trade is not None else None
                ),
                symbol=trade.symbol if trade is not None else None,
                side=trade.side if trade is not None else "",
                unmatched_quantity=unmatched_qty,
                matched_quantity=matched_qty,
                issue_code=issue.issue_code,
                severity=issue.severity,
                message_zh=msg,
                trade_id=issue.trade_id,
                run_id=run.id,
                detail_json=json.dumps(detail, ensure_ascii=False),
                attribution_year=attribution_year,
                unattributed=unattributed,
            )
        )
    return out


def project_annual_rows_for_account(
    session: Session,
    *,
    account_id: str,
    report_year: int,
    as_of: date,
    allow_partial: bool = False,
    include_unattributed_exceptions: bool = True,
) -> AccountAnnualProjection:
    """對單一帳戶做截止日投影後再依買入年過濾（不呼叫 FIFO）。

    ``include_unattributed_exceptions``：多年度批次僅首年為 True，
    避免同一未歸屬例外重複計入多年例外統計；Blocking 仍於年篩前判斷。
    """
    (
        account,
        run,
        trades,
        allocations,
        opening_rows,
        _issues,
        deferred,
    ) = load_valid_allocation_snapshot(
        session,
        account_id=account_id,
        as_of=as_of,
        allow_partial=allow_partial,
    )
    broker_name = account.broker.name if account.broker else ""
    trades_by_id = {t.id: t for t in trades}

    trade_views_all = [
        TradeView(
            trade_id=t.id,
            symbol=t.symbol,
            name=t.name,
            trade_date=date.fromisoformat(t.trade_date),
            side=t.side,
            quantity=t.quantity,
            unit_price=txt_to_decimal(t.unit_price_txt),
            gross_amount=txt_to_decimal(t.gross_amount_txt),
            commission=txt_to_decimal(t.commission_txt),
            tax=txt_to_decimal(t.tax_txt),
            interest=txt_to_decimal(t.interest_txt),
            broker_name=broker_name,
            trade_type=t.trade_type,
        )
        for t in trades
    ]
    alloc_asof: list[AllocationView] = []
    for a in allocations:
        sell = trades_by_id.get(a.sell_trade_id)
        if sell is None:
            raise TradingReportError(f"配對缺少賣出交易：{a.sell_trade_id}")
        if date.fromisoformat(sell.trade_date) > as_of:
            continue
        alloc_asof.append(
            AllocationView(
                allocation_id=a.id,
                buy_trade_id=a.buy_trade_id,
                opening_lot_id=a.opening_lot_id,
                sell_trade_id=a.sell_trade_id,
                quantity=a.allocated_quantity,
                sequence_no=a.sequence_no,
                match_type=getattr(a, "match_type", None) or "STANDARD_FIFO",
            )
        )

    lot_views = [
        OpeningLotView(
            lot_id=o.id,
            symbol=o.symbol,
            name=None,
            buy_date=date.fromisoformat(o.buy_date),
            quantity=o.quantity,
            unit_cost=txt_to_decimal(o.unit_cost_txt),
            broker_name=broker_name,
        )
        for o in opening_rows
        if date.fromisoformat(o.buy_date) <= as_of
    ]
    # 投影用交易：需含 as_of 前之買賣（賣出日 ≤ as_of 的 SELL 與買入日 ≤ as_of 的 BUY）
    trade_views = [
        tv
        for tv in trade_views_all
        if tv.trade_date <= as_of
    ]

    unsold = _compute_unsold(trade_views, alloc_asof, lot_views)
    # 僅保留 buy/lot 日期 ≤ as_of 的 unsold（_compute_unsold 已只看傳入集合）
    from backend.services.margin_report_integration import (
        allocation_views_to_domain,
        ensure_run_usable_for_margin_reports,
        require_margin_overlay_from_inputs,
        trades_to_margin_amounts,
    )

    margin_overlay = None
    if any(t.trade_type == "MARGIN" for t in trade_views):
        ctx = f"annual account_id={account_id} as_of={as_of.isoformat()}"
        ensure_run_usable_for_margin_reports(session, run, account_id, context=ctx)
        trade_rows_asof = [
            t for t in trades if date.fromisoformat(t.trade_date) <= as_of
        ]
        margin_overlay = require_margin_overlay_from_inputs(
            trades_to_margin_amounts(trade_rows_asof),
            allocation_views_to_domain(run.id, alloc_asof),
            unsold=unsold,
            context=ctx,
        )
    detail_rows = project_detail_rows(
        trade_views,
        alloc_asof,
        unsold,
        lot_views,
        margin_overlay=margin_overlay,
    )
    year_rows = [r for r in detail_rows if r.buy_date.year == report_year]

    lines: list[AnnualLine] = []
    for row in year_rows:
        settled = row.sell_date is not None
        currency = "TWD"
        if row.buy_trade_id and row.buy_trade_id in trades_by_id:
            currency = trades_by_id[row.buy_trade_id].currency
        elif row.opening_lot_id:
            for o in opening_rows:
                if o.id == row.opening_lot_id:
                    currency = o.currency
                    break
        lines.append(
            AnnualLine(
                row=row,
                account_label=account.account_label,
                broker_name=broker_name,
                currency=currency,
                settled=settled,
                run_id=run.id,
            )
        )

    exception_rows = _build_exception_rows(
        account=account,
        broker_name=broker_name,
        run=run,
        trades=trades,
        allocations=allocations,
        opening_rows=opening_rows,
        deferred=deferred,
    )
    # FR-17：可歸屬者依買入年；未歸屬者僅在允許時納入（批次首年），不得遺失於整批
    year_exceptions = [
        e
        for e in exception_rows
        if (e.unattributed and include_unattributed_exceptions)
        or (not e.unattributed and e.attribution_year == report_year)
    ]
    return AccountAnnualProjection(
        account_id=account.id,
        account_label=account.account_label,
        broker_name=broker_name,
        run_id=run.id,
        algorithm_version=run.algorithm_version,
        rows=year_rows,
        lines=lines,
        exception_rows=year_exceptions,
        draft=bool(deferred),
    )


def validate_account_scope_flags(
    *,
    account: str | None = None,
    broker: str | None = None,
    all_accounts: bool = False,
    account_labels: list[str] | None = None,
) -> None:
    """帳戶範圍互斥：account（含多標籤同一模式）、broker、all-accounts 擇一。"""
    has_account = bool(account) or bool(account_labels)
    flags = sum(bool(x) for x in (has_account, broker, all_accounts))
    if flags != 1:
        raise TradingReportError(
            "帳戶範圍請擇一指定：--account、--broker 或 --all-accounts（不可混用）。"
            "範例：report annual --year 2025 --account \"main\""
        )


def resolve_account_scope(
    session: Session,
    *,
    account: str | None,
    broker: str | None,
    all_accounts: bool,
) -> list[Account]:
    """解析單一帳戶／指定券商／全部帳戶。"""
    validate_account_scope_flags(
        account=account, broker=broker, all_accounts=all_accounts
    )
    if account:
        acct = session.scalar(
            select(Account)
            .options(joinedload(Account.broker))
            .where(Account.account_label == account)
        )
        if acct is None:
            raise TradingReportError(f"找不到帳戶標籤：{account}")
        return [acct]
    if broker:
        rows = list(
            session.scalars(
                select(Account)
                .join(Broker)
                .options(joinedload(Account.broker))
                .where(Broker.name == broker)
                .order_by(Account.account_label)
            )
        )
        if not rows:
            raise TradingReportError(f"券商下無帳戶：{broker}")
        return rows
    return list(
        session.scalars(
            select(Account)
            .options(joinedload(Account.broker))
            .order_by(Account.account_label)
        )
    )


def build_summary_rows(lines: list[AnnualLine]) -> list[dict[str, object]]:
    """依帳戶／幣別彙總；已結清依配對狀態（settled），非僅 profit is None。"""
    buckets: dict[tuple[str, str, str], dict[str, Decimal]] = {}
    for line in lines:
        key = (line.broker_name, line.account_label, line.currency)
        bucket = buckets.setdefault(
            key,
            {
                "buy_cost_total": Decimal(0),
                "settled_cost": Decimal(0),
                "unsettled_cost": Decimal(0),
                "settled_income": Decimal(0),
                "realized_pnl": Decimal(0),
                "buy_commission": Decimal(0),
                "sell_commission": Decimal(0),
                "tax": Decimal(0),
                "interest": Decimal(0),
                "settled_qty": 0,
                "unsettled_qty": 0,
            },
        )
        cost = line.row.cost
        bucket["buy_cost_total"] += cost
        bucket["buy_commission"] += line.row.buy_commission
        if line.settled:
            bucket["settled_cost"] += cost
            bucket["settled_qty"] += int(line.row.buy_qty)
            if line.row.income is not None:
                bucket["settled_income"] += line.row.income
            if line.row.profit is not None:
                bucket["realized_pnl"] += line.row.profit
            if line.row.sell_commission is not None:
                bucket["sell_commission"] += line.row.sell_commission
            if line.row.sell_tax is not None:
                bucket["tax"] += line.row.sell_tax
            if line.row.interest is not None:
                bucket["interest"] += line.row.interest
        else:
            bucket["unsettled_cost"] += cost
            bucket["unsettled_qty"] += int(line.row.buy_qty)

    out: list[dict[str, object]] = []
    for (broker, acct, ccy), b in sorted(buckets.items()):
        rate: Decimal | None
        if b["settled_cost"] > 0:
            rate = (b["realized_pnl"] / b["settled_cost"]).quantize(Decimal("0.0001"))
        else:
            rate = None
        fee_total = (
            b["buy_commission"] + b["sell_commission"] + b["tax"] + b["interest"]
        )
        out.append(
            {
                "broker": broker,
                "account": acct,
                "currency": ccy,
                "buy_cost_total": b["buy_cost_total"],
                "settled_cost": b["settled_cost"],
                "unsettled_cost": b["unsettled_cost"],
                "settled_income": b["settled_income"],
                "realized_pnl": b["realized_pnl"],
                "settled_profit_rate": rate,
                "settled_qty": int(b["settled_qty"]),
                "unsettled_qty": int(b["unsettled_qty"]),
                "buy_commission": b["buy_commission"],
                "sell_commission": b["sell_commission"],
                "tax": b["tax"],
                "interest": b["interest"],
                "fee_total": fee_total,
            }
        )
    return out


def generate_annual_detail_report(
    session: Session,
    *,
    report_year: int,
    output_dir: Path,
    as_of: date | None = None,
    today: date | None = None,
    account_labels: list[str] | None = None,
    broker_name: str | None = None,
    all_accounts: bool = False,
    allow_partial: bool = False,
    include_unattributed_exceptions: bool = True,
    report_version: str | None = None,
) -> Path:
    """產生年度明細＋摘要（＋部分模式例外）XLSX；完全零 DB 寫入。

    ``report_version``：``legacy``（預設）或 ``v2``（FR-19）。
    """
    from backend.reports.report_version import ReportVersion, parse_report_version

    version = parse_report_version(report_version)
    validate_account_scope_flags(
        account_labels=account_labels,
        broker=broker_name,
        all_accounts=bool(all_accounts),
    )
    today_d = today or date.today()
    as_of_d = resolve_annual_as_of(report_year, as_of, today=today_d)
    _ensure_consistent_read_snapshot(session)

    accounts: list[Account]
    if account_labels is not None:
        accounts = []
        for label in account_labels:
            accounts.extend(
                resolve_account_scope(
                    session, account=label, broker=None, all_accounts=False
                )
            )
    else:
        accounts = resolve_account_scope(
            session,
            account=None,
            broker=broker_name,
            all_accounts=bool(all_accounts),
        )
    if not accounts:
        raise TradingReportError("沒有可匯出的帳戶")

    # MARGIN 閘門於 project_annual_rows_for_account 依 as-of 過濾後投影驗證
    all_lines: list[AnnualLine] = []
    all_rows: list[DetailRow] = []
    all_exceptions: list[AnnualExceptionRow] = []
    run_ids: list[str] = []
    any_draft = False
    for acct in accounts:
        proj = project_annual_rows_for_account(
            session,
            account_id=acct.id,
            report_year=report_year,
            as_of=as_of_d,
            allow_partial=allow_partial,
            include_unattributed_exceptions=include_unattributed_exceptions,
        )
        all_lines.extend(proj.lines)
        all_rows.extend(proj.rows)
        all_exceptions.extend(proj.exception_rows)
        run_ids.append(proj.run_id)
        any_draft = any_draft or proj.draft

    # 與 report detail 對齊：僅當 allow_partial 且實際存在適用 blocking 時標 DRAFT
    draft = bool(allow_partial and any_draft)
    summary = build_summary_rows(all_lines)
    if draft:
        integrity = "DRAFT_PARTIAL"
        note = (
            "DRAFT／資料不完整：投影自已歸檔 AllocationRun；含截止日適用之未配對例外；"
            "摘要非完整財務結論；報表未執行 FIFO；零 DB 寫入"
        )
    else:
        integrity = "ok"
        note = "投影自已歸檔 AllocationRun；報表未執行 FIFO；零 DB 寫入"
    meta = {
        "report_year": report_year,
        "as_of": as_of_d.isoformat(),
        "algorithm_version": ALGORITHM_VERSION,
        "allocation_run_ids": ",".join(run_ids),
        "account_count": len(accounts),
        "integrity": integrity,
        "note": note,
        "exception_count": len(all_exceptions),
        "unmatched_sell_qty": sum(
            (e.unmatched_quantity or 0) for e in all_exceptions
        ),
    }
    if version is ReportVersion.V2:
        from backend.reports.annual_writer import write_annual_xlsx_v2

        return write_annual_xlsx_v2(
            all_lines,
            summary_rows=summary,
            meta=meta,
            output_dir=output_dir,
            report_year=report_year,
            as_of=as_of_d,
            draft=draft,
            exception_rows=all_exceptions,
        )
    return write_annual_xlsx(
        all_rows,
        summary_rows=summary,
        meta=meta,
        output_dir=output_dir,
        report_year=report_year,
        as_of=as_of_d,
        draft=draft,
        exception_rows=all_exceptions,
    )
