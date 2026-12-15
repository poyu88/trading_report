"""FR-16 Stage 3：CLI／選單呈現與報表閘（合成測資）。"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import select

from backend.config import PROJECT_ROOT
from backend.db.models import TradeRow
from backend.db.session import init_db, make_session_factory
from backend.domain.exceptions import TradingReportError
from backend.domain.models import ReconciliationIssue
from backend.services.allocation_service import match_fifo_for_account
from backend.services.annual_report_service import generate_annual_detail_report
from backend.services.import_service import apply_import
from backend.services.margin_finance_service import assert_run_usable_for_margin_finance
from backend.services.margin_same_day_order import (
    ISSUE_MARGIN_SAME_DAY_ORDER_AMBIGUOUS,
    ISSUE_MARGIN_SAME_DAY_ORDER_SEARCH_LIMIT,
    ISSUE_MARGIN_SAME_DAY_ORDER_UNRESOLVED,
)
from backend.services.margin_same_day_order_presentation import (
    format_fr16_blocking_diagnosis,
    format_fr16_stderr_messages,
    parse_fr16_config,
    summarize_fr16_json_fields,
)
from backend.services.report_service import generate_detail_report
from backend.services.stock_report_service import build_stock_report
from backend.services.workflow_stage2_service import (
    FifoMatchAccountResult,
    format_fifo_match_account_line,
    format_fifo_match_fr16_followup_blocks,
)
from tests.test_standard_trade_export_import import _add_row, _write_standard_csv


def _run_cli(db: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "backend.cli", "--db", str(db), *args],
        cwd=str(PROJECT_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )


def _session(tmp_path, monkeypatch):
    monkeypatch.setenv("TRADING_SOURCE_ARCHIVE_DIR", str(tmp_path / "arch"))
    engine = init_db(tmp_path / "fr16_s3.db")
    return make_session_factory(engine)()


def _import(session, tmp_path, rows, name="t.csv"):
    path = _write_standard_csv(tmp_path / name, rows)
    r = apply_import(session, path, "TEST_BROKER", "TEST_ACCT", "standard_trade_csv_v1")
    session.commit()
    assert r.error_count == 0
    return session.scalar(select(TradeRow.account_id))


def _ambiguous_rows() -> list[dict[str, str]]:
    return [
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
    ]


def test_diagnosis_texts_cover_three_codes_and_forbid_sql() -> None:
    for code in (
        ISSUE_MARGIN_SAME_DAY_ORDER_AMBIGUOUS,
        ISSUE_MARGIN_SAME_DAY_ORDER_UNRESOLVED,
        ISSUE_MARGIN_SAME_DAY_ORDER_SEARCH_LIMIT,
    ):
        text = format_fr16_blocking_diagnosis(
            issue_code=code,
            detail={
                "symbol": "2345",
                "currency": "TWD",
                "candidates_evaluated": 4,
                "candidates_planned": 4,
                "valid_economic_solutions": 2,
            },
        )
        assert "2345" in text
        assert code in text
        assert "SQL" in text
        assert "請勿" in text
        assert "真實成交" in text or "虛擬排序" in text


def test_cli_ambiguous_stderr_diagnosis_stdout_json(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TRADING_SOURCE_ARCHIVE_DIR", str(tmp_path / "arch"))
    db = tmp_path / "uat" / "amb.db"
    db.parent.mkdir(parents=True)
    csv_path = _write_standard_csv(tmp_path / "a.csv", _ambiguous_rows())
    assert _run_cli(db, "db", "init").returncode == 0
    assert (
        _run_cli(
            db,
            "import",
            "apply",
            "--file",
            str(csv_path),
            "--broker",
            "TEST_BROKER",
            "--account",
            "TEST_ACCT",
            "--profile",
            "standard_trade_csv_v1",
        ).returncode
        == 0
    )
    fifo = _run_cli(db, "match", "fifo", "--account", "TEST_ACCT")
    assert fifo.returncode == 0
    payload = json.loads(fifo.stdout)
    assert "說明" not in fifo.stdout
    assert payload["blocking"] is True
    assert ISSUE_MARGIN_SAME_DAY_ORDER_AMBIGUOUS in payload["fr16_issue_codes"]
    assert ISSUE_MARGIN_SAME_DAY_ORDER_AMBIGUOUS in (fifo.stderr or "")
    assert "多組" in (fifo.stderr or "") or "有效經濟解" in (fifo.stderr or "")
    assert "SQL" in (fifo.stderr or "")


def test_cli_unique_success_stderr_has_disclaimer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TRADING_SOURCE_ARCHIVE_DIR", str(tmp_path / "arch"))
    db = tmp_path / "uat" / "uniq.db"
    db.parent.mkdir(parents=True)
    rows = [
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
    ]
    csv_path = _write_standard_csv(tmp_path / "u.csv", rows)
    assert _run_cli(db, "db", "init").returncode == 0
    assert (
        _run_cli(
            db,
            "import",
            "apply",
            "--file",
            str(csv_path),
            "--broker",
            "TEST_BROKER",
            "--account",
            "TEST_ACCT",
            "--profile",
            "standard_trade_csv_v1",
        ).returncode
        == 0
    )
    fifo = _run_cli(db, "match", "fifo", "--account", "TEST_ACCT")
    assert fifo.returncode == 0
    payload = json.loads(fifo.stdout)
    assert payload["blocking"] is False
    assert payload["fr16_order_status"] == "unique_applied"
    assert "推定" in (fifo.stderr or "")
    assert "真實成交" in (fifo.stderr or "") or "證實" in (fifo.stderr or "")


def test_menu_line_and_followup_blocks() -> None:
    row = FifoMatchAccountResult(
        account_id="a",
        broker_name="測券",
        account_label="主戶",
        outcome="completed_with_issues",
        run_id="r",
        run_status="completed_with_issues",
        blocking=True,
        issue_count=1,
        margin_excluded_count=0,
        error=None,
        fr16_issue_codes=(ISSUE_MARGIN_SAME_DAY_ORDER_AMBIGUOUS,),
        fr16_diagnosis_lines=(
            format_fr16_blocking_diagnosis(
                issue_code=ISSUE_MARGIN_SAME_DAY_ORDER_AMBIGUOUS,
                detail={"symbol": "2345"},
            ),
        ),
        fr16_success_lines=(),
    )
    line = format_fifo_match_account_line(row)
    assert ISSUE_MARGIN_SAME_DAY_ORDER_AMBIGUOUS in line
    blocks = format_fifo_match_fr16_followup_blocks([row])
    assert any("2345" in b for b in blocks)


def test_unresolved_and_search_limit_stderr_diagnosis(
    tmp_path, monkeypatch
) -> None:
    session = _session(tmp_path, monkeypatch)
    unresolved_acct = _import(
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
        name="unr.csv",
    )
    run_u, result_u = match_fifo_for_account(session, unresolved_acct)
    session.commit()
    msgs_u = format_fr16_stderr_messages(
        fr16_config=parse_fr16_config(run_u.config_json),
        issues=result_u.issues,
        margin_trade_count=3,
        margin_excluded_count=0,
    )
    assert any(ISSUE_MARGIN_SAME_DAY_ORDER_UNRESOLVED in m for m in msgs_u)
    assert any("找不到" in m or "符合" in m for m in msgs_u)
    assert any("SQL" in m for m in msgs_u)

    session2 = _session(tmp_path / "sl", monkeypatch)
    rows = [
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
        for i in range(1, 10)
    ]
    limit_acct = _import(session2, tmp_path / "sl", rows, name="sl.csv")
    run_l, result_l = match_fifo_for_account(session2, limit_acct)
    session2.commit()
    msgs_l = format_fr16_stderr_messages(
        fr16_config=parse_fr16_config(run_l.config_json),
        issues=result_l.issues,
        margin_trade_count=9,
        margin_excluded_count=0,
    )
    assert any(ISSUE_MARGIN_SAME_DAY_ORDER_SEARCH_LIMIT in m for m in msgs_l)
    assert any("搜尋上限" in m for m in msgs_l)


def test_reports_reject_fr16_blocking_run(tmp_path, monkeypatch) -> None:
    session = _session(tmp_path, monkeypatch)
    acct = _import(session, tmp_path, _ambiguous_rows())
    run, result = match_fifo_for_account(session, acct)
    session.commit()
    assert result.blocking is True
    assert run.status == "completed_with_issues"
    bad = assert_run_usable_for_margin_finance(session, run, acct)
    assert bad is not None
    assert bad.issue_code == "MARGIN_RUN_STATUS_NOT_USABLE"
    with pytest.raises(TradingReportError):
        generate_detail_report(session, acct, tmp_path / "out", allow_partial=True)
    with pytest.raises(TradingReportError):
        generate_annual_detail_report(
            session,
            report_year=2024,
            output_dir=tmp_path / "ann",
            account_labels=["TEST_ACCT"],
            allow_partial=True,
        )
    with pytest.raises(TradingReportError):
        build_stock_report(
            session,
            symbols=["2345"],
            allow_partial=True,
        )


def test_cash_only_no_fr16_noise_in_stderr(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TRADING_SOURCE_ARCHIVE_DIR", str(tmp_path / "arch"))
    db = tmp_path / "uat" / "cash.db"
    db.parent.mkdir(parents=True)
    rows = [
        _add_row(trade_type="CASH", symbol="0050", side="BUY"),
        _add_row(
            trade_type="CASH",
            symbol="0050",
            side="SELL",
            trade_date="2024-02-01",
            quantity="1000",
            unit_price="130",
            gross_amount="130000",
            commission="20",
            tax="130",
            net_settlement="129850",
        ),
    ]
    csv_path = _write_standard_csv(tmp_path / "c.csv", rows)
    assert _run_cli(db, "db", "init").returncode == 0
    assert (
        _run_cli(
            db,
            "import",
            "apply",
            "--file",
            str(csv_path),
            "--broker",
            "TEST_BROKER",
            "--account",
            "TEST_ACCT",
            "--profile",
            "standard_trade_csv_v1",
        ).returncode
        == 0
    )
    fifo = _run_cli(db, "match", "fifo", "--account", "TEST_ACCT")
    assert fifo.returncode == 0
    payload = json.loads(fifo.stdout)
    assert payload["fr16_order_status"] == "none"
    assert "融資同日" not in (fifo.stderr or "")
    assert "推定" not in (fifo.stderr or "")


def test_summarize_json_fields_machine_readable() -> None:
    issue = ReconciliationIssue(
        issue_code=ISSUE_MARGIN_SAME_DAY_ORDER_UNRESOLVED,
        severity="blocking",
        detail={"symbol": "X"},
    )
    fields = summarize_fr16_json_fields(fr16_config=None, issues=[issue])
    assert fields["fr16_issue_codes"] == [ISSUE_MARGIN_SAME_DAY_ORDER_UNRESOLVED]
    msgs = format_fr16_stderr_messages(
        fr16_config=None,
        issues=[issue],
        margin_trade_count=2,
        margin_excluded_count=0,
    )
    assert msgs and "SQL" in msgs[0]
