"""台股互動選單：執行結果／錯誤／取消／空資料須等待 Enter。

SOURCE: SYNTHETIC_CONTRACT — disposable／tmp；非正式 DB。
"""

from __future__ import annotations

import inspect
from pathlib import Path

import pytest

from backend.config import DEFAULT_DB_PATH
from backend.db.session import init_db


def _answers(monkeypatch: pytest.MonkeyPatch, seq: list[str]) -> list[str]:
    """依序回覆 input；並記錄 prompt 文字。"""
    it = iter(seq)
    prompts: list[str] = []

    def _inp(prompt: str = "", *_a, **_k):
        prompts.append(str(prompt))
        try:
            return next(it)
        except StopIteration as exc:
            raise AssertionError(f"input exhausted; prompts={prompts}") from exc

    monkeypatch.setattr("builtins.input", _inp)
    return prompts


def test_tw_ux_01_safety_gate_pauses_before_return(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    from backend import cli as cli_mod

    settings = type("S", (), {"input_dir": str(tmp_path), "output_dir": str(tmp_path)})()
    prompts = _answers(monkeypatch, [""])  # Enter after gate message
    cli_mod._menu_batch_import(DEFAULT_DB_PATH, settings)
    out = capsys.readouterr().out
    assert "安全閘門" in out or "拒絕" in out or "正式" in out
    assert any("Enter" in p or "返回" in p for p in prompts), prompts


def test_tw_ux_02_fifo_empty_scope_pauses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    from backend import cli as cli_mod

    db = tmp_path / "uat" / "tw_ux.db"
    init_db(db)
    settings = type("S", (), {"input_dir": str(tmp_path), "output_dir": str(tmp_path)})()
    # scope: 全部帳戶 → 空範圍訊息 → 須 pause
    prompts = _answers(monkeypatch, ["1", ""])
    cli_mod._menu_fifo_match_update(db, settings)
    out = capsys.readouterr().out
    assert "沒有帳戶" in out or "沒有" in out
    assert any("Enter" in p or "返回" in p for p in prompts), prompts


def test_tw_ux_03_trace_empty_pauses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    from backend import cli as cli_mod

    db = tmp_path / "uat" / "tw_trace.db"
    init_db(db)
    prompts = _answers(monkeypatch, [""])
    cli_mod._menu_trace(db)
    out = capsys.readouterr().out
    assert "沒有" in out or "可查詢" in out
    assert any("Enter" in p or "返回" in p for p in prompts), prompts


def test_tw_ux_04_batch_import_result_documents_wait() -> None:
    from backend import cli as cli_mod

    src = inspect.getsource(cli_mod._menu_batch_import)
    assert "_tw_wait_return" in src or "按 Enter" in src
    gate = inspect.getsource(cli_mod._menu_batch_import)
    # 安全閘門路徑不得裸 return
    assert "安全閘門" in gate
    assert "_tw_wait_return" in gate


def test_tw_ux_05_export_safety_gate_pauses(
    monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    from backend import cli as cli_mod

    settings = type("S", (), {"input_dir": ".", "output_dir": "output"})()
    prompts = _answers(monkeypatch, [""])
    cli_mod._menu_export_trades(DEFAULT_DB_PATH, settings)
    out = capsys.readouterr().out
    assert "安全閘門" in out or "拒絕" in out or "正式" in out
    assert any("Enter" in p or "返回" in p for p in prompts), prompts
