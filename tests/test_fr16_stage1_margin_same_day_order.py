"""FR-16 Stage 1：同日融資虛擬排序 Resolver（合成測資；禁止私人樣本／DB 副作用）。"""

from __future__ import annotations

from dataclasses import replace
from datetime import date
from decimal import Decimal

from backend.services.fifo_matcher import MatchInputTrade, run_fifo
from backend.services.margin_finance import (
    ISSUE_MARGIN_CROSS_VALIDATE_FAIL,
    ISSUE_MARGIN_PRINCIPAL_OVERSHOOT,
    MarginTradeAmounts,
    project_margin_finance,
)
from backend.services.margin_same_day_order import (
    INFERENCE_DISCLAIMER,
    ISSUE_MARGIN_SAME_DAY_ORDER_AMBIGUOUS,
    ISSUE_MARGIN_SAME_DAY_ORDER_SEARCH_LIMIT,
    ISSUE_MARGIN_SAME_DAY_ORDER_UNRESOLVED,
    economic_fingerprint,
    economic_solution_key,
    is_movable_margin_trade,
    resolve_margin_same_day_order,
)

DAY = date(2024, 6, 10)
DAY_PREV = date(2024, 6, 9)


def _mt(
    tid: str,
    *,
    side: str,
    qty: int,
    price: str,
    order: int,
    day: date = DAY,
    seq: int | None = None,
    ttime: str | None = None,
    symbol: str = "2345",
    account_id: str = "acct",
    currency: str = "TWD",
) -> MatchInputTrade:
    return MatchInputTrade(
        trade_id=tid,
        account_id=account_id,
        symbol=symbol,
        trade_date=day,
        trade_time=ttime,
        trade_sequence=seq,
        side=side,
        trade_type="MARGIN",
        currency=currency,
        quantity=qty,
        unit_price=Decimal(price),
        source_order=order,
    )


def _amt(
    tid: str,
    *,
    side: str,
    qty: int,
    price: str,
    gross: str,
    commission: str,
    tax: str,
    interest: str,
    net: str,
    symbol: str = "2345",
) -> MarginTradeAmounts:
    return MarginTradeAmounts(
        trade_id=tid,
        side=side,
        trade_type="MARGIN",
        symbol=symbol,
        quantity=qty,
        unit_price=Decimal(price),
        gross_amount=Decimal(gross),
        commission=Decimal(commission),
        tax=Decimal(tax),
        interest=Decimal(interest),
        net_settlement=Decimal(net),
    )


# B1 margin 60000; B2 margin 40000; S1 repay 60000; S2 repay 40000
def _unique_ratio_amounts() -> dict[str, MarginTradeAmounts]:
    return {
        "B1": _amt(
            "B1",
            side="BUY",
            qty=1000,
            price="100",
            gross="100000",
            commission="100",
            tax="0",
            interest="0",
            net="40100",
        ),
        "B2": _amt(
            "B2",
            side="BUY",
            qty=1000,
            price="100",
            gross="100000",
            commission="100",
            tax="0",
            interest="0",
            net="60100",
        ),
        "S1": _amt(
            "S1",
            side="SELL",
            qty=1000,
            price="110",
            gross="110000",
            commission="100",
            tax="100",
            interest="0",
            net="49800",
        ),
        "S2": _amt(
            "S2",
            side="SELL",
            qty=1000,
            price="105",
            gross="105000",
            commission="50",
            tax="100",
            interest="0",
            net="64850",
        ),
    }


def test_is_movable_requires_missing_time_and_seq() -> None:
    assert is_movable_margin_trade(_mt("a", side="BUY", qty=1, price="1", order=1))
    assert not is_movable_margin_trade(
        _mt("b", side="BUY", qty=1, price="1", order=1, ttime="09:00:00")
    )
    assert not is_movable_margin_trade(
        _mt("c", side="BUY", qty=1, price="1", order=1, seq=1)
    )


def test_wrong_source_order_finance_fails_but_resolver_finds_unique() -> None:
    """Stage0：錯列序股數成功、財務失敗 → Resolver 唯一經濟解。"""
    amounts = _unique_ratio_amounts()
    # Buy order B1,B2 + sell order S2,S1 → wrong pairing
    trades = [
        _mt("B1", side="BUY", qty=1000, price="100", order=1),
        _mt("B2", side="BUY", qty=1000, price="100", order=2),
        _mt("S2", side="SELL", qty=1000, price="105", order=3),
        _mt("S1", side="SELL", qty=1000, price="110", order=4),
    ]
    baseline = run_fifo("r0", trades)
    assert baseline.blocking is False
    base_proj = project_margin_finance(baseline.allocations, amounts, unsold=baseline.unsold)
    assert base_proj.valid is False
    assert {i.issue_code for i in base_proj.issues} >= {
        ISSUE_MARGIN_CROSS_VALIDATE_FAIL,
        ISSUE_MARGIN_PRINCIPAL_OVERSHOOT,
    }

    result = resolve_margin_same_day_order(trades, amounts)
    assert result.status == "unique"
    assert result.issue_code is None
    assert result.virtual_source_orders is not None
    assert INFERENCE_DISCLAIMER in result.inference_disclaimer
    assert "真實成交" in result.inference_disclaimer or "證實" in result.inference_disclaimer

    applied = [
        replace(t, source_order=result.virtual_source_orders.get(t.trade_id, t.source_order))
        for t in trades
    ]
    fr = run_fifo("r1", applied)
    proj = project_margin_finance(fr.allocations, amounts, unsold=fr.unsold)
    assert proj.valid is True
    pairs = {(a.buy_trade_id, a.sell_trade_id) for a in fr.allocations}
    assert pairs == {("B1", "S1"), ("B2", "S2")}


def test_original_order_valid_but_ambiguous_same_ratio() -> None:
    """原始排序 valid，但同成數存在多個有效經濟解 → AMBIGUOUS。"""
    amounts = {
        "Ba": _amt(
            "Ba",
            side="BUY",
            qty=1000,
            price="100",
            gross="100000",
            commission="100",
            tax="0",
            interest="0",
            net="40100",
        ),
        "Bb": _amt(
            "Bb",
            side="BUY",
            qty=1000,
            price="100",
            gross="100000",
            commission="100",
            tax="0",
            interest="0",
            net="40100",
        ),
        "Sa": _amt(
            "Sa",
            side="SELL",
            qty=1000,
            price="110",
            gross="110000",
            commission="100",
            tax="100",
            interest="0",
            net="49800",
        ),
        "Sb": _amt(
            "Sb",
            side="SELL",
            qty=1000,
            price="110",
            gross="110000",
            commission="100",
            tax="100",
            interest="0",
            net="49800",
        ),
    }
    trades = [
        _mt("Ba", side="BUY", qty=1000, price="100", order=1),
        _mt("Bb", side="BUY", qty=1000, price="100", order=2),
        _mt("Sa", side="SELL", qty=1000, price="110", order=3),
        _mt("Sb", side="SELL", qty=1000, price="110", order=4),
    ]
    baseline = run_fifo("r", trades)
    assert project_margin_finance(
        baseline.allocations, amounts, unsold=baseline.unsold
    ).valid
    result = resolve_margin_same_day_order(trades, amounts)
    assert result.status == "ambiguous"
    assert result.issue_code == ISSUE_MARGIN_SAME_DAY_ORDER_AMBIGUOUS
    assert result.virtual_source_orders is None
    assert result.valid_economic_solutions >= 2


def test_unresolved_when_repay_matches_no_buy() -> None:
    amounts = {
        "B1": _amt(
            "B1",
            side="BUY",
            qty=1000,
            price="100",
            gross="100000",
            commission="100",
            tax="0",
            interest="0",
            net="40100",
        ),
        "B2": _amt(
            "B2",
            side="BUY",
            qty=1000,
            price="100",
            gross="100000",
            commission="100",
            tax="0",
            interest="0",
            net="60100",
        ),
        "Sn": _amt(
            "Sn",
            side="SELL",
            qty=1000,
            price="110",
            gross="110000",
            commission="100",
            tax="100",
            interest="0",
            net="54800",
        ),
    }
    trades = [
        _mt("B1", side="BUY", qty=1000, price="100", order=1),
        _mt("B2", side="BUY", qty=1000, price="100", order=2),
        _mt("Sn", side="SELL", qty=1000, price="110", order=3),
    ]
    result = resolve_margin_same_day_order(trades, amounts)
    assert result.status == "unresolved"
    assert result.issue_code == ISSUE_MARGIN_SAME_DAY_ORDER_UNRESOLVED


def test_search_limit_movable_per_day() -> None:
    trades = [
        _mt(f"B{i}", side="BUY", qty=100, price="10", order=i) for i in range(1, 10)
    ]
    amounts = {
        t.trade_id: _amt(
            t.trade_id,
            side="BUY",
            qty=100,
            price="10",
            gross="1000",
            commission="1",
            tax="0",
            interest="0",
            net="401",
        )
        for t in trades
    }
    result = resolve_margin_same_day_order(trades, amounts, max_movable_per_day=8)
    assert result.status == "search_limit"
    assert result.issue_code == ISSUE_MARGIN_SAME_DAY_ORDER_SEARCH_LIMIT
    assert result.candidates_evaluated == 0
    assert result.virtual_source_orders is None


def test_search_limit_candidates_before_claiming_unique() -> None:
    """完整搜尋前達上限 → SEARCH_LIMIT；不得宣稱唯一解。"""
    # 3 days × 3 movable buys each → 6^3 = 216; set max_candidates=10
    trades: list[MatchInputTrade] = []
    amounts: dict[str, MarginTradeAmounts] = {}
    order = 0
    for d_offset in range(3):
        day = date(2024, 8, 1 + d_offset)
        for i in range(3):
            order += 1
            tid = f"B{d_offset}_{i}"
            trades.append(
                _mt(tid, side="BUY", qty=100, price="10", order=order, day=day)
            )
            amounts[tid] = _amt(
                tid,
                side="BUY",
                qty=100,
                price="10",
                gross="1000",
                commission="1",
                tax="0",
                interest="0",
                net="401",
            )
    result = resolve_margin_same_day_order(trades, amounts, max_candidates=10)
    assert result.status == "search_limit"
    assert result.issue_code == ISSUE_MARGIN_SAME_DAY_ORDER_SEARCH_LIMIT
    assert result.status != "unique"
    assert result.candidates_planned > 10


def test_explicit_sequence_not_overridden_when_finance_fails() -> None:
    amounts = _unique_ratio_amounts()
    trades = [
        _mt("B1", side="BUY", qty=1000, price="100", order=1, seq=1),
        _mt("B2", side="BUY", qty=1000, price="100", order=2, seq=2),
        _mt("S2", side="SELL", qty=1000, price="105", order=3, seq=1),
        _mt("S1", side="SELL", qty=1000, price="110", order=4, seq=2),
    ]
    result = resolve_margin_same_day_order(trades, amounts)
    # 全部固定 → 無實質可動歧義；維持 baseline 財務失敗
    assert result.status == "no_ambiguity"
    assert result.baseline_finance_valid is False
    assert result.virtual_source_orders is None or result.virtual_source_orders == {}


def test_mixed_explicit_and_movable() -> None:
    """明確與不明確成交序混合：僅排列可動者。"""
    amounts = _unique_ratio_amounts()
    # B1 fixed by seq; B2/S1/S2 movable — still can resolve sells relative to fixed B1 lot order
    trades = [
        _mt("B1", side="BUY", qty=1000, price="100", order=1, seq=1),
        _mt("B2", side="BUY", qty=1000, price="100", order=2),
        _mt("S2", side="SELL", qty=1000, price="105", order=3),
        _mt("S1", side="SELL", qty=1000, price="110", order=4),
    ]
    result = resolve_margin_same_day_order(trades, amounts)
    assert result.status == "unique"
    assert result.virtual_source_orders is not None
    assert "B1" not in result.virtual_source_orders
    assert set(result.virtual_source_orders) <= {"B2", "S1", "S2"}


def test_cross_date_pass1_prior_inventory_not_bypassed() -> None:
    """保留 Pass1：同日賣出先沖前日庫存；Resolver 不得改為同日買優先。"""
    amounts = {
        "B0": _amt(
            "B0",
            side="BUY",
            qty=1000,
            price="100",
            gross="100000",
            commission="100",
            tax="0",
            interest="0",
            net="50100",
        ),
        "B1": _amt(
            "B1",
            side="BUY",
            qty=1000,
            price="100",
            gross="100000",
            commission="100",
            tax="0",
            interest="0",
            net="40100",
        ),
        "S1": _amt(
            "S1",
            side="SELL",
            qty=1000,
            price="110",
            gross="110000",
            commission="100",
            tax="100",
            interest="0",
            net="49800",
        ),
    }
    trades = [
        _mt("B0", side="BUY", qty=1000, price="100", order=1, day=DAY_PREV),
        _mt("B1", side="BUY", qty=1000, price="100", order=2, day=DAY),
        _mt("S1", side="SELL", qty=1000, price="110", order=3, day=DAY),
    ]
    result = resolve_margin_same_day_order(trades, amounts)
    # 同日可動僅 B1+S1 兩筆 → 有歧義搜尋；但 Pass1 仍使 S1→B0，財務無解
    assert result.status in {"unresolved", "no_ambiguity"}
    if result.status == "unresolved":
        assert result.issue_code == ISSUE_MARGIN_SAME_DAY_ORDER_UNRESOLVED
    applied_orders = result.virtual_source_orders or {}
    probe = [
        replace(t, source_order=applied_orders.get(t.trade_id, t.source_order))
        for t in trades
    ]
    fr = run_fifo("r", probe)
    assert any(a.buy_trade_id == "B0" and a.sell_trade_id == "S1" for a in fr.allocations)


def test_cross_date_dependent_search_not_per_day_local() -> None:
    """跨日相依：不得分日提前選定局部解（聯合經濟指紋）。"""
    # Day1: two buys different margins (no same-day sell)
    # Day2: two sells matching those margins — day1 buy order + day2 sell order jointly matter
    d1, d2 = date(2024, 9, 1), date(2024, 9, 2)
    amounts = {
        "B1": _amt(
            "B1",
            side="BUY",
            qty=1000,
            price="100",
            gross="100000",
            commission="100",
            tax="0",
            interest="0",
            net="40100",
            symbol="X9",
        ),
        "B2": _amt(
            "B2",
            side="BUY",
            qty=1000,
            price="100",
            gross="100000",
            commission="100",
            tax="0",
            interest="0",
            net="60100",
            symbol="X9",
        ),
        "S1": _amt(
            "S1",
            side="SELL",
            qty=1000,
            price="110",
            gross="110000",
            commission="100",
            tax="100",
            interest="0",
            net="49800",
            symbol="X9",
        ),
        "S2": _amt(
            "S2",
            side="SELL",
            qty=1000,
            price="105",
            gross="105000",
            commission="50",
            tax="100",
            interest="0",
            net="64850",
            symbol="X9",
        ),
    }
    # Wrong local: day1 B1,B2 ok for inventory order matching S1,S2 if sells ordered right;
    # start with sells wrong on day2
    trades = [
        _mt("B1", side="BUY", qty=1000, price="100", order=1, day=d1, symbol="X9"),
        _mt("B2", side="BUY", qty=1000, price="100", order=2, day=d1, symbol="X9"),
        _mt("S2", side="SELL", qty=1000, price="105", order=3, day=d2, symbol="X9"),
        _mt("S1", side="SELL", qty=1000, price="110", order=4, day=d2, symbol="X9"),
    ]
    result = resolve_margin_same_day_order(trades, amounts)
    assert result.status == "unique"
    assert result.candidates_planned == 2 * 2  # 2! × 2!
    applied = [
        replace(t, source_order=(result.virtual_source_orders or {}).get(t.trade_id, t.source_order))
        for t in trades
    ]
    fr = run_fifo("r", applied)
    proj = project_margin_finance(fr.allocations, amounts, unsold=fr.unsold)
    assert proj.valid is True
    assert {(a.buy_trade_id, a.sell_trade_id) for a in fr.allocations} == {
        ("B1", "S1"),
        ("B2", "S2"),
    }


def test_n01_one_buy_two_sells_fee_landing_is_ambiguous() -> None:
    """N-01／方案 A：一買兩賣、買佣 100；賣出順序不同 → 個別 pnl 4880／4980，合計相同。

    個別片段財務結果不同 ⇒ 不同經濟解 ⇒ AMBIGUOUS；不得以合計損益一致誤判 unique。
    """
    amounts = {
        "B": _amt(
            "B",
            side="BUY",
            qty=1000,
            price="100",
            gross="100000",
            commission="100",
            tax="0",
            interest="0",
            net="40100",
        ),
        "Sa": _amt(
            "Sa",
            side="SELL",
            qty=500,
            price="110",
            gross="55000",
            commission="10",
            tax="10",
            interest="0",
            net="24980",
        ),
        "Sb": _amt(
            "Sb",
            side="SELL",
            qty=500,
            price="110",
            gross="55000",
            commission="50",
            tax="50",
            interest="100",
            net="24800",
        ),
    }
    t_ab = [
        _mt("B", side="BUY", qty=1000, price="100", order=1),
        _mt("Sa", side="SELL", qty=500, price="110", order=2),
        _mt("Sb", side="SELL", qty=500, price="110", order=3),
    ]
    t_ba = [
        _mt("B", side="BUY", qty=1000, price="100", order=1),
        _mt("Sb", side="SELL", qty=500, price="110", order=2),
        _mt("Sa", side="SELL", qty=500, price="110", order=3),
    ]
    fr_ab = run_fifo("a", t_ab)
    fr_ba = run_fifo("b", t_ba)
    proj_ab = project_margin_finance(fr_ab.allocations, amounts, unsold=fr_ab.unsold)
    proj_ba = project_margin_finance(fr_ba.allocations, amounts, unsold=fr_ba.unsold)
    assert proj_ab.valid and proj_ba.valid
    pairs_ab = tuple(
        sorted((a.buy_trade_id, a.sell_trade_id, a.quantity) for a in fr_ab.allocations)
    )
    pairs_ba = tuple(
        sorted((a.buy_trade_id, a.sell_trade_id, a.quantity) for a in fr_ba.allocations)
    )
    assert pairs_ab == pairs_ba
    pnl_ab = {
        f.sell_trade_id: f.settlement_pnl for f in proj_ab.fragments
    }
    pnl_ba = {
        f.sell_trade_id: f.settlement_pnl for f in proj_ba.fragments
    }
    assert pnl_ab["Sa"] == Decimal("4880.00")
    assert pnl_ba["Sa"] == Decimal("4980.00")
    total_ab = sum(pnl_ab.values(), start=Decimal(0))
    total_ba = sum(pnl_ba.values(), start=Decimal(0))
    assert total_ab == total_ba == Decimal("9680.00")
    assert economic_fingerprint(fr_ab, proj_ab) != economic_fingerprint(fr_ba, proj_ba)
    assert economic_solution_key(fr_ab, proj_ab) != economic_solution_key(fr_ba, proj_ba)

    result = resolve_margin_same_day_order(t_ab, amounts)
    assert result.status == "ambiguous"
    assert result.issue_code == ISSUE_MARGIN_SAME_DAY_ORDER_AMBIGUOUS
    assert result.valid_economic_solutions >= 2
    assert result.virtual_source_orders is None


def test_n01_two_buys_one_sell_fee_landing_is_ambiguous() -> None:
    """N-01 對稱：一賣兩買；賣費落點隨買入順序改變個別片段損益，合計相同 → AMBIGUOUS。"""
    amounts = {
        "Ba": _amt(
            "Ba",
            side="BUY",
            qty=500,
            price="100",
            gross="50000",
            commission="50",
            tax="0",
            interest="0",
            net="20050",
        ),
        "Bb": _amt(
            "Bb",
            side="BUY",
            qty=500,
            price="100",
            gross="50000",
            commission="50",
            tax="0",
            interest="0",
            net="20050",
        ),
        "S": _amt(
            "S",
            side="SELL",
            qty=1000,
            price="110",
            gross="110000",
            commission="100",
            tax="100",
            interest="0",
            net="49800",
        ),
    }
    t_ab = [
        _mt("Ba", side="BUY", qty=500, price="100", order=1),
        _mt("Bb", side="BUY", qty=500, price="100", order=2),
        _mt("S", side="SELL", qty=1000, price="110", order=3),
    ]
    t_ba = [
        _mt("Bb", side="BUY", qty=500, price="100", order=1),
        _mt("Ba", side="BUY", qty=500, price="100", order=2),
        _mt("S", side="SELL", qty=1000, price="110", order=3),
    ]
    fr_ab = run_fifo("a", t_ab)
    fr_ba = run_fifo("b", t_ba)
    proj_ab = project_margin_finance(fr_ab.allocations, amounts, unsold=fr_ab.unsold)
    proj_ba = project_margin_finance(fr_ba.allocations, amounts, unsold=fr_ba.unsold)
    assert proj_ab.valid and proj_ba.valid
    total_ab = sum((f.settlement_pnl for f in proj_ab.fragments), start=Decimal(0))
    total_ba = sum((f.settlement_pnl for f in proj_ba.fragments), start=Decimal(0))
    assert total_ab == total_ba
    assert economic_solution_key(fr_ab, proj_ab) != economic_solution_key(fr_ba, proj_ba)
    result = resolve_margin_same_day_order(t_ab, amounts)
    assert result.status == "ambiguous"
    assert result.issue_code == ISSUE_MARGIN_SAME_DAY_ORDER_AMBIGUOUS
    assert result.valid_economic_solutions >= 2


def test_n01_identical_finance_permutations_remain_one_solution() -> None:
    """排列不同但逐片段財務完全相同 → 同一經濟解；仍可 unique。"""
    amounts = {
        "B": _amt(
            "B",
            side="BUY",
            qty=1000,
            price="100",
            gross="100000",
            commission="0",
            tax="0",
            interest="0",
            net="40000",
        ),
        "Sa": _amt(
            "Sa",
            side="SELL",
            qty=500,
            price="110",
            gross="55000",
            commission="0",
            tax="0",
            interest="0",
            net="25000",
        ),
        "Sb": _amt(
            "Sb",
            side="SELL",
            qty=500,
            price="110",
            gross="55000",
            commission="0",
            tax="0",
            interest="0",
            net="25000",
        ),
    }
    t_ab = [
        _mt("B", side="BUY", qty=1000, price="100", order=1),
        _mt("Sa", side="SELL", qty=500, price="110", order=2),
        _mt("Sb", side="SELL", qty=500, price="110", order=3),
    ]
    t_ba = [
        _mt("B", side="BUY", qty=1000, price="100", order=1),
        _mt("Sb", side="SELL", qty=500, price="110", order=2),
        _mt("Sa", side="SELL", qty=500, price="110", order=3),
    ]
    fr_ab = run_fifo("a", t_ab)
    fr_ba = run_fifo("b", t_ba)
    proj_ab = project_margin_finance(fr_ab.allocations, amounts, unsold=fr_ab.unsold)
    proj_ba = project_margin_finance(fr_ba.allocations, amounts, unsold=fr_ba.unsold)
    assert proj_ab.valid and proj_ba.valid
    assert economic_fingerprint(fr_ab, proj_ab) == economic_fingerprint(fr_ba, proj_ba)
    assert economic_solution_key(fr_ab, proj_ab) == economic_solution_key(fr_ba, proj_ba)
    result = resolve_margin_same_day_order(t_ab, amounts)
    assert result.status == "unique"
    assert result.valid_economic_solutions == 1
    assert result.virtual_source_orders is not None


def test_n01_unique_ratio_still_resolves() -> None:
    """既有唯一有效經濟解（成數相異）仍可成功解析；不因 N-01 誤殺。"""
    amounts = _unique_ratio_amounts()
    trades = [
        _mt("B1", side="BUY", qty=1000, price="100", order=1),
        _mt("B2", side="BUY", qty=1000, price="100", order=2),
        _mt("S2", side="SELL", qty=1000, price="105", order=3),
        _mt("S1", side="SELL", qty=1000, price="110", order=4),
    ]
    result = resolve_margin_same_day_order(trades, amounts)
    assert result.status == "unique"
    assert result.valid_economic_solutions == 1
    assert result.virtual_source_orders is not None


def test_partial_sell_unique_passthrough_or_unique() -> None:
    amounts = {
        "Bp": _amt(
            "Bp",
            side="BUY",
            qty=1000,
            price="100",
            gross="100000",
            commission="100",
            tax="0",
            interest="0",
            net="40100",
        ),
        "Sp": _amt(
            "Sp",
            side="SELL",
            qty=400,
            price="110",
            gross="44000",
            commission="40",
            tax="40",
            interest="0",
            net="19920",
        ),
    }
    trades = [
        _mt("Bp", side="BUY", qty=1000, price="100", order=1),
        _mt("Sp", side="SELL", qty=400, price="110", order=2),
    ]
    result = resolve_margin_same_day_order(trades, amounts)
    assert result.status in {"unique", "no_ambiguity"}
    if result.status == "unique":
        assert result.virtual_source_orders is not None


def test_deterministic_repeat() -> None:
    amounts = _unique_ratio_amounts()
    trades = [
        _mt("B1", side="BUY", qty=1000, price="100", order=1),
        _mt("B2", side="BUY", qty=1000, price="100", order=2),
        _mt("S2", side="SELL", qty=1000, price="105", order=3),
        _mt("S1", side="SELL", qty=1000, price="110", order=4),
    ]
    a = resolve_margin_same_day_order(trades, amounts)
    b = resolve_margin_same_day_order(trades, amounts)
    assert a.status == b.status == "unique"
    assert a.virtual_source_orders == b.virtual_source_orders
    assert a.economic_fingerprint == b.economic_fingerprint


def test_account_symbol_currency_isolation() -> None:
    amounts = _unique_ratio_amounts()
    amounts_b = {
        "B1b": _amt(
            "B1b",
            side="BUY",
            qty=1000,
            price="100",
            gross="100000",
            commission="100",
            tax="0",
            interest="0",
            net="40100",
            symbol="9999",
        ),
        "B2b": _amt(
            "B2b",
            side="BUY",
            qty=1000,
            price="100",
            gross="100000",
            commission="100",
            tax="0",
            interest="0",
            net="60100",
            symbol="9999",
        ),
        "S1b": _amt(
            "S1b",
            side="SELL",
            qty=1000,
            price="110",
            gross="110000",
            commission="100",
            tax="100",
            interest="0",
            net="49800",
            symbol="9999",
        ),
        "S2b": _amt(
            "S2b",
            side="SELL",
            qty=1000,
            price="105",
            gross="105000",
            commission="50",
            tax="100",
            interest="0",
            net="64850",
            symbol="9999",
        ),
    }
    trades_a = [
        _mt("B1", side="BUY", qty=1000, price="100", order=1, symbol="2345"),
        _mt("B2", side="BUY", qty=1000, price="100", order=2, symbol="2345"),
        _mt("S2", side="SELL", qty=1000, price="105", order=3, symbol="2345"),
        _mt("S1", side="SELL", qty=1000, price="110", order=4, symbol="2345"),
    ]
    trades_b = [
        _mt("B1b", side="BUY", qty=1000, price="100", order=1, symbol="9999"),
        _mt("B2b", side="BUY", qty=1000, price="100", order=2, symbol="9999"),
        _mt("S2b", side="SELL", qty=1000, price="105", order=3, symbol="9999"),
        _mt("S1b", side="SELL", qty=1000, price="110", order=4, symbol="9999"),
    ]
    from backend.services.margin_same_day_order import resolve_margin_same_day_orders

    results = resolve_margin_same_day_orders(
        trades_a + trades_b, {**amounts, **amounts_b}
    )
    assert len(results) == 2
    assert {r.symbol for r in results} == {"2345", "9999"}
    assert all(r.status == "unique" for r in results)


def test_search_has_no_db_side_effects(tmp_path, monkeypatch) -> None:
    """搜尋過程不得寫入 DB（無 session／engine 呼叫）。"""
    amounts = _unique_ratio_amounts()
    trades = [
        _mt("B1", side="BUY", qty=1000, price="100", order=1),
        _mt("B2", side="BUY", qty=1000, price="100", order=2),
        _mt("S2", side="SELL", qty=1000, price="105", order=3),
        _mt("S1", side="SELL", qty=1000, price="110", order=4),
    ]

    def _boom(*_a, **_k):
        raise AssertionError("DB access during margin same-day search is forbidden")

    monkeypatch.setattr("sqlalchemy.create_engine", _boom)
    monkeypatch.setattr("backend.db.session.init_db", _boom, raising=False)
    result = resolve_margin_same_day_order(trades, amounts)
    assert result.status == "unique"
    # 原始 trades 未被就地修改
    assert [t.source_order for t in trades] == [1, 2, 3, 4]
    assert all(t.trade_sequence is None for t in trades)


def test_multi_buy_one_sell_total_match_still_ambiguous_under_n01() -> None:
    """N-01：多買一賣即使合計損益／配對多重集相同，賣費落點不同 → 不得再併為一解。"""
    amounts = {
        "B1": _amt(
            "B1",
            side="BUY",
            qty=600,
            price="100",
            gross="60000",
            commission="60",
            tax="0",
            interest="0",
            net="24060",
        ),
        "B2": _amt(
            "B2",
            side="BUY",
            qty=400,
            price="100",
            gross="40000",
            commission="40",
            tax="0",
            interest="0",
            net="24040",
        ),
        "S": _amt(
            "S",
            side="SELL",
            qty=1000,
            price="110",
            gross="110000",
            commission="100",
            tax="100",
            interest="0",
            net="57800",
        ),
    }
    trades = [
        _mt("B2", side="BUY", qty=400, price="100", order=1),
        _mt("B1", side="BUY", qty=600, price="100", order=2),
        _mt("S", side="SELL", qty=1000, price="110", order=3),
    ]
    result = resolve_margin_same_day_order(trades, amounts)
    assert result.status == "ambiguous"
    assert result.issue_code == ISSUE_MARGIN_SAME_DAY_ORDER_AMBIGUOUS
    assert result.valid_economic_solutions >= 2
