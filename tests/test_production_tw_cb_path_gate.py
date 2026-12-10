"""ADV-B01：台股 CLI 拒絕 CB 正式 reserved 路徑；正式選單不進入 CB 管理。

SOURCE: SYNTHETIC_CONTRACT
"""

from __future__ import annotations

from pathlib import Path

import pytest

from backend.cli import _run_workflow_menu, main
from backend.domain.exceptions import TradingReportError
from backend.services.batch_workflow_service import (
    assert_cli_db_access,
    set_production_cli_mode,
)


def _patch_cb_reserved(monkeypatch: pytest.MonkeyPatch, reserved: Path) -> None:
    monkeypatch.setattr(
        "backend.complex_brokerage.config.DEFAULT_CB_DB_PATH", reserved
    )
    monkeypatch.setattr(
        "backend.services.batch_workflow_service.DEFAULT_CB_DB_PATH",
        reserved,
        raising=False,
    )


def test_dev_cli_db_access_rejects_cb_reserved_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    reserved = tmp_path / "data" / "complex_brokerage.db"
    reserved.parent.mkdir(parents=True)
    _patch_cb_reserved(monkeypatch, reserved)
    with pytest.raises(TradingReportError, match="複委託|complex_brokerage"):
        assert_cli_db_access(reserved, production=False)


def test_tw_db_init_rejects_cb_reserved_path_without_creating(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    reserved = tmp_path / "data" / "complex_brokerage.db"
    reserved.parent.mkdir(parents=True)
    _patch_cb_reserved(monkeypatch, reserved)
    code = main(["--db", str(reserved), "db", "init"])
    assert code != 0
    assert not reserved.exists()


def test_tw_db_init_still_allows_isolated_path(tmp_path: Path) -> None:
    iso = tmp_path / "uat" / "tw_iso.db"
    iso.parent.mkdir(parents=True)
    code = main(["--db", str(iso), "db", "init"])
    assert code == 0
    assert iso.exists()


def test_dev_cb_init_isolated_path_still_allowed(tmp_path: Path) -> None:
    iso = tmp_path / "uat" / "complex_brokerage" / "cb_iso.db"
    iso.parent.mkdir(parents=True)
    code = main(["cb", "--cb-db", str(iso), "db", "init"])
    assert code == 0
    assert iso.exists()


def test_production_menu_does_not_enter_cb_management(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    calls: list[str] = []
    monkeypatch.setattr(
        "backend.cli._run_cb_workflow_menu", lambda: calls.append("cb")
    )
    monkeypatch.setattr("backend.cli.clear_terminal_if_tty", lambda: None)
    monkeypatch.setattr("backend.cli._tw_wait_return", lambda *_a, **_k: None)
    answers = iter(["2", "0"])
    monkeypatch.setattr("builtins.input", lambda *_a, **_k: next(answers))
    set_production_cli_mode(True)
    try:
        code = _run_workflow_menu(Path("unused-formal-menu.db"))
    finally:
        set_production_cli_mode(False)
    captured = capsys.readouterr()
    assert code == 0
    assert calls == []
    text = captured.out + captured.err
    assert "尚未啟用" in text or "未啟用" in text


def test_dev_menu_still_enters_cb_management(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[str] = []
    monkeypatch.setattr(
        "backend.cli._run_cb_workflow_menu", lambda: calls.append("cb")
    )
    monkeypatch.setattr("backend.cli.clear_terminal_if_tty", lambda: None)
    monkeypatch.setattr("backend.cli._tw_wait_return", lambda *_a, **_k: None)
    answers = iter(["2", "0"])
    monkeypatch.setattr("builtins.input", lambda *_a, **_k: next(answers))
    set_production_cli_mode(False)
    code = _run_workflow_menu(Path("unused-dev-menu.db"))
    assert code == 0
    assert calls == ["cb"]
