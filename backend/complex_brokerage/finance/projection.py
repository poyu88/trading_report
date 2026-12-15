"""複委託財務投影：已結清／未結清／未配對；唯讀；不重跑 FIFO。"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.complex_brokerage.db.models import CbFifoAllocation, CbTradeRow
from backend.complex_brokerage.db_guard import assert_cb_session_writable
from backend.complex_brokerage.finance.rounding import (
    CbRoundingVerdict,
    allocate_cb_fragment_gross,
)
from backend.complex_brokerage.ingest.fees import compute_fee_total
from backend.complex_brokerage.services.match_service import (
    cb_allocation_run_is_current,
    latest_cb_allocation_run,
)
from backend.domain.models import txt_to_decimal
from backend.services.fifo_matcher import run_fifo


@dataclass(frozen=True)
class CbFeeBundle:
    commission: Decimal
    trade_tax: Decimal
    stamp_duty: Decimal
    exchange_tax: Decimal
    remittance_fee: Decimal
    management_fee: Decimal
    service_fee: Decimal
    transaction_levy: Decimal

    @property
    def fee_total(self) -> Decimal:
        return compute_fee_total(
            {
                "commission": self.commission,
                "trade_tax": self.trade_tax,
                "stamp_duty": self.stamp_duty,
                "exchange_tax": self.exchange_tax,
                "remittance_fee": self.remittance_fee,
                "management_fee": self.management_fee,
                "service_fee": self.service_fee,
                "transaction_levy": self.transaction_levy,
            }
        )

    @classmethod
    def from_trade(cls, row: CbTradeRow) -> CbFeeBundle:
        return cls(
            commission=txt_to_decimal(row.commission_txt),
            trade_tax=txt_to_decimal(row.trade_tax_txt),
            stamp_duty=txt_to_decimal(row.stamp_duty_txt),
            exchange_tax=txt_to_decimal(row.exchange_tax_txt),
            remittance_fee=txt_to_decimal(row.remittance_fee_txt),
            management_fee=txt_to_decimal(row.management_fee_txt),
            service_fee=txt_to_decimal(row.service_fee_txt),
            transaction_levy=txt_to_decimal(row.transaction_levy_txt),
        )

    @classmethod
    def zero(cls) -> CbFeeBundle:
        z = Decimal(0)
        return cls(z, z, z, z, z, z, z, z)


@dataclass
class CbProjectedFragment:
    kind: str  # MATCHED | UNSOLD_BUY | UNMATCHED_SELL
    trade_id: str
    side: str
    symbol: str
    currency: str
    trade_date: date
    quantity: int
    unit_price: Decimal
    gross: Decimal
    fees: CbFeeBundle
    buy_cost: Decimal | None
    sell_income: Decimal | None
    pnl: Decimal | None
    is_first_fee_fragment: bool
    rounding_delta: Decimal
    allocation_id: str | None = None
    counterparty_trade_id: str | None = None
    match_type: str | None = None


@dataclass
class CbTradeGrossAudit:
    trade_id: str
    side: str
    verdict: CbRoundingVerdict
    source_diff: Decimal
    e_sum: Decimal
    correction_c: Decimal
    rounding_delta: Decimal
    conservation_ok: bool
    quantities: list[int]


@dataclass
class CbFinanceProjection:
    account_id: str
    as_of: date | None
    run_id: str
    run_current: bool
    fragments: list[CbProjectedFragment] = field(default_factory=list)
    trade_audits: list[CbTradeGrossAudit] = field(default_factory=list)
    overall_verdict: str = "PASS"
    realized_pnl_by_currency: dict[str, Decimal] = field(default_factory=dict)
    remaining_cost_by_currency: dict[str, Decimal] = field(default_factory=dict)
    fee_total_by_currency: dict[str, Decimal] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)


def _assert_cb_read_session(session: Session) -> None:
    """唯讀投影：重用 Session／產品閘（擋錯 bind）；本函式不寫入。"""
    assert_cb_session_writable(session)


def _fees_on_first(fees: CbFeeBundle, is_first: bool) -> CbFeeBundle:
    return fees if is_first else CbFeeBundle.zero()


def _split_trade_fragments(
    trade: CbTradeRow,
    piece_qtys: list[int],
) -> tuple[list[Decimal], CbTradeGrossAudit]:
    unit = txt_to_decimal(trade.unit_price_txt)
    gross = txt_to_decimal(trade.gross_amount_txt)
    result = allocate_cb_fragment_gross(unit, gross, piece_qtys, trade_id=trade.id)
    audit = CbTradeGrossAudit(
        trade_id=trade.id,
        side=trade.side,
        verdict=result.verdict,
        source_diff=result.source_diff,
        e_sum=result.e_sum,
        correction_c=result.correction_c,
        rounding_delta=result.rounding_delta,
        conservation_ok=result.conservation_ok,
        quantities=list(piece_qtys),
    )
    return result.final_gross, audit


def _rebuild_unsold_and_unmatched(
    trades: list[CbTradeRow],
    allocations: list[CbFifoAllocation],
) -> tuple[dict[str, int], dict[str, int]]:
    """回傳 buy_id→剩餘、sell_id→未配對殘量。"""
    buy_qty = {t.id: t.quantity for t in trades if t.side == "BUY"}
    sell_qty = {t.id: t.quantity for t in trades if t.side == "SELL"}
    sold_from_buy: dict[str, int] = defaultdict(int)
    alloc_sell: dict[str, int] = defaultdict(int)
    for a in allocations:
        if a.buy_trade_id:
            sold_from_buy[a.buy_trade_id] += a.allocated_quantity
        alloc_sell[a.sell_trade_id] += a.allocated_quantity
    unsold = {
        bid: buy_qty[bid] - sold_from_buy.get(bid, 0)
        for bid in buy_qty
        if buy_qty[bid] - sold_from_buy.get(bid, 0) > 0
    }
    unmatched = {
        sid: sell_qty[sid] - alloc_sell.get(sid, 0)
        for sid in sell_qty
        if sell_qty[sid] - alloc_sell.get(sid, 0) > 0
    }
    return unsold, unmatched


def project_cb_finance_for_account(
    session: Session,
    account_id: str,
    *,
    as_of: date | None = None,
    require_persisted_run: bool = False,
) -> CbFinanceProjection:
    """唯讀財務投影（不寫 DB、不呼叫 match 持久化）。

    預設：若無有效 run 則以記憶體 ``run_fifo`` 計算配對視圖（仍不持久化；非報表路徑）。
    報表路徑請設 ``require_persisted_run=True``：缺／過期 Run 明確阻擋，禁止記憶體重算。
    """
    from backend.domain.exceptions import TradingReportError

    _assert_cb_read_session(session)

    trades = list(
        session.scalars(
            select(CbTradeRow)
            .where(CbTradeRow.account_id == account_id)
            .order_by(CbTradeRow.trade_date, CbTradeRow.source_order, CbTradeRow.id)
        )
    )
    trade_map = {t.id: t for t in trades}

    run = latest_cb_allocation_run(session, account_id)
    run_current = cb_allocation_run_is_current(session, account_id, run) if run else False

    if require_persisted_run:
        if run is None:
            raise TradingReportError(
                "缺少有效複委託 AllocationRun（FIFO 配對結果）；"
                "請先執行複委託 FIFO 更新後再產生報表"
            )
        if not run_current:
            raise TradingReportError(
                "複委託 AllocationRun 已過期或無效（與目前交易不一致）；"
                "請先重新執行複委託 FIFO 更新後再產生報表"
            )

    if run is not None:
        allocs = list(
            session.scalars(
                select(CbFifoAllocation)
                .where(CbFifoAllocation.run_id == run.id)
                .order_by(CbFifoAllocation.sequence_no)
            )
        )
        run_id = run.id
    else:
        # 無 run：純記憶體配對供投影（不寫入；僅非報表路徑）
        from backend.complex_brokerage.services.match_service import load_cb_match_inputs

        inputs = load_cb_match_inputs(session, account_id)
        mem = run_fifo("memory-projection", inputs, [])
        run_id = "memory-projection"
        # 合成 Allocation-like
        @dataclass
        class _A:
            id: str
            buy_trade_id: str | None
            sell_trade_id: str
            allocated_quantity: int
            sequence_no: int
            match_type: str

        allocs = [
            _A(
                id=a.allocation_id,
                buy_trade_id=a.buy_trade_id,
                sell_trade_id=a.sell_trade_id,
                allocated_quantity=a.quantity,
                sequence_no=a.sequence_no,
                match_type=a.match_type,
            )
            for a in mem.allocations
        ]

    # as-of：僅保留賣出日 ≤ as_of 的配對；買入日 > as_of 的 BUY 不進供給
    if as_of is not None:
        allocs = [
            a
            for a in allocs
            if date.fromisoformat(trade_map[a.sell_trade_id].trade_date) <= as_of
        ]
        trades_asof = [
            t for t in trades if date.fromisoformat(t.trade_date) <= as_of
        ]
    else:
        trades_asof = trades

    trade_map_asof = {t.id: t for t in trades_asof}
    # 過濾配對中引用不在 as-of 集合者
    allocs = [
        a
        for a in allocs
        if a.sell_trade_id in trade_map_asof
        and (a.buy_trade_id is None or a.buy_trade_id in trade_map_asof)
    ]

    unsold, unmatched = _rebuild_unsold_and_unmatched(trades_asof, allocs)  # type: ignore[arg-type]

    # 依交易蒐集片段順序：BUY＝已配（sequence）＋未結清；SELL＝已配＋未配對
    buy_pieces: dict[str, list[tuple[str, int, object | None]]] = defaultdict(list)
    sell_pieces: dict[str, list[tuple[str, int, object | None]]] = defaultdict(list)

    for a in sorted(allocs, key=lambda x: x.sequence_no):
        if a.buy_trade_id:
            buy_pieces[a.buy_trade_id].append(("matched", a.allocated_quantity, a))
        sell_pieces[a.sell_trade_id].append(("matched", a.allocated_quantity, a))

    for bid, qty in unsold.items():
        buy_pieces[bid].append(("unsold", qty, None))
    for sid, qty in unmatched.items():
        sell_pieces[sid].append(("unmatched", qty, None))

    fragments: list[CbProjectedFragment] = []
    audits: list[CbTradeGrossAudit] = []
    verdict_rank = {
        "PASS": 0,
        "PASS_WITH_WARNING": 1,
        "REVIEW_REQUIRED": 2,
        "BLOCKING": 3,
    }
    worst = "PASS"

    # 預先拆分每筆交易價金
    buy_gross_parts: dict[str, list[Decimal]] = {}
    sell_gross_parts: dict[str, list[Decimal]] = {}
    for tid, pieces in buy_pieces.items():
        qtys = [q for _, q, _ in pieces]
        parts, audit = _split_trade_fragments(trade_map_asof[tid], qtys)
        buy_gross_parts[tid] = parts
        audits.append(audit)
        if verdict_rank[audit.verdict.code] > verdict_rank[worst]:
            worst = audit.verdict.code
    for tid, pieces in sell_pieces.items():
        qtys = [q for _, q, _ in pieces]
        parts, audit = _split_trade_fragments(trade_map_asof[tid], qtys)
        sell_gross_parts[tid] = parts
        audits.append(audit)
        if verdict_rank[audit.verdict.code] > verdict_rank[worst]:
            worst = audit.verdict.code

    realized: dict[str, Decimal] = defaultdict(lambda: Decimal(0))
    remaining_cost: dict[str, Decimal] = defaultdict(lambda: Decimal(0))
    fee_tot: dict[str, Decimal] = defaultdict(lambda: Decimal(0))

    # 建立 matched 片段：需 buy／sell 價金對齊 sequence
    # 對每個 sell matched 片段，找對應 buy 價金（同 allocation）
    buy_part_idx = {tid: 0 for tid in buy_pieces}
    sell_part_idx = {tid: 0 for tid in sell_pieces}
    buy_fee_used = {tid: False for tid in buy_pieces}
    sell_fee_used = {tid: False for tid in sell_pieces}

    for a in sorted(allocs, key=lambda x: x.sequence_no):
        sell = trade_map_asof[a.sell_trade_id]
        buy = trade_map_asof.get(a.buy_trade_id) if a.buy_trade_id else None
        si = sell_part_idx[a.sell_trade_id]
        sell_g = sell_gross_parts[a.sell_trade_id][si]
        sell_part_idx[a.sell_trade_id] = si + 1
        sell_first = not sell_fee_used[a.sell_trade_id]
        sell_fees = _fees_on_first(CbFeeBundle.from_trade(sell), sell_first)
        sell_fee_used[a.sell_trade_id] = True
        sell_income = sell_g - sell_fees.fee_total
        fee_tot[sell.currency] += sell_fees.fee_total

        buy_cost: Decimal | None = None
        buy_fees = CbFeeBundle.zero()
        if buy is not None and a.buy_trade_id:
            bi = buy_part_idx[a.buy_trade_id]
            buy_g = buy_gross_parts[a.buy_trade_id][bi]
            buy_part_idx[a.buy_trade_id] = bi + 1
            buy_first = not buy_fee_used[a.buy_trade_id]
            buy_fees = _fees_on_first(CbFeeBundle.from_trade(buy), buy_first)
            buy_fee_used[a.buy_trade_id] = True
            buy_cost = buy_g + buy_fees.fee_total
            fee_tot[buy.currency] += buy_fees.fee_total
            pnl = sell_income - buy_cost
            # 幣別：複委託配對同組同幣別
            realized[sell.currency] += pnl
        else:
            buy_g = Decimal(0)
            pnl = None

        fragments.append(
            CbProjectedFragment(
                kind="MATCHED",
                trade_id=a.sell_trade_id,
                side="SELL",
                symbol=sell.symbol,
                currency=sell.currency,
                trade_date=date.fromisoformat(sell.trade_date),
                quantity=a.allocated_quantity,
                unit_price=txt_to_decimal(sell.unit_price_txt),
                gross=sell_g,
                fees=sell_fees,
                buy_cost=buy_cost,
                sell_income=sell_income,
                pnl=pnl,
                is_first_fee_fragment=sell_first,
                rounding_delta=Decimal(0),
                allocation_id=getattr(a, "id", None),
                counterparty_trade_id=a.buy_trade_id,
                match_type=a.match_type,
            )
        )
        if buy is not None and a.buy_trade_id:
            fragments.append(
                CbProjectedFragment(
                    kind="MATCHED",
                    trade_id=a.buy_trade_id,
                    side="BUY",
                    symbol=buy.symbol,
                    currency=buy.currency,
                    trade_date=date.fromisoformat(buy.trade_date),
                    quantity=a.allocated_quantity,
                    unit_price=txt_to_decimal(buy.unit_price_txt),
                    gross=buy_g,
                    fees=buy_fees,
                    buy_cost=buy_cost,
                    sell_income=None,
                    pnl=None,
                    is_first_fee_fragment=buy_fees.fee_total != 0,
                    rounding_delta=Decimal(0),
                    allocation_id=getattr(a, "id", None),
                    counterparty_trade_id=a.sell_trade_id,
                    match_type=a.match_type,
                )
            )

    # 未結清買進
    for bid, qty in unsold.items():
        buy = trade_map_asof[bid]
        bi = buy_part_idx[bid]
        buy_g = buy_gross_parts[bid][bi]
        buy_part_idx[bid] = bi + 1
        buy_first = not buy_fee_used[bid]
        buy_fees = _fees_on_first(CbFeeBundle.from_trade(buy), buy_first)
        buy_fee_used[bid] = True
        cost = buy_g + buy_fees.fee_total
        fee_tot[buy.currency] += buy_fees.fee_total
        remaining_cost[buy.currency] += cost
        fragments.append(
            CbProjectedFragment(
                kind="UNSOLD_BUY",
                trade_id=bid,
                side="BUY",
                symbol=buy.symbol,
                currency=buy.currency,
                trade_date=date.fromisoformat(buy.trade_date),
                quantity=qty,
                unit_price=txt_to_decimal(buy.unit_price_txt),
                gross=buy_g,
                fees=buy_fees,
                buy_cost=cost,
                sell_income=None,
                pnl=None,
                is_first_fee_fragment=buy_first,
                rounding_delta=Decimal(0),
            )
        )

    # 未配對賣出
    for sid, qty in unmatched.items():
        sell = trade_map_asof[sid]
        si = sell_part_idx[sid]
        sell_g = sell_gross_parts[sid][si]
        sell_part_idx[sid] = si + 1
        sell_first = not sell_fee_used[sid]
        sell_fees = _fees_on_first(CbFeeBundle.from_trade(sell), sell_first)
        sell_fee_used[sid] = True
        income = sell_g - sell_fees.fee_total
        fee_tot[sell.currency] += sell_fees.fee_total
        fragments.append(
            CbProjectedFragment(
                kind="UNMATCHED_SELL",
                trade_id=sid,
                side="SELL",
                symbol=sell.symbol,
                currency=sell.currency,
                trade_date=date.fromisoformat(sell.trade_date),
                quantity=qty,
                unit_price=txt_to_decimal(sell.unit_price_txt),
                gross=sell_g,
                fees=sell_fees,
                buy_cost=None,
                sell_income=income,
                pnl=None,
                is_first_fee_fragment=sell_first,
                rounding_delta=Decimal(0),
            )
        )

    notes: list[str] = []
    if worst == "REVIEW_REQUIRED":
        notes.append("存在 REVIEW REQUIRED 尾差；確認完成前不得正常匯出；禁止 Allow Partial 繞過")
    if worst == "BLOCKING":
        notes.append("存在 BLOCKING 財務／尾差異常；禁止 Allow Partial 繞過")
    if not run_current and run is not None:
        notes.append("Allocation run 與現行 fingerprint／版本不一致；投影仍基於該 run 快照")

    return CbFinanceProjection(
        account_id=account_id,
        as_of=as_of,
        run_id=run_id,
        run_current=run_current if run is not None else False,
        fragments=fragments,
        trade_audits=audits,
        overall_verdict=worst,
        realized_pnl_by_currency=dict(realized),
        remaining_cost_by_currency=dict(remaining_cost),
        fee_total_by_currency=dict(fee_tot),
        notes=notes,
    )
