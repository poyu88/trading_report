"""FR-15 Stage 4：CLI 整合／端到端（合成測資；不含私人樣本）。"""

from __future__ import annotations

import json
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest
from openpyxl import load_workbook

from backend.config import PROJECT_ROOT
from backend.db.repositories import find_account_by_label
from backend.db.schema_compat import (
    TW_SCHEMA_INCOMPATIBLE,
    assert_tw_db_schema_compatible,
)
from backend.db.session import create_db_engine, init_db, make_session_factory
from backend.domain.exceptions import TradingReportError
from backend.services.allocation_service import match_fifo_for_account
from backend.services.import_service import apply_import
from backend.services.workflow_ux import format_trade_type_counts_line, label_trade_type
from tests.test_fr15_stage3_margin_excel_reports import _conserved_margin_pair
from tests.test_standard_trade_export_import import _add_row, _write_standard_csv


def _run_cli(db: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    cmd = [sys.executable, "-m", "backend.cli", "--db", str(db), *args]
    return subprocess.run(
        cmd,
        cwd=str(PROJECT_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=check,
    )


def _first_json_object(text: str) -> dict:
    start = text.find("{")
    end = text.rfind("}")
    assert start >= 0 and end > start, text
    return json.loads(text[start : end + 1])


def test_preview_summary_shows_zh_trade_type_labels() -> None:
    """非互動 Preview 摘要須完整顯示現股／現沖／融資分類。"""
    line = format_trade_type_counts_line({"CASH": 24, "MARGIN": 5})
    assert label_trade_type("CASH") in line
    assert label_trade_type("DAY_TRADE") in line
    assert label_trade_type("MARGIN") in line
    assert "24" in line
    assert "0" in line
    assert "5" in line
    assert "CASH" not in line
    assert "MARGIN" not in line


def test_schema_compat_rejects_pre_margin_db(tmp_path: Path) -> None:
    """既有 DB 若 trades CHECK 不含 MARGIN，須明確提示且不擅自 Migration。"""
    db = tmp_path / "old.db"
    con = sqlite3.connect(db)
    con.execute(
        "CREATE TABLE trades ("
        "id TEXT PRIMARY KEY, "
        "trade_type TEXT NOT NULL CHECK (trade_type IN ('CASH','DAY_TRADE'))"
        ")"
    )
    con.commit()
    con.close()
    with pytest.raises(TradingReportError) as exc:
        assert_tw_db_schema_compatible(db)
    msg = str(exc.value)
    assert TW_SCHEMA_INCOMPATIBLE in msg
    assert "MARGIN" in msg or "融資" in msg
    con2 = sqlite3.connect(db)
    sql = con2.execute(
        "select sql from sqlite_master where type='table' and name='trades'"
    ).fetchone()[0]
    con2.close()
    assert "MARGIN" not in sql


def test_schema_compat_accepts_margin_db(tmp_path: Path) -> None:
    db = tmp_path / "ok.db"
    r = _run_cli(db, "db", "init")
    assert r.returncode == 0
    assert_tw_db_schema_compatible(db)


def test_cli_e2e_cash_day_trade_margin_reports(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """合成 CLI：init→preview→apply→fifo→detail/annual/stock；重啟後資料保留。"""
    monkeypatch.setenv("TRADING_SOURCE_ARCHIVE_DIR", str(tmp_path / "arch"))
    db = tmp_path / "uat" / "fr15_s4" / "e2e.db"
    db.parent.mkdir(parents=True, exist_ok=True)
    out = tmp_path / "output" / "uat_fr15_s4"
    out.mkdir(parents=True, exist_ok=True)

    rows = [
        _add_row(
            trade_type="CASH",
            side="BUY",
            trade_date="2024-01-02",
            symbol="C001",
            name="合成現股",
            quantity="1000",
            unit_price="100",
            gross_amount="100000",
            commission="20",
            tax="0",
            interest="0",
            net_settlement="-100020",
        ),
        _add_row(
            trade_type="CASH",
            side="SELL",
            trade_date="2024-01-20",
            symbol="C001",
            name="合成現股",
            quantity="1000",
            unit_price="110",
            gross_amount="110000",
            commission="20",
            tax="110",
            interest="0",
            net_settlement="109870",
        ),
        _add_row(
            trade_type="DAY_TRADE",
            side="BUY",
            trade_date="2024-02-10",
            symbol="D001",
            name="合成現沖",
            quantity="1000",
            unit_price="50",
            gross_amount="50000",
            commission="50",
            tax="0",
            interest="0",
            net_settlement="-50050",
        ),
        _add_row(
            trade_type="DAY_TRADE",
            side="SELL",
            trade_date="2024-02-10",
            symbol="D001",
            name="合成現沖",
            quantity="1000",
            unit_price="51",
            gross_amount="51000",
            commission="50",
            tax="25",
            interest="0",
            net_settlement="50925",
        ),
        *_conserved_margin_pair(symbol="M001", buy_date="2024-03-01", sell_date="2024-03-21"),
    ]
    csv_path = tmp_path / "mix.csv"
    _write_standard_csv(csv_path, rows)

    assert _run_cli(db, "db", "init").returncode == 0

    preview = _run_cli(
        db, "import", "preview", "--file", str(csv_path), "--profile", "standard_trade_csv_v1"
    )
    assert preview.returncode == 0
    assert "現股" in preview.stdout
    assert "現沖" in preview.stdout
    assert "融資" in preview.stdout

    apply = _run_cli(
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
    )
    assert apply.returncode == 0
    apply_json = _first_json_object(apply.stdout)
    assert apply_json["trade_count"] == 6
    assert apply_json["error_count"] == 0

    fifo = _run_cli(db, "match", "fifo", "--account", "TEST_ACCT")
    assert fifo.returncode == 0
    fifo_json = _first_json_object(fifo.stdout)
    assert fifo_json["status"] == "completed"
    assert fifo_json["margin_excluded_count"] == 0
    assert fifo_json["blocking"] is False
    assert "融資" in fifo.stdout and "未再排除" in fifo.stdout
    run_id = fifo_json["run_id"]

    detail = _run_cli(
        db,
        "report",
        "detail",
        "--account",
        "TEST_ACCT",
        "--output-dir",
        str(out),
        check=False,
    )
    assert detail.returncode == 0, detail.stderr + detail.stdout
    xlsx = next(out.glob("交易明細_*.xlsx"))
    wb = load_workbook(xlsx, data_only=True)
    ws = wb.active
    headers = [c.value for c in next(ws.iter_rows(min_row=1, max_row=1))]
    body = list(ws.iter_rows(min_row=2, values_only=True))
    assert len(body) >= 3
    e_idx = headers.index("類別")
    labels = {row[e_idx] for row in body if row[e_idx]}
    assert "現股" in labels
    assert "現沖" in labels
    assert "融資" in labels

    annual = _run_cli(
        db,
        "report",
        "annual",
        "--year",
        "2024",
        "--account",
        "TEST_ACCT",
        "--output-dir",
        str(out),
    )
    assert annual.returncode == 0
    assert list(out.glob("年度交易明細_2024_*.xlsx"))

    stock = _run_cli(
        db,
        "report",
        "stock",
        "--symbol",
        "M001",
        "--layout",
        "per_stock",
        "--output-dir",
        str(out),
    )
    assert stock.returncode == 0
    assert list(out.glob("個股交易_M001_*.xlsx"))

    restart = _run_cli(db, "export", "trades", "--output", str(out / "restart.csv"))
    assert restart.returncode == 0
    con = sqlite3.connect(db)
    trades = con.execute("select count(*) from trades").fetchone()[0]
    runs = con.execute(
        "select id, status from allocation_runs where id=?", (run_id,)
    ).fetchone()
    types = dict(con.execute("select trade_type, count(*) from trades group by trade_type"))
    excl = con.execute(
        "select count(*) from reconciliation_issues "
        "where issue_code='MARGIN_EXCLUDED_FROM_FIFO'"
    ).fetchone()[0]
    con.close()
    assert trades == 6
    assert runs is not None and runs[1] == "completed"
    assert types.get("CASH") == 2
    assert types.get("DAY_TRADE") == 2
    assert types.get("MARGIN") == 2
    assert excl == 0


def test_cli_invalid_margin_projection_not_bypassable_by_allow_partial(
    tmp_path: Path,
) -> None:
    """無效融資投影不得以 Allow Partial 繞過（CLI）。"""
    db = tmp_path / "bad.db"
    init_db(db)
    session = make_session_factory(create_db_engine(db))()
    rows = [
        _add_row(
            trade_type="MARGIN",
            side="BUY",
            trade_date="2024-05-01",
            symbol="BAD1",
            name="無效閘",
            quantity="1000",
            unit_price="100",
            gross_amount="100000",
            commission="100",
            tax="0",
            interest="0",
            net_settlement="-40100",
        ),
        _add_row(
            trade_type="MARGIN",
            side="SELL",
            trade_date="2024-05-20",
            symbol="BAD1",
            name="無效閘",
            quantity="1000",
            unit_price="90",
            gross_amount="90000",
            commission="90",
            tax="90",
            interest="200",
            net_settlement="29720",
        ),
    ]
    path = tmp_path / "bad.csv"
    _write_standard_csv(path, rows)
    apply_import(session, path, "TEST_BROKER", "TEST_ACCT", "standard_trade_csv_v1")
    acct = find_account_by_label(session, "TEST_ACCT")
    assert acct is not None
    run, _ = match_fifo_for_account(session, acct.id)
    run.status = "completed_with_issues"
    session.commit()
    session.close()

    out = tmp_path / "out"
    out.mkdir()
    detail = _run_cli(
        db,
        "report",
        "detail",
        "--account",
        "TEST_ACCT",
        "--output-dir",
        str(out),
        "--allow-partial",
        check=False,
    )
    assert detail.returncode != 0
    err = (detail.stderr or "") + (detail.stdout or "")
    assert (
        "Allow Partial" in err
        or "不得" in err
        or "無效" in err
        or "MARGIN" in err
        or "usable" in err.lower()
        or "狀態" in err
    )
