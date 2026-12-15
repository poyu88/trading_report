"""F-07／F-08：明示匯入／CSV 匯出跨根路徑閘門（合成測資）。

SOURCE: SYNTHETIC_CONTRACT
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from backend.complex_brokerage import PROFILE_SINOPAC_CB_XLSX_V1
from backend.complex_brokerage.db.session import init_cb_db, make_cb_session_factory
from backend.complex_brokerage.services.import_service import (
    apply_cb_import,
    preview_cb_import,
)
from backend.config import PROJECT_ROOT
from backend.db.session import init_db, make_session_factory
from backend.domain.exceptions import FileFormatError, TradingReportError
from backend.services.batch_workflow_service import set_production_cli_mode
from backend.services.export_service import (
    export_standard_trade_template_csv,
    export_standard_trades_csv,
    write_standard_trade_csv_rows,
)
from backend.services.import_service import apply_import, preview_import
from backend.services.standard_trade_csv import STANDARD_TRADE_PROFILE_ID

ENV = "TRADING_REPORT_PRIVATE_ROOT"


def _make_private_root(tmp_path: Path) -> Path:
    root = tmp_path / "private_root"
    (root / "data" / "backups").mkdir(parents=True)
    (root / "input").mkdir(parents=True)
    (root / "output").mkdir(parents=True)
    (root / "data" / "source_archive").mkdir(parents=True)
    return root.resolve()


def _make_dir_reparse(link: Path, target: Path) -> str:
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
                "無法建立 symlink／junction；不得以普通字串路徑取代 Reparse 驗證"
            )
        return "junction"


def _dummy_source(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("synthetic-source\n", encoding="utf-8")
    return path


def _tw_session(tmp_path: Path):
    db = tmp_path / "uat" / "tw_io.db"
    db.parent.mkdir(parents=True, exist_ok=True)
    engine = init_db(db)
    return make_session_factory(engine)()


def _cb_session(tmp_path: Path):
    db = tmp_path / "uat" / "complex_brokerage" / "cb_io.db"
    db.parent.mkdir(parents=True, exist_ok=True)
    engine = init_cb_db(db, use_alembic=True)
    return make_cb_session_factory(engine)()


# --- F-07 ---


def test_f07_tw_preview_rejects_source_under_private_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _make_private_root(tmp_path)
    monkeypatch.setenv(ENV, str(root))
    set_production_cli_mode(False)
    src = _dummy_source(root / "input" / "stmt.csv")
    with pytest.raises(TradingReportError, match="開發模式不得讀寫正式資料外部根"):
        preview_import(src, STANDARD_TRADE_PROFILE_ID)


def test_f07_tw_apply_rejects_source_under_private_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _make_private_root(tmp_path)
    monkeypatch.setenv(ENV, str(root))
    set_production_cli_mode(False)
    src = _dummy_source(root / "input" / "stmt_apply.csv")
    session = _tw_session(tmp_path)
    try:
        with pytest.raises(TradingReportError, match="開發模式不得讀寫正式資料外部根"):
            apply_import(session, src, "券商", "帳", STANDARD_TRADE_PROFILE_ID)
    finally:
        session.close()


def test_f07_cb_preview_rejects_source_under_private_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _make_private_root(tmp_path)
    monkeypatch.setenv(ENV, str(root))
    set_production_cli_mode(False)
    src = _dummy_source(root / "input" / "cb.xlsx")
    with pytest.raises(TradingReportError, match="開發模式不得讀寫正式資料外部根"):
        preview_cb_import(src, PROFILE_SINOPAC_CB_XLSX_V1)


def test_f07_cb_apply_rejects_source_under_private_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _make_private_root(tmp_path)
    monkeypatch.setenv(ENV, str(root))
    set_production_cli_mode(False)
    src = _dummy_source(root / "input" / "cb_apply.xlsx")
    session = _cb_session(tmp_path)
    try:
        with pytest.raises(TradingReportError, match="開發模式不得讀寫正式資料外部根"):
            apply_cb_import(session, src, "券商", "帳", PROFILE_SINOPAC_CB_XLSX_V1)
    finally:
        session.close()


def test_f07_production_rejects_source_under_project_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _make_private_root(tmp_path)
    monkeypatch.setenv(ENV, str(root))
    set_production_cli_mode(True)
    try:
        # 使用專案內既有公開路徑語意（合成檔寫入 tmp 後無法寫 PROJECT_ROOT）；
        # 以 PROJECT_ROOT 下相對路徑字串解析（若目錄不可寫則用既有檔或 skip）。
        probe = PROJECT_ROOT / "README.md"
        if not probe.is_file():
            pytest.skip("開發工作區缺少 README.md 作為正式模式拒讀探測")
        with pytest.raises(TradingReportError, match="開發工作區"):
            preview_import(probe, STANDARD_TRADE_PROFILE_ID)
        with pytest.raises(TradingReportError, match="開發工作區"):
            preview_cb_import(probe, PROFILE_SINOPAC_CB_XLSX_V1)
    finally:
        set_production_cli_mode(False)


def test_f07_production_allows_legal_external_source(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _make_private_root(tmp_path)
    monkeypatch.setenv(ENV, str(root))
    set_production_cli_mode(True)
    external = _dummy_source(tmp_path / "owner_inbox" / "stmt.csv")
    try:
        # 路徑閘門通過後，內容可能因格式失敗；不得因跨根政策拒絕。
        try:
            preview_import(external, STANDARD_TRADE_PROFILE_ID)
        except FileFormatError:
            pass
        except TradingReportError as exc:
            msg = str(exc)
            assert "開發工作區" not in msg
            assert "正式資料外部根" not in msg
    finally:
        set_production_cli_mode(False)


def test_f07_dev_allows_legal_external_source(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _make_private_root(tmp_path)
    monkeypatch.setenv(ENV, str(root))
    set_production_cli_mode(False)
    external = _dummy_source(tmp_path / "legal_inbox" / "stmt.csv")
    try:
        preview_import(external, STANDARD_TRADE_PROFILE_ID)
    except FileFormatError:
        pass
    except TradingReportError as exc:
        msg = str(exc)
        assert "正式資料外部根" not in msg
        assert "開發工作區" not in msg


# --- F-08 ---


def test_f08_dev_template_rejects_under_private_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _make_private_root(tmp_path)
    monkeypatch.setenv(ENV, str(root))
    set_production_cli_mode(False)
    out = root / "output" / "template.csv"
    with pytest.raises(TradingReportError, match="開發模式不得讀寫正式資料外部根"):
        export_standard_trade_template_csv(out)
    assert not out.exists()
    assert list((root / "output").glob("*.csv")) == []
    assert list((root / "output").glob("*.tmp")) == []


def test_f08_dev_trades_rejects_under_private_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _make_private_root(tmp_path)
    monkeypatch.setenv(ENV, str(root))
    set_production_cli_mode(False)
    out = root / "output" / "trades.csv"
    session = _tw_session(tmp_path)
    try:
        with pytest.raises(TradingReportError, match="開發模式不得讀寫正式資料外部根"):
            export_standard_trades_csv(session, out)
    finally:
        session.close()
    assert not out.exists()


def test_f08_production_template_rejects_under_project_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _make_private_root(tmp_path)
    monkeypatch.setenv(ENV, str(root))
    set_production_cli_mode(True)
    out = PROJECT_ROOT / "output" / "_f08_r4_probe_template.csv"
    try:
        with pytest.raises(TradingReportError, match="開發工作區"):
            export_standard_trade_template_csv(out)
        assert not out.exists()
    finally:
        set_production_cli_mode(False)
        if out.exists():
            out.unlink(missing_ok=True)


def test_f08_production_trades_rejects_under_project_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _make_private_root(tmp_path)
    monkeypatch.setenv(ENV, str(root))
    set_production_cli_mode(True)
    out = PROJECT_ROOT / "output" / "_f08_r4_probe_trades.csv"
    session = _tw_session(tmp_path)
    try:
        with pytest.raises(TradingReportError, match="開發工作區"):
            export_standard_trades_csv(session, out)
        assert not out.exists()
    finally:
        session.close()
        set_production_cli_mode(False)
        if out.exists():
            out.unlink(missing_ok=True)


def test_f08_production_allows_legal_external_export(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _make_private_root(tmp_path)
    monkeypatch.setenv(ENV, str(root))
    set_production_cli_mode(True)
    out = tmp_path / "owner_export" / "template.csv"
    try:
        result = export_standard_trade_template_csv(out)
        assert result.is_file()
        assert result.resolve() == out.resolve()
    finally:
        set_production_cli_mode(False)


def test_f08_dev_allows_legal_external_export(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _make_private_root(tmp_path)
    monkeypatch.setenv(ENV, str(root))
    set_production_cli_mode(False)
    out = tmp_path / "legal_out" / "template.csv"
    result = export_standard_trade_template_csv(out)
    assert result.is_file()
    write_standard_trade_csv_rows(tmp_path / "legal_out" / "rows.csv", [])
    assert (tmp_path / "legal_out" / "rows.csv").is_file()


def test_f08_junction_to_private_or_project_rejected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _make_private_root(tmp_path)
    monkeypatch.setenv(ENV, str(root))
    set_production_cli_mode(False)
    link = tmp_path / "dev_out_link"
    _make_dir_reparse(link, root / "output")
    out = link / "via_junction.csv"
    with pytest.raises(TradingReportError, match="開發模式不得讀寫正式資料外部根"):
        export_standard_trade_template_csv(out)
    assert list((root / "output").glob("*.csv")) == []

    set_production_cli_mode(True)
    try:
        # 正式模式：Junction 指向開發工作區 output
        proj_link = tmp_path / "prod_to_project_out"
        proj_target = PROJECT_ROOT / "output"
        if not proj_target.is_dir():
            pytest.skip("開發工作區 output 目錄不存在，略過正式→專案 Junction")
        _make_dir_reparse(proj_link, proj_target)
        with pytest.raises(TradingReportError, match="開發工作區"):
            export_standard_trade_template_csv(proj_link / "leak.csv")
    finally:
        set_production_cli_mode(False)
