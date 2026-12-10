"""FR-13 Stage 3：個股全歷史財務報表核心（唯讀投影；重用 FR-12；不執行 FIFO）。

對選定股票代號，於各相關帳戶驗證最新 AllocationRun 後做 as-of 投影，
再合併顯示。不寫 DB、不寫主檔、不跨帳戶配對、不產出 Excel（Stage 4）。
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from backend.db.models import Account, OpeningLotRow, StockMaster, TradeRow
from backend.domain.exceptions import TradingReportError
from backend.domain.models import DetailRow, txt_to_decimal
from backend.reports.detail_projector import (
    AllocationView,
    OpeningLotView,
    TradeView,
    project_detail_rows,
)
from backend.services.annual_report_service import (
    AnnualExceptionRow,
    _build_exception_rows,
    _ensure_consistent_read_snapshot,
    load_valid_allocation_snapshot,
)
from backend.services.report_service import _compute_unsold
from backend.services.stock_history_query import StockAllocationRunRef
from backend.services.stock_master_service import (
    _normalize_name,
    derive_display_name_from_trades,
)


@dataclass(frozen=True)
class StockReportLine:
    """個股報表明細列（A～W 語意＋帳戶／幣別／結清／顯示名追溯）。"""

    row: DetailRow
    account_label: str
    broker_name: str
    currency: str
    settled: bool
    run_id: str
    display_name: str
    account_id: str


@dataclass(frozen=True)
class StockSummary:
    """個股＋幣別財務摘要。"""

    symbol: str
    display_name: str
    currency: str
    buy_cost_total: Decimal
    settled_cost: Decimal
    unsettled_cost: Decimal
    settled_income: Decimal
    realized_pnl: Decimal
    settled_qty: int
    unsettled_qty: int
    buy_commission: Decimal
    sell_commission: Decimal
    tax: Decimal
    interest: Decimal


@dataclass(frozen=True)
class CurrencySummary:
    """依幣別分組之財務摘要（禁止跨幣別直加）。"""

    currency: str
    buy_cost_total: Decimal
    settled_cost: Decimal
    unsettled_cost: Decimal
    settled_income: Decimal
    realized_pnl: Decimal
    settled_qty: int
    unsettled_qty: int
    buy_commission: Decimal
    sell_commission: Decimal
    tax: Decimal
    interest: Decimal


@dataclass(frozen=True)
class StockReportResult:
    """個股全歷史報表結果（Stage 3 核心；無 Excel）。"""

    symbols: tuple[str, ...]
    as_of: date
    lines: tuple[StockReportLine, ...]
    exception_rows: tuple[AnnualExceptionRow, ...]
    stock_summaries: tuple[StockSummary, ...]
    currency_summaries: tuple[CurrencySummary, ...]
    allocation_runs: tuple[StockAllocationRunRef, ...]
    draft: bool


def resolve_stock_as_of(*, as_of: date | None, today: date) -> date:
    """解析個股報表截止日（預設今天；禁止未來）。"""
    chosen = today if as_of is None else as_of
    if chosen > today:
        raise TradingReportError(f"禁止未來截止日：{chosen.isoformat()}")
    return chosen


def resolve_stock_display_name(session: Session, symbol: str) -> str:
    """顯示名稱回退：主檔有效名 → 交易推導名 → 代號。

    Args:
        session: SQLAlchemy session。
        symbol: 股票代號（``stock_id``）。

    Returns:
        非空顯示字串。
    """
    master = session.get(StockMaster, symbol)
    if master is not None:
        master_name = _normalize_name(master.stock_name)
        if master_name is not None:
            return master_name

    trades = list(session.scalars(select(TradeRow).where(TradeRow.symbol == symbol)).all())
    derived = derive_display_name_from_trades(trades)
    if derived is not None:
        return derived
    return symbol


def _resolve_requested_symbols(
    session: Session,
    symbols: Sequence[str] | None,
) -> tuple[str, ...]:
    if symbols is None:
        rows = session.scalars(select(TradeRow.symbol).distinct()).all()
        return tuple(sorted({str(s) for s in rows if s}))
    cleaned = [str(s) for s in symbols if s is not None and str(s) != ""]
    # 保留呼叫端順序去重；空清單視為全部有交易代號
    if not cleaned:
        rows = session.scalars(select(TradeRow.symbol).distinct()).all()
        return tuple(sorted({str(s) for s in rows if s}))
    seen: set[str] = set()
    ordered: list[str] = []
    for sym in cleaned:
        if sym not in seen:
            seen.add(sym)
            ordered.append(sym)
    return tuple(ordered)


def _accounts_touching_symbols(
    session: Session,
    symbols: set[str],
) -> list[Account]:
    """找出持有指定代號交易或核准 opening lot 的帳戶。"""
    if not symbols:
        return []
    trade_account_ids = set(
        session.scalars(
            select(TradeRow.account_id).where(TradeRow.symbol.in_(symbols)).distinct()
        ).all()
    )
    lot_account_ids = set(
        session.scalars(
            select(OpeningLotRow.account_id).where(
                OpeningLotRow.symbol.in_(symbols),
                OpeningLotRow.status == "approved",
            ).distinct()
        ).all()
    )
    account_ids = trade_account_ids | lot_account_ids
    if not account_ids:
        return []
    return list(
        session.scalars(
            select(Account)
            .options(joinedload(Account.broker))
            .where(Account.id.in_(account_ids))
            .order_by(Account.account_label)
        ).unique().all()
    )


def _project_account_stock_lines(
    session: Session,
    *,
    account: Account,
    symbols: set[str],
    as_of: date,
    allow_partial: bool,
    display_names: dict[str, str],
) -> tuple[list[StockReportLine], list[AnnualExceptionRow], StockAllocationRunRef, bool]:
    (
        acct,
        run,
        trades,
        allocations,
        opening_rows,
        _issues,
        deferred,
    ) = load_valid_allocation_snapshot(
        session,
        account_id=account.id,
        as_of=as_of,
        allow_partial=allow_partial,
    )
    broker_name = acct.broker.name if acct.broker else ""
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
        if t.symbol in symbols and date.fromisoformat(t.trade_date) <= as_of
    ]
    trade_id_set = {tv.trade_id for tv in trade_views_all}

    alloc_asof: list[AllocationView] = []
    for a in allocations:
        sell = trades_by_id.get(a.sell_trade_id)
        if sell is None:
            raise TradingReportError(f"配對缺少賣出交易：{a.sell_trade_id}")
        if date.fromisoformat(sell.trade_date) > as_of:
            continue
        if sell.symbol not in symbols:
            continue
        # 買進／opening 亦須屬請求代號（同帳戶不同股不得混入）
        if a.buy_trade_id:
            buy = trades_by_id.get(a.buy_trade_id)
            if buy is None or buy.symbol not in symbols:
                continue
        if a.opening_lot_id:
            lot_ok = any(
                o.id == a.opening_lot_id and o.symbol in symbols for o in opening_rows
            )
            if not lot_ok and not a.buy_trade_id:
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
        if o.symbol in symbols and date.fromisoformat(o.buy_date) <= as_of
    ]

    unsold = _compute_unsold(trade_views_all, alloc_asof, lot_views)
    from backend.services.margin_finance_service import run_has_stage1_margin_exclusion
    from backend.services.margin_report_integration import (
        MARGIN_FINANCE_PROJECTION_INVALID,
        allocation_views_to_domain,
        require_margin_overlay_from_inputs,
        trades_to_margin_amounts,
    )

    margin_overlay = None
    if any(t.trade_type == "MARGIN" for t in trade_views_all):
        if run_has_stage1_margin_exclusion(session, run.id):
            raise TradingReportError(
                f"{MARGIN_FINANCE_PROJECTION_INVALID}：account_id={account.id}；"
                "blocking=MARGIN_STAGE1_EXCLUSION_RUN_REQUIRES_REMATCH；"
                "不得以 Allow Partial 繞過無效融資財務投影"
            )
        # 僅納入代號＋as_of 範圍內交易金額，避免未來賣出被誤判未配對
        scoped_rows = [
            t
            for t in trades
            if t.symbol in symbols and date.fromisoformat(t.trade_date) <= as_of
        ]
        margin_overlay = require_margin_overlay_from_inputs(
            trades_to_margin_amounts(scoped_rows),
            allocation_views_to_domain(run.id, alloc_asof),
            unsold=unsold,
            context=(
                f"stock account_id={account.id} symbols={sorted(symbols)} "
                f"as_of={as_of.isoformat()}"
            ),
        )
    detail_rows = project_detail_rows(
        trade_views_all,
        alloc_asof,
        unsold,
        lot_views,
        margin_overlay=margin_overlay,
    )

    lines: list[StockReportLine] = []
    for row in detail_rows:
        if row.symbol not in symbols:
            continue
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
            StockReportLine(
                row=row,
                account_label=acct.account_label,
                broker_name=broker_name,
                currency=currency,
                settled=settled,
                run_id=run.id,
                display_name=display_names.get(row.symbol, row.symbol),
                account_id=acct.id,
            )
        )

    exception_rows = _build_exception_rows(
        account=acct,
        broker_name=broker_name,
        run=run,
        trades=trades,
        allocations=allocations,
        deferred=deferred,
    )
    # 僅保留與請求代號相關之例外
    filtered_exceptions = [
        e
        for e in exception_rows
        if e.symbol in symbols
        or (e.trade_id is not None and e.trade_id in trade_id_set)
    ]

    run_ref = StockAllocationRunRef(
        run_id=run.id,
        account_id=run.account_id,
        algorithm_version=run.algorithm_version,
        input_fingerprint=run.input_fingerprint,
        status=run.status,
    )
    return lines, filtered_exceptions, run_ref, bool(deferred)


@dataclass
class _AggBucket:
    buy_cost_total: Decimal = Decimal(0)
    settled_cost: Decimal = Decimal(0)
    unsettled_cost: Decimal = Decimal(0)
    settled_income: Decimal = Decimal(0)
    realized_pnl: Decimal = Decimal(0)
    settled_qty: int = 0
    unsettled_qty: int = 0
    buy_commission: Decimal = Decimal(0)
    sell_commission: Decimal = Decimal(0)
    tax: Decimal = Decimal(0)
    interest: Decimal = Decimal(0)

    def add(self, line: StockReportLine) -> None:
        cost = line.row.cost
        self.buy_cost_total += cost
        self.buy_commission += line.row.buy_commission
        if line.settled:
            self.settled_cost += cost
            self.settled_qty += line.row.buy_qty
            if line.row.income is not None:
                self.settled_income += line.row.income
            if line.row.profit is not None:
                self.realized_pnl += line.row.profit
            if line.row.sell_commission is not None:
                self.sell_commission += line.row.sell_commission
            if line.row.sell_tax is not None:
                self.tax += line.row.sell_tax
            if line.row.interest is not None:
                self.interest += line.row.interest
        else:
            self.unsettled_cost += cost
            self.unsettled_qty += line.row.buy_qty


def _build_stock_summaries(
    lines: list[StockReportLine],
    display_names: dict[str, str],
) -> list[StockSummary]:
    buckets: dict[tuple[str, str], _AggBucket] = {}
    for line in lines:
        key = (line.row.symbol, line.currency)
        buckets.setdefault(key, _AggBucket()).add(line)
    return [
        StockSummary(
            symbol=symbol,
            display_name=display_names.get(symbol, symbol),
            currency=currency,
            buy_cost_total=b.buy_cost_total,
            settled_cost=b.settled_cost,
            unsettled_cost=b.unsettled_cost,
            settled_income=b.settled_income,
            realized_pnl=b.realized_pnl,
            settled_qty=b.settled_qty,
            unsettled_qty=b.unsettled_qty,
            buy_commission=b.buy_commission,
            sell_commission=b.sell_commission,
            tax=b.tax,
            interest=b.interest,
        )
        for (symbol, currency), b in sorted(buckets.items())
    ]


def _build_currency_summaries(lines: list[StockReportLine]) -> list[CurrencySummary]:
    buckets: dict[str, _AggBucket] = {}
    for line in lines:
        buckets.setdefault(line.currency, _AggBucket()).add(line)
    return [
        CurrencySummary(
            currency=currency,
            buy_cost_total=b.buy_cost_total,
            settled_cost=b.settled_cost,
            unsettled_cost=b.unsettled_cost,
            settled_income=b.settled_income,
            realized_pnl=b.realized_pnl,
            settled_qty=b.settled_qty,
            unsettled_qty=b.unsettled_qty,
            buy_commission=b.buy_commission,
            sell_commission=b.sell_commission,
            tax=b.tax,
            interest=b.interest,
        )
        for currency, b in sorted(buckets.items())
    ]


def build_stock_report(
    session: Session,
    *,
    symbols: Sequence[str] | None = None,
    as_of: date | None = None,
    today: date | None = None,
    allow_partial: bool = False,
) -> StockReportResult:
    """建立個股全歷史財務報表（唯讀；重用 FR-12 驗證與投影）。

    Args:
        session: SQLAlchemy session（唯讀使用）。
        symbols: 指定代號；``None`` 或空＝全部有交易紀錄之代號。
        as_of: 截止日；預設 ``today``。
        today: 可注入「今天」以便測試。
        allow_partial: 對齊 FR-12／detail — 適用 blocking 時產 DRAFT＋例外。

    Returns:
        ``StockReportResult``。

    Raises:
        TradingReportError: 截止日非法、缺／過期／版本不符 run、完整模式 blocking 等。
    """
    _ensure_consistent_read_snapshot(session)
    today_d = today or date.today()
    as_of_d = resolve_stock_as_of(as_of=as_of, today=today_d)
    requested = _resolve_requested_symbols(session, symbols)
    symbol_set = set(requested)

    # MARGIN 閘門於 _project_account_stock_lines 依代號／as-of 過濾後投影驗證（Stage 3）

    display_names = {sym: resolve_stock_display_name(session, sym) for sym in requested}

    if not symbol_set:
        return StockReportResult(
            symbols=(),
            as_of=as_of_d,
            lines=(),
            exception_rows=(),
            stock_summaries=(),
            currency_summaries=(),
            allocation_runs=(),
            draft=False,
        )

    # 主檔-only／無交易觸及帳戶：回傳空明細（仍保留請求代號）
    accounts = _accounts_touching_symbols(session, symbol_set)
    if not accounts:
        return StockReportResult(
            symbols=requested,
            as_of=as_of_d,
            lines=(),
            exception_rows=(),
            stock_summaries=(),
            currency_summaries=(),
            allocation_runs=(),
            draft=False,
        )

    all_lines: list[StockReportLine] = []
    all_exceptions: list[AnnualExceptionRow] = []
    run_refs: list[StockAllocationRunRef] = []
    any_draft = False

    for account in accounts:
        lines, exceptions, run_ref, deferred = _project_account_stock_lines(
            session,
            account=account,
            symbols=symbol_set,
            as_of=as_of_d,
            allow_partial=allow_partial,
            display_names=display_names,
        )
        all_lines.extend(lines)
        all_exceptions.extend(exceptions)
        run_refs.append(run_ref)
        any_draft = any_draft or deferred

    all_lines.sort(
        key=lambda ln: (
            ln.row.symbol,
            ln.broker_name,
            ln.account_label,
            ln.row.buy_date,
            ln.row.sell_date or date.max,
            ln.row.allocation_id or "",
            ln.row.buy_trade_id or "",
            ln.row.opening_lot_id or "",
        )
    )

    draft = bool(allow_partial and any_draft)
    return StockReportResult(
        symbols=requested,
        as_of=as_of_d,
        lines=tuple(all_lines),
        exception_rows=tuple(all_exceptions),
        stock_summaries=tuple(_build_stock_summaries(all_lines, display_names)),
        currency_summaries=tuple(_build_currency_summaries(all_lines)),
        allocation_runs=tuple(
            sorted(run_refs, key=lambda r: (r.account_id or "", r.run_id))
        ),
        draft=draft,
    )
