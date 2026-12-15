"""FR-18 Stage 1：共用 CLI Shell／選單編號／Adapter／匯出路徑閘（合成測資）。"""

from __future__ import annotations

from pathlib import Path

import pytest

from backend.cli_shell.adapters.base import DispatchResult
from backend.cli_shell.adapters.cb_adapter import CbProductAdapter
from backend.cli_shell.adapters.tw_adapter import TwProductAdapter
from backend.cli_shell.export_paths import ensure_output_dir
from backend.cli_shell.menu_catalog import (
    MENU_ITEMS,
    MenuSection,
    product_menu_titles,
)
from backend.cli_shell.menu_render import render_unified_main_menu_lines
from backend.cli_shell.menu_shell import run_product_main_menu
from backend.domain.exceptions import TradingReportError


def test_fr18_s1_catalog_numbers_and_titles_match_owner_d01() -> None:
    titles = product_menu_titles(product="TW")
    assert titles[1] == "批次匯入交易資料"
    assert titles[2] == "單一檔案預覽"
    assert titles[3] == "產生交易模板"
    assert titles[4] == "查詢匯入來源"
    assert titles[5] == "FIFO 配對更新"
    assert titles[6] == "財務投影與驗證"
    assert titles[7] == "對帳異常查詢"
    assert titles[8] == "匯出交易資料"
    assert titles[9] == "年度交易報表"
    assert titles[10] == "個股全歷史報表"
    assert titles[11] == "設定預設值"
    assert titles[12] == "顯示完整路徑"
    assert titles[13] == "資料庫備份"
    assert titles[0] == "返回產品選擇"
    assert product_menu_titles(product="CB") == titles


def test_fr18_s1_single_layer_three_visual_sections() -> None:
    lines = render_unified_main_menu_lines()
    text = "\n".join(lines)
    assert MenuSection.IMPORT.value in text
    assert MenuSection.EXPORT.value in text
    assert MenuSection.SYSTEM.value in text
    # 非巢狀：三大標題後直接列編號
    assert " 1. 批次匯入交易資料" in text
    assert "10. 個股全歷史報表" in text
    assert "13. 資料庫備份" in text
    assert " 0. 返回產品選擇" in text
    # 僅一份選單定義
    assert len([i for i in MENU_ITEMS if i.number == 5]) == 1


def test_fr18_s1_menu_zero_returns_to_product_not_exit(monkeypatch: pytest.MonkeyPatch) -> None:
    adapter = TwProductAdapter(Path("data/uat/tw_dev.db"))
    answers = iter(["0"])
    monkeypatch.setattr(
        "backend.cli_shell.menu_shell.clear_terminal_if_tty", lambda: None
    )
    run_product_main_menu(
        adapter,
        header_lines=["mode"],
        input_func=lambda _p="": next(answers),
        wait_return=lambda _m="": None,
    )


def test_fr18_s1_product_menu_zero_exits() -> None:
    import inspect

    from backend import cli as cli_mod

    src = inspect.getsource(cli_mod._run_workflow_menu)
    assert "離開程式" in src
    assert '_menu_option_label(0, "離開程式")' in src or "離開程式" in src


def test_fr18_s1_tw_cb_same_numbers_different_availability() -> None:
    tw = TwProductAdapter(Path("data/uat/tw_dev.db"))
    cb = CbProductAdapter(Path("data/uat/complex_brokerage/cb_dev.db"))
    for n in range(14):
        assert n in product_menu_titles(product="TW")
    assert tw.availability(3).status.value == "available"
    assert cb.availability(3).status.value == "not_applicable"
    assert "不適用" in cb.availability(3).message or "不得" in cb.availability(3).message
    assert cb.availability(8).status.value == "not_applicable"
    # Stage 3：D-04／D-05 已接入；CB #3／#8 維持 N/A
    assert cb.availability(2).status.value == "available"
    assert cb.availability(4).status.value == "available"
    assert tw.availability(6).status.value == "available"
    assert tw.availability(7).status.value == "available"
    assert tw.availability(13).status.value == "available"
    assert cb.availability(13).status.value == "available"


def test_fr18_s1_cb_na_does_not_call_tw_template(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    called: list[str] = []
    monkeypatch.setattr(
        "backend.cli._menu_export_template",
        lambda *_a, **_k: called.append("tw_template"),
    )
    adapter = CbProductAdapter(Path("data/uat/complex_brokerage/cb_dev.db"))
    result = adapter.dispatch(3)
    assert result is DispatchResult.NOT_APPLICABLE
    assert called == []
    out = capsys.readouterr().out
    assert "不適用" in out or "不得" in out


def test_fr18_s1_ensure_output_dir_gates_before_mkdir(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "out" / "nested"
    ensure_output_dir(target, production=False)
    assert target.is_dir()

    # 開發模式：拒絕寫入 PRIVATE_ROOT
    private = tmp_path / "private_root"
    private.mkdir()
    monkeypatch.setenv("TRADING_REPORT_PRIVATE_ROOT", str(private.resolve()))
    blocked = private / "leak_out"
    with pytest.raises(TradingReportError):
        ensure_output_dir(blocked, production=False)
    assert not blocked.exists()


def test_fr18_s1_cli_uses_shared_shell_not_parallel_menus() -> None:
    import inspect

    from backend import cli as cli_mod

    tw = inspect.getsource(cli_mod._run_tw_workflow_menu)
    cb = inspect.getsource(cli_mod._run_cb_workflow_menu)
    assert "run_product_main_menu" in tw
    assert "run_product_main_menu" in cb
    assert "TwProductAdapter" in tw
    assert "CbProductAdapter" in cb
    # 不得再內嵌舊式平行編號列印（1～10 舊清單）
    assert '_menu_option_label(8, "FIFO 配對更新")' not in tw
    assert '_menu_option_label(0, "離開程式")' not in tw


def test_fr18_s1_tw_menu_zero_returns_without_process_exit(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """D-02：TW 主選單 0 返回產品選擇，不結束整個 menu。"""
    from backend import cli as cli_mod

    db = tmp_path / "tw.db"
    db.touch()
    monkeypatch.setattr("backend.cli.ensure_dev_tw_db", lambda p: p)
    monkeypatch.setattr("backend.cli.production_cli_mode", lambda: False)
    monkeypatch.setattr(
        "backend.cli_shell.menu_shell.clear_terminal_if_tty", lambda: None
    )
    monkeypatch.setattr(
        "backend.services.batch_workflow_service.load_workflow_settings",
        lambda: type(
            "S",
            (),
            {
                "input_dir": str(tmp_path / "in"),
                "output_dir": str(tmp_path / "out"),
            },
        )(),
    )
    answers = iter(["0"])
    monkeypatch.setattr("builtins.input", lambda *_a, **_k: next(answers))
    code = cli_mod._run_tw_workflow_menu(db)
    assert code == 1
