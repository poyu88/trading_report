"""FR-15 Stage 2：MARGIN 本金／交割財務投影（重用 FIFO Allocation；禁止比例本金）。"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from backend.domain.models import Allocation, LotRemaining, ReconciliationIssue
from backend.services.report_finance import (
    allocate_trade_fragment_amounts,
    q2,
    split_sell_gross_with_residual,
)

ISSUE_MARGIN_MISSING_NET = "MARGIN_MISSING_NET_SETTLEMENT"
ISSUE_MARGIN_NEGATIVE_PRINCIPAL = "MARGIN_NEGATIVE_PRINCIPAL"
ISSUE_MARGIN_PRINCIPAL_OVERSHOOT = "MARGIN_PRINCIPAL_OVERSHOOT"
ISSUE_MARGIN_CAPITAL_AMBIGUOUS = "MARGIN_CAPITAL_AMBIGUOUS"
ISSUE_MARGIN_CROSS_VALIDATE_FAIL = "MARGIN_CROSS_VALIDATE_FAIL"
ISSUE_MARGIN_SIGN_ANOMALY = "MARGIN_SETTLEMENT_SIGN_ANOMALY"
ISSUE_MARGIN_UNMATCHED_SELL = "MARGIN_UNMATCHED_SELL"
ISSUE_MARGIN_UNSOLD_MISMATCH = "MARGIN_UNSOLD_QTY_MISMATCH"
ISSUE_MARGIN_STAGE1_EXCLUSION_RUN = "MARGIN_STAGE1_EXCLUSION_RUN_REQUIRES_REMATCH"
AMOUNT_CONSERVATION_OUT_OF_TOLERANCE = "AMOUNT_CONSERVATION_OUT_OF_TOLERANCE"


@dataclass(frozen=True)
class MarginTradeAmounts:
    """投影所需之來源金額（不得覆寫；缺欄則發 issue）。"""

    trade_id: str
    side: str
    trade_type: str
    symbol: str
    quantity: int
    unit_price: Decimal
    gross_amount: Decimal
    commission: Decimal
    tax: Decimal
    interest: Decimal
    net_settlement: Decimal | None


@dataclass
class _BuyBalance:
    trade: MarginTradeAmounts
    rem_qty: int
    rem_gross: Decimal
    rem_delivery_principal: Decimal
    rem_margin_principal: Decimal
    delivery_input: Decimal
    buy_fees: Decimal


@dataclass(frozen=True)
class MarginFragmentProjection:
    allocation_id: str
    buy_trade_id: str
    sell_trade_id: str
    quantity: int
    sequence_no: int
    buy_gross_fragment: Decimal
    sell_gross_fragment: Decimal
    margin_principal_fragment: Decimal
    delivery_principal_fragment: Decimal
    buy_commission: Decimal
    sell_commission: Decimal
    sell_tax: Decimal
    interest: Decimal
    buy_input: Decimal
    sell_recovery: Decimal
    settlement_pnl: Decimal
    own_capital_return_rate: Decimal | None
    notes: tuple[str, ...] = ()


@dataclass
class MarginFinanceProjection:
    """MARGIN 財務投影結果（Stage 2；Stage 3 報表重用，Writer 不重算）。"""

    fragments: list[MarginFragmentProjection] = field(default_factory=list)
    issues: list[ReconciliationIssue] = field(default_factory=list)
    remaining_lots: list[dict[str, Any]] = field(default_factory=list)
    buy_capitals: dict[str, dict[str, Decimal]] = field(default_factory=dict)
    sell_repays: dict[str, dict[str, Decimal]] = field(default_factory=dict)

    @property
    def blocking(self) -> bool:
        return any(i.severity == "blocking" for i in self.issues)

    @property
    def valid(self) -> bool:
        """僅非 blocking 時可視為有效財務成果。"""
        return not self.blocking


def compute_buy_capitals(
    trade: MarginTradeAmounts,
) -> tuple[dict[str, Decimal] | None, ReconciliationIssue | None]:
    """買入交割本金＝交割投入－買入費用；融資本金＝成交價金－交割本金。

    正負號：不以 abs 掩蓋。台股樣本買入交割投入為正（投資人現金支出）。
    負號交割投入語意未另裁示 → ``MARGIN_SETTLEMENT_SIGN_ANOMALY``（不推算）。
    """
    if trade.net_settlement is None:
        return None, ReconciliationIssue(
            issue_code=ISSUE_MARGIN_MISSING_NET,
            severity="blocking",
            trade_id=trade.trade_id,
            detail={"side": "BUY", "message": "缺少交割（淨收付），無法推算本金"},
        )
    delivery_input = trade.net_settlement
    if delivery_input < 0:
        return None, ReconciliationIssue(
            issue_code=ISSUE_MARGIN_SIGN_ANOMALY,
            severity="blocking",
            trade_id=trade.trade_id,
            detail={
                "side": "BUY",
                "net_settlement": str(delivery_input),
                "message": (
                    "買入交割投入為負；不以絕對值掩蓋；"
                    "合法負現金流語意未裁示，停止本筆本金推算"
                ),
            },
        )
    buy_fees = trade.commission
    delivery_principal = delivery_input - buy_fees
    margin_principal = trade.gross_amount - delivery_principal
    if delivery_principal < 0 or margin_principal < 0:
        return None, ReconciliationIssue(
            issue_code=ISSUE_MARGIN_NEGATIVE_PRINCIPAL,
            severity="blocking",
            trade_id=trade.trade_id,
            detail={
                "delivery_principal": str(delivery_principal),
                "margin_principal": str(margin_principal),
            },
        )
    return {
        "gross": trade.gross_amount,
        "delivery_input": delivery_input,
        "buy_fees": buy_fees,
        "delivery_principal": delivery_principal,
        "margin_principal": margin_principal,
    }, None


def compute_sell_repay(
    trade: MarginTradeAmounts,
) -> tuple[dict[str, Decimal] | None, ReconciliationIssue | None]:
    """賣出償還本金＝成交價金－費稅利息－實際交割淨收入。

    Owner 裁示（2026-12-09）：合法負數賣出交割金額代表實際額外支付，
    **保留正負號、不以 abs 掩蓋**；負交割 ≠ 負融資本金。
    償還本金仍須 ≥ 0；本金異常／不守恆依既有契約拒絕。
    """
    if trade.net_settlement is None:
        return None, ReconciliationIssue(
            issue_code=ISSUE_MARGIN_MISSING_NET,
            severity="blocking",
            trade_id=trade.trade_id,
            detail={"side": "SELL", "message": "缺少交割（淨收付），無法推算償還本金"},
        )
    net = trade.net_settlement
    fees_tax_interest = trade.commission + trade.tax + trade.interest
    # 保留原始正負號：repay＝gross－fees－net（net 為負時 repay 增大）
    repay = trade.gross_amount - fees_tax_interest - net
    if repay < 0:
        return None, ReconciliationIssue(
            issue_code=ISSUE_MARGIN_NEGATIVE_PRINCIPAL,
            severity="blocking",
            trade_id=trade.trade_id,
            detail={
                "repay_principal": str(repay),
                "net_settlement": str(net),
                "message": "推得負償還本金；負交割合法但不代表負融資本金",
            },
        )
    return {
        "gross": trade.gross_amount,
        "fees_tax_interest": fees_tax_interest,
        "net_proceeds": net,
        "repay_principal": repay,
        "commission": trade.commission,
        "tax": trade.tax,
        "interest": trade.interest,
    }, None


def _invalidate(out: MarginFinanceProjection) -> MarginFinanceProjection:
    """Blocking 診斷不得冒充有效財務成果。"""
    if out.blocking:
        out.fragments = []
        for row in out.remaining_lots:
            row["diagnostic_only"] = True
    return out


def project_margin_finance(
    allocations: Sequence[Allocation],
    trades: Mapping[str, MarginTradeAmounts],
    *,
    unsold: Sequence[LotRemaining] | None = None,
) -> MarginFinanceProjection:
    """依 FIFO Allocation 順序投影 MARGIN 本金與逐片段交割損益。

    Financial invariants:
        - 成交價金分割重用 TRUNC；買入／賣出均納入剩餘／未配對殘量股數。
        - 本金禁止比例／固定成數；完整消耗買入承接剩餘；賣出最後片段以償還本金反推。
        - 逐片段：投入＝交割本金＋第一片段買費；回收＝賣出價金－償還本金－第一片段賣費稅息。
        - ``unsold=None`` 略過 unsold 交叉核對；明確 ``[]``／清單須含 0 股與缺 lot。
        - Blocking 時清空 fragments；remaining 僅診斷（``diagnostic_only``）。
    """
    out = MarginFinanceProjection()
    unsold_provided = unsold is not None
    unsold_list: list[LotRemaining] = list(unsold) if unsold_provided else []

    margin_allocs = [
        a
        for a in allocations
        if a.buy_trade_id
        and a.buy_trade_id in trades
        and a.sell_trade_id in trades
        and trades[a.buy_trade_id].trade_type == "MARGIN"
        and trades[a.sell_trade_id].trade_type == "MARGIN"
    ]

    buys: dict[str, _BuyBalance] = {}
    for tid, t in trades.items():
        if t.trade_type != "MARGIN" or t.side != "BUY":
            continue
        caps, issue = compute_buy_capitals(t)
        if issue:
            out.issues.append(issue)
            continue
        assert caps is not None
        out.buy_capitals[tid] = caps
        buys[tid] = _BuyBalance(
            trade=t,
            rem_qty=t.quantity,
            rem_gross=caps["gross"],
            rem_delivery_principal=caps["delivery_principal"],
            rem_margin_principal=caps["margin_principal"],
            delivery_input=caps["delivery_input"],
            buy_fees=caps["buy_fees"],
        )

    sells_meta: dict[str, dict[str, Decimal]] = {}
    for tid, t in trades.items():
        if t.trade_type != "MARGIN" or t.side != "SELL":
            continue
        repay, issue = compute_sell_repay(t)
        if issue:
            out.issues.append(issue)
            continue
        assert repay is not None
        out.sell_repays[tid] = repay
        sells_meta[tid] = repay

    # 完全／部分未配對賣出
    matched_sell_qty: dict[str, int] = defaultdict(int)
    for a in margin_allocs:
        matched_sell_qty[a.sell_trade_id] += a.quantity
    for tid, t in trades.items():
        if t.trade_type != "MARGIN" or t.side != "SELL":
            continue
        matched = matched_sell_qty.get(tid, 0)
        if matched < t.quantity:
            out.issues.append(
                ReconciliationIssue(
                    issue_code=ISSUE_MARGIN_UNMATCHED_SELL,
                    severity="blocking",
                    trade_id=tid,
                    detail={
                        "sell_qty": t.quantity,
                        "matched_qty": matched,
                        "unmatched_qty": t.quantity - matched,
                        "message": "MARGIN 賣出未完全配對；不虛構本金／損益",
                    },
                )
            )

    if out.blocking:
        if unsold_provided:
            _cross_check_unsold(out, buys, unsold_list)
        _fill_remaining(out, buys)
        return _invalidate(out)

    if not margin_allocs:
        if unsold_provided:
            _cross_check_unsold(out, buys, unsold_list)
        _fill_remaining(out, buys)
        return _invalidate(out)

    by_sell: dict[str, list[Allocation]] = defaultdict(list)
    for a in sorted(margin_allocs, key=lambda x: x.sequence_no):
        by_sell[a.sell_trade_id].append(a)

    buy_fee_used: set[str] = set()
    sell_fee_used: set[str] = set()

    # CR-B01：買入價金分割須含剩餘庫存股數
    buy_frag_gross: dict[str, dict[str, Decimal]] = defaultdict(dict)
    for buy_id, bal in buys.items():
        buy_allocs = sorted(
            [a for a in margin_allocs if a.buy_trade_id == buy_id],
            key=lambda x: x.sequence_no,
        )
        matched_qty = sum(a.quantity for a in buy_allocs)
        rem_qty = bal.trade.quantity - matched_qty
        if rem_qty < 0:
            out.issues.append(
                ReconciliationIssue(
                    issue_code=ISSUE_MARGIN_CROSS_VALIDATE_FAIL,
                    severity="blocking",
                    trade_id=buy_id,
                    detail={
                        "message": "買入配對股數超過來源股數",
                        "buy_qty": bal.trade.quantity,
                        "matched_qty": matched_qty,
                    },
                )
            )
            continue
        if not buy_allocs and rem_qty == 0:
            continue
        qtys = [a.quantity for a in buy_allocs]
        if rem_qty > 0:
            qtys.append(rem_qty)
        if not qtys:
            continue
        frag = allocate_trade_fragment_amounts(
            bal.trade.unit_price,
            bal.trade.gross_amount,
            qtys,
            trade_id=buy_id,
        )
        if frag.out_of_tolerance:
            out.issues.append(
                ReconciliationIssue(
                    issue_code=AMOUNT_CONSERVATION_OUT_OF_TOLERANCE,
                    severity="blocking",
                    trade_id=buy_id,
                    detail=frag.exception_detail(),
                )
            )
            continue
        for a, amt in zip(buy_allocs, frag.amounts[: len(buy_allocs)], strict=True):
            buy_frag_gross[buy_id][a.allocation_id] = amt

    # CR-B01：賣出價金分割納入未配對殘量（若有）
    sell_frag_gross: dict[str, dict[str, Decimal]] = defaultdict(dict)
    for sell_id, allocs in by_sell.items():
        st = trades[sell_id]
        matched_qtys = [a.quantity for a in allocs]
        try:
            parts, _resid, _uq, frag = split_sell_gross_with_residual(
                st.quantity,
                st.gross_amount,
                matched_qtys,
                unit_price=st.unit_price,
                trade_id=sell_id,
            )
        except ValueError as exc:
            out.issues.append(
                ReconciliationIssue(
                    issue_code=ISSUE_MARGIN_CROSS_VALIDATE_FAIL,
                    severity="blocking",
                    trade_id=sell_id,
                    detail={"message": str(exc)},
                )
            )
            continue
        if frag.out_of_tolerance:
            out.issues.append(
                ReconciliationIssue(
                    issue_code=AMOUNT_CONSERVATION_OUT_OF_TOLERANCE,
                    severity="blocking",
                    trade_id=sell_id,
                    detail=frag.exception_detail(),
                )
            )
            continue
        for a, amt in zip(allocs, parts, strict=True):
            sell_frag_gross[sell_id][a.allocation_id] = amt

    if out.blocking:
        if unsold_provided:
            _cross_check_unsold(out, buys, unsold_list)
        _fill_remaining(out, buys)
        return _invalidate(out)

    draft_fragments: list[MarginFragmentProjection] = []

    for sell_id, allocs in by_sell.items():
        repay_info = sells_meta.get(sell_id)
        if repay_info is None:
            continue
        sell_repay = repay_info["repay_principal"]
        assigned_margin = Decimal(0)
        for idx, alloc in enumerate(allocs):
            is_last = idx == len(allocs) - 1
            buy_id = alloc.buy_trade_id
            assert buy_id is not None
            bal = buys.get(buy_id)
            if bal is None:
                out.issues.append(
                    ReconciliationIssue(
                        issue_code=ISSUE_MARGIN_CAPITAL_AMBIGUOUS,
                        severity="blocking",
                        trade_id=buy_id,
                        detail={
                            "allocation_id": alloc.allocation_id,
                            "reason": "buy_balance_missing",
                        },
                    )
                )
                continue

            buy_g = buy_frag_gross[buy_id][alloc.allocation_id]
            sell_g = sell_frag_gross[sell_id][alloc.allocation_id]
            consumes_buy = alloc.quantity == bal.rem_qty

            if not is_last:
                if not consumes_buy:
                    out.issues.append(
                        ReconciliationIssue(
                            issue_code=ISSUE_MARGIN_CAPITAL_AMBIGUOUS,
                            severity="blocking",
                            trade_id=sell_id,
                            detail={
                                "allocation_id": alloc.allocation_id,
                                "message": (
                                    "非最後片段卻僅部分消耗買入批次；"
                                    "禁止比例分配本金"
                                ),
                            },
                        )
                    )
                    continue
                margin_frag = bal.rem_margin_principal
                delivery_frag = bal.rem_delivery_principal
                if buy_g != bal.rem_gross:
                    out.issues.append(
                        ReconciliationIssue(
                            issue_code=ISSUE_MARGIN_CROSS_VALIDATE_FAIL,
                            severity="blocking",
                            trade_id=buy_id,
                            detail={
                                "fragment_buy_gross": str(buy_g),
                                "remaining_gross": str(bal.rem_gross),
                            },
                        )
                    )
            else:
                margin_frag = sell_repay - assigned_margin
                delivery_frag = buy_g - margin_frag
                if margin_frag < 0:
                    out.issues.append(
                        ReconciliationIssue(
                            issue_code=ISSUE_MARGIN_PRINCIPAL_OVERSHOOT,
                            severity="blocking",
                            trade_id=sell_id,
                            detail={
                                "sell_repay": str(sell_repay),
                                "assigned_before_last": str(assigned_margin),
                                "implied_last_margin": str(margin_frag),
                            },
                        )
                    )
                    continue
                if delivery_frag < 0:
                    out.issues.append(
                        ReconciliationIssue(
                            issue_code=ISSUE_MARGIN_NEGATIVE_PRINCIPAL,
                            severity="blocking",
                            trade_id=buy_id,
                            detail={
                                "delivery_principal_fragment": str(delivery_frag),
                                "buy_gross_fragment": str(buy_g),
                                "margin_principal_fragment": str(margin_frag),
                            },
                        )
                    )
                    continue
                if consumes_buy:
                    if margin_frag != bal.rem_margin_principal:
                        out.issues.append(
                            ReconciliationIssue(
                                issue_code=ISSUE_MARGIN_CROSS_VALIDATE_FAIL,
                                severity="blocking",
                                trade_id=sell_id,
                                detail={
                                    "message": "最後結清融資本金與買入剩餘不一致",
                                    "implied_margin": str(margin_frag),
                                    "buy_remaining_margin": str(bal.rem_margin_principal),
                                },
                            )
                        )
                    if delivery_frag != bal.rem_delivery_principal:
                        out.issues.append(
                            ReconciliationIssue(
                                issue_code=ISSUE_MARGIN_CROSS_VALIDATE_FAIL,
                                severity="blocking",
                                trade_id=buy_id,
                                detail={
                                    "message": "最後結清交割本金與買入剩餘不一致",
                                    "implied_delivery": str(delivery_frag),
                                    "buy_remaining_delivery": str(
                                        bal.rem_delivery_principal
                                    ),
                                },
                            )
                        )

            buy_comm = Decimal(0)
            if buy_id not in buy_fee_used:
                buy_comm = bal.buy_fees
                buy_fee_used.add(buy_id)
            sell_comm = Decimal(0)
            sell_tax = Decimal(0)
            interest = Decimal(0)
            if sell_id not in sell_fee_used:
                sell_comm = repay_info["commission"]
                sell_tax = repay_info["tax"]
                interest = repay_info["interest"]
                sell_fee_used.add(sell_id)

            # CR-B02：逐片段交割損益（不把整筆淨收付誤作第一片段）
            buy_input = delivery_frag + buy_comm
            sell_recovery = sell_g - margin_frag - (sell_comm + sell_tax + interest)
            settlement_pnl = q2(sell_recovery - buy_input)
            own_rate: Decimal | None = None
            if buy_input > 0:
                own_rate = (settlement_pnl / buy_input).quantize(Decimal("0.0001"))

            draft_fragments.append(
                MarginFragmentProjection(
                    allocation_id=alloc.allocation_id,
                    buy_trade_id=buy_id,
                    sell_trade_id=sell_id,
                    quantity=alloc.quantity,
                    sequence_no=alloc.sequence_no,
                    buy_gross_fragment=buy_g,
                    sell_gross_fragment=sell_g,
                    margin_principal_fragment=margin_frag,
                    delivery_principal_fragment=delivery_frag,
                    buy_commission=buy_comm,
                    sell_commission=sell_comm,
                    sell_tax=sell_tax,
                    interest=interest,
                    buy_input=buy_input,
                    sell_recovery=sell_recovery,
                    settlement_pnl=settlement_pnl,
                    own_capital_return_rate=own_rate,
                )
            )
            assigned_margin += margin_frag
            bal.rem_qty -= alloc.quantity
            bal.rem_gross -= buy_g
            bal.rem_delivery_principal -= delivery_frag
            bal.rem_margin_principal -= margin_frag
            if (
                bal.rem_qty < 0
                or bal.rem_gross < 0
                or bal.rem_delivery_principal < 0
                or bal.rem_margin_principal < 0
            ):
                out.issues.append(
                    ReconciliationIssue(
                        issue_code=ISSUE_MARGIN_PRINCIPAL_OVERSHOOT,
                        severity="blocking",
                        trade_id=buy_id,
                        detail={
                            "rem_qty": bal.rem_qty,
                            "rem_gross": str(bal.rem_gross),
                            "rem_delivery": str(bal.rem_delivery_principal),
                            "rem_margin": str(bal.rem_margin_principal),
                        },
                    )
                )

        already_overshoot = any(
            i.trade_id == sell_id and i.issue_code == ISSUE_MARGIN_PRINCIPAL_OVERSHOOT
            for i in out.issues
        )
        if assigned_margin != sell_repay and not already_overshoot and not out.blocking:
            out.issues.append(
                ReconciliationIssue(
                    issue_code=ISSUE_MARGIN_CROSS_VALIDATE_FAIL,
                    severity="blocking",
                    trade_id=sell_id,
                    detail={
                        "message": "賣出償還本金與片段融資本金合計不一致",
                        "sell_repay": str(sell_repay),
                        "assigned_margin": str(assigned_margin),
                    },
                )
            )

    if unsold_provided:
        _cross_check_unsold(out, buys, unsold_list)
    _fill_remaining(out, buys)

    if out.blocking:
        return _invalidate(out)

    out.fragments = draft_fragments
    return out


def _cross_check_unsold(
    out: MarginFinanceProjection,
    buys: dict[str, _BuyBalance],
    unsold: Sequence[LotRemaining],
) -> None:
    """明確提供 unsold 時完整核對（含 0 股、缺 lot）；未提供（None）不呼叫本函。"""
    unsold_by_buy: dict[str, int] = defaultdict(int)
    for lot in unsold:
        if lot.buy_trade_id:
            unsold_by_buy[lot.buy_trade_id] += lot.available
    for buy_id, bal in buys.items():
        uq = unsold_by_buy.get(buy_id, 0)
        if uq != bal.rem_qty:
            out.issues.append(
                ReconciliationIssue(
                    issue_code=ISSUE_MARGIN_UNSOLD_MISMATCH,
                    severity="blocking",
                    trade_id=buy_id,
                    detail={
                        "unsold_qty": uq,
                        "projected_remaining_qty": bal.rem_qty,
                        "message": (
                            "FIFO unsold 與本金投影剩餘股數不一致"
                            "（含 0 股／缺少 lot）"
                        ),
                    },
                )
            )


def _fill_remaining(
    out: MarginFinanceProjection,
    buys: dict[str, _BuyBalance] | None,
) -> None:
    if buys is None:
        return
    for buy_id, bal in buys.items():
        if bal.rem_qty <= 0:
            continue
        out.remaining_lots.append(
            {
                "buy_trade_id": buy_id,
                "symbol": bal.trade.symbol,
                "quantity": bal.rem_qty,
                "remaining_gross": str(bal.rem_gross),
                "remaining_delivery_principal": str(bal.rem_delivery_principal),
                "remaining_margin_principal": str(bal.rem_margin_principal),
                "original_delivery_input": str(bal.delivery_input)
                if bal.rem_qty == bal.trade.quantity
                else None,
            }
        )
