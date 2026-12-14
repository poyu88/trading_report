"""TRADING_REPORT_PRIVATE_ROOT：正式外部根路徑契約（合成測資）。

SOURCE: SYNTHETIC_CONTRACT
"""

from __future__ import annotations

from pathlib import Path

import pytest

from backend.cli import main
from backend.complex_brokerage.config import (
    DEFAULT_CB_DB_PATH,
    DEFAULT_DEV_CB_DB_PATH,
    resolve_cb_db_path,
    resolve_cb_production_db_path,
)
from backend.config import (
    DEFAULT_DB_PATH,
    DEFAULT_DEV_TW_DB_PATH,
    DEFAULT_OUTPUT_DIR,
    PROJECT_ROOT,
    formal_backup_dir,
    formal_cb_db_path,
    formal_input_dir,
    formal_output_dir,
    formal_tw_db_path,
    resolve_cli_input_dir,
    resolve_cli_output_dir,
    resolve_db_path,
    resolve_private_root,
)
from backend.domain.exceptions import TradingReportError
from backend.services.backup_service import backup_database
from backend.services.batch_workflow_service import assert_isolated_db_path

ENV = "TRADING_REPORT_PRIVATE_ROOT"


def _make_private_root(tmp_path: Path) -> Path:
    root = tmp_path / "private_root"
    (root / "data" / "backups").mkdir(parents=True)
    (root / "input").mkdir(parents=True)
    (root / "output").mkdir(parents=True)
    return root.resolve()


def test_resolve_private_root_unset_returns_none(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv(ENV, raising=False)
    assert resolve_private_root(required=False) is None


def test_resolve_private_root_required_when_unset_raises(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv(ENV, raising=False)
    with pytest.raises(TradingReportError, match="TRADING_REPORT_PRIVATE_ROOT"):
        resolve_private_root(required=True)


def test_resolve_private_root_invalid_path_raises_no_fallback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    missing = tmp_path / "does_not_exist"
    monkeypatch.setenv(ENV, str(missing))
    with pytest.raises(TradingReportError, match="無效|不存在|不可用"):
        resolve_private_root(required=False)
    with pytest.raises(TradingReportError, match="無效|不存在|不可用"):
        resolve_db_path(None, production=True)


def test_resolve_private_root_file_not_dir_raises(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    file_path = tmp_path / "not_a_dir.txt"
    file_path.write_text("x", encoding="utf-8")
    monkeypatch.setenv(ENV, str(file_path))
    with pytest.raises(TradingReportError, match="目錄|無效|不可用"):
        resolve_private_root(required=False)


def test_production_without_private_root_rejects_silent_fallback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv(ENV, raising=False)
    monkeypatch.delenv("TRADING_DB_PATH", raising=False)
    with pytest.raises(TradingReportError, match="TRADING_REPORT_PRIVATE_ROOT"):
        resolve_db_path(None, production=True)
    # 不得靜默落到開發工作區正式相對路徑
    assert DEFAULT_DB_PATH.resolve().is_relative_to(PROJECT_ROOT.resolve())


def test_production_with_valid_root_resolves_under_private(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _make_private_root(tmp_path)
    monkeypatch.setenv(ENV, str(root))
    monkeypatch.delenv("TRADING_DB_PATH", raising=False)

    tw = resolve_db_path(None, production=True)
    assert tw == (root / "data" / "trading.db").resolve()
    assert tw == formal_tw_db_path(production=True)
    assert not tw.is_relative_to(PROJECT_ROOT.resolve())

    cb = resolve_cb_production_db_path(None)
    assert cb == (root / "data" / "complex_brokerage.db").resolve()
    assert cb == formal_cb_db_path(production=True)

    assert formal_backup_dir(production=True) == (root / "data" / "backups").resolve()
    assert formal_input_dir(production=True) == (root / "input").resolve()
    assert formal_output_dir(production=True) == (root / "output").resolve()


def test_production_rejects_db_outside_private_formal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _make_private_root(tmp_path)
    monkeypatch.setenv(ENV, str(root))
    other = tmp_path / "uat" / "iso.db"
    with pytest.raises(TradingReportError, match="正式模式"):
        resolve_db_path(str(other), production=True)
    # 開發工作區相對正式路徑亦不得在正式模式使用
    with pytest.raises(TradingReportError, match="正式模式"):
        resolve_db_path(str(DEFAULT_DB_PATH), production=True)


def test_dev_mode_without_private_root_keeps_project_layout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv(ENV, raising=False)
    monkeypatch.delenv("TRADING_DB_PATH", raising=False)
    assert resolve_db_path(None) == DEFAULT_DEV_TW_DB_PATH.resolve()
    assert resolve_cb_db_path(None) == DEFAULT_DEV_CB_DB_PATH.resolve()
    assert formal_tw_db_path(production=False) == DEFAULT_DB_PATH.resolve()
    assert formal_cb_db_path(production=False) == DEFAULT_CB_DB_PATH.resolve()
    assert formal_backup_dir(production=False) == (
        PROJECT_ROOT / "data" / "backups"
    ).resolve()
    assert formal_input_dir(production=False) == (PROJECT_ROOT / "input").resolve()
    assert formal_output_dir(production=False) == (PROJECT_ROOT / "output").resolve()


def test_dev_mode_with_private_root_formal_identity_under_private(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """開發模式若已設定外部根，正式 reserved 身分改指向外部根（閘門仍拒絕寫入）。"""
    root = _make_private_root(tmp_path)
    monkeypatch.setenv(ENV, str(root))
    monkeypatch.delenv("TRADING_DB_PATH", raising=False)

    formal = formal_tw_db_path(production=False)
    assert formal == (root / "data" / "trading.db").resolve()
    # 開發預設仍在專案隔離 UAT，不寫入外部正式根
    assert resolve_db_path(None) == DEFAULT_DEV_TW_DB_PATH.resolve()
    with pytest.raises(TradingReportError, match="正式|拒絕"):
        assert_isolated_db_path(formal)


def test_production_cli_fails_without_private_root(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv(ENV, raising=False)
    code = main(["--production", "db", "init"])
    assert code == 1
    err = capsys.readouterr().err
    assert "TRADING_REPORT_PRIVATE_ROOT" in err


def test_production_cli_init_uses_private_root_db(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _make_private_root(tmp_path)
    monkeypatch.setenv(ENV, str(root))
    target = root / "data" / "trading.db"
    assert not target.exists()
    code = main(["--production", "db", "init"])
    assert code == 0
    assert target.exists()
    # 不得在開發工作區建立同名正式庫
    project_formal = PROJECT_ROOT / "data" / "trading.db"
    if project_formal.exists():
        # 若既有檔案存在，本測試不得改其 mtime；僅確認 init 目標為外部根
        assert target.resolve() != project_formal.resolve()


def test_production_backup_default_dir_under_private_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _make_private_root(tmp_path)
    monkeypatch.setenv(ENV, str(root))
    db = root / "data" / "trading.db"
    # 最小可用 SQLite
    import sqlite3

    with sqlite3.connect(db) as conn:
        conn.execute("CREATE TABLE t (id INTEGER)")
        conn.commit()

    dest = backup_database(db, production=True)
    assert dest.is_file()
    assert dest.parent == (root / "data" / "backups").resolve()
    assert not dest.is_relative_to(PROJECT_ROOT.resolve())


def test_production_cb_path_requires_private_root(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv(ENV, raising=False)
    with pytest.raises(TradingReportError, match="TRADING_REPORT_PRIVATE_ROOT"):
        resolve_cb_production_db_path(None)


def test_production_cli_default_output_remaps_off_project_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """正式模式 argparse 預設專案 output 不得靜默落在開發工作區。"""
    root = _make_private_root(tmp_path)
    monkeypatch.setenv(ENV, str(root))
    remapped = resolve_cli_output_dir(str(DEFAULT_OUTPUT_DIR), production=True)
    assert remapped == (root / "output").resolve()
    assert not remapped.is_relative_to(PROJECT_ROOT.resolve())
    explicit = tmp_path / "custom_out"
    explicit.mkdir()
    assert resolve_cli_output_dir(str(explicit), production=True) == explicit.resolve()


def test_production_cli_default_input_remaps_off_project_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _make_private_root(tmp_path)
    monkeypatch.setenv(ENV, str(root))
    remapped = resolve_cli_input_dir(str(PROJECT_ROOT / "input"), production=True)
    assert remapped == (root / "input").resolve()
    assert not remapped.is_relative_to(PROJECT_ROOT.resolve())


def test_dev_cli_output_keeps_project_default_without_private_root(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv(ENV, raising=False)
    assert resolve_cli_output_dir(str(DEFAULT_OUTPUT_DIR), production=False) == (
        DEFAULT_OUTPUT_DIR.resolve()
    )
