"""FR-16 Stage 2：Resolver 接入 match_fifo_for_account（合成測資；無正式 DB）。"""

from __future__ import annotations

import json

import pytest
from sqlalchemy import select

from backend.db.models import AllocationRun, FifoAllocation, ReconciliationIssueRow, TradeRow
from backend.db.session import init_db, make_session_factory
from backend.domain.exceptions import TradingReportError
from backend.services.allocation_service import (
    compute_account_input_fingerprint,
    match_fifo_for_account,
)
from backend.services.import_service import apply_import
from backend.services.margin_finance_service import (
    assert_run_usable_for_margin_finance,
    project_margin_finance_for_account,
)
from backend.services.margin_safety import assert_margin_finance_reports_allowed
from backend.services.margin_same_day_order import (
    FR16_ORDER_VERSION,
    INFERENCE_DISCLAIMER,
    ISSUE_MARGIN_SAME_DAY_ORDER_AMBIGUOUS,
    ISSUE_MARGIN_SAME_DAY_ORDER_SEARCH_LIMIT,
    ISSUE_MARGIN_SAME_DAY_ORDER_UNRESOLVED,
)
from backend.services.report_service import generate_detail_report
from tests.test_standard_trade_export_import import _add_row, _write_standard_csv


def _session(tmp_path, monkeypatch):
    monkeypatch.setenv("TRADING_SOURCE_ARCHIVE_DIR", str(tmp_path / "arch"))
    engine = init_db(tmp_path / "fr16_s2.db")
    return make_session_factory(engine)()


def _import_rows(session, tmp_path, rows: list[dict[str, str]], name: str = "t.csv"):
    path = _write_standard_csv(tmp_path / name, rows)
    result = apply_import(session, path, "TEST_BROKER", "TEST_ACCT", "standard_trade_csv_v1")
    session.commit()
    assert result.error_count == 0
    acct = session.scalar(select(TradeRow.account_id))
    assert acct is not None
    return acct


def test_unique_resolution_integrates_into_fifo_run(tmp_path, monkeypatch) -> None:
    """錯列序同日兩買兩賣 → Run completed；虛擬序生效；原始 DB 欄位不變。"""
    session = _session(tmp_path, monkeypatch)
    # CSV 列序：B1,B2,S2,S1（錯）→ Resolver 應推定 B1↔S1、B2↔S2
    acct = _import_rows(
        session,
        tmp_path,
        [
            _add_row(
                trade_date="2024-06-10",
                symbol="2345",
                side="BUY",
                trade_type="MARGIN",
                quantity="1000",
                unit_price="100",
                gross_amount="100000",
                commission="100",
                tax="0",
                interest="0",
                net_settlement="40100",
                external_trade_id="B1",
            ),
            _add_row(
                trade_date="2024-06-10",
                symbol="2345",
                side="BUY",
                trade_type="MARGIN",
                quantity="1000",
                unit_price="100",
                gross_amount="100000",
                commission="100",
                tax="0",
                interest="0",
                net_settlement="60100",
                external_trade_id="B2",
            ),
            _add_row(
                trade_date="2024-06-10",
                symbol="2345",
                side="SELL",
                trade_type="MARGIN",
                quantity="1000",
                unit_price="105",
                gross_amount="105000",
                commission="50",
                tax="100",
                interest="0",
                net_settlement="64850",
                external_trade_id="S2",
            ),
            _add_row(
                trade_date="2024-06-10",
                symbol="2345",
                side="SELL",
                trade_type="MARGIN",
                quantity="1000",
                unit_price="110",
                gross_amount="110000",
                commission="100",
                tax="100",
                interest="0",
                net_settlement="49800",
                external_trade_id="S1",
            ),
        ],
    )
    trades_before = {
        t.id: (
            t.trade_time,
            t.trade_sequence,
            t.gross_amount_txt,
            t.net_settlement_txt,
            t.commission_txt,
        )
        for t in session.scalars(select(TradeRow).where(TradeRow.account_id == acct))
    }

    run, result = match_fifo_for_account(session, acct)
    session.commit()
    assert result.blocking is False
    assert run.status == "completed"
    cfg = json.loads(run.config_json)
    fr16 = cfg["fr16_margin_same_day_order"]
    assert fr16["version"] == FR16_ORDER_VERSION
    assert INFERENCE_DISCLAIMER in fr16["inference_disclaimer"]
    assert fr16["applied_virtual_orders"] is True
    assert fr16["groups"][0]["status"] == "unique"

    # 原始欄位未改
    for t in session.scalars(select(TradeRow).where(TradeRow.account_id == acct)):
        assert (
            t.trade_time,
            t.trade_sequence,
            t.gross_amount_txt,
            t.net_settlement_txt,
            t.commission_txt,
        ) == trades_before[t.id]

    run2, proj = project_margin_finance_for_account(session, acct)
    assert run2 is not None and run2.id == run.id
    assert proj.valid is True
    assert assert_run_usable_for_margin_finance(session, run, acct) is None


def test_ambiguous_original_valid_blocks_usable_run(tmp_path, monkeypatch) -> None:
    """原始列序財務可能 valid，但同成數多解 → AMBIGUOUS；Run 不可供融資報表。"""
    session = _session(tmp_path, monkeypatch)
    acct = _import_rows(
        session,
        tmp_path,
        [
            _add_row(
                trade_date="2024-06-10",
                symbol="2345",
                side="BUY",
                trade_type="MARGIN",
                quantity="1000",
                unit_price="100",
                gross_amount="100000",
                commission="100",
                net_settlement="40100",
                external_trade_id="Ba",
            ),
            _add_row(
                trade_date="2024-06-10",
                symbol="2345",
                side="BUY",
                trade_type="MARGIN",
                quantity="1000",
                unit_price="100",
                gross_amount="100000",
                commission="100",
                net_settlement="40100",
                external_trade_id="Bb",
            ),
            _add_row(
                trade_date="2024-06-10",
                symbol="2345",
                side="SELL",
                trade_type="MARGIN",
                quantity="1000",
                unit_price="110",
                gross_amount="110000",
                commission="100",
                tax="100",
                net_settlement="49800",
                external_trade_id="Sa",
            ),
            _add_row(
                trade_date="2024-06-10",
                symbol="2345",
                side="SELL",
                trade_type="MARGIN",
                quantity="1000",
                unit_price="110",
                gross_amount="110000",
                commission="100",
                tax="100",
                net_settlement="49800",
                external_trade_id="Sb",
            ),
        ],
    )
    run, result = match_fifo_for_account(session, acct)
    session.commit()
    assert result.blocking is True
    assert run.status == "completed_with_issues"
    codes = {i.issue_code for i in result.issues}
    assert ISSUE_MARGIN_SAME_DAY_ORDER_AMBIGUOUS in codes
    assert any(
        r.issue_code == ISSUE_MARGIN_SAME_DAY_ORDER_AMBIGUOUS
        for r in session.scalars(
            select(ReconciliationIssueRow).where(ReconciliationIssueRow.run_id == run.id)
        )
    )
    bad = assert_run_usable_for_margin_finance(session, run, acct)
    assert bad is not None
    assert bad.issue_code == "MARGIN_RUN_STATUS_NOT_USABLE"

    with pytest.raises(TradingReportError):
        assert_margin_finance_reports_allowed(session, acct)


def test_n01_fee_landing_ambiguous_blocks_and_rejects_allow_partial(
    tmp_path, monkeypatch
) -> None:
    """N-01：一買兩賣費用落點多解 → Blocking Issue 入庫；Allow Partial 不可繞過報表。"""
    session = _session(tmp_path, monkeypatch)
    acct = _import_rows(
        session,
        tmp_path,
        [
            _add_row(
                trade_date="2024-06-10",
                symbol="2345",
                side="BUY",
                trade_type="MARGIN",
                quantity="1000",
                unit_price="100",
                gross_amount="100000",
                commission="100",
                tax="0",
                interest="0",
                net_settlement="40100",
                external_trade_id="B",
            ),
            _add_row(
                trade_date="2024-06-10",
                symbol="2345",
                side="SELL",
                trade_type="MARGIN",
                quantity="500",
                unit_price="110",
                gross_amount="55000",
                commission="10",
                tax="10",
                interest="0",
                net_settlement="24980",
                external_trade_id="Sa",
            ),
            _add_row(
                trade_date="2024-06-10",
                symbol="2345",
                side="SELL",
                trade_type="MARGIN",
                quantity="500",
                unit_price="110",
                gross_amount="55000",
                commission="50",
                tax="50",
                interest="100",
                net_settlement="24800",
                external_trade_id="Sb",
            ),
        ],
        name="n01.csv",
    )
    run, result = match_fifo_for_account(session, acct)
    session.commit()
    assert result.blocking is True
    assert run.status == "completed_with_issues"
    assert ISSUE_MARGIN_SAME_DAY_ORDER_AMBIGUOUS in {
        i.issue_code for i in result.issues
    }
    cfg = json.loads(run.config_json)["fr16_margin_same_day_order"]
    assert cfg["applied_virtual_orders"] is False
    with pytest.raises(TradingReportError):
        generate_detail_report(
            session, acct, tmp_path / "out_n01", allow_partial=True
        )


def test_unresolved_blocks_run(tmp_path, monkeypatch) -> None:
    session = _session(tmp_path, monkeypatch)
    acct = _import_rows(
        session,
        tmp_path,
        [
            _add_row(
                trade_date="2024-06-10",
                symbol="2345",
                side="BUY",
                trade_type="MARGIN",
                quantity="1000",
                unit_price="100",
                gross_amount="100000",
                commission="100",
                net_settlement="40100",
                external_trade_id="B1",
            ),
            _add_row(
                trade_date="2024-06-10",
                symbol="2345",
                side="BUY",
                trade_type="MARGIN",
                quantity="1000",
                unit_price="100",
                gross_amount="100000",
                commission="100",
                net_settlement="60100",
                external_trade_id="B2",
            ),
            _add_row(
                trade_date="2024-06-10",
                symbol="2345",
                side="SELL",
                trade_type="MARGIN",
                quantity="1000",
                unit_price="110",
                gross_amount="110000",
                commission="100",
                tax="100",
                net_settlement="54800",
                external_trade_id="Sn",
            ),
        ],
    )
    run, result = match_fifo_for_account(session, acct)
    session.commit()
    assert result.blocking is True
    assert ISSUE_MARGIN_SAME_DAY_ORDER_UNRESOLVED in {i.issue_code for i in result.issues}
    assert run.status == "completed_with_issues"


def test_search_limit_blocks_without_partial_apply(tmp_path, monkeypatch) -> None:
    session = _session(tmp_path, monkeypatch)
    rows = []
    for i in range(1, 10):
        rows.append(
            _add_row(
                trade_date="2024-06-10",
                symbol="2345",
                side="BUY",
                trade_type="MARGIN",
                quantity="100",
                unit_price="10",
                gross_amount="1000",
                commission="1",
                net_settlement="401",
                external_trade_id=f"B{i}",
            )
        )
    acct = _import_rows(session, tmp_path, rows)
    run, result = match_fifo_for_account(session, acct)
    session.commit()
    assert result.blocking is True
    assert ISSUE_MARGIN_SAME_DAY_ORDER_SEARCH_LIMIT in {i.issue_code for i in result.issues}
    cfg = json.loads(run.config_json)["fr16_margin_same_day_order"]
    assert cfg["applied_virtual_orders"] is False


def test_cross_date_dependent_unique(tmp_path, monkeypatch) -> None:
    session = _session(tmp_path, monkeypatch)
    acct = _import_rows(
        session,
        tmp_path,
        [
            _add_row(
                trade_date="2024-09-01",
                symbol="X9",
                side="BUY",
                trade_type="MARGIN",
                quantity="1000",
                unit_price="100",
                gross_amount="100000",
                commission="100",
                net_settlement="40100",
                external_trade_id="B1",
            ),
            _add_row(
                trade_date="2024-09-01",
                symbol="X9",
                side="BUY",
                trade_type="MARGIN",
                quantity="1000",
                unit_price="100",
                gross_amount="100000",
                commission="100",
                net_settlement="60100",
                external_trade_id="B2",
            ),
            _add_row(
                trade_date="2024-09-02",
                symbol="X9",
                side="SELL",
                trade_type="MARGIN",
                quantity="1000",
                unit_price="105",
                gross_amount="105000",
                commission="50",
                tax="100",
                net_settlement="64850",
                external_trade_id="S2",
            ),
            _add_row(
                trade_date="2024-09-02",
                symbol="X9",
                side="SELL",
                trade_type="MARGIN",
                quantity="1000",
                unit_price="110",
                gross_amount="110000",
                commission="100",
                tax="100",
                net_settlement="49800",
                external_trade_id="S1",
            ),
        ],
    )
    run, result = match_fifo_for_account(session, acct)
    session.commit()
    assert result.blocking is False
    assert run.status == "completed"
    _r, proj = project_margin_finance_for_account(session, acct)
    assert proj.valid is True


def test_explicit_sequence_not_overridden(tmp_path, monkeypatch) -> None:
    """明確 seq 導致錯配時不推定覆寫；維持 blocking（財務或 no_ambiguity 失敗路徑）。"""
    session = _session(tmp_path, monkeypatch)
    acct = _import_rows(
        session,
        tmp_path,
        [
            _add_row(
                trade_date="2024-06-10",
                trade_time="09:00:00",
                symbol="2345",
                side="BUY",
                trade_type="MARGIN",
                quantity="1000",
                unit_price="100",
                gross_amount="100000",
                commission="100",
                net_settlement="40100",
                external_trade_id="B1",
            ),
            _add_row(
                trade_date="2024-06-10",
                trade_time="10:00:00",
                symbol="2345",
                side="BUY",
                trade_type="MARGIN",
                quantity="1000",
                unit_price="100",
                gross_amount="100000",
                commission="100",
                net_settlement="60100",
                external_trade_id="B2",
            ),
            _add_row(
                trade_date="2024-06-10",
                trade_time="09:30:00",
                symbol="2345",
                side="SELL",
                trade_type="MARGIN",
                quantity="1000",
                unit_price="105",
                gross_amount="105000",
                commission="50",
                tax="100",
                net_settlement="64850",
                external_trade_id="S2",
            ),
            _add_row(
                trade_date="2024-06-10",
                trade_time="11:00:00",
                symbol="2345",
                side="SELL",
                trade_type="MARGIN",
                quantity="1000",
                unit_price="110",
                gross_amount="110000",
                commission="100",
                tax="100",
                net_settlement="49800",
                external_trade_id="S1",
            ),
        ],
    )
    # 有 time → 全部固定；錯 time 序使財務失敗 → no_ambiguity，Run 可能 completed 但投影失敗
    run, _result = match_fifo_for_account(session, acct)
    session.commit()
    cfg = json.loads(run.config_json)["fr16_margin_same_day_order"]
    assert cfg["applied_virtual_orders"] is False
    for t in session.scalars(select(TradeRow).where(TradeRow.account_id == acct)):
        assert t.trade_time is not None
    _r, proj = project_margin_finance_for_account(session, acct)
    # 明確序錯配：若 Run completed，投影應 blocking；不得宣稱 FR-16 覆寫成功
    if run.status in {"completed", "completed_with_warnings"}:
        assert proj.valid is False


def test_repeat_match_fingerprint_stable(tmp_path, monkeypatch) -> None:
    session = _session(tmp_path, monkeypatch)
    acct = _import_rows(
        session,
        tmp_path,
        [
            _add_row(
                trade_type="MARGIN",
                symbol="2345",
                side="BUY",
                quantity="1000",
                unit_price="100",
                gross_amount="100000",
                commission="100",
                net_settlement="40100",
            ),
        ],
    )
    run1, _ = match_fifo_for_account(session, acct)
    session.commit()
    fp1 = run1.input_fingerprint
    fp_recompute = compute_account_input_fingerprint(session, acct)
    assert fp1 == fp_recompute
    run2, _ = match_fifo_for_account(session, acct)
    session.commit()
    assert run2.input_fingerprint == fp1


def test_legacy_run_without_fr16_extra_is_stale(tmp_path, monkeypatch) -> None:
    session = _session(tmp_path, monkeypatch)
    acct = _import_rows(
        session,
        tmp_path,
        [
            _add_row(
                trade_type="MARGIN",
                symbol="2345",
                side="BUY",
                quantity="1000",
                unit_price="100",
                gross_amount="100000",
                commission="100",
                net_settlement="40100",
            ),
        ],
    )
    import uuid
    from datetime import UTC, datetime

    from backend.services.fifo_matcher import input_fingerprint
    from backend.services.margin_finance_service import _load_fingerprint_inputs

    inputs, lots = _load_fingerprint_inputs(session, acct)
    old_fp = input_fingerprint(inputs, lots)  # 無 FR-16 extra
    old_id = str(uuid.uuid4())
    from backend.config import ALGORITHM_VERSION

    session.add(
        AllocationRun(
            id=old_id,
            algorithm_version=ALGORITHM_VERSION,
            input_fingerprint=old_fp,
            started_at_utc=datetime.now(UTC),
            finished_at_utc=datetime.now(UTC),
            status="completed",
            config_json="{}",
            account_id=acct,
        )
    )
    session.commit()
    old = session.get(AllocationRun, old_id)
    assert old is not None
    bad = assert_run_usable_for_margin_finance(session, old, acct)
    assert bad is not None
    assert bad.issue_code == "MARGIN_RUN_STALE_FINGERPRINT"


def test_cash_and_margin_isolation_same_account(tmp_path, monkeypatch) -> None:
    session = _session(tmp_path, monkeypatch)
    acct = _import_rows(
        session,
        tmp_path,
        [
            _add_row(
                trade_date="2024-01-01",
                symbol="0050",
                side="BUY",
                trade_type="CASH",
                quantity="1000",
                unit_price="100",
                gross_amount="100000",
                commission="20",
                net_settlement="100020",
            ),
            _add_row(
                trade_date="2024-01-10",
                symbol="0050",
                side="SELL",
                trade_type="CASH",
                quantity="1000",
                unit_price="110",
                gross_amount="110000",
                commission="20",
                tax="100",
                net_settlement="109880",
            ),
            _add_row(
                trade_date="2024-06-10",
                symbol="2345",
                side="BUY",
                trade_type="MARGIN",
                quantity="1000",
                unit_price="100",
                gross_amount="100000",
                commission="100",
                net_settlement="40100",
                external_trade_id="B1",
            ),
            _add_row(
                trade_date="2024-06-10",
                symbol="2345",
                side="BUY",
                trade_type="MARGIN",
                quantity="1000",
                unit_price="100",
                gross_amount="100000",
                commission="100",
                net_settlement="60100",
                external_trade_id="B2",
            ),
            _add_row(
                trade_date="2024-06-10",
                symbol="2345",
                side="SELL",
                trade_type="MARGIN",
                quantity="1000",
                unit_price="105",
                gross_amount="105000",
                commission="50",
                tax="100",
                net_settlement="64850",
                external_trade_id="S2",
            ),
            _add_row(
                trade_date="2024-06-10",
                symbol="2345",
                side="SELL",
                trade_type="MARGIN",
                quantity="1000",
                unit_price="110",
                gross_amount="110000",
                commission="100",
                tax="100",
                net_settlement="49800",
                external_trade_id="S1",
            ),
        ],
    )
    run, result = match_fifo_for_account(session, acct)
    session.commit()
    assert result.blocking is False
    allocs = list(
        session.scalars(select(FifoAllocation).where(FifoAllocation.run_id == run.id))
    )
    trades = {t.id: t for t in session.scalars(select(TradeRow).where(TradeRow.account_id == acct))}
    for a in allocs:
        buy = trades.get(a.buy_trade_id) if a.buy_trade_id else None
        sell = trades[a.sell_trade_id]
        if buy is not None:
            assert buy.trade_type == sell.trade_type


def test_report_guard_no_regression_buy_only_margin(tmp_path, monkeypatch) -> None:
    session = _session(tmp_path, monkeypatch)
    acct = _import_rows(
        session,
        tmp_path,
        [
            _add_row(trade_type="CASH", symbol="0050"),
            _add_row(
                trade_type="MARGIN",
                symbol="2345",
                commission="100",
                net_settlement="40100",
                gross_amount="100000",
                unit_price="100",
            ),
        ],
    )
    match_fifo_for_account(session, acct)
    session.commit()
    assert_margin_finance_reports_allowed(session, acct)
    xlsx, _, _ = generate_detail_report(
        session, acct, tmp_path / "out", allow_partial=True
    )
    assert xlsx.exists()


def test_allow_partial_cannot_bypass_fr16_ambiguous(tmp_path, monkeypatch) -> None:
    session = _session(tmp_path, monkeypatch)
    acct = _import_rows(
        session,
        tmp_path,
        [
            _add_row(
                trade_date="2024-06-10",
                symbol="2345",
                side="BUY",
                trade_type="MARGIN",
                quantity="1000",
                unit_price="100",
                gross_amount="100000",
                commission="100",
                net_settlement="40100",
                external_trade_id="Ba",
            ),
            _add_row(
                trade_date="2024-06-10",
                symbol="2345",
                side="BUY",
                trade_type="MARGIN",
                quantity="1000",
                unit_price="100",
                gross_amount="100000",
                commission="100",
                net_settlement="40100",
                external_trade_id="Bb",
            ),
            _add_row(
                trade_date="2024-06-10",
                symbol="2345",
                side="SELL",
                trade_type="MARGIN",
                quantity="1000",
                unit_price="110",
                gross_amount="110000",
                commission="100",
                tax="100",
                net_settlement="49800",
                external_trade_id="Sa",
            ),
            _add_row(
                trade_date="2024-06-10",
                symbol="2345",
                side="SELL",
                trade_type="MARGIN",
                quantity="1000",
                unit_price="110",
                gross_amount="110000",
                commission="100",
                tax="100",
                net_settlement="49800",
                external_trade_id="Sb",
            ),
        ],
    )
    match_fifo_for_account(session, acct)
    session.commit()
    with pytest.raises(TradingReportError):
        generate_detail_report(session, acct, tmp_path / "out", allow_partial=True)
