"""TRADING_REPORT_PRIVATE_ROOT：正式外部根路徑契約（合成測資）。

SOURCE: SYNTHETIC_CONTRACT
涵蓋 ICR F-01～F-05 及 Delta F-01-R1／R2／F-04／F-06 修復驗證。
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from backend.cli import main
from backend.complex_brokerage.config import (
    DEFAULT_CB_DB_PATH,
    DEFAULT_DEV_CB_DB_PATH,
    assert_cb_isolated_db_path,
    resolve_cb_db_path,
    resolve_cb_production_db_path,
    resolve_cb_source_archive_dir,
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
    formal_settings_path,
    formal_source_archive_dir,
    formal_tw_db_path,
    reserved_tw_db_path,
    resolve_cli_input_dir,
    resolve_cli_output_dir,
    resolve_db_path,
    resolve_private_root,
    resolve_source_archive_dir,
)
from backend.domain.exceptions import TradingReportError
from backend.services.backup_service import backup_database
from backend.services.batch_workflow_service import (
    WorkflowUserSettings,
    assert_cli_db_access,
    assert_isolated_db_path,
    load_workflow_settings,
    resolve_settings_path,
    save_workflow_settings,
    set_production_cli_mode,
)

ENV = "TRADING_REPORT_PRIVATE_ROOT"


def _make_private_root(tmp_path: Path) -> Path:
    root = tmp_path / "private_root"
    (root / "data" / "backups").mkdir(parents=True)
    (root / "input").mkdir(parents=True)
    (root / "output").mkdir(parents=True)
    (root / "data" / "source_archive").mkdir(parents=True)
    (root / "data" / "uat").mkdir(parents=True)
    (root / "data" / "cb_source_archive").mkdir(parents=True)
    return root.resolve()


def _make_dir_reparse(link: Path, target: Path) -> str:
    """建立目錄 Junction／Symlink；失敗則 skip（不以普通路徑取代）。"""
    import os

    target.mkdir(parents=True, exist_ok=True)
    if link.exists() or link.is_symlink():
        raise AssertionError(f"連結路徑已存在：{link}")
    link.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.symlink(str(target), str(link), target_is_directory=True)
        return "symlink"
    except OSError:
        rc = os.system(f'cmd /c mklink /J "{link}" "{target}"')
        if rc != 0:
            pytest.skip(
                "無法建立 symlink／junction（需 Windows 權限）；"
                "不得以普通字串路徑測試取代 Reparse Point 驗證"
            )
        return "junction"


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
    monkeypatch.setenv(ENV, str(missing.resolve()))
    with pytest.raises(TradingReportError, match="無效|不存在|不可用"):
        resolve_private_root(required=False)
    with pytest.raises(TradingReportError, match="無效|不存在|不可用"):
        resolve_db_path(None, production=True)


def test_resolve_private_root_file_not_dir_raises(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    file_path = tmp_path / "not_a_dir.txt"
    file_path.write_text("x", encoding="utf-8")
    monkeypatch.setenv(ENV, str(file_path.resolve()))
    with pytest.raises(TradingReportError, match="目錄|無效|不可用"):
        resolve_private_root(required=False)


def test_f02_relative_private_root_rejected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rel = Path("relative_private_root")
    (tmp_path / rel).mkdir(exist_ok=True)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv(ENV, str(rel))
    with pytest.raises(TradingReportError, match="絕對路徑"):
        resolve_private_root(required=False)


def test_f03_private_root_inside_project_rejected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    inside = PROJECT_ROOT / "data" / "uat" / "_icr_fake_private_root_test"
    inside.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv(ENV, str(inside.resolve()))
    try:
        with pytest.raises(TradingReportError, match="重疊"):
            resolve_private_root(required=False)
    finally:
        try:
            inside.rmdir()
        except OSError:
            pass


def test_production_without_private_root_rejects_silent_fallback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv(ENV, raising=False)
    monkeypatch.delenv("TRADING_DB_PATH", raising=False)
    with pytest.raises(TradingReportError, match="TRADING_REPORT_PRIVATE_ROOT"):
        resolve_db_path(None, production=True)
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


def test_f01_dev_with_private_root_keeps_project_io_defaults(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """F-01：開發模式＋外部根 → 操作預設不得落在外部根；閘門身分仍指向外部根。"""
    root = _make_private_root(tmp_path)
    monkeypatch.setenv(ENV, str(root))
    monkeypatch.delenv("TRADING_DB_PATH", raising=False)
    monkeypatch.delenv("TRADING_SOURCE_ARCHIVE_DIR", raising=False)
    monkeypatch.delenv("COMPLEX_BROKERAGE_SOURCE_ARCHIVE_DIR", raising=False)
    monkeypatch.delenv("TRADING_WORKFLOW_SETTINGS_PATH", raising=False)
    set_production_cli_mode(False)

    assert resolve_db_path(None) == DEFAULT_DEV_TW_DB_PATH.resolve()
    assert formal_input_dir(production=False) == (PROJECT_ROOT / "input").resolve()
    assert formal_output_dir(production=False) == (PROJECT_ROOT / "output").resolve()
    assert formal_backup_dir(production=False) == (
        PROJECT_ROOT / "data" / "backups"
    ).resolve()
    assert formal_source_archive_dir(production=False) == (
        PROJECT_ROOT / "data" / "source_archive"
    ).resolve()
    assert formal_settings_path(production=False) == (
        PROJECT_ROOT / "data" / "user_workflow_settings.json"
    ).resolve()
    assert resolve_cli_output_dir(None, production=False) == (
        PROJECT_ROOT / "output"
    ).resolve()
    assert resolve_cli_input_dir(None, production=False) == (
        PROJECT_ROOT / "input"
    ).resolve()
    assert resolve_source_archive_dir() == (
        PROJECT_ROOT / "data" / "source_archive"
    ).resolve()
    assert resolve_cb_source_archive_dir() == (
        PROJECT_ROOT / "data" / "cb_source_archive"
    ).resolve()

    reserved = reserved_tw_db_path()
    assert reserved == (root / "data" / "trading.db").resolve()
    with pytest.raises(TradingReportError, match="正式|拒絕"):
        assert_isolated_db_path(reserved)


def test_f01_dev_rejects_explicit_paths_under_private_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _make_private_root(tmp_path)
    monkeypatch.setenv(ENV, str(root))
    set_production_cli_mode(False)
    with pytest.raises(TradingReportError, match="開發模式不得讀寫正式資料外部根"):
        resolve_cli_output_dir(str(root / "output"), production=False)
    with pytest.raises(TradingReportError, match="開發模式不得讀寫正式資料外部根"):
        resolve_cli_input_dir(str(root / "input"), production=False)
    with pytest.raises(TradingReportError, match="開發模式不得讀寫正式資料外部根"):
        resolve_source_archive_dir(str(root / "data" / "source_archive"))


def test_f01_dev_settings_and_backup_stay_off_private_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _make_private_root(tmp_path)
    monkeypatch.setenv(ENV, str(root))
    monkeypatch.delenv("TRADING_WORKFLOW_SETTINGS_PATH", raising=False)
    set_production_cli_mode(False)
    settings_path = tmp_path / "uat" / "user_workflow_settings.json"
    settings_path.parent.mkdir(parents=True)
    monkeypatch.setattr(
        "backend.services.batch_workflow_service.DEFAULT_SETTINGS_PATH",
        settings_path,
    )
    loaded = load_workflow_settings()
    assert not Path(loaded.input_dir).resolve().is_relative_to(root)
    assert not Path(loaded.output_dir).resolve().is_relative_to(root)
    assert resolve_settings_path().resolve() == settings_path.resolve()

    saved = save_workflow_settings(
        WorkflowUserSettings(
            input_dir=str(tmp_path / "uat_input"),
            output_dir=str(tmp_path / "uat_output"),
        )
    )
    assert saved.resolve() == settings_path.resolve()
    assert not saved.resolve().is_relative_to(root)

    with pytest.raises(TradingReportError, match="開發模式不得讀寫正式資料外部根"):
        save_workflow_settings(
            WorkflowUserSettings(
                input_dir=str(root / "input"),
                output_dir=str(root / "output"),
            )
        )

    assert formal_backup_dir(production=False) == (
        PROJECT_ROOT / "data" / "backups"
    ).resolve()
    assert not formal_backup_dir(production=False).is_relative_to(root)
    db = tmp_path / "uat" / "bak_src.db"
    db.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db) as conn:
        conn.execute("CREATE TABLE t (id INTEGER)")
        conn.commit()
    dest = backup_database(db, output_dir=tmp_path / "bak", production=False)
    assert dest.is_file()
    assert not dest.is_relative_to(root)


def test_f05_escaped_child_under_private_root_rejected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """F-05：子路徑 resolve 後越出外部根時拒絕（以 symlink／junction 模擬）。"""
    root = _make_private_root(tmp_path)
    outside = tmp_path / "outside_escape"
    outside.mkdir()
    # 若 output 已存在則改為檔案替換為連結目標探測：改測 backup 子連結
    escaped = root / "data" / "backups"
    # 重建 backups 為指向外部的連結（Windows junction 或 symlink）
    import os
    import shutil

    shutil.rmtree(escaped)
    try:
        os.symlink(outside, escaped, target_is_directory=True)
    except OSError:
        # Windows 無 symlink 權限時改用 junction
        rc = os.system(f'cmd /c mklink /J "{escaped}" "{outside}"')
        if rc != 0:
            pytest.skip("無法建立 symlink／junction 以驗證 containment")
    monkeypatch.setenv(ENV, str(root))
    with pytest.raises(TradingReportError, match="越出|外部根"):
        formal_backup_dir(production=True)


def test_f04_production_explicit_output_outside_still_allowed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """F-04：正式模式明示非 DB 路徑可在外部根外（不自行全面禁止）。"""
    root = _make_private_root(tmp_path)
    monkeypatch.setenv(ENV, str(root))
    custom = tmp_path / "custom_out"
    custom.mkdir()
    assert resolve_cli_output_dir(str(custom), production=True) == custom.resolve()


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
    project_formal = PROJECT_ROOT / "data" / "trading.db"
    if project_formal.exists():
        assert target.resolve() != project_formal.resolve()


def test_production_backup_default_dir_under_private_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _make_private_root(tmp_path)
    monkeypatch.setenv(ENV, str(root))
    db = root / "data" / "trading.db"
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
    root = _make_private_root(tmp_path)
    monkeypatch.setenv(ENV, str(root))
    remapped = resolve_cli_output_dir(str(DEFAULT_OUTPUT_DIR), production=True)
    assert remapped == (root / "output").resolve()
    assert not remapped.is_relative_to(PROJECT_ROOT.resolve())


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


def test_tw_cb_reserved_remain_separated(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _make_private_root(tmp_path)
    monkeypatch.setenv(ENV, str(root))
    monkeypatch.delenv("TRADING_SOURCE_ARCHIVE_DIR", raising=False)
    monkeypatch.delenv("COMPLEX_BROKERAGE_SOURCE_ARCHIVE_DIR", raising=False)
    tw = formal_tw_db_path(production=True)
    cb = formal_cb_db_path(production=True)
    assert tw != cb
    set_production_cli_mode(True)
    try:
        tw_arch = resolve_source_archive_dir()
        cb_arch = resolve_cb_source_archive_dir()
    finally:
        set_production_cli_mode(False)
    assert tw_arch != cb_arch
    assert tw_arch.is_relative_to(root)
    assert cb_arch.is_relative_to(root)


def _make_sqlite(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path) as conn:
        conn.execute("CREATE TABLE t (id INTEGER)")
        conn.commit()
    return path


def test_f01_r1_dev_backup_rejects_explicit_dest_under_private_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """F-01-R1：開發 Backup 明示目的地在正式根內 → 寫入前拒絕。"""
    root = _make_private_root(tmp_path)
    monkeypatch.setenv(ENV, str(root))
    src = _make_sqlite(tmp_path / "uat" / "bak_src.db")
    dest_dir = root / "data" / "backups"
    with pytest.raises(TradingReportError, match="開發模式不得讀寫正式資料外部根"):
        backup_database(src, output_dir=dest_dir, production=False)
    assert list(dest_dir.glob("*.db")) == []


def test_f01_r1_dev_backup_rejects_source_under_private_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """F-01-R1：開發 Backup 來源在正式根內 → 開啟 DB 前拒絕。"""
    root = _make_private_root(tmp_path)
    monkeypatch.setenv(ENV, str(root))
    src = _make_sqlite(root / "data" / "uat" / "src_under_private.db")
    safe_dest = tmp_path / "safe_bak"
    with pytest.raises(TradingReportError, match="開發模式不得讀寫正式資料外部根"):
        backup_database(src, output_dir=safe_dest, production=False)
    assert list(safe_dest.glob("*.db")) == [] if safe_dest.exists() else True


def test_f01_r1_dev_backup_default_dest_stays_off_private_and_works(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """合法隔離 Backup：來源與明示目的皆在專案外／tmp → 成功。"""
    root = _make_private_root(tmp_path)
    monkeypatch.setenv(ENV, str(root))
    src = _make_sqlite(tmp_path / "uat" / "ok_src.db")
    dest_dir = tmp_path / "uat_backups"
    dest = backup_database(src, output_dir=dest_dir, production=False)
    assert dest.is_file()
    assert dest.is_relative_to(dest_dir.resolve())
    assert not dest.is_relative_to(root)


def test_f01_r2_uat_named_db_under_private_root_rejected_tw_cb(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """F-01-R2：外部根內 UAT 命名 DB 仍須被 TW／CB 閘門拒絕。"""
    root = _make_private_root(tmp_path)
    monkeypatch.setenv(ENV, str(root))
    set_production_cli_mode(False)
    tw_uat = root / "data" / "uat" / "tw_dev.db"
    cb_uat = root / "data" / "uat" / "complex_brokerage" / "cb_dev.db"
    tw_uat.parent.mkdir(parents=True, exist_ok=True)
    cb_uat.parent.mkdir(parents=True, exist_ok=True)

    with pytest.raises(TradingReportError, match="開發模式不得讀寫正式資料外部根"):
        resolve_db_path(str(tw_uat), production=False)
    with pytest.raises(TradingReportError, match="開發模式不得讀寫正式資料外部根"):
        resolve_cb_db_path(str(cb_uat))
    with pytest.raises(TradingReportError, match="開發模式不得讀寫正式資料外部根"):
        assert_isolated_db_path(tw_uat)
    with pytest.raises(TradingReportError, match="開發模式不得讀寫正式資料外部根"):
        assert_cb_isolated_db_path(cb_uat)
    with pytest.raises(TradingReportError, match="開發模式不得讀寫正式資料外部根"):
        assert_cli_db_access(tw_uat, production=False)


def test_f04_production_rejects_sensitive_dest_under_project_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """F-04：正式模式不得將敏感輸出指向開發工作區；外部根外合法目的地仍可。"""
    root = _make_private_root(tmp_path)
    monkeypatch.setenv(ENV, str(root))
    external = tmp_path / "owner_export"
    external.mkdir()
    assert resolve_cli_output_dir(str(external), production=True) == external.resolve()

    project_out = PROJECT_ROOT / "output" / "prod_leak_probe"
    with pytest.raises(TradingReportError, match="開發工作區"):
        resolve_cli_output_dir(str(project_out), production=True)

    src = _make_sqlite(root / "data" / "trading.db")
    with pytest.raises(TradingReportError, match="開發工作區"):
        backup_database(
            src,
            output_dir=PROJECT_ROOT / "data" / "backups",
            production=True,
        )
    dest = backup_database(src, output_dir=external / "bak", production=True)
    assert dest.is_file()
    assert dest.is_relative_to(external.resolve())


def test_f04_production_settings_and_archive_defaults_under_private(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """F-04：Settings／Archive 預設在正式根；明示外部合法覆寫可；指向專案工作區拒。"""
    root = _make_private_root(tmp_path)
    monkeypatch.setenv(ENV, str(root))
    monkeypatch.delenv("TRADING_SOURCE_ARCHIVE_DIR", raising=False)
    monkeypatch.delenv("COMPLEX_BROKERAGE_SOURCE_ARCHIVE_DIR", raising=False)
    monkeypatch.delenv("TRADING_WORKFLOW_SETTINGS_PATH", raising=False)
    set_production_cli_mode(True)
    try:
        assert resolve_source_archive_dir().is_relative_to(root)
        assert resolve_cb_source_archive_dir().is_relative_to(root)
        assert resolve_settings_path().is_relative_to(root)
        external = tmp_path / "owner_archive"
        external.mkdir()
        assert resolve_source_archive_dir(str(external)) == external.resolve()
        with pytest.raises(TradingReportError, match="開發工作區"):
            resolve_source_archive_dir(str(PROJECT_ROOT / "data" / "source_archive"))
    finally:
        set_production_cli_mode(False)


def test_f01_r3_output_junction_to_private_rejected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """F-01-R3 A：開發 output Junction→正式根；formal／resolve 預設須拒絕。"""
    root = _make_private_root(tmp_path)
    monkeypatch.setenv(ENV, str(root))
    link = tmp_path / "dev_layout" / "output"
    kind = _make_dir_reparse(link, root / "output")
    assert link.resolve() == (root / "output").resolve()
    monkeypatch.setattr("backend.config.DEFAULT_OUTPUT_DIR", link)
    with pytest.raises(TradingReportError, match="開發模式不得讀寫正式資料外部根"):
        formal_output_dir(production=False)
    with pytest.raises(TradingReportError, match="開發模式不得讀寫正式資料外部根"):
        resolve_cli_output_dir(None, production=False)
    assert kind in {"symlink", "junction"}


def test_f01_r3_input_junction_to_private_rejected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """F-01-R3 B：預設 input resolver 同類 Junction 漏洞。"""
    root = _make_private_root(tmp_path)
    monkeypatch.setenv(ENV, str(root))
    link = tmp_path / "dev_layout" / "input"
    _make_dir_reparse(link, root / "input")
    monkeypatch.setattr("backend.config.DEFAULT_INPUT_DIR", link)
    with pytest.raises(TradingReportError, match="開發模式不得讀寫正式資料外部根"):
        formal_input_dir(production=False)
    with pytest.raises(TradingReportError, match="開發模式不得讀寫正式資料外部根"):
        resolve_cli_input_dir(None, production=False)


def test_f01_r3_backup_default_junction_rejected_before_write(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """F-01-R3 C：預設 backup 經 Junction 落入正式根 → formal／service 拒絕。"""
    root = _make_private_root(tmp_path)
    monkeypatch.setenv(ENV, str(root))
    link = tmp_path / "dev_layout" / "backups"
    _make_dir_reparse(link, root / "data" / "backups")
    monkeypatch.setattr("backend.config.BACKUP_DIR", link)
    with pytest.raises(TradingReportError, match="開發模式不得讀寫正式資料外部根"):
        formal_backup_dir(production=False)
    src = _make_sqlite(tmp_path / "uat" / "src.db")
    with pytest.raises(TradingReportError, match="開發模式不得讀寫正式資料外部根"):
        backup_database(src, output_dir=None, production=False)
    assert list((root / "data" / "backups").glob("*.db")) == []


def test_f01_r3_archive_and_settings_junction_rejected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """F-01-R3 D／E：archive／settings 預設經 Junction 落入正式根須拒絕。"""
    root = _make_private_root(tmp_path)
    monkeypatch.setenv(ENV, str(root))
    monkeypatch.delenv("TRADING_SOURCE_ARCHIVE_DIR", raising=False)
    monkeypatch.delenv("COMPLEX_BROKERAGE_SOURCE_ARCHIVE_DIR", raising=False)
    monkeypatch.delenv("TRADING_WORKFLOW_SETTINGS_PATH", raising=False)
    set_production_cli_mode(False)

    arch_link = tmp_path / "dev_layout" / "source_archive"
    _make_dir_reparse(arch_link, root / "data" / "source_archive")
    monkeypatch.setattr("backend.config.SOURCE_ARCHIVE_DIR", arch_link)
    with pytest.raises(TradingReportError, match="開發模式不得讀寫正式資料外部根"):
        formal_source_archive_dir(production=False)
    with pytest.raises(TradingReportError, match="開發模式不得讀寫正式資料外部根"):
        resolve_source_archive_dir()

    cb_arch_link = tmp_path / "dev_layout" / "cb_source_archive"
    _make_dir_reparse(cb_arch_link, root / "data" / "cb_source_archive")
    monkeypatch.setattr(
        "backend.complex_brokerage.config.CB_SOURCE_ARCHIVE_DIR", cb_arch_link
    )
    with pytest.raises(TradingReportError, match="開發模式不得讀寫正式資料外部根"):
        resolve_cb_source_archive_dir()

    settings_parent = tmp_path / "dev_layout" / "data"
    _make_dir_reparse(settings_parent, root / "data")
    settings_link = settings_parent / "user_workflow_settings.json"
    monkeypatch.setattr(
        "backend.services.batch_workflow_service.DEFAULT_SETTINGS_PATH",
        settings_link,
    )
    monkeypatch.setattr(
        "backend.config.PROJECT_ROOT",
        tmp_path / "dev_layout",
    )
    with pytest.raises(TradingReportError, match="開發模式不得讀寫正式資料外部根"):
        formal_settings_path(production=False)
    with pytest.raises(TradingReportError, match="開發模式不得讀寫正式資料外部根"):
        resolve_settings_path()
    with pytest.raises(TradingReportError, match="開發模式不得讀寫正式資料外部根"):
        save_workflow_settings(
            WorkflowUserSettings(
                input_dir=str(tmp_path / "uat_in"),
                output_dir=str(tmp_path / "uat_out"),
            )
        )


def test_f01_r3_dev_db_defaults_via_uat_junction_rejected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """F-01-R3 F：開發預設 TW／CB DB 父目錄 Junction 至正式根 → resolve 拒絕。"""
    root = _make_private_root(tmp_path)
    monkeypatch.setenv(ENV, str(root))
    monkeypatch.delenv("TRADING_DB_PATH", raising=False)
    monkeypatch.delenv("COMPLEX_BROKERAGE_DB_PATH", raising=False)

    tw_uat_link = tmp_path / "dev_layout" / "uat"
    _make_dir_reparse(tw_uat_link, root / "data" / "uat")
    tw_db = tw_uat_link / "tw_dev.db"
    monkeypatch.setattr("backend.config.DEFAULT_DEV_TW_DB_PATH", tw_db)
    with pytest.raises(TradingReportError, match="開發模式不得讀寫正式資料外部根"):
        resolve_db_path(None, production=False)

    cb_parent = tmp_path / "dev_layout" / "cb_uat"
    _make_dir_reparse(cb_parent, root / "data" / "uat")
    cb_db = cb_parent / "complex_brokerage" / "cb_dev.db"
    monkeypatch.setattr(
        "backend.complex_brokerage.config.DEFAULT_DEV_CB_DB_PATH", cb_db
    )
    with pytest.raises(TradingReportError, match="開發模式不得讀寫正式資料外部根"):
        resolve_cb_db_path(None)

    # 正式根內 UAT 命名（R2 回歸）
    with pytest.raises(TradingReportError, match="開發模式不得讀寫正式資料外部根"):
        assert_isolated_db_path(root / "data" / "uat" / "tw_dev.db")
    with pytest.raises(TradingReportError, match="開發模式不得讀寫正式資料外部根"):
        assert_cb_isolated_db_path(
            root / "data" / "uat" / "complex_brokerage" / "cb_dev.db"
        )


def test_f01_r3_f04_contract_still_allows_external_explicit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """F-01-R3 G：F-04 合法明示外部路徑仍可；正式不得寫入開發工作區。"""
    root = _make_private_root(tmp_path)
    monkeypatch.setenv(ENV, str(root))
    external = tmp_path / "owner_ok"
    external.mkdir()
    assert resolve_cli_output_dir(str(external), production=True) == external.resolve()
    assert resolve_cli_input_dir(str(external), production=True) == external.resolve()
    src = _make_sqlite(root / "data" / "trading.db")
    dest = backup_database(src, output_dir=external / "bak", production=True)
    assert dest.is_file()
    with pytest.raises(TradingReportError, match="開發工作區"):
        backup_database(
            src, output_dir=PROJECT_ROOT / "data" / "backups", production=True
        )
