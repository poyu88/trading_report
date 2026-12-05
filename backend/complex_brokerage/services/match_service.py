"""複委託 FIFO adapter：轉接 CbTradeRow → 重用 ``run_fifo``／fingerprint／持久化。

不另建複委託 FIFO 演算法；不修改台股 ``ALGORITHM_VERSION``／fingerprint 契約。
"""

from __future__ import annotations

import json
import uuid
from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.complex_brokerage.db.models import (
    CbAllocationRun,
    CbFifoAllocation,
    CbReconciliationIssueRow,
    CbTradeRow,
)
from backend.complex_brokerage.db_guard import assert_cb_session_writable
from backend.config import ALGORITHM_VERSION, CASH_SAME_DAY_POLICY
from backend.domain.models import txt_to_decimal
from backend.services.fifo_matcher import MatchInputTrade, MatchResult, input_fingerprint, run_fifo


def cb_row_to_match_input(row: CbTradeRow) -> MatchInputTrade:
    """將複委託成交列轉成共用 ``MatchInputTrade``（一律 CASH）。"""
    return MatchInputTrade(
        trade_id=row.id,
        account_id=row.account_id,
        symbol=row.symbol,
        trade_date=date.fromisoformat(row.trade_date),
        trade_time=row.trade_time,
        trade_sequence=None,
        side=row.side,
        trade_type="CASH",
        currency=row.currency,
        quantity=row.quantity,
        unit_price=txt_to_decimal(row.unit_price_txt),
        source_order=row.source_order,
    )


def load_cb_match_inputs(session: Session, account_id: str) -> list[MatchInputTrade]:
    """載入帳戶成交並依日期／source_order／id 排序（source_order≠真實成交時間）。"""
    rows = list(
        session.scalars(
            select(CbTradeRow)
            .where(CbTradeRow.account_id == account_id)
            .order_by(CbTradeRow.trade_date, CbTradeRow.source_order, CbTradeRow.id)
        )
    )
    return [cb_row_to_match_input(r) for r in rows]


def latest_cb_allocation_run(session: Session, account_id: str) -> CbAllocationRun | None:
    return session.scalars(
        select(CbAllocationRun)
        .where(CbAllocationRun.account_id == account_id)
        .order_by(CbAllocationRun.started_at_utc.desc(), CbAllocationRun.id.desc())
    ).first()


def cb_allocation_run_is_current(
    session: Session,
    account_id: str,
    run: CbAllocationRun | None = None,
) -> bool:
    """以現行 ALGORITHM_VERSION＋配對輸入 fingerprint 判定 run 是否仍有效。

    純費稅欄位不在 fingerprint 內 → 變更八費不使 run 失效。
    """
    current = run if run is not None else latest_cb_allocation_run(session, account_id)
    if current is None:
        return False
    if current.algorithm_version != ALGORITHM_VERSION:
        return False
    inputs = load_cb_match_inputs(session, account_id)
    expected = input_fingerprint(inputs, [])
    return current.input_fingerprint == expected


def match_cb_fifo_for_account(
    session: Session, account_id: str
) -> tuple[CbAllocationRun, MatchResult]:
    """執行複委託 FIFO 並持久化新 run（不覆寫舊 run）。

    Side Effects:
        寫入 ``allocation_runs``／``fifo_allocations``／``reconciliation_issues``；
        呼叫端負責 commit／rollback。
    """
    assert_cb_session_writable(session)
    inputs = load_cb_match_inputs(session, account_id)
    lots: list = []
    run_id = str(uuid.uuid4())
    fingerprint = input_fingerprint(inputs, lots)
    result = run_fifo(run_id, inputs, lots)

    status = "completed_with_issues" if result.blocking else "completed"
    if result.issues and not result.blocking:
        status = "completed_with_warnings"

    run = CbAllocationRun(
        id=run_id,
        algorithm_version=ALGORITHM_VERSION,
        input_fingerprint=fingerprint,
        started_at_utc=datetime.now(UTC),
        finished_at_utc=datetime.now(UTC),
        status=status,
        config_json=json.dumps(
            {
                "account_id": account_id,
                "product_line": "complex_brokerage",
                "cash_same_day_policy": CASH_SAME_DAY_POLICY,
                "algorithm_version": ALGORITHM_VERSION,
            },
            ensure_ascii=False,
        ),
        account_id=account_id,
    )
    session.add(run)

    for alloc in result.allocations:
        session.add(
            CbFifoAllocation(
                id=alloc.allocation_id,
                run_id=run_id,
                buy_trade_id=alloc.buy_trade_id,
                opening_lot_id=alloc.opening_lot_id,
                sell_trade_id=alloc.sell_trade_id,
                allocated_quantity=alloc.quantity,
                sequence_no=alloc.sequence_no,
                match_type=alloc.match_type,
            )
        )

    for issue in result.issues:
        session.add(
            CbReconciliationIssueRow(
                id=str(uuid.uuid4()),
                run_id=run_id,
                trade_id=issue.trade_id,
                issue_code=issue.issue_code,
                severity=issue.severity,
                detail_json=json.dumps(issue.detail, ensure_ascii=False),
            )
        )

    session.flush()
    return run, result


def cb_quantity_conservation(
    trades: list[CbTradeRow],
    allocations: list[CbFifoAllocation],
) -> dict[str, Decimal | int | bool]:
    """複委託數量守恆（無 opening lots 時；重用台股守恆語意）。"""
    buy_qty = sum(t.quantity for t in trades if t.side == "BUY")
    sell_qty = sum(t.quantity for t in trades if t.side == "SELL")
    supply_qty = buy_qty
    allocated = sum(a.allocated_quantity for a in allocations)

    sold_by_buy: dict[str, int] = {}
    sold_by_sell: dict[str, int] = {}
    for a in allocations:
        if a.buy_trade_id:
            sold_by_buy[a.buy_trade_id] = sold_by_buy.get(a.buy_trade_id, 0) + a.allocated_quantity
        sold_by_sell[a.sell_trade_id] = sold_by_sell.get(a.sell_trade_id, 0) + a.allocated_quantity

    sold_from_buys = sum(sold_by_buy.values())
    ok = True
    for t in trades:
        if t.side == "BUY":
            if sold_by_buy.get(t.id, 0) > t.quantity:
                ok = False
        elif sold_by_sell.get(t.id, 0) > t.quantity:
            ok = False

    if sold_from_buys != allocated:
        ok = False
    if allocated > supply_qty or allocated > sell_qty:
        ok = False

    return {
        "buy_qty": buy_qty,
        "sell_qty": sell_qty,
        "opening_qty": 0,
        "supply_qty": supply_qty,
        "allocated_qty": allocated,
        "sold_from_buys": sold_from_buys,
        "sold_from_openings": 0,
        "ok": ok,
    }
