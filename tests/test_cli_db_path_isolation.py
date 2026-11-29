"""CLI --db 路徑隔離：不得靜默回退正式 trading.db（純 Parser；不開 SQLite）。"""

from __future__ import annotations

import argparse
from pathlib import Path

import pytest

from backend.cli import _build_parser
from backend.config import DEFAULT_DB_PATH, resolve_db_path


def _parse(argv: list[str]) -> argparse.Namespace:
    return _build_parser().parse_args(argv)


def test_root_db_before_import_apply_is_honored(tmp_path: Path) -> None:
    """``prog --db PATH import apply ...`` 必須使用 PATH，不得變 None／正式 DB。"""
    iso = tmp_path / "iso_apply.db"
    args = _parse(
        [
            "--db",
            str(iso),
            "import",
            "apply",
            "--file",
            "x.xlsx",
            "--broker",
            "玉山",
            "--account",
            "u",
            "--profile",
            "esun_xlsx_v1",
        ]
    )
    assert args.db is not None
    assert Path(args.db) == iso
    assert resolve_db_path(args.db) == iso.resolve()
    assert resolve_db_path(args.db) != DEFAULT_DB_PATH.resolve()


def test_subparser_db_on_import_apply_is_honored(tmp_path: Path) -> None:
    iso = tmp_path / "iso_apply2.db"
    args = _parse(
        [
            "import",
            "apply",
            "--db",
            str(iso),
            "--file",
            "x.xlsx",
            "--broker",
            "玉山",
            "--account",
            "u",
            "--profile",
            "esun_xlsx_v1",
        ]
    )
    assert args.db is not None
    assert resolve_db_path(args.db) == iso.resolve()


def test_root_db_before_db_init_is_honored(tmp_path: Path) -> None:
    iso = tmp_path / "iso_init.db"
    args = _parse(["--db", str(iso), "db", "init"])
    assert args.db is not None
    assert resolve_db_path(args.db) == iso.resolve()
    assert resolve_db_path(args.db) != DEFAULT_DB_PATH.resolve()


def test_subparser_db_on_db_init_is_honored(tmp_path: Path) -> None:
    iso = tmp_path / "iso_init2.db"
    args = _parse(["db", "init", "--db", str(iso)])
    assert args.db is not None
    assert resolve_db_path(args.db) == iso.resolve()


def test_trading_db_path_env_used_only_when_db_omitted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env_db = tmp_path / "env_uat.db"
    monkeypatch.setenv("TRADING_DB_PATH", str(env_db))
    args = _parse(
        [
            "import",
            "preview",
            "--file",
            "x.xlsx",
            "--profile",
            "esun_xlsx_v1",
        ]
    )
    assert args.db is None
    assert resolve_db_path(args.db) == env_db.resolve()
    assert resolve_db_path(args.db) != DEFAULT_DB_PATH.resolve()


def test_explicit_db_overrides_trading_db_path_env(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env_db = tmp_path / "env_uat.db"
    cli_db = tmp_path / "cli_uat.db"
    monkeypatch.setenv("TRADING_DB_PATH", str(env_db))
    args = _parse(["--db", str(cli_db), "db", "init"])
    assert resolve_db_path(args.db) == cli_db.resolve()
    assert resolve_db_path(args.db) != env_db.resolve()


def test_conflicting_root_and_subparser_db_prefers_subparser(tmp_path: Path) -> None:
    """同時指定時以 subparser 為準（較靠近子命令）；不得回退正式 DB。"""
    root_db = tmp_path / "root.db"
    sub_db = tmp_path / "sub.db"
    args = _parse(
        [
            "--db",
            str(root_db),
            "import",
            "apply",
            "--db",
            str(sub_db),
            "--file",
            "x.xlsx",
            "--broker",
            "b",
            "--account",
            "a",
            "--profile",
            "p",
        ]
    )
    assert resolve_db_path(args.db) == sub_db.resolve()
    assert resolve_db_path(args.db) != DEFAULT_DB_PATH.resolve()


def test_workflow_scan_parser_contract(tmp_path: Path) -> None:
    in_dir = tmp_path / "input"
    args = _parse(["workflow", "scan", "--input-dir", str(in_dir), "--json"])
    assert args.command == "workflow"
    assert args.workflow_command == "scan"
    assert args.input_dir == str(in_dir)
    assert args.json_output is True


def test_workflow_apply_batch_parser_contract(tmp_path: Path) -> None:
    in_dir = tmp_path / "input"
    args = _parse(
        [
            "--db",
            str(tmp_path / "uat.db"),
            "workflow",
            "apply-batch",
            "--input-dir",
            str(in_dir),
            "--broker",
            "富邦",
            "--account",
            "TEST_ONLY",
            "--yes",
            "--files",
            "a.csv,b.csv",
        ]
    )
    assert args.command == "workflow"
    assert args.workflow_command == "apply-batch"
    assert args.broker == "富邦"
    assert args.account == "TEST_ONLY"
    assert args.yes is True
    assert args.files == "a.csv,b.csv"


def test_workflow_apply_batch_allows_omitting_global_broker_account(tmp_path: Path) -> None:
    args = _parse(
        [
            "--db",
            str(tmp_path / "uat.db"),
            "workflow",
            "apply-batch",
            "--input-dir",
            str(tmp_path / "input"),
            "--yes",
        ]
    )
    assert args.broker is None
    assert args.account is None
