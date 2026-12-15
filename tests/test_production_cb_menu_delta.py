"""正式 CB 選單輸出、私人 Sample 與產品 DB 獨立檢查（合成測資）。

SOURCE: SYNTHETIC_CONTRACT
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from backend.cli import _cb_default_output_dir, _menu_cb_import, main
from backend.config import DEFAULT_DB_PATH
from backend.services.batch_workflow_service import set_production_cli_mode


def _patch_formal_paths(
    monkeypatch: pytest.MonkeyPatch, formal_tw: Path, formal_cb: Path
) -> None:
    root = formal_tw.parent.parent
    monkeypatch.setenv("TRADING_REPORT_PRIVATE_ROOT", str(root.resolve()))
    monkeypatch.setattr("backend.config.DEFAULT_DB_PATH", formal_tw)
    monkeypatch.setattr("backend.services.batch_workflow_service.DEFAULT_DB_PATH", formal_tw)
    monkeypatch.setattr("backend.complex_brokerage.config.DEFAULT_CB_DB_PATH", formal_cb)
    monkeypatch.setattr("backend.complex_brokerage.config.DEFAULT_DB_PATH", formal_tw)


def test_production_cb_default_output_stays_on_formal_output(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "proj"
    output = root / "output"
    preferred = output / "uat_complex_brokerage" / "fr14_s6_owner_uat_20261208"
    preferred.mkdir(parents=True)
    monkeypatch.setattr("backend.cli.PROJECT_ROOT", root)
    settings = SimpleNamespace(output_dir=str(output))
    set_production_cli_mode(True)
    try:
        chosen = _cb_default_output_dir(settings)
    finally:
        set_production_cli_mode(False)
    assert chosen == output.resolve()
    assert "uat_complex_brokerage" not in chosen.parts


def test_dev_cb_default_output_keeps_existing_uat_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "proj"
    output = root / "output"
    preferred = output / "uat_complex_brokerage" / "fr14_s6_owner_uat_20261208"
    preferred.mkdir(parents=True)
    monkeypatch.setattr("backend.cli.PROJECT_ROOT", root)
    settings = SimpleNamespace(output_dir=str(output))
    set_production_cli_mode(False)
    chosen = _cb_default_output_dir(settings)
    assert chosen == preferred.resolve()


def test_production_cb_import_hides_private_sample_shortcut(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    root = tmp_path / "proj"
    sample = (
        root
        / "data"
        / "golden"
        / "private_fixtures"
        / "sinopac_complex_brokerage_2021_sample.xlsx"
    )
    sample.parent.mkdir(parents=True)
    sample.write_bytes(b"synthetic-placeholder")
    monkeypatch.setattr("backend.cli.PROJECT_ROOT", root)
    monkeypatch.setattr("builtins.input", lambda *_a, **_k: "0")
    monkeypatch.setattr("backend.cli._cb_wait_return", lambda *_a, **_k: None)
    set_production_cli_mode(True)
    try:
        _menu_cb_import(tmp_path / "unused.db", SimpleNamespace())
    finally:
        set_production_cli_mode(False)
    printed = capsys.readouterr().out
    assert "私人 Sample" not in printed
    assert "1. 手動輸入檔案路徑" in printed


def test_dev_cb_import_keeps_private_sample_shortcut(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    root = tmp_path / "proj"
    sample = (
        root
        / "data"
        / "golden"
        / "private_fixtures"
        / "sinopac_complex_brokerage_2021_sample.xlsx"
    )
    sample.parent.mkdir(parents=True)
    sample.write_bytes(b"synthetic-placeholder")
    monkeypatch.setattr("backend.cli.PROJECT_ROOT", root)
    monkeypatch.setattr("builtins.input", lambda *_a, **_k: "0")
    monkeypatch.setattr("backend.cli._cb_wait_return", lambda *_a, **_k: None)
    set_production_cli_mode(False)
    _menu_cb_import(tmp_path / "unused.db", SimpleNamespace())
    printed = capsys.readouterr().out
    assert "私人 Sample" in printed


def test_production_menu_allows_cb_when_tw_formal_db_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    formal_tw = tmp_path / "data" / "trading.db"
    formal_cb = tmp_path / "data" / "complex_brokerage.db"
    formal_cb.parent.mkdir(parents=True)
    formal_cb.write_bytes(b"")
    _patch_formal_paths(monkeypatch, formal_tw, formal_cb)
    monkeypatch.setattr("backend.cli.clear_terminal_if_tty", lambda: None)
    monkeypatch.setattr(
        "backend.cli_shell.menu_shell.clear_terminal_if_tty", lambda: None
    )
    monkeypatch.setattr("backend.cli._tw_wait_return", lambda *_a, **_k: None)
    monkeypatch.setattr("backend.cli._cb_wait_return", lambda *_a, **_k: None)
    answers = iter(["2", "0", "0"])
    monkeypatch.setattr("builtins.input", lambda *_a, **_k: next(answers))
    real_before = DEFAULT_DB_PATH.stat().st_mtime_ns if DEFAULT_DB_PATH.exists() else None
    code = main(["--production", "workflow", "menu"])
    printed = capsys.readouterr()
    assert code == 0
    assert "複委託交易管理" in printed.out
    assert str(formal_cb.resolve()) in printed.out
    assert not formal_tw.exists()
    real_after = DEFAULT_DB_PATH.stat().st_mtime_ns if DEFAULT_DB_PATH.exists() else None
    assert real_after == real_before


def test_production_menu_checks_tw_db_only_when_tw_selected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    formal_tw = tmp_path / "data" / "trading.db"
    formal_cb = tmp_path / "data" / "complex_brokerage.db"
    formal_cb.parent.mkdir(parents=True)
    formal_cb.write_bytes(b"")
    _patch_formal_paths(monkeypatch, formal_tw, formal_cb)
    monkeypatch.setattr("backend.cli.clear_terminal_if_tty", lambda: None)
    monkeypatch.setattr(
        "backend.cli_shell.menu_shell.clear_terminal_if_tty", lambda: None
    )
    monkeypatch.setattr("backend.cli._tw_wait_return", lambda *_a, **_k: None)
    monkeypatch.setattr("backend.cli._cb_wait_return", lambda *_a, **_k: None)
    answers = iter(["1", "0"])
    monkeypatch.setattr("builtins.input", lambda *_a, **_k: next(answers))
    code = main(["--production", "workflow", "menu"])
    printed = capsys.readouterr()
    combined = printed.out + printed.err
    assert "正式資料庫不存在" in combined
    assert not formal_tw.exists()
    assert formal_cb.exists()
    assert code == 0


def test_production_menu_checks_cb_db_only_when_cb_selected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    formal_tw = tmp_path / "data" / "trading.db"
    formal_cb = tmp_path / "data" / "complex_brokerage.db"
    formal_tw.parent.mkdir(parents=True)
    formal_tw.write_bytes(b"")
    _patch_formal_paths(monkeypatch, formal_tw, formal_cb)
    monkeypatch.setattr("backend.cli.clear_terminal_if_tty", lambda: None)
    monkeypatch.setattr(
        "backend.cli_shell.menu_shell.clear_terminal_if_tty", lambda: None
    )
    monkeypatch.setattr("backend.cli._tw_wait_return", lambda *_a, **_k: None)
    monkeypatch.setattr("backend.cli._cb_wait_return", lambda *_a, **_k: None)
    answers = iter(["2", "0"])
    monkeypatch.setattr("builtins.input", lambda *_a, **_k: next(answers))
    before = formal_tw.read_bytes()
    code = main(["--production", "workflow", "menu"])
    printed = capsys.readouterr()
    combined = printed.out + printed.err
    assert code == 0
    assert "正式複委託資料庫不存在" in combined
    assert not formal_cb.exists()
    assert formal_tw.read_bytes() == before
