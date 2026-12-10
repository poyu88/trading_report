"""FR-15 Stage 2 ChatGPT CR Delta：重現並鎖定 CR-B01～B04（合成測資）。"""

from __future__ import annotations

import json
import uuid
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path

from sqlalchemy import select

from backend.config import ALGORITHM_VERSION
from backend.db.models import (
    AllocationRun,
    ReconciliationIssueRow,
    TradeRow,
)
from backend.db.session import init_db, make_session_factory
from backend.domain.exceptions import TradingReportError
from backend.services.allocation_service import match_fifo_for_account
from backend.services.fifo_matcher import (
    ISSUE_MARGIN_EXCLUDED_FROM_FIFO,
    MatchInputTrade,
    run_fifo,
)
from backend.services.import_service import apply_import
from backend.services.margin_finance import (
    ISSUE_MARGIN_STAGE1_EXCLUSION_RUN,
    ISSUE_MARGIN_UNMATCHED_SELL,
    MarginTradeAmounts,
    project_margin_finance,
)
from backend.services.margin_finance_service import (
    project_margin_finance_for_account,
    run_has_stage1_margin_exclusion,
)
from backend.services.margin_safety import assert_margin_finance_reports_allowed
from tests.test_standard_trade_export_import import _add_row, _write_standard_csv


def _amt(**kwargs) -> MarginTradeAmounts:
    defaults = {
        "trade_id": "t",
        "side": "BUY",
        "trade_type": "MARGIN",
        "symbol": "SYN",
        "quantity": 1000,
        "unit_price": Decimal(50),
        "gross_amount": Decimal(50000),
        "commission": Decimal(0),
        "tax": Decimal(0),
        "interest": Decimal(0),
        "net_settlement": Decimal(20000),
    }
    defaults.update(kwargs)
    return MarginTradeAmounts(**defaults)


def test_cr_b01_partial_sell_with_residual_inventory_not_false_tolerance() -> None:
    """CR-B01：部分賣出＋剩餘庫存不得誤判價金超容許差。"""
    buy = _amt(
        trade_id="b",
        side="BUY",
        quantity=1000,
        unit_price=Decimal(50),
        gross_amount=Decimal(50000),
        commission=Decimal(100),
        net_settlement=Decimal(20100),
    )
    sell = _amt(
        trade_id="s",
        side="SELL",
        quantity=400,
        unit_price=Decimal(55),
        gross_amount=Decimal(22000),
        commission=Decimal(50),
        tax=Decimal(40),
        interest=Decimal(10),
        net_settlement=Decimal(8800),
    )
    # repay = 22000 - 100 - 8800 = 13100
    inputs = [
        MatchInputTrade(
            "b", "a", "SYN", date(2024, 1, 1), None, None, "BUY", "MARGIN", "TWD", 1000, Decimal(50), 1
        ),
        MatchInputTrade(
            "s", "a", "SYN", date(2024, 1, 2), None, None, "SELL", "MARGIN", "TWD", 400, Decimal(55), 2
        ),
    ]
    matched = run_fifo("r", inputs)
    assert matched.blocking is False
    unsold = matched.unsold
    assert any(u.buy_trade_id == "b" and u.available == 600 for u in unsold)
    proj = project_margin_finance(
        matched.allocations, {"b": buy, "s": sell}, unsold=unsold
    )
    assert proj.valid is True, [i.issue_code for i in proj.issues]
    assert len(proj.fragments) == 1
    assert proj.fragments[0].quantity == 400
    assert sum(r["quantity"] for r in proj.remaining_lots) == 600
    assert not any(
        i.issue_code == "AMOUNT_CONSERVATION_OUT_OF_TOLERANCE" for i in proj.issues
    )


def test_cr_b02_per_fragment_settlement_pnl_and_conservation() -> None:
    """CR-B02：逐片段交割損益；不把整筆淨收付塞進第一片段。"""
    buy = _amt(
        trade_id="b",
        side="BUY",
        quantity=1000,
        unit_price=Decimal(100),
        gross_amount=Decimal(100000),
        commission=Decimal(200),
        net_settlement=Decimal(40200),
    )
    # delivery_prin=40000, margin=60000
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
    # repay1 = 44000-100-17500 = 26400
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
    # repay2 = 63000-150-29250 = 33600; sum repay=60000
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
    proj = project_margin_finance(
        matched.allocations,
        {"b": buy, "s1": s1, "s2": s2},
        unsold=matched.unsold,
    )
    assert proj.valid is True, [(i.issue_code, i.detail) for i in proj.issues]
    assert len(proj.fragments) == 2
    f1, f2 = proj.fragments[0], proj.fragments[1]
    assert f1.settlement_pnl is not None and f2.settlement_pnl is not None
    # 買費僅第一片段
    assert f1.buy_commission == Decimal(200)
    assert f2.buy_commission == Decimal(0)
    # 投入／回收公式
    assert f1.buy_input == f1.delivery_principal_fragment + f1.buy_commission
    assert f1.sell_recovery == (
        f1.sell_gross_fragment
        - f1.margin_principal_fragment
        - (f1.sell_commission + f1.sell_tax + f1.interest)
    )
    assert f1.settlement_pnl == (f1.sell_recovery - f1.buy_input).quantize(Decimal("0.01"))
    # 兩片段融資本金合計＝買入融資本金
    assert (
        f1.margin_principal_fragment + f2.margin_principal_fragment
        == Decimal(60000)
    )
    # 不把整筆 s1 淨收付誤標為片段淨收付欄（已移除該誤用欄位語意）
    assert not hasattr(f1, "sell_net_proceeds")
    # 逐片段金額與剩餘：兩賣後應無庫存
    assert proj.remaining_lots == []
    assert f1.quantity == 400 and f2.quantity == 600


def test_cr_b03_unmatched_sell_blocking_not_valid_finance() -> None:
    sell = _amt(
        trade_id="s",
        side="SELL",
        quantity=1000,
        unit_price=Decimal(100),
        gross_amount=Decimal(100000),
        commission=Decimal(100),
        tax=Decimal(100),
        net_settlement=Decimal(50000),
    )
    proj = project_margin_finance([], {"s": sell})
    assert proj.valid is False
    assert proj.fragments == []
    assert any(i.issue_code == ISSUE_MARGIN_UNMATCHED_SELL for i in proj.issues)


def test_cr_b03_sign_anomaly_no_abs(tmp_path: Path) -> None:
    buy = _amt(trade_id="b", side="BUY", net_settlement=Decimal(-1))
    from backend.services.margin_finance import ISSUE_MARGIN_SIGN_ANOMALY, compute_buy_capitals

    caps, issue = compute_buy_capitals(buy)
    assert caps is None
    assert issue is not None
    assert issue.issue_code == ISSUE_MARGIN_SIGN_ANOMALY
    assert "絕對值" in str(issue.detail.get("message", ""))


def test_cr_b04_stage1_exclusion_run_requires_rematch(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setenv("TRADING_SOURCE_ARCHIVE_DIR", str(tmp_path / "arch"))
    engine = init_db(tmp_path / "old.db")
    session = make_session_factory(engine)()
    path = _write_standard_csv(
        tmp_path / "m.csv",
        [
            # 合成守恆：交割本金 40000／融資本金 60000；賣出償還本金＝60000
            _add_row(
                trade_type="MARGIN",
                symbol="2345",
                unit_price="100",
                gross_amount="100000",
                commission="200",
                net_settlement="40200",
            ),
            _add_row(
                trade_type="MARGIN",
                trade_date="2024-02-01",
                symbol="2345",
                side="SELL",
                unit_price="110",
                gross_amount="110000",
                commission="100",
                tax="100",
                interest="50",
                net_settlement="49750",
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

    # 模擬 Stage 1 歷史 Run：指紋正確但含 MARGIN_EXCLUDED_FROM_FIFO（不刪）
    from backend.services.fifo_matcher import input_fingerprint
    from backend.services.margin_finance_service import _load_fingerprint_inputs

    inputs, lots = _load_fingerprint_inputs(session, acct)
    fp = input_fingerprint(inputs, lots)
    old_run_id = str(uuid.uuid4())
    session.add(
        AllocationRun(
            id=old_run_id,
            algorithm_version=ALGORITHM_VERSION,
            input_fingerprint=fp,
            started_at_utc=datetime.now(UTC),
            finished_at_utc=datetime.now(UTC),
            status="completed_with_warnings",
            config_json="{}",
            account_id=acct,
        )
    )
    session.add(
        ReconciliationIssueRow(
            id=str(uuid.uuid4()),
            run_id=old_run_id,
            trade_id=None,
            issue_code=ISSUE_MARGIN_EXCLUDED_FROM_FIFO,
            severity="warning",
            detail_json=json.dumps({"excluded_count": 1}, ensure_ascii=False),
        )
    )
    session.commit()
    assert run_has_stage1_margin_exclusion(session, old_run_id) is True

    run, proj = project_margin_finance_for_account(session, acct, run_id=old_run_id)
    assert run is not None and run.id == old_run_id
    assert proj.valid is False
    assert proj.fragments == []
    assert any(i.issue_code == ISSUE_MARGIN_STAGE1_EXCLUSION_RUN for i in proj.issues)
    # 歷史 Evidence 仍在
    assert session.get(AllocationRun, old_run_id) is not None

    # 重配後可用
    match_fifo_for_account(session, acct)
    session.commit()
    run2, proj2 = project_margin_finance_for_account(session, acct)
    assert run2 is not None
    assert run2.id != old_run_id
    assert proj2.valid is True, [i.issue_code for i in proj2.issues]
    assert len(proj2.fragments) == 1
    assert proj2.fragments[0].settlement_pnl is not None

    # 報表閘仍保留
    with __import__("pytest").raises(TradingReportError, match="MARGIN_FINANCE_NOT_IMPLEMENTED"):
        assert_margin_finance_reports_allowed(session, acct)


def test_cr_b04_db_service_read_only_projection(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("TRADING_SOURCE_ARCHIVE_DIR", str(tmp_path / "arch"))
    engine = init_db(tmp_path / "svc.db")
    session = make_session_factory(engine)()
    path = _write_standard_csv(
        tmp_path / "x.csv",
        [
            # 合成守恆：交割本金 32000／融資本金 48000；賣出償還本金＝48000
            _add_row(
                trade_type="MARGIN",
                symbol="S1",
                quantity="1000",
                unit_price="80",
                gross_amount="80000",
                commission="160",
                net_settlement="32160",
            ),
            _add_row(
                trade_type="MARGIN",
                trade_date="2024-05-01",
                symbol="S1",
                side="SELL",
                quantity="1000",
                unit_price="90",
                gross_amount="90000",
                commission="100",
                tax="200",
                interest="50",
                net_settlement="41650",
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
    run, proj = project_margin_finance_for_account(session, acct)
    assert run is not None
    assert proj.valid is True
    assert len(proj.fragments) == 1
    f = proj.fragments[0]
    assert f.buy_input == f.delivery_principal_fragment + f.buy_commission
    assert f.settlement_pnl == (f.sell_recovery - f.buy_input).quantize(Decimal("0.01"))
