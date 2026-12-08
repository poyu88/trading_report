"""Owner UAT Correction：default 帳戶／全選／內容辨識／跨產品相容。

SOURCE: SYNTHETIC_CONTRACT — tmp／合成；非正式 DB；保留原 Candidate Evidence。
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from sqlalchemy import func, select

from backend.complex_brokerage import PROFILE_SINOPAC_CB_XLSX_V1
from backend.db.models import TradeRow
from backend.db.session import create_db_engine, init_db, make_session_factory
from backend.services.batch_workflow_service import (
    WorkflowUserSettings,
    detect_profile_candidates,
    resolve_account_for_broker,
)
from backend.services.workflow_ux import apply_file_selection_command, label_detect_reason
from tests.fr14_cb_fixtures import make_row, write_cb_xlsx


def _write_fubon_csv(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "成交日期,交易類別,股票名稱,成交股數,成交單價,成交價金,手續費,交易稅,利息,淨收付金額,幣別\n"
        "2024/01/15,現股買進,測試(0050),1000,10,10000,1,0,0,-10001.00,TWD\n",
        encoding="utf-8-sig",
    )
    return path


def test_delta_01_select_a_selects_all_listed_files() -> None:
    selected, action = apply_file_selection_command(
        "a", set(), total=5, auto_indices={0, 1}
    )
    assert action in {"select_all", "select_auto"}
    assert selected == {0, 1, 2, 3, 4}


def test_delta_02_unconfigured_broker_uses_literal_default_account() -> None:
    settings = WorkflowUserSettings(default_accounts={"富邦": "custom_fubon"})
    assert resolve_account_for_broker("富邦", settings) == "custom_fubon"
    assert resolve_account_for_broker("玉山", settings) == "default"
    assert resolve_account_for_broker("永豐複委託", settings) == "default"


def test_delta_03_does_not_persist_default_into_empty_settings(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from backend.services import batch_workflow_service as bws

    settings_path = tmp_path / "settings.json"
    monkeypatch.setenv("TRADING_WORKFLOW_SETTINGS_PATH", str(settings_path))
    loaded = bws.load_workflow_settings()
    assert loaded.default_accounts == {}
    assert resolve_account_for_broker("富邦", loaded) == "default"
    # 不得因解析而寫回 settings
    assert not settings_path.exists() or "富邦" not in settings_path.read_text(
        encoding="utf-8"
    )


def test_delta_04_cb_content_rejected_by_tw_detection_regardless_of_filename(
    tmp_path: Path,
) -> None:
    cb = write_cb_xlsx(tmp_path / "一般台股報表.xlsx", [make_row()])
    renamed = tmp_path / "no_keyword.xlsx"
    shutil.copy2(cb, renamed)
    for path in (cb, renamed):
        det = detect_profile_candidates(path)
        assert det.selected_profile != PROFILE_SINOPAC_CB_XLSX_V1
        assert det.selected_profile is None or det.reason.startswith("incompatible")
        assert "incompatible" in det.reason or det.reason == "incompatible_complex_brokerage"
        zh = label_detect_reason(det.reason)
        assert "複委託" in zh or "不相容" in zh or "台股" in zh


def test_delta_05_tw_content_still_detected_when_filename_has_cb_keyword(
    tmp_path: Path,
) -> None:
    path = _write_fubon_csv(tmp_path / "永豐複委託_看起來像.csv")
    det = detect_profile_candidates(path)
    assert det.selected_profile == "fubon_csv_v1"
    assert det.suggested_broker == "富邦"
    assert det.reason == "single_match"


def test_delta_06_broker_hint_from_profile_not_filename(tmp_path: Path) -> None:
    path = _write_fubon_csv(tmp_path / "玉山證券對帳單.csv")
    det = detect_profile_candidates(path)
    assert det.selected_profile == "fubon_csv_v1"
    assert det.suggested_broker == "富邦"
    assert det.suggested_broker != "玉山"


def test_delta_07_tw_apply_batch_skips_cb_file_no_write(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from backend.cli import main

    input_dir = tmp_path / "input"
    input_dir.mkdir()
    write_cb_xlsx(input_dir / "plain.xlsx", [make_row()])
    db = tmp_path / "uat" / "tw.db"
    init_db(db)
    monkeypatch.setenv("TRADING_SOURCE_ARCHIVE_DIR", str(tmp_path / "archive"))
    monkeypatch.setenv(
        "TRADING_WORKFLOW_SETTINGS_PATH", str(tmp_path / "settings.json")
    )
    code = main(
        [
            "--db",
            str(db),
            "workflow",
            "apply-batch",
            "--input-dir",
            str(input_dir),
            "--yes",
        ]
    )
    assert code != 0
    Session = make_session_factory(create_db_engine(db))
    with Session() as session:
        assert (session.scalar(select(func.count()).select_from(TradeRow)) or 0) == 0


def test_delta_08_cb_import_rejects_tw_file_with_chinese_reason(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    from backend import cli as cli_mod
    from backend.complex_brokerage.db.session import upgrade_cb_db

    cb_db = tmp_path / "uat" / "complex_brokerage" / "cb.db"
    upgrade_cb_db(cb_db)
    tw_file = _write_fubon_csv(tmp_path / "複委託看起來像.csv")
    settings = type("S", (), {"input_dir": str(tmp_path), "output_dir": str(tmp_path)})()
    answers = iter(["1", str(tw_file), ""])  # manual path → pause

    def _inp(*_a, **_k):
        try:
            return next(answers)
        except StopIteration as exc:
            raise AssertionError("input exhausted") from exc

    monkeypatch.setattr("builtins.input", _inp)
    cli_mod._menu_cb_import(cb_db, settings)
    out = capsys.readouterr().out
    assert "台股" in out or "不相容" in out or "無法" in out
    assert "複委託" in out or "產品" in out or "辨識" in out
