"""FR-15 Stage 2：MARGIN FIFO Adapter＋本金投影（合成測資；禁止私人樣本入 Git）。"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from backend.config import ALGORITHM_VERSION
from backend.domain.models import Allocation
from backend.services.fifo_matcher import MatchInputTrade, run_fifo
from backend.services.margin_finance import (
    ISSUE_MARGIN_MISSING_NET,
    ISSUE_MARGIN_SIGN_ANOMALY,
    MarginTradeAmounts,
    compute_buy_capitals,
    compute_sell_repay,
    project_margin_finance,
)
from backend.services.workflow_ux import format_preview_summary_block, label_trade_type


def _mt(
    tid: str,
    *,
    side: str,
    day: date,
    qty: int,
    price: str,
    trade_type: str = "MARGIN",
    symbol: str = "S001",
    order: int = 0,
) -> MatchInputTrade:
    return MatchInputTrade(
        trade_id=tid,
        account_id="acct",
        symbol=symbol,
        trade_date=day,
        trade_time=None,
        trade_sequence=None,
        side=side,
        trade_type=trade_type,
        currency="TWD",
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
    commission: str = "0",
    tax: str = "0",
    interest: str = "0",
    net: str | None = "0",
    symbol: str = "S001",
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
        net_settlement=None if net is None else Decimal(net),
    )


def test_algorithm_version_unchanged() -> None:
    assert ALGORITHM_VERSION == "fifo_v3_two_pass_same_day_reconcile"


def test_preview_summary_shows_margin_count() -> None:
    assert label_trade_type("MARGIN") == "融資"
    block = format_preview_summary_block(
        {
            "file_name": "syn.csv",
            "broker": "合成券商",
            "account": "syn",
            "profile": "standard_trade_csv_v1",
            "trade_count": 5,
            "buy_count": 3,
            "sell_count": 2,
            "reference_count": 0,
            "excluded_count": 0,
            "error_count": 0,
            "finance_totals": {
                "quantity": 1000,
                "gross_amount": "1",
                "commission": "0",
                "tax": "0",
                "interest": "0",
                "net_settlement": "0",
            },
            "trade_type_counts": {"CASH": 2, "DAY_TRADE": 0, "MARGIN": 3},
            "guard_broker_mismatch": 0,
            "guard_account_mismatch": 0,
        }
    )
    assert "融資" in block
    assert "3" in block


def test_margin_fifo_single_complete_pair_isolated_from_cash() -> None:
    trades = [
        _mt("mb", side="BUY", day=date(2024, 1, 1), qty=1000, price="100", order=1),
        _mt("ms", side="SELL", day=date(2024, 1, 10), qty=1000, price="110", order=2),
        _mt(
            "cb",
            side="BUY",
            day=date(2024, 1, 1),
            qty=1000,
            price="50",
            trade_type="CASH",
            symbol="CASH1",
            order=3,
        ),
        _mt(
            "cs",
            side="SELL",
            day=date(2024, 1, 5),
            qty=1000,
            price="55",
            trade_type="CASH",
            symbol="CASH1",
            order=4,
        ),
    ]
    result = run_fifo("r1", trades)
    assert result.blocking is False
    assert not any(i.issue_code == "MARGIN_EXCLUDED_FROM_FIFO" for i in result.issues)
    margin_allocs = [a for a in result.allocations if a.buy_trade_id == "mb"]
    cash_allocs = [a for a in result.allocations if a.buy_trade_id == "cb"]
    assert len(margin_allocs) == 1
    assert margin_allocs[0].sell_trade_id == "ms"
    assert margin_allocs[0].quantity == 1000
    assert len(cash_allocs) == 1
    assert cash_allocs[0].sell_trade_id == "cs"
    assert all(a.sell_trade_id != "cs" for a in margin_allocs)


def test_margin_fifo_same_symbol_cash_margin_no_cross() -> None:
    trades = [
        _mt(
            "c_b",
            side="BUY",
            day=date(2024, 2, 1),
            qty=1000,
            price="100",
            trade_type="CASH",
            order=1,
        ),
        _mt("m_b", side="BUY", day=date(2024, 2, 2), qty=2000, price="115", order=2),
        _mt(
            "c_s",
            side="SELL",
            day=date(2024, 2, 3),
            qty=1000,
            price="112",
            trade_type="CASH",
            order=3,
        ),
    ]
    result = run_fifo("r2", trades)
    assert result.blocking is False
    cash = [a for a in result.allocations if a.sell_trade_id == "c_s"]
    assert len(cash) == 1
    assert cash[0].buy_trade_id == "c_b"
    unsold = {u.buy_trade_id: u.available for u in result.unsold}
    assert unsold.get("m_b") == 2000


def test_margin_fifo_one_buy_partial_sells() -> None:
    trades = [
        _mt("b", side="BUY", day=date(2024, 3, 1), qty=1000, price="100", order=1),
        _mt("s1", side="SELL", day=date(2024, 3, 2), qty=400, price="105", order=2),
        _mt("s2", side="SELL", day=date(2024, 3, 3), qty=600, price="108", order=3),
    ]
    result = run_fifo("r3", trades)
    assert result.blocking is False
    assert sum(a.quantity for a in result.allocations) == 1000
    assert {a.sell_trade_id for a in result.allocations} == {"s1", "s2"}


def test_margin_fifo_multi_buy_one_sell() -> None:
    trades = [
        _mt("b1", side="BUY", day=date(2024, 4, 1), qty=600, price="30", order=1),
        _mt("b2", side="BUY", day=date(2024, 4, 2), qty=400, price="31", order=2),
        _mt("s", side="SELL", day=date(2024, 4, 10), qty=1000, price="32", order=3),
    ]
    result = run_fifo("r4", trades)
    assert result.blocking is False
    allocs = sorted(result.allocations, key=lambda a: a.sequence_no)
    assert len(allocs) == 2
    assert allocs[0].buy_trade_id == "b1" and allocs[0].quantity == 600
    assert allocs[1].buy_trade_id == "b2" and allocs[1].quantity == 400


def test_buy_sell_capital_formulas_synthetic_equivalent() -> None:
    """真正合成測資：交割投入／融資本金／償還本金／損益守恆。"""
    buy = _amt(
        "b",
        side="BUY",
        qty=1000,
        price="120",
        gross="120000",
        commission="150",
        net="48150",
        symbol="SYN1",
    )
    sell = _amt(
        "s",
        side="SELL",
        qty=1000,
        price="100",
        gross="100000",
        commission="120",
        tax="200",
        interest="80",
        net="27600",
        symbol="SYN1",
    )
    bc, bi = compute_buy_capitals(buy)
    sc, si = compute_sell_repay(sell)
    assert bi is None and si is None
    assert bc is not None and sc is not None
    assert bc["delivery_principal"] == Decimal(48000)
    assert bc["margin_principal"] == Decimal(72000)
    assert sc["repay_principal"] == Decimal(72000)
    assert sc["repay_principal"] - bc["margin_principal"] == Decimal(0)
    assert Decimal(27600) - Decimal(48150) == Decimal(-20550)


def test_project_single_complete_pair_and_fees_first_slice() -> None:
    buy = _amt(
        "b",
        side="BUY",
        qty=1000,
        price="120",
        gross="120000",
        commission="150",
        net="48150",
    )
    sell = _amt(
        "s",
        side="SELL",
        qty=1000,
        price="100",
        gross="100000",
        commission="120",
        tax="200",
        interest="80",
        net="27600",
    )
    alloc = Allocation(
        run_id="r",
        allocation_id="a1",
        buy_trade_id="b",
        opening_lot_id=None,
        sell_trade_id="s",
        quantity=1000,
        sequence_no=1,
    )
    proj = project_margin_finance([alloc], {"b": buy, "s": sell}, unsold=[])
    assert proj.blocking is False
    assert len(proj.fragments) == 1
    f = proj.fragments[0]
    assert f.margin_principal_fragment == Decimal(72000)
    assert f.delivery_principal_fragment == Decimal(48000)
    assert f.buy_commission == Decimal(150)
    assert f.sell_commission == Decimal(120)
    assert f.sell_tax == Decimal(200)
    assert f.interest == Decimal(80)
    assert f.buy_input == Decimal(48150)
    assert f.sell_recovery == Decimal(27600)
    assert f.settlement_pnl == Decimal(-20550)
    assert proj.remaining_lots == []
    assert proj.valid is True


def test_project_multi_buy_one_sell_complete_then_last_infer() -> None:
    b1 = _amt(
        "b1", side="BUY", qty=600, price="100", gross="60000", commission="100", net="24100"
    )
    b2 = _amt(
        "b2", side="BUY", qty=400, price="100", gross="40000", commission="80", net="16080"
    )
    sell = _amt(
        "s",
        side="SELL",
        qty=1000,
        price="110",
        gross="110000",
        commission="150",
        tax="200",
        interest="50",
        net="49600",
    )
    allocs = [
        Allocation(
            run_id="r",
            allocation_id="a1",
            buy_trade_id="b1",
            opening_lot_id=None,
            sell_trade_id="s",
            quantity=600,
            sequence_no=1,
        ),
        Allocation(
            run_id="r",
            allocation_id="a2",
            buy_trade_id="b2",
            opening_lot_id=None,
            sell_trade_id="s",
            quantity=400,
            sequence_no=2,
        ),
    ]
    proj = project_margin_finance(allocs, {"b1": b1, "b2": b2, "s": sell})
    assert proj.blocking is False, [i.issue_code for i in proj.issues]
    assert len(proj.fragments) == 2
    assert proj.fragments[0].margin_principal_fragment == Decimal(36000)
    assert proj.fragments[1].margin_principal_fragment == Decimal(24000)
    assert proj.fragments[0].buy_commission == Decimal(100)
    assert proj.fragments[1].buy_commission == Decimal(80)
    assert proj.fragments[0].interest == Decimal(50)
    assert proj.fragments[1].interest == Decimal(0)
    assert proj.fragments[1].sell_commission == Decimal(0)


def test_project_remaining_inventory_totals() -> None:
    """合成剩餘庫存合計（非私人樣本金額）。"""
    b1 = _amt(
        "b1",
        side="BUY",
        qty=2000,
        price="100",
        gross="200000",
        commission="200",
        net="80200",
        symbol="X1",
    )
    b2 = _amt(
        "b2",
        side="BUY",
        qty=5000,
        price="40",
        gross="200000",
        commission="200",
        net="80200",
        symbol="X2",
    )
    b3 = _amt(
        "b3",
        side="BUY",
        qty=5000,
        price="50",
        gross="250000",
        commission="250",
        net="100250",
        symbol="X2",
    )
    # unsold=None：略過交叉核對，僅投影剩餘
    proj = project_margin_finance([], {"b1": b1, "b2": b2, "b3": b3}, unsold=None)
    assert proj.valid is True
    assert sum(r["quantity"] for r in proj.remaining_lots) == 12000
    gross = sum(Decimal(r["remaining_gross"]) for r in proj.remaining_lots)
    assert gross == Decimal(650000)
    delivery_inputs = sum(
        Decimal(proj.buy_capitals[r["buy_trade_id"]]["delivery_input"])
        for r in proj.remaining_lots
    )
    assert delivery_inputs == Decimal(260650)


def test_project_missing_net_and_negative_sign_no_abs_mask() -> None:
    buy = _amt(
        "b", side="BUY", qty=1000, price="100", gross="100000", commission="100", net=None
    )
    caps, issue = compute_buy_capitals(buy)
    assert caps is None
    assert issue is not None and issue.issue_code == ISSUE_MARGIN_MISSING_NET

    buy_neg = _amt(
        "b2", side="BUY", qty=1000, price="100", gross="100000", commission="100", net="-1"
    )
    caps2, issue2 = compute_buy_capitals(buy_neg)
    assert caps2 is None
    assert issue2 is not None and issue2.issue_code == ISSUE_MARGIN_SIGN_ANOMALY

    # Owner：合法負賣出交割；repay＝100000－0－(－5)＝100005
    sell = _amt(
        "s", side="SELL", qty=1000, price="100", gross="100000", commission="0", net="-5"
    )
    sc, si = compute_sell_repay(sell)
    assert si is None and sc is not None
    assert sc["repay_principal"] == Decimal(100005)
    assert sc["net_proceeds"] == Decimal(-5)


def test_project_unmatched_sell_no_fiction() -> None:
    from backend.services.margin_finance import ISSUE_MARGIN_UNMATCHED_SELL

    sell = _amt(
        "s",
        side="SELL",
        qty=1000,
        price="100",
        gross="100000",
        commission="100",
        tax="100",
        net="50000",
    )
    proj = project_margin_finance([], {"s": sell})
    assert proj.valid is False
    assert proj.fragments == []
    assert "s" in proj.sell_repays
    assert any(i.issue_code == ISSUE_MARGIN_UNMATCHED_SELL for i in proj.issues)


def test_report_guard_still_blocks_stage2(tmp_path, monkeypatch) -> None:
    import pytest
    from sqlalchemy import select

    from backend.db.models import TradeRow
    from backend.db.session import init_db, make_session_factory
    from backend.domain.exceptions import TradingReportError
    from backend.services.allocation_service import match_fifo_for_account
    from backend.services.import_service import apply_import
    from backend.services.margin_safety import (
        assert_margin_finance_reports_allowed,
        count_margin_trades,
    )
    from backend.services.report_service import generate_detail_report
    from tests.test_standard_trade_export_import import _add_row, _write_standard_csv

    monkeypatch.setenv("TRADING_SOURCE_ARCHIVE_DIR", str(tmp_path / "arch"))
    engine = init_db(tmp_path / "g.db")
    session = make_session_factory(engine)()
    path = _write_standard_csv(
        tmp_path / "m.csv",
        [
            _add_row(trade_type="CASH", symbol="0050"),
            _add_row(trade_type="MARGIN", symbol="2345", net_settlement="40100"),
        ],
    )
    result = apply_import(session, path, "TEST_BROKER", "TEST_ACCT", "standard_trade_csv_v1")
    session.commit()
    assert result.error_count == 0
    acct = session.scalar(select(TradeRow.account_id))
    assert acct is not None
    assert count_margin_trades(session, acct) == 1
    match_fifo_for_account(session, acct)
    session.commit()
    with pytest.raises(TradingReportError, match="MARGIN_FINANCE_NOT_IMPLEMENTED"):
        assert_margin_finance_reports_allowed(session, acct)
    with pytest.raises(TradingReportError, match="MARGIN_FINANCE_NOT_IMPLEMENTED"):
        generate_detail_report(
            session,
            acct,
            tmp_path / "out",
            allow_partial=True,
        )
