"""FR-15 Stage 2 Final Delta：Owner 負交割裁示＋B03 缺口（合成測資）。"""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path

from sqlalchemy import select

from backend.config import ALGORITHM_VERSION
from backend.db.models import AllocationRun, TradeRow
from backend.db.session import init_db, make_session_factory
from backend.domain.models import Allocation, LotRemaining
from backend.services.allocation_service import match_fifo_for_account
from backend.services.fifo_matcher import MatchInputTrade, input_fingerprint, run_fifo
from backend.services.import_service import apply_import
from backend.services.margin_finance import (
    ISSUE_MARGIN_NEGATIVE_PRINCIPAL,
    ISSUE_MARGIN_UNSOLD_MISMATCH,
    MarginTradeAmounts,
    compute_buy_capitals,
    compute_sell_repay,
    project_margin_finance,
)
from backend.services.margin_finance_service import (
    _load_fingerprint_inputs,
    project_margin_finance_for_account,
)
from tests.test_standard_trade_export_import import _add_row, _write_standard_csv


def _amt(**kwargs) -> MarginTradeAmounts:
    defaults = {
        "trade_id": "t",
        "side": "BUY",
        "trade_type": "MARGIN",
        "symbol": "SYN",
        "quantity": 1000,
        "unit_price": Decimal(100),
        "gross_amount": Decimal(100000),
        "commission": Decimal(0),
        "tax": Decimal(0),
        "interest": Decimal(0),
        "net_settlement": Decimal(40000),
    }
    defaults.update(kwargs)
    return MarginTradeAmounts(**defaults)


def test_owner_negative_sell_settlement_legal_full_close() -> None:
    """Owner 裁示：合法負賣出交割；償還 60000；損益 −50400；報酬率約 −125.69%。"""
    buy = _amt(
        trade_id="b",
        side="BUY",
        quantity=1000,
        unit_price=Decimal(100),
        gross_amount=Decimal(100000),
        commission=Decimal(100),
        net_settlement=Decimal(40100),
    )
    sell = _amt(
        trade_id="s",
        side="SELL",
        quantity=1000,
        unit_price=Decimal(50),
        gross_amount=Decimal(50000),
        commission=Decimal(100),
        tax=Decimal(100),
        interest=Decimal(100),
        net_settlement=Decimal(-10300),
    )
    bc, bi = compute_buy_capitals(buy)
    sc, si = compute_sell_repay(sell)
    assert bi is None and si is None
    assert bc is not None and sc is not None
    assert bc["delivery_principal"] == Decimal(40000)
    assert bc["margin_principal"] == Decimal(60000)
    assert sc["repay_principal"] == Decimal(60000)
    assert sc["repay_principal"] - bc["margin_principal"] == Decimal(0)
    assert sc["net_proceeds"] == Decimal(-10300)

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
    assert proj.valid is True, [(i.issue_code, i.detail) for i in proj.issues]
    assert len(proj.fragments) == 1
    f = proj.fragments[0]
    assert f.margin_principal_fragment == Decimal(60000)
    assert f.delivery_principal_fragment == Decimal(40000)
    assert f.buy_input == Decimal(40100)
    assert f.sell_recovery == Decimal(-10300)
    assert f.settlement_pnl == Decimal("-50400.00")
    assert f.own_capital_return_rate == Decimal("-1.2569")
    assert proj.remaining_lots == []


def test_zero_sell_settlement_allowed_when_principal_conserves() -> None:
    buy = _amt(
        trade_id="b",
        commission=Decimal(100),
        net_settlement=Decimal(40100),
    )
    # repay = 60000 - 0 - 0 = 60000
    sell = _amt(
        trade_id="s",
        side="SELL",
        unit_price=Decimal(60),
        gross_amount=Decimal(60000),
        commission=Decimal(0),
        tax=Decimal(0),
        interest=Decimal(0),
        net_settlement=Decimal(0),
    )
    sc, si = compute_sell_repay(sell)
    assert si is None and sc is not None
    assert sc["repay_principal"] == Decimal(60000)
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
    assert proj.valid is True, [i.issue_code for i in proj.issues]
    assert proj.fragments[0].settlement_pnl == Decimal("-40100.00")


def test_negative_sell_but_principal_anomaly_still_blocks() -> None:
    """負交割合法，但推得負償還本金仍拒絕（非 abs 掩蓋）。"""
    _amt(
        trade_id="s",
        side="SELL",
        gross_amount=Decimal(1000),
        commission=Decimal(100),
        tax=Decimal(0),
        interest=Decimal(0),
        net_settlement=Decimal(-50),
    )
    # repay = 1000 - 100 - (-50) = 950 OK — need case where repay < 0
    # repay = gross - fees - net < 0 ⇒ net > gross - fees
    sell2 = _amt(
        trade_id="s2",
        side="SELL",
        gross_amount=Decimal(1000),
        commission=Decimal(50),
        net_settlement=Decimal(2000),  # 正數但過大 → repay 負
    )
    sc, si = compute_sell_repay(sell2)
    assert sc is None
    assert si is not None
    assert si.issue_code == ISSUE_MARGIN_NEGATIVE_PRINCIPAL

    sell3 = _amt(
        trade_id="s3",
        side="SELL",
        gross_amount=Decimal(100),
        commission=Decimal(50),
        tax=Decimal(50),
        interest=Decimal(50),
        net_settlement=Decimal(-10),
    )
    # repay = 100 - 150 - (-10) = -40
    sc3, si3 = compute_sell_repay(sell3)
    assert sc3 is None
    assert si3 is not None
    assert si3.issue_code == ISSUE_MARGIN_NEGATIVE_PRINCIPAL
    assert Decimal(si3.detail["repay_principal"]) < 0


def test_unsold_none_skips_full_cross_check() -> None:
    buy = _amt(trade_id="b", commission=Decimal(100), net_settlement=Decimal(40100))
    proj = project_margin_finance([], {"b": buy}, unsold=None)
    assert proj.valid is True
    assert len(proj.remaining_lots) == 1
    assert not any(i.issue_code == ISSUE_MARGIN_UNSOLD_MISMATCH for i in proj.issues)


def test_unsold_explicit_empty_requires_zero_remaining() -> None:
    buy = _amt(trade_id="b", commission=Decimal(100), net_settlement=Decimal(40100))
    proj = project_margin_finance([], {"b": buy}, unsold=[])
    assert proj.valid is False
    assert proj.fragments == []
    assert any(i.issue_code == ISSUE_MARGIN_UNSOLD_MISMATCH for i in proj.issues)
    # Blocking 時 remaining 僅診斷，不得當有效成果
    assert proj.remaining_lots  # 診斷資訊可保留
    assert all(r.get("diagnostic_only") is True for r in proj.remaining_lots)


def test_unsold_zero_qty_and_missing_lot_mismatch() -> None:
    buy = _amt(trade_id="b", commission=Decimal(100), net_settlement=Decimal(40100))
    sell = _amt(
        trade_id="s",
        side="SELL",
        unit_price=Decimal(50),
        gross_amount=Decimal(50000),
        commission=Decimal(100),
        tax=Decimal(100),
        interest=Decimal(100),
        net_settlement=Decimal(-10300),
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
    # 完全結清但 unsold 仍報 100 股
    bad_unsold = [
        LotRemaining(
            buy_trade_id="b",
            opening_lot_id=None,
            available=100,
            trade_date=date(2024, 1, 1),
            unit_price=Decimal(100),
            provenance_order=0,
        )
    ]
    proj = project_margin_finance([alloc], {"b": buy, "s": sell}, unsold=bad_unsold)
    assert proj.valid is False
    assert any(i.issue_code == ISSUE_MARGIN_UNSOLD_MISMATCH for i in proj.issues)

    # 完全結清：明確 unsold=[] 且 rem=0 → OK
    proj_ok = project_margin_finance([alloc], {"b": buy, "s": sell}, unsold=[])
    assert proj_ok.valid is True


def test_multi_fragment_amounts_and_remaining_principal() -> None:
    buy = _amt(
        trade_id="b",
        quantity=1000,
        commission=Decimal(200),
        net_settlement=Decimal(40200),
    )
    # margin 60000, delivery 40000
    s1 = _amt(
        trade_id="s1",
        side="SELL",
        quantity=400,
        unit_price=Decimal(110),
        gross_amount=Decimal(44000),
        commission=Decimal(40),
        tax=Decimal(50),
        interest=Decimal(10),
        net_settlement=Decimal(17500),
    )
    # repay1=26400
    s2 = _amt(
        trade_id="s2",
        side="SELL",
        quantity=600,
        unit_price=Decimal(105),
        gross_amount=Decimal(63000),
        commission=Decimal(60),
        tax=Decimal(70),
        interest=Decimal(20),
        net_settlement=Decimal(29250),
    )
    # repay2=33600
    inputs = [
        MatchInputTrade(
            "b", "a", "SYN", date(2024, 3, 1), None, None, "BUY", "MARGIN", "TWD", 1000, Decimal(100), 1
        ),
        MatchInputTrade(
            "s1", "a", "SYN", date(2024, 3, 2), None, None, "SELL", "MARGIN", "TWD", 400, Decimal(110), 2
        ),
        MatchInputTrade(
            "s2", "a", "SYN", date(2024, 3, 3), None, None, "SELL", "MARGIN", "TWD", 600, Decimal(105), 3
        ),
    ]
    matched = run_fifo("r", inputs)
    # 僅第一賣後投影：剩餘本金應可核對
    alloc_partial = [a for a in matched.allocations if a.sell_trade_id == "s1"]
    unsold_after_s1 = [
        LotRemaining(
            buy_trade_id="b",
            opening_lot_id=None,
            available=600,
            trade_date=date(2024, 3, 1),
            unit_price=Decimal(100),
            provenance_order=0,
        )
    ]
    proj1 = project_margin_finance(
        alloc_partial, {"b": buy, "s1": s1}, unsold=unsold_after_s1
    )
    assert proj1.valid is True, [i.issue_code for i in proj1.issues]
    assert len(proj1.fragments) == 1
    f1 = proj1.fragments[0]
    assert f1.quantity == 400
    assert f1.margin_principal_fragment == Decimal(26400)
    assert f1.delivery_principal_fragment == f1.buy_gross_fragment - f1.margin_principal_fragment
    assert f1.buy_commission == Decimal(200)
    assert f1.settlement_pnl is not None
    assert len(proj1.remaining_lots) == 1
    rem = proj1.remaining_lots[0]
    assert rem["quantity"] == 600
    assert Decimal(rem["remaining_margin_principal"]) == Decimal(60000) - Decimal(26400)
    assert Decimal(rem["remaining_delivery_principal"]) == Decimal(40000) - f1.delivery_principal_fragment

    proj_full = project_margin_finance(
        matched.allocations,
        {"b": buy, "s1": s1, "s2": s2},
        unsold=matched.unsold,
    )
    assert proj_full.valid is True
    assert len(proj_full.fragments) == 2
    assert sum(f.margin_principal_fragment for f in proj_full.fragments) == Decimal(60000)
    assert proj_full.remaining_lots == []


def test_illegal_allocation_run_status_rejected(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("TRADING_SOURCE_ARCHIVE_DIR", str(tmp_path / "arch"))
    engine = init_db(tmp_path / "st.db")
    session = make_session_factory(engine)()
    path = _write_standard_csv(
        tmp_path / "m.csv",
        [
            _add_row(
                trade_type="MARGIN",
                symbol="S9",
                unit_price="100",
                gross_amount="100000",
                commission="100",
                net_settlement="40100",
            ),
            _add_row(
                trade_type="MARGIN",
                trade_date="2024-02-01",
                symbol="S9",
                side="SELL",
                unit_price="50",
                gross_amount="50000",
                commission="100",
                tax="100",
                interest="100",
                net_settlement="-10300",
            ),
        ],
    )
    result = apply_import(
        session, path, "TEST_BROKER", "TEST_ACCT", "standard_trade_csv_v1"
    )
    session.commit()
    assert result.error_count == 0
    acct = session.scalar(select(TradeRow.account_id))
    assert acct is not None
    match_fifo_for_account(session, acct)
    session.commit()

    good_run, good_proj = project_margin_finance_for_account(session, acct)
    assert good_run is not None and good_proj.valid is True

    inputs, lots = _load_fingerprint_inputs(session, acct)
    fp = input_fingerprint(inputs, lots)
    bad_id = str(uuid.uuid4())
    session.add(
        AllocationRun(
            id=bad_id,
            algorithm_version=ALGORITHM_VERSION,
            input_fingerprint=fp,
            started_at_utc=datetime.now(UTC),
            finished_at_utc=datetime.now(UTC),
            status="completed_with_issues",
            config_json="{}",
            account_id=acct,
        )
    )
    session.commit()
    run, proj = project_margin_finance_for_account(session, acct, run_id=bad_id)
    assert run is not None
    assert proj.valid is False
    assert proj.fragments == []
    assert any(
        i.issue_code == "MARGIN_RUN_STATUS_NOT_USABLE" for i in proj.issues
    )

    # 未完成
    running_id = str(uuid.uuid4())
    session.add(
        AllocationRun(
            id=running_id,
            algorithm_version=ALGORITHM_VERSION,
            input_fingerprint=fp,
            started_at_utc=datetime.now(UTC),
            finished_at_utc=None,
            status="running",
            config_json="{}",
            account_id=acct,
        )
    )
    session.commit()
    _run_r, proj_r = project_margin_finance_for_account(session, acct, run_id=running_id)
    assert proj_r.valid is False
    assert any(i.issue_code == "MARGIN_RUN_STATUS_NOT_USABLE" for i in proj_r.issues)
