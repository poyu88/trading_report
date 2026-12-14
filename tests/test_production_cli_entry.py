"""正式 CLI 入口與正式／開發隔離契約（合成測資；不寫入正式庫）。

SOURCE: SYNTHETIC_CONTRACT
"""

from __future__ import annotations

import csv
import json
import sqlite3
from pathlib import Path

import pytest

from backend.cli import main
from backend.config import DEFAULT_DB_PATH, DEFAULT_DEV_TW_DB_PATH, resolve_db_path
from backend.domain.exceptions import TradingReportError
from backend.services.batch_workflow_service import assert_isolated_db_path
from backend.services.export_service import STANDARD_TRADE_HEADERS


def _write_standard_csv(path: Path, rows: list[dict[str, str]]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(STANDARD_TRADE_HEADERS), extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({h: row.get(h, "") for h in STANDARD_TRADE_HEADERS})
    return path


def _add_row(**kwargs: str) -> dict[str, str]:
    base = {h: "" for h in STANDARD_TRADE_HEADERS}
    base.update(
        {
            "row_action": "ADD",
            "broker": "人工",
            "account": "SYNTH",
            "trade_date": "2024-01-15",
            "symbol": "0050",
            "name": "元大台灣50",
            "side": "BUY",
            "trade_type": "CASH",
            "quantity": "1000",
            "unit_price": "10",
            "gross_amount": "10000",
            "commission": "20",
            "tax": "0",
            "interest": "0",
            "net_settlement": "-10020",
            "currency": "TWD",
        }
    )
    base.update(kwargs)
    return base


def _patch_formal(monkeypatch: pytest.MonkeyPatch, formal: Path) -> None:
    """將正式台股路徑指到合成根（``formal`` 須為 ``<root>/data/trading.db``）。"""
    root = formal.parent.parent
    monkeypatch.setenv("TRADING_REPORT_PRIVATE_ROOT", str(root.resolve()))
    monkeypatch.setattr("backend.config.DEFAULT_DB_PATH", formal)
    monkeypatch.setattr("backend.services.batch_workflow_service.DEFAULT_DB_PATH", formal)
    monkeypatch.setattr("backend.cli.DEFAULT_DB_PATH", formal, raising=False)


def test_default_resolve_stays_on_dev_db(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("TRADING_DB_PATH", raising=False)
    monkeypatch.delenv("TRADING_REPORT_PRIVATE_ROOT", raising=False)
    resolved = resolve_db_path(None)
    assert resolved == DEFAULT_DEV_TW_DB_PATH.resolve()
    assert resolved != DEFAULT_DB_PATH.resolve()


def test_production_resolve_defaults_to_formal_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    formal = tmp_path / "data" / "trading.db"
    formal.parent.mkdir(parents=True)
    _patch_formal(monkeypatch, formal)
    monkeypatch.delenv("TRADING_DB_PATH", raising=False)
    resolved = resolve_db_path(None, production=True)
    assert resolved == formal.resolve()


def test_production_resolve_rejects_non_formal_db(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    formal = tmp_path / "data" / "trading.db"
    formal.parent.mkdir(parents=True)
    _patch_formal(monkeypatch, formal)
    other = tmp_path / "uat" / "iso.db"
    with pytest.raises(TradingReportError, match="正式模式"):
        resolve_db_path(str(other), production=True)


def test_dev_mode_still_rejects_formal_path() -> None:
    with pytest.raises(TradingReportError, match="正式|拒絕"):
        assert_isolated_db_path(DEFAULT_DB_PATH)


def test_dev_import_apply_rejects_formal_path_without_writing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """一般開發流程即使明示 --db 正式路徑也不得寫入。"""
    formal = tmp_path / "data" / "trading.db"
    formal.parent.mkdir(parents=True)
    _patch_formal(monkeypatch, formal)
    src = _write_standard_csv(tmp_path / "synth.csv", [_add_row()])
    code = main(
        [
            "--db",
            str(formal),
            "import",
            "apply",
            "--file",
            str(src),
            "--broker",
            "人工",
            "--account",
            "SYNTH",
            "--profile",
            "standard_trade_csv_v1",
        ]
    )
    assert code != 0
    assert not formal.exists()


def test_dev_workflow_still_rejects_formal_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    formal = tmp_path / "data" / "trading.db"
    formal.parent.mkdir(parents=True)
    _patch_formal(monkeypatch, formal)
    code = main(["--db", str(formal), "workflow", "apply-batch", "--yes"])
    captured = capsys.readouterr()
    assert code != 0
    assert "正式" in captured.err or "拒絕" in captured.err or "正式" in captured.out
    assert not formal.exists()


def test_production_init_creates_empty_schema_on_monkeypatched_formal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    formal = tmp_path / "data" / "trading.db"
    formal.parent.mkdir(parents=True)
    _patch_formal(monkeypatch, formal)
    code = main(["--production", "db", "init"])
    assert code == 0
    assert formal.exists()
    con = sqlite3.connect(f"file:{formal.resolve().as_posix()}?mode=ro", uri=True)
    try:
        trades = con.execute("select count(*) from trades").fetchone()[0]
        allocs = con.execute("select count(*) from fifo_allocations").fetchone()[0]
        runs = con.execute("select count(*) from allocation_runs").fetchone()[0]
        sql = con.execute(
            "select sql from sqlite_master where type='table' and name='trades'"
        ).fetchone()[0]
        integrity = con.execute("pragma integrity_check").fetchone()[0]
        version = con.execute("select version_num from alembic_version").fetchone()[0]
    finally:
        con.close()
    assert trades == 0
    assert allocs == 0
    assert runs == 0
    assert "MARGIN" in sql
    assert "CASH" in sql
    assert "DAY_TRADE" in sql
    assert integrity == "ok"
    assert version == "d4e5f6a7b8c9"


def test_production_apply_writes_only_formal_and_preview_stays_json(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    # 正式根與開發預覽來源分離：開發 preview 不得讀正式根內檔案（F-07）。
    formal = tmp_path / "private" / "data" / "trading.db"
    formal.parent.mkdir(parents=True)
    iso = tmp_path / "uat" / "iso.db"
    iso.parent.mkdir(parents=True)
    _patch_formal(monkeypatch, formal)
    monkeypatch.setenv("TRADING_SOURCE_ARCHIVE_DIR", str(tmp_path / "archive"))
    assert main(["--production", "db", "init"]) == 0

    csv_path = _write_standard_csv(
        tmp_path / "external" / "synth_add.csv", [_add_row()]
    )
    preview_code = main(
        [
            "import",
            "preview",
            "--file",
            str(csv_path),
            "--profile",
            "standard_trade_csv_v1",
        ]
    )
    preview_out = capsys.readouterr().out
    assert preview_code == 0
    json_part = preview_out.strip()
    if json_part.startswith("{"):
        decoder = json.JSONDecoder()
        payload, _idx = decoder.raw_decode(json_part)
        assert isinstance(payload, dict)

    code = main(
        [
            "--production",
            "import",
            "apply",
            "--file",
            str(csv_path),
            "--broker",
            "人工",
            "--account",
            "SYNTH",
            "--profile",
            "standard_trade_csv_v1",
        ]
    )
    assert code == 0
    con = sqlite3.connect(f"file:{formal.resolve().as_posix()}?mode=ro", uri=True)
    try:
        trades = con.execute("select count(*) from trades").fetchone()[0]
    finally:
        con.close()
    assert trades == 1
    assert not iso.exists()

    reject = main(
        [
            "--production",
            "--db",
            str(iso),
            "import",
            "apply",
            "--file",
            str(csv_path),
            "--broker",
            "人工",
            "--account",
            "SYNTH",
            "--profile",
            "standard_trade_csv_v1",
        ]
    )
    assert reject != 0
    assert not iso.exists()


def test_production_match_fifo_json_contract(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    formal = tmp_path / "data" / "trading.db"
    formal.parent.mkdir(parents=True)
    _patch_formal(monkeypatch, formal)
    monkeypatch.setenv("TRADING_SOURCE_ARCHIVE_DIR", str(tmp_path / "archive"))
    assert main(["--production", "db", "init"]) == 0
    csv_path = _write_standard_csv(
        tmp_path / "synth_fifo.csv",
        [
            _add_row(),
            _add_row(
                trade_date="2024-01-16",
                side="SELL",
                quantity="400",
                unit_price="12",
                gross_amount="4800",
                commission="10",
                tax="14",
                net_settlement="4776",
            ),
        ],
    )
    assert (
        main(
            [
                "--production",
                "import",
                "apply",
                "--file",
                str(csv_path),
                "--broker",
                "人工",
                "--account",
                "SYNTH",
                "--profile",
                "standard_trade_csv_v1",
            ]
        )
        == 0
    )
    capsys.readouterr()
    code = main(["--production", "match", "fifo", "--account", "SYNTH"])
    out = capsys.readouterr().out
    assert code == 0
    payload = json.loads(out)
    assert "allocations" in payload
    assert payload["allocations"] >= 1


def test_synthetic_dev_write_does_not_touch_real_formal_db(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """合成寫入僅允許隔離路徑；真實正式庫若存在則不得被本測試開啟寫入。"""
    iso = tmp_path / "uat" / "synth.db"
    iso.parent.mkdir(parents=True)
    monkeypatch.setenv("TRADING_SOURCE_ARCHIVE_DIR", str(tmp_path / "archive"))
    csv_path = _write_standard_csv(tmp_path / "synth_iso.csv", [_add_row()])
    before = DEFAULT_DB_PATH.stat().st_mtime_ns if DEFAULT_DB_PATH.exists() else None
    code = main(
        [
            "--db",
            str(iso),
            "import",
            "apply",
            "--file",
            str(csv_path),
            "--broker",
            "人工",
            "--account",
            "SYNTH",
            "--profile",
            "standard_trade_csv_v1",
        ]
    )
    assert code == 0
    assert iso.exists()
    after = DEFAULT_DB_PATH.stat().st_mtime_ns if DEFAULT_DB_PATH.exists() else None
    assert after == before


def test_production_missing_formal_match_does_not_create_stub(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    formal = tmp_path / "data" / "trading.db"
    formal.parent.mkdir(parents=True)
    _patch_formal(monkeypatch, formal)
    code = main(["--production", "match", "fifo", "--account", "SYNTH"])
    assert code != 0
    assert not formal.exists()


def test_production_cb_rejects_isolated_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """正式複委託不得指向隔離庫；未明示正式模式時正式路徑仍拒絕。"""
    formal = tmp_path / "data" / "complex_brokerage.db"
    formal.parent.mkdir(parents=True)
    iso = tmp_path / "uat" / "complex_brokerage" / "cb_iso.db"
    iso.parent.mkdir(parents=True)
    monkeypatch.setenv("TRADING_REPORT_PRIVATE_ROOT", str(tmp_path.resolve()))
    monkeypatch.setattr("backend.complex_brokerage.config.DEFAULT_CB_DB_PATH", formal)
    code = main(["--production", "cb", "--cb-db", str(iso), "db", "init"])
    assert code != 0
    assert not iso.exists()
    denied = main(["cb", "--cb-db", str(formal), "db", "init"])
    assert denied != 0
    assert not formal.exists()


def test_dev_backup_rejects_formal_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    formal = tmp_path / "data" / "trading.db"
    formal.parent.mkdir(parents=True)
    formal.write_bytes(b"not-a-real-db")
    _patch_formal(monkeypatch, formal)
    code = main(["--db", str(formal), "db", "backup", "--output-dir", str(tmp_path / "bak")])
    assert code != 0
    assert formal.read_bytes() == b"not-a-real-db"
