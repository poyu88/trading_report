"""FR-13：個股全歷史唯讀關聯查詢（Stage 1＋Stage 2 主檔聯集搜尋／顯示）。

重用既有 trades／allocation_runs／fifo_allocations／reconciliation_issues／stock_master。
不呼叫 FIFO、不寫入 DB；主檔缺漏時仍回傳原始交易（LEFT JOIN 語意）。
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from backend.db.models import (
    Account,
    AllocationRun,
    FifoAllocation,
    OpeningLotRow,
    ReconciliationIssueRow,
    StockMaster,
    TradeRow,
)
from backend.db.repositories import latest_allocation_run


@dataclass(frozen=True)
class StockSymbolInfo:
    """交易庫中出現過的股票代號摘要。"""

    symbol: str
    names: tuple[str, ...]
    trade_count: int
    account_count: int
    broker_names: tuple[str, ...]


@dataclass(frozen=True)
class NameResolveHit:
    """名稱搜尋命中之一個代號。"""

    symbol: str
    matched_names: tuple[str, ...]


@dataclass(frozen=True)
class NameResolveResult:
    """名稱搜尋結果（含歧義旗標）。"""

    query: str
    hits: tuple[NameResolveHit, ...]
    is_ambiguous: bool
    is_empty: bool


@dataclass(frozen=True)
class StockTradeRecord:
    """單一原始交易列（不去重以外的粒度）。"""

    trade_id: str
    account_id: str
    broker_name: str
    account_label: str
    symbol: str
    name: str | None
    trade_date: str
    trade_time: str | None
    trade_sequence: int | None
    side: str
    trade_type: str
    currency: str
    quantity: int
    unit_price_txt: str
    gross_amount_txt: str
    commission_txt: str
    tax_txt: str
    interest_txt: str
    net_settlement_txt: str | None
    external_trade_id: str | None


@dataclass(frozen=True)
class StockFifoAllocationLink:
    """FIFO 配對與原始交易之連結列（與交易集合分離）。"""

    allocation_id: str
    run_id: str
    account_id: str
    broker_name: str
    account_label: str
    symbol: str
    buy_trade_id: str | None
    opening_lot_id: str | None
    sell_trade_id: str
    allocated_quantity: int
    sequence_no: int
    match_type: str
    currency: str
    trade_type: str


@dataclass(frozen=True)
class StockHistoryIssueRecord:
    """與查詢代號相關之 reconciliation issue。"""

    issue_id: str
    run_id: str | None
    trade_id: str | None
    account_id: str | None
    broker_name: str | None
    account_label: str | None
    symbol: str | None
    issue_code: str
    severity: str
    detail_json: str


@dataclass(frozen=True)
class StockAllocationRunRef:
    """查詢結果所用之 AllocationRun 來源追溯（不驗證有效性）。

    Stage 1 僅暴露既有 run 欄位供追溯；**不**保證 fingerprint／版本／完整性
    已通過 FR-12 等級驗證。正式報表驗證屬 Stage 3。
    """

    run_id: str
    account_id: str | None
    algorithm_version: str
    input_fingerprint: str
    status: str


@dataclass(frozen=True)
class StockMasterProfile:
    """查詢結果附帶之股票主檔摘要（邏輯關聯；可缺漏）。"""

    stock_id: str
    stock_name: str | None
    industry: str | None


@dataclass(frozen=True)
class StockHistoryQueryResult:
    """個股歷史查詢結果：交易／配對／例外分離集合。

    ``trades_without_fifo_link_ids`` 僅表示該原始交易 ID **未出現在任何**
    回傳之 FIFO 連結列（中性資料標示）。**不等於**未結清部位：部分結清之
    BUY 可能已有連結但仍有剩餘股數；無連結之 SELL 可能是缺歷史買進等例外，
    亦非一般未結清多頭。剩餘股數／成本／部分結清狀態屬 Stage 3。

    ``stock_profiles`` 為對應 ``stock_master`` 之 LEFT JOIN 語意結果；主檔缺漏
    時為空 tuple，**不**吞交易。
    """

    symbols: tuple[str, ...]
    trades: tuple[StockTradeRecord, ...]
    fifo_links: tuple[StockFifoAllocationLink, ...]
    issues: tuple[StockHistoryIssueRecord, ...]
    allocation_runs: tuple[StockAllocationRunRef, ...]
    trades_without_fifo_link_ids: frozenset[str]
    stock_profiles: tuple[StockMasterProfile, ...]


def list_distinct_symbols(session: Session) -> list[StockSymbolInfo]:
    """列出所有曾出現於 trades 的股票代號摘要（確定性排序）。

    Args:
        session: SQLAlchemy session（唯讀使用）。

    Returns:
        依 symbol 排序的摘要清單。
    """
    rows = session.scalars(
        select(TradeRow).options(joinedload(TradeRow.account).joinedload(Account.broker))
    ).unique().all()

    names_by: dict[str, set[str]] = {}
    trade_ids_by: dict[str, set[str]] = {}
    account_ids_by: dict[str, set[str]] = {}
    brokers_by: dict[str, set[str]] = {}
    for trade in rows:
        names_by.setdefault(trade.symbol, set())
        if trade.name:
            names_by[trade.symbol].add(trade.name)
        trade_ids_by.setdefault(trade.symbol, set()).add(trade.id)
        account_ids_by.setdefault(trade.symbol, set()).add(trade.account_id)
        brokers_by.setdefault(trade.symbol, set()).add(trade.account.broker.name)

    return [
        StockSymbolInfo(
            symbol=symbol,
            names=tuple(sorted(names_by.get(symbol, set()))),
            trade_count=len(trade_ids_by.get(symbol, set())),
            account_count=len(account_ids_by.get(symbol, set())),
            broker_names=tuple(sorted(brokers_by.get(symbol, set()))),
        )
        for symbol in sorted(trade_ids_by)
    ]


def resolve_symbols_by_name(session: Session, name_query: str) -> NameResolveResult:
    """依股票名稱子字串解析可能代號（不區分大小寫）。

    搜尋範圍為 ``stock_master.stock_name`` ∪ 歷史 ``trades.name``；
    同一 ``stock_id`` 去重；同名不同代號維持 ambiguous。

    Note:
        可能命中「僅有主檔、尚無交易」之 ``stock_id``（識別解析用途）。
        **不**表示該代號具有交易歷史；具交易歷史之清單以
        ``list_distinct_symbols``／``query_stock_history``（trades 範圍）為準。

    Args:
        session: SQLAlchemy session。
        name_query: 名稱關鍵字；空白視為無命中。

    Returns:
        命中清單；多於一個代號時 ``is_ambiguous=True``。
    """
    query = (name_query or "").strip()
    if not query:
        return NameResolveResult(query=name_query, hits=(), is_ambiguous=False, is_empty=True)

    needle = query.casefold()
    by_symbol: dict[str, set[str]] = {}

    rows = session.scalars(select(TradeRow).where(TradeRow.name.is_not(None))).all()
    for trade in rows:
        name = trade.name or ""
        if needle in name.casefold():
            by_symbol.setdefault(trade.symbol, set()).add(name)

    master_rows = session.scalars(
        select(StockMaster).where(StockMaster.stock_name.is_not(None))
    ).all()
    for master in master_rows:
        name = master.stock_name or ""
        if needle in name.casefold():
            by_symbol.setdefault(master.stock_id, set()).add(name)

    hits = tuple(
        NameResolveHit(symbol=symbol, matched_names=tuple(sorted(names)))
        for symbol, names in sorted(by_symbol.items())
    )
    return NameResolveResult(
        query=name_query,
        hits=hits,
        is_ambiguous=len(hits) > 1,
        is_empty=len(hits) == 0,
    )


def query_stock_history(
    session: Session,
    *,
    symbols: Sequence[str] | None = None,
) -> StockHistoryQueryResult:
    """查詢個股全歷史原始交易與 FIFO 連結（分離集合、零寫入）。

    Args:
        session: SQLAlchemy session。
        symbols: 指定代號清單；``None`` 或空序列表示全部有交易之代號。

    Returns:
        ``StockHistoryQueryResult``；無符合時各集合為空。
    """
    symbol_filter: set[str] | None
    if symbols is None:
        symbol_filter = None
    else:
        cleaned = [s for s in symbols if s is not None and str(s) != ""]
        if not cleaned:
            symbol_filter = None
        else:
            symbol_filter = set(cleaned)

    trade_stmt = select(TradeRow).options(
        joinedload(TradeRow.account).joinedload(Account.broker)
    )
    if symbol_filter is not None:
        trade_stmt = trade_stmt.where(TradeRow.symbol.in_(symbol_filter))
    trade_rows = list(session.scalars(trade_stmt).unique().all())

    trade_records = tuple(
        _to_trade_record(trade)
        for trade in sorted(
            trade_rows,
            key=lambda t: (
                t.symbol,
                t.trade_date,
                t.trade_sequence is None,
                t.trade_sequence if t.trade_sequence is not None else 0,
                t.id,
            ),
        )
    )

    if not trade_records and symbol_filter is not None:
        profiles = _load_stock_profiles(session, tuple(sorted(symbol_filter)))
        return StockHistoryQueryResult(
            symbols=tuple(sorted(symbol_filter)),
            trades=(),
            fifo_links=(),
            issues=(),
            allocation_runs=(),
            trades_without_fifo_link_ids=frozenset(),
            stock_profiles=profiles,
        )

    result_symbols = tuple(sorted({t.symbol for t in trade_records}))
    trade_by_id = {t.id: t for t in trade_rows}
    trade_ids = set(trade_by_id)
    account_ids = {t.account_id for t in trade_rows}

    account_meta: dict[str, tuple[str, str]] = {}
    for trade in trade_rows:
        account_meta[trade.account_id] = (trade.account.broker.name, trade.account.account_label)

    latest_runs: dict[str, AllocationRun] = {}
    for account_id in sorted(account_ids):
        run = latest_allocation_run(session, account_id)
        if run is not None:
            latest_runs[account_id] = run

    run_ids = {run.id for run in latest_runs.values()}
    fifo_links: list[StockFifoAllocationLink] = []
    linked_trade_ids: set[str] = set()

    if run_ids and result_symbols:
        opening_lots = list(
            session.scalars(
                select(OpeningLotRow).where(
                    OpeningLotRow.account_id.in_(account_ids),
                    OpeningLotRow.symbol.in_(result_symbols),
                )
            ).all()
        )
        opening_by_id = {lot.id: lot for lot in opening_lots}

        allocations = list(
            session.scalars(
                select(FifoAllocation).where(FifoAllocation.run_id.in_(run_ids))
            ).all()
        )
        for alloc in allocations:
            sell = trade_by_id.get(alloc.sell_trade_id)
            buy = trade_by_id.get(alloc.buy_trade_id) if alloc.buy_trade_id else None
            opening = opening_by_id.get(alloc.opening_lot_id) if alloc.opening_lot_id else None

            symbol: str | None = None
            currency = ""
            trade_type = ""
            if sell is not None and sell.symbol in result_symbols:
                symbol = sell.symbol
                currency = sell.currency
                trade_type = sell.trade_type
            elif buy is not None and buy.symbol in result_symbols:
                symbol = buy.symbol
                currency = buy.currency
                trade_type = buy.trade_type
            elif opening is not None and opening.symbol in result_symbols:
                symbol = opening.symbol
                currency = opening.currency
                trade_type = "CASH"
            else:
                continue

            account_id = (
                sell.account_id
                if sell is not None
                else buy.account_id
                if buy is not None
                else opening.account_id
                if opening is not None
                else ""
            )
            broker_name, account_label = account_meta.get(account_id, ("", ""))
            fifo_links.append(
                StockFifoAllocationLink(
                    allocation_id=alloc.id,
                    run_id=alloc.run_id,
                    account_id=account_id,
                    broker_name=broker_name,
                    account_label=account_label,
                    symbol=symbol,
                    buy_trade_id=alloc.buy_trade_id,
                    opening_lot_id=alloc.opening_lot_id,
                    sell_trade_id=alloc.sell_trade_id,
                    allocated_quantity=alloc.allocated_quantity,
                    sequence_no=alloc.sequence_no,
                    match_type=alloc.match_type,
                    currency=currency,
                    trade_type=trade_type,
                )
            )
            if alloc.buy_trade_id and alloc.buy_trade_id in trade_ids:
                linked_trade_ids.add(alloc.buy_trade_id)
            if alloc.sell_trade_id in trade_ids:
                linked_trade_ids.add(alloc.sell_trade_id)

    fifo_links_sorted = tuple(
        sorted(
            fifo_links,
            key=lambda link: (
                link.symbol,
                link.account_id,
                link.sequence_no,
                link.allocation_id,
            ),
        )
    )

    issues: list[StockHistoryIssueRecord] = []
    if run_ids:
        issue_rows = list(
            session.scalars(
                select(ReconciliationIssueRow).where(
                    ReconciliationIssueRow.run_id.in_(run_ids)
                )
            ).all()
        )
        for issue in issue_rows:
            related_trade = trade_by_id.get(issue.trade_id) if issue.trade_id else None
            if related_trade is None and issue.trade_id is not None:
                # Issue points to trade outside filter — skip unless no trade_id
                # and we cannot attribute to symbol; keep only related trades.
                continue
            if related_trade is None:
                # Issues without trade_id: include only if we cannot filter better.
                # Stage 1 keeps account-scoped issues for accounts in result when
                # trade_id is missing — skip to avoid cross-symbol noise.
                continue
            if related_trade.symbol not in result_symbols:
                continue
            broker_name, account_label = account_meta.get(
                related_trade.account_id, ("", "")
            )
            issues.append(
                StockHistoryIssueRecord(
                    issue_id=issue.id,
                    run_id=issue.run_id,
                    trade_id=issue.trade_id,
                    account_id=related_trade.account_id,
                    broker_name=broker_name,
                    account_label=account_label,
                    symbol=related_trade.symbol,
                    issue_code=issue.issue_code,
                    severity=issue.severity,
                    detail_json=issue.detail_json,
                )
            )

    issues_sorted = tuple(
        sorted(
            issues,
            key=lambda item: (
                item.symbol or "",
                item.account_id or "",
                item.issue_code,
                item.issue_id,
            ),
        )
    )

    without_link = frozenset(tid for tid in trade_ids if tid not in linked_trade_ids)
    allocation_run_refs = tuple(
        sorted(
            (
                StockAllocationRunRef(
                    run_id=run.id,
                    account_id=run.account_id,
                    algorithm_version=run.algorithm_version,
                    input_fingerprint=run.input_fingerprint,
                    status=run.status,
                )
                for run in latest_runs.values()
            ),
            key=lambda ref: (ref.account_id or "", ref.run_id),
        )
    )

    return StockHistoryQueryResult(
        symbols=result_symbols,
        trades=trade_records,
        fifo_links=fifo_links_sorted,
        issues=issues_sorted,
        allocation_runs=allocation_run_refs,
        trades_without_fifo_link_ids=without_link,
        stock_profiles=_load_stock_profiles(session, result_symbols),
    )


def _load_stock_profiles(
    session: Session,
    symbols: Sequence[str],
) -> tuple[StockMasterProfile, ...]:
    """以 stock_id IN symbols 載入主檔（LEFT JOIN 語意；缺漏不造假）。"""
    if not symbols:
        return ()
    rows = list(
        session.scalars(select(StockMaster).where(StockMaster.stock_id.in_(list(symbols)))).all()
    )
    return tuple(
        StockMasterProfile(
            stock_id=row.stock_id,
            stock_name=row.stock_name,
            industry=row.industry,
        )
        for row in sorted(rows, key=lambda item: item.stock_id)
    )


def _to_trade_record(trade: TradeRow) -> StockTradeRecord:
    return StockTradeRecord(
        trade_id=trade.id,
        account_id=trade.account_id,
        broker_name=trade.account.broker.name,
        account_label=trade.account.account_label,
        symbol=trade.symbol,
        name=trade.name,
        trade_date=trade.trade_date,
        trade_time=trade.trade_time,
        trade_sequence=trade.trade_sequence,
        side=trade.side,
        trade_type=trade.trade_type,
        currency=trade.currency,
        quantity=trade.quantity,
        unit_price_txt=trade.unit_price_txt,
        gross_amount_txt=trade.gross_amount_txt,
        commission_txt=trade.commission_txt,
        tax_txt=trade.tax_txt,
        interest_txt=trade.interest_txt,
        net_settlement_txt=trade.net_settlement_txt,
        external_trade_id=trade.external_trade_id,
    )
