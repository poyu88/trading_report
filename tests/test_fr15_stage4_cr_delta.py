"""FR-15 Stage 4 ChatGPT CR Delta：CR-B01 非互動 JSON 契約＋Schema CLI 閘。"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from backend.config import PROJECT_ROOT
from backend.db.schema_compat import TW_SCHEMA_INCOMPATIBLE
from backend.services.workflow_stage2_service import (
    FifoMatchAccountResult,
    format_fifo_match_account_line,
)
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


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    h.update(path.read_bytes())
    return h.hexdigest()


def test_match_fifo_stdout_is_pure_json_loads(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """CR-B01：非互動 match fifo stdout 必須可直接 json.loads（不得夾中文）。"""
    monkeypatch.setenv("TRADING_SOURCE_ARCHIVE_DIR", str(tmp_path / "arch"))
    db = tmp_path / "uat" / "match_json.db"
    db.parent.mkdir(parents=True)
    rows = [
        *_conserved_margin_pair(symbol="M001"),
        _add_row(
            trade_type="CASH",
            side="BUY",
            trade_date="2024-01-02",
            symbol="C001",
            name="現股",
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
            name="現股",
            quantity="1000",
            unit_price="110",
            gross_amount="110000",
            commission="20",
            tax="110",
            interest="0",
            net_settlement="109870",
        ),
    ]
    csv_path = tmp_path / "mix.csv"
    _write_standard_csv(csv_path, rows)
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
    assert set(payload) >= {
        "run_id",
        "status",
        "allocations",
        "issues",
        "blocking",
        "margin_excluded_count",
        "unsold_lots",
    }
    assert payload["status"] == "completed"
    assert payload["margin_excluded_count"] == 0
    assert payload["blocking"] is False
    # 中文說明不得污染 stdout
    assert "說明" not in fifo.stdout
    assert "融資" not in fifo.stdout
    # 有 MARGIN 時可於 stderr 說明實際納入（非 stdout）
    assert "融資" in (fifo.stderr or "") and "納入" in (fifo.stderr or "")


def test_match_fifo_no_margin_does_not_claim_margin_matched(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """無 MARGIN 交易時，不得誤稱已完成融資配對。"""
    monkeypatch.setenv("TRADING_SOURCE_ARCHIVE_DIR", str(tmp_path / "arch"))
    db = tmp_path / "uat" / "cash_only.db"
    db.parent.mkdir(parents=True)
    rows = [
        _add_row(
            trade_type="CASH",
            side="BUY",
            trade_date="2024-01-02",
            symbol="C001",
            name="現股",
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
            name="現股",
            quantity="1000",
            unit_price="110",
            gross_amount="110000",
            commission="20",
            tax="110",
            interest="0",
            net_settlement="109870",
        ),
    ]
    csv_path = tmp_path / "cash.csv"
    _write_standard_csv(csv_path, rows)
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
    assert payload["margin_excluded_count"] == 0
    combined = (fifo.stdout or "") + (fifo.stderr or "")
    assert "已納入" not in combined
    assert "融資（MARGIN）已納入" not in combined


def test_format_fifo_line_omits_exclusion_when_zero() -> None:
    row = FifoMatchAccountResult(
        account_id="a1",
        broker_name="測券",
        account_label="default",
        outcome="success",
        run_id="r1",
        run_status="completed",
        blocking=False,
        issue_count=0,
        margin_excluded_count=0,
        error=None,
    )
    line = format_fifo_match_account_line(row)
    assert "歷史Stage1融資排除" not in line
    assert "融資排除" not in line


def test_cli_old_schema_rejected_at_import_and_match_without_mutate(
    tmp_path: Path,
) -> None:
    """舊 Schema 於實際 CLI 入口拒絕；DB 位元組不變。"""
    db = tmp_path / "old_cli.db"
    con = sqlite3.connect(db)
    con.execute(
        "CREATE TABLE trades ("
        "id TEXT PRIMARY KEY, "
        "trade_type TEXT NOT NULL CHECK (trade_type IN ('CASH','DAY_TRADE'))"
        ")"
    )
    con.execute("CREATE TABLE accounts (id TEXT PRIMARY KEY, account_label TEXT)")
    con.execute(
        "INSERT INTO accounts (id, account_label) VALUES ('a1', 'default')"
    )
    con.commit()
    con.close()
    before = _sha256(db)

    csv_path = tmp_path / "x.csv"
    _write_standard_csv(csv_path, _conserved_margin_pair())

    apply = _run_cli(
        db,
        "import",
        "apply",
        "--file",
        str(csv_path),
        "--broker",
        "TEST_BROKER",
        "--account",
        "default",
        "--profile",
        "standard_trade_csv_v1",
        check=False,
    )
    assert apply.returncode != 0
    err = (apply.stderr or "") + (apply.stdout or "")
    assert TW_SCHEMA_INCOMPATIBLE in err or "不相容" in err

    match = _run_cli(db, "match", "fifo", "--account", "default", check=False)
    assert match.returncode != 0
    err2 = (match.stderr or "") + (match.stdout or "")
    assert TW_SCHEMA_INCOMPATIBLE in err2 or "不相容" in err2

    assert _sha256(db) == before
    con2 = sqlite3.connect(db)
    sql = con2.execute(
        "select sql from sqlite_master where type='table' and name='trades'"
    ).fetchone()[0]
    con2.close()
    assert "MARGIN" not in sql
