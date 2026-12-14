"""複委託正式 CLI 入口與 TW／CB 路徑隔離（合成測資；不寫入真實正式庫）。

SOURCE: SYNTHETIC_CONTRACT
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from backend.cli import _run_workflow_menu, main
from backend.config import DEFAULT_DB_PATH
from backend.services.batch_workflow_service import set_production_cli_mode
from tests.fr14_cb_fixtures import make_row, write_cb_xlsx


def _patch_cb_formal(monkeypatch: pytest.MonkeyPatch, formal: Path) -> None:
    """將正式複委託路徑指到合成根（``formal`` 須為 ``<root>/data/complex_brokerage.db``）。"""
    root = formal.parent.parent
    monkeypatch.setenv("TRADING_REPORT_PRIVATE_ROOT", str(root.resolve()))
    monkeypatch.setattr("backend.complex_brokerage.config.DEFAULT_CB_DB_PATH", formal)


def _buy_sell_rows() -> list:
    return [
        make_row(
            trade_date="20210301",
            market="NVDA.US",
            name="NVIDIA",
            side="B",
            qty="10",
            avg="100",
            currency="USD",
            fees={"手續費": "1"},
        ),
        make_row(
            trade_date="20210315",
            market="NVDA.US",
            name="NVIDIA",
            side="S",
            qty="10",
            avg="110",
            currency="USD",
            fees={"手續費": "1"},
        ),
    ]


def _table_count(db_path: Path, table: str) -> int:
    con = sqlite3.connect(f"file:{db_path.resolve().as_posix()}?mode=ro", uri=True)
    try:
        return int(con.execute(f"select count(*) from {table}").fetchone()[0])
    finally:
        con.close()


def test_production_cb_init_creates_empty_schema_on_monkeypatched_formal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    formal = tmp_path / "data" / "complex_brokerage.db"
    formal.parent.mkdir(parents=True)
    _patch_cb_formal(monkeypatch, formal)
    tw_before = DEFAULT_DB_PATH.stat().st_mtime_ns if DEFAULT_DB_PATH.exists() else None
    code = main(["--production", "cb", "db", "init"])
    assert code == 0
    assert formal.exists()
    con = sqlite3.connect(f"file:{formal.resolve().as_posix()}?mode=ro", uri=True)
    try:
        integrity = con.execute("pragma integrity_check").fetchone()[0]
        version = con.execute("select version_num from alembic_version").fetchone()[0]
        tables = {
            row[0]
            for row in con.execute("select name from sqlite_master where type='table'")
        }
    finally:
        con.close()
    assert integrity == "ok"
    assert version == "d2e3f4a5b6c7"
    assert "cb_trades" in tables
    for table in (
        "brokers",
        "accounts",
        "import_batches",
        "raw_rows",
        "cb_trades",
        "allocation_runs",
        "fifo_allocations",
        "reconciliation_issues",
    ):
        assert _table_count(formal, table) == 0
    tw_after = DEFAULT_DB_PATH.stat().st_mtime_ns if DEFAULT_DB_PATH.exists() else None
    assert tw_after == tw_before
    assert not (tmp_path / "data" / "trading.db").exists()


def test_production_cb_rejects_non_formal_cb_db(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    formal = tmp_path / "data" / "complex_brokerage.db"
    formal.parent.mkdir(parents=True)
    iso = tmp_path / "uat" / "complex_brokerage" / "cb_iso.db"
    iso.parent.mkdir(parents=True)
    _patch_cb_formal(monkeypatch, formal)
    code = main(["--production", "cb", "--cb-db", str(iso), "db", "init"])
    assert code != 0
    assert not iso.exists()
    assert not formal.exists()


def test_dev_cb_init_still_rejects_formal_cb_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    formal = tmp_path / "data" / "complex_brokerage.db"
    formal.parent.mkdir(parents=True)
    _patch_cb_formal(monkeypatch, formal)
    code = main(["cb", "--cb-db", str(formal), "db", "init"])
    assert code != 0
    assert not formal.exists()


def test_production_cb_rejects_tw_formal_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    formal_cb = tmp_path / "data" / "complex_brokerage.db"
    formal_cb.parent.mkdir(parents=True)
    formal_tw = tmp_path / "data" / "trading.db"
    _patch_cb_formal(monkeypatch, formal_cb)
    monkeypatch.setattr("backend.config.DEFAULT_DB_PATH", formal_tw)
    monkeypatch.setattr("backend.complex_brokerage.config.DEFAULT_DB_PATH", formal_tw)
    code = main(["--production", "cb", "--cb-db", str(formal_tw), "db", "init"])
    assert code != 0
    assert not formal_tw.exists()
    assert not formal_cb.exists()


def test_tw_production_init_still_rejects_cb_formal_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    formal_cb = tmp_path / "data" / "complex_brokerage.db"
    formal_cb.parent.mkdir(parents=True)
    formal_tw = tmp_path / "data" / "trading.db"
    _patch_cb_formal(monkeypatch, formal_cb)
    monkeypatch.setattr("backend.config.DEFAULT_DB_PATH", formal_tw)
    monkeypatch.setattr("backend.services.batch_workflow_service.DEFAULT_DB_PATH", formal_tw)
    code = main(["--production", "--db", str(formal_cb), "db", "init"])
    assert code != 0
    assert not formal_cb.exists()


def test_production_cb_import_fifo_and_report_on_monkeypatched_formal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    formal = tmp_path / "data" / "complex_brokerage.db"
    formal.parent.mkdir(parents=True)
    _patch_cb_formal(monkeypatch, formal)
    monkeypatch.setenv("COMPLEX_BROKERAGE_SOURCE_ARCHIVE_DIR", str(tmp_path / "cb_archive"))
    tw_before = DEFAULT_DB_PATH.stat().st_mtime_ns if DEFAULT_DB_PATH.exists() else None
    assert main(["--production", "cb", "db", "init"]) == 0
    xlsx = write_cb_xlsx(tmp_path / "synth_cb.xlsx", _buy_sell_rows())
    assert (
        main(
            [
                "--production",
                "cb",
                "import",
                "apply",
                "--file",
                str(xlsx),
                "--broker",
                "永豐複委託",
                "--account",
                "default",
            ]
        )
        == 0
    )
    assert _table_count(formal, "cb_trades") == 2
    assert (
        main(
            [
                "--production",
                "cb",
                "match",
                "fifo",
                "--broker",
                "永豐複委託",
                "--account",
                "default",
            ]
        )
        == 0
    )
    assert _table_count(formal, "fifo_allocations") >= 1
    out = tmp_path / "cb_out"
    assert (
        main(
            [
                "--production",
                "cb",
                "report",
                "annual",
                "--year",
                "2021",
                "--broker",
                "永豐複委託",
                "--account",
                "default",
                "--output-dir",
                str(out),
            ]
        )
        == 0
    )
    assert any(out.glob("*.xlsx"))
    tw_after = DEFAULT_DB_PATH.stat().st_mtime_ns if DEFAULT_DB_PATH.exists() else None
    assert tw_after == tw_before


def test_production_menu_routes_tw_and_cb(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []
    monkeypatch.setattr(
        "backend.cli._run_tw_workflow_menu", lambda _path: calls.append("tw") or 1
    )
    monkeypatch.setattr(
        "backend.cli._run_cb_workflow_menu", lambda: calls.append("cb")
    )
    monkeypatch.setattr("backend.cli.clear_terminal_if_tty", lambda: None)
    monkeypatch.setattr("backend.cli._tw_wait_return", lambda *_a, **_k: None)
    answers = iter(["1", "2", "0"])
    monkeypatch.setattr("builtins.input", lambda *_a, **_k: next(answers))
    set_production_cli_mode(True)
    try:
        code = _run_workflow_menu(Path("unused-formal-menu.db"))
    finally:
        set_production_cli_mode(False)
    assert code == 0
    assert calls == ["tw", "cb"]
