"""B1-A apply-batch Exit Code／逐檔券商帳戶（合成；隔離 DB）。"""

from __future__ import annotations

import csv
import json
import os
import subprocess
import sys
from pathlib import Path

from sqlalchemy import func, select

from backend.db.models import TradeRow
from backend.db.session import create_db_engine, make_session_factory
from backend.services.batch_workflow_service import (
    MOVE_SKIPPED_BY_SETTING,
    ImportArchiveConfig,
    WorkflowUserSettings,
    save_workflow_settings,
)
from backend.services.export_service import STANDARD_TRADE_HEADERS
from backend.services.standard_trade_csv import STANDARD_TRADE_PROFILE_ID

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _write_add_csv(path: Path, **overrides: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    row = {h: "" for h in STANDARD_TRADE_HEADERS}
    row.update(
        {
            "row_action": "ADD",
            "broker": "人工",
            "account": "UAT_ACCT",
            "trade_date": "2024-01-15",
            "symbol": "0050",
            "name": "元大台灣50",
            "side": "BUY",
            "trade_type": "CASH",
            "quantity": "1000",
            "unit_price": "10",
            "gross_amount": "10000",
            "commission": "1",
            "tax": "0",
            "interest": "0",
            "net_settlement": "-10001",
            "currency": "TWD",
        }
    )
    row.update(overrides)
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(STANDARD_TRADE_HEADERS))
        writer.writeheader()
        writer.writerow(row)


def _write_fubon_csv(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    headers = [
        "成交日期",
        "交易類別",
        "股票名稱",
        "成交股數",
        "成交單價",
        "成交價金",
        "手續費",
        "交易稅",
        "利息",
        "淨收付金額",
        "幣別",
    ]
    row = [
        "2024/01/15",
        "現股買進",
        "測試(0050)",
        "1000",
        "10",
        "10000",
        "1",
        "0",
        "0",
        "-10001.00",
        "TWD",
    ]
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(headers)
        writer.writerow(row)


def _write_capital_csv(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    # 雙列表頭：第二列對應 profile required／column_map
    line1 = "商品,成交日,買賣別,幣別,成交價,成交股數,成交金額,手續費,交易稅,淨收付,利息\n"
    line2 = "0050 測試,2024/01/16,現股賣出,臺幣,11,500,5500,5,3,5492,0\n"
    path.write_text(line1 + line2, encoding="utf-8-sig")


def _run_cli(env: dict[str, str], *parts: str) -> subprocess.CompletedProcess[str]:
    cmd = [sys.executable, "-m", "backend.cli", *parts]
    return subprocess.run(
        cmd,
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        timeout=120,
        check=False,
        input="y\n",
    )


def _base_env(tmp_path: Path, settings: WorkflowUserSettings) -> tuple[dict[str, str], Path, Path]:
    input_dir = tmp_path / "input"
    input_dir.mkdir(parents=True, exist_ok=True)
    db_path = tmp_path / "uat" / "trading_uat.db"
    archive = tmp_path / "archive"
    settings_path = tmp_path / "settings.json"
    save_workflow_settings(settings, path=settings_path)
    env = os.environ.copy()
    env["TRADING_SOURCE_ARCHIVE_DIR"] = str(archive)
    env["TRADING_WORKFLOW_SETTINGS_PATH"] = str(settings_path)
    env.pop("TRADING_DB_PATH", None)
    return env, db_path, input_dir


def test_apply_batch_per_file_broker_and_success_exit(tmp_path: Path) -> None:
    settings = WorkflowUserSettings(default_accounts={"人工": "UAT_ACCT"})
    env, db_path, input_dir = _base_env(tmp_path, settings)
    _write_add_csv(input_dir / "one.csv")

    init = _run_cli(env, "--db", str(db_path), "db", "init")
    assert init.returncode == 0, init.stderr

    result = _run_cli(
        env,
        "--db",
        str(db_path),
        "workflow",
        "apply-batch",
        "--input-dir",
        str(input_dir),
        "--files",
        "one.csv",
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert '"applied"' in result.stdout
    assert "人工" in result.stdout
    assert "UAT_ACCT" in result.stdout
    moved = list((input_dir / "imported").rglob("one.csv"))
    assert moved, "成功匯入後應移動至 imported/"
    assert not (input_dir / "one.csv").exists()
    _ = STANDARD_TRADE_PROFILE_ID, json


def test_apply_batch_rejects_formal_db(tmp_path: Path) -> None:
    from backend.config import DEFAULT_DB_PATH

    settings = WorkflowUserSettings(default_accounts={"人工": "UAT_ACCT"})
    env, _db_path, input_dir = _base_env(tmp_path, settings)
    result = _run_cli(
        env,
        "--db",
        str(DEFAULT_DB_PATH),
        "workflow",
        "apply-batch",
        "--input-dir",
        str(input_dir),
        "--yes",
    )
    assert result.returncode != 0
    assert "正式" in result.stderr or "拒絕" in result.stderr or "錯誤" in result.stderr


def test_mixed_broker_global_account_rejected_before_write(tmp_path: Path) -> None:
    """CR-03：混合券商不得用無範圍全域 --account。"""
    settings = WorkflowUserSettings(
        default_accounts={"富邦": "UAT_FUBON", "群益": "UAT_CAPITAL"}
    )
    env, db_path, input_dir = _base_env(tmp_path, settings)
    _write_fubon_csv(input_dir / "fubon.csv")
    _write_capital_csv(input_dir / "capital.csv")
    assert _run_cli(env, "--db", str(db_path), "db", "init").returncode == 0

    result = _run_cli(
        env,
        "--db",
        str(db_path),
        "workflow",
        "apply-batch",
        "--input-dir",
        str(input_dir),
        "--account",
        "SHARED_WRONG",
        "--yes",
    )
    assert result.returncode != 0
    assert "混合券商" in result.stderr or "全域" in result.stderr or "錯誤" in result.stderr
    assert (input_dir / "fubon.csv").exists()
    assert (input_dir / "capital.csv").exists()
    engine = create_db_engine(db_path)
    session = make_session_factory(engine)()
    try:
        assert (session.scalar(select(func.count()).select_from(TradeRow)) or 0) == 0
    finally:
        session.close()


def test_mixed_broker_uses_per_broker_defaults(tmp_path: Path) -> None:
    settings = WorkflowUserSettings(
        default_accounts={"富邦": "UAT_FUBON", "群益": "UAT_CAPITAL"}
    )
    env, db_path, input_dir = _base_env(tmp_path, settings)
    _write_fubon_csv(input_dir / "fubon.csv")
    _write_capital_csv(input_dir / "capital.csv")
    assert _run_cli(env, "--db", str(db_path), "db", "init").returncode == 0

    result = _run_cli(
        env,
        "--db",
        str(db_path),
        "workflow",
        "apply-batch",
        "--input-dir",
        str(input_dir),
        "--yes",
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "UAT_FUBON" in result.stdout
    assert "UAT_CAPITAL" in result.stdout
    assert "SHARED" not in result.stdout


def test_scoped_broker_account_override(tmp_path: Path) -> None:
    settings = WorkflowUserSettings(
        default_accounts={"富邦": "UAT_FUBON", "群益": "UAT_CAPITAL"}
    )
    env, db_path, input_dir = _base_env(tmp_path, settings)
    _write_fubon_csv(input_dir / "fubon.csv")
    _write_capital_csv(input_dir / "capital.csv")
    assert _run_cli(env, "--db", str(db_path), "db", "init").returncode == 0

    result = _run_cli(
        env,
        "--db",
        str(db_path),
        "workflow",
        "apply-batch",
        "--input-dir",
        str(input_dir),
        "--broker",
        "富邦",
        "--account",
        "UAT_FUBON_OVERRIDE",
        "--yes",
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "UAT_FUBON_OVERRIDE" in result.stdout
    assert "UAT_CAPITAL" in result.stdout


def test_auto_move_disabled_is_success_not_move_error(tmp_path: Path) -> None:
    """CR-04：auto_move_success=false 正常入帳、原檔保留、Exit 0。"""
    settings = WorkflowUserSettings(
        default_accounts={"人工": "UAT_ACCT"},
        archive=ImportArchiveConfig(auto_move_success=False),
    )
    env, db_path, input_dir = _base_env(tmp_path, settings)
    _write_add_csv(input_dir / "keep.csv")
    assert _run_cli(env, "--db", str(db_path), "db", "init").returncode == 0

    result = _run_cli(
        env,
        "--db",
        str(db_path),
        "workflow",
        "apply-batch",
        "--input-dir",
        str(input_dir),
        "--files",
        "keep.csv",
        "--yes",
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert MOVE_SKIPPED_BY_SETTING in result.stdout
    assert '"move_error": null' in result.stdout or '"move_error":null' in result.stdout
    assert (input_dir / "keep.csv").exists()
    assert not list((input_dir / "imported").rglob("keep.csv")) if (input_dir / "imported").exists() else True


def test_partial_success_moves_to_review(tmp_path: Path) -> None:
    """合成部分成功：合法 ADD 入帳、錯誤列保留、檔案→review。"""
    settings = WorkflowUserSettings(default_accounts={"人工": "UAT_ACCT"})
    env, db_path, input_dir = _base_env(tmp_path, settings)
    path = input_dir / "partial.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    ok = {h: "" for h in STANDARD_TRADE_HEADERS}
    ok.update(
        {
            "row_action": "ADD",
            "broker": "人工",
            "account": "UAT_ACCT",
            "trade_date": "2024-01-15",
            "symbol": "0050",
            "side": "BUY",
            "trade_type": "CASH",
            "quantity": "100",
            "unit_price": "10",
            "gross_amount": "1000",
            "commission": "1",
            "tax": "0",
            "interest": "0",
            "currency": "TWD",
        }
    )
    bad = dict(ok)
    bad["trade_date"] = "not-a-date"
    bad["symbol"] = "2330"
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(STANDARD_TRADE_HEADERS))
        writer.writeheader()
        writer.writerow(ok)
        writer.writerow(bad)

    assert _run_cli(env, "--db", str(db_path), "db", "init").returncode == 0
    result = _run_cli(
        env,
        "--db",
        str(db_path),
        "workflow",
        "apply-batch",
        "--input-dir",
        str(input_dir),
        "--files",
        "partial.csv",
        "--yes",
    )
    assert result.returncode == 1, result.stdout + result.stderr
    assert '"bucket": "review"' in result.stdout or '"bucket":"review"' in result.stdout
    review_files = list((input_dir / "review").rglob("partial.csv"))
    assert review_files, "部分成功應移至 review/"
    engine = create_db_engine(db_path)
    session = make_session_factory(engine)()
    try:
        count = session.scalar(select(func.count()).select_from(TradeRow)) or 0
        assert count == 1
        trade = session.scalars(select(TradeRow)).one()
        assert trade.symbol == "0050"
    finally:
        session.close()
