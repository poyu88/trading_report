"""共用 CLI Shell：單層主選單迴圈。"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from backend.cli_shell.adapters.base import DispatchResult, ProductAdapter
from backend.cli_shell.menu_catalog import MENU_BY_NUMBER
from backend.cli_shell.menu_render import menu_option_label, render_unified_main_menu_lines
from backend.services.workflow_ux import clear_terminal_if_tty


def run_product_main_menu(
    adapter: ProductAdapter,
    *,
    header_lines: list[str] | Callable[[], list[str]] | None = None,
    wait_return: Callable[[str], None] | None = None,
    input_func: Callable[[str], str] | None = None,
) -> None:
    """執行產品共用主選單直至使用者選 0（返回產品選擇）。

    Args:
        adapter: TW／CB Adapter。
        header_lines: 模式／路徑等標題列，或每次重繪時呼叫的 factory。
        wait_return: 結果停留；``None`` 時 PENDING／N/A 仍暫停。
        input_func: 可注入測試；``None`` 時於呼叫時解析 ``input``（利於 monkeypatch）。
    """
    read = input if input_func is None else input_func
    pause = wait_return or (lambda msg="按 Enter 返回主選單…": read(msg))

    while True:
        clear_terminal_if_tty()
        print(f"=== {adapter.product_title} ===")
        print()
        headers = header_lines() if callable(header_lines) else (header_lines or [])
        for line in headers:
            print(line)
        if headers:
            print()
        for line in render_unified_main_menu_lines():
            print(line)
        print()
        choice = read("請輸入選項：").strip()
        if not choice.isdigit():
            print("輸入無效。請輸入 0～13 的選項編號。")
            pause("按 Enter 繼續…")
            continue
        num = int(choice)
        if num not in MENU_BY_NUMBER:
            print("輸入無效。請輸入 0～13 的選項編號。")
            pause("按 Enter 繼續…")
            continue

        result = adapter.dispatch(num)
        if result is DispatchResult.BACK:
            return
        if result in {
            DispatchResult.NOT_APPLICABLE,
            DispatchResult.PENDING,
        }:
            pause("按 Enter 返回主選單…")


def build_tw_header_lines(db_path: Path, settings: Any, *, production: bool) -> list[str]:
    """台股主選單路徑標題。"""
    from backend.config import PROJECT_ROOT
    from backend.services.workflow_ux import shorten_display_path

    mode = (
        "模式：正式台股 DB（data/trading.db）"
        if production
        else "模式：開發測試 DB（禁止正式 reserved 路徑）"
    )
    return [
        mode,
        f"資料庫：{shorten_display_path(db_path, project_root=PROJECT_ROOT)}",
        f"來源：{shorten_display_path(Path(settings.input_dir), project_root=PROJECT_ROOT)}",
        f"輸出：{shorten_display_path(Path(settings.output_dir), project_root=PROJECT_ROOT)}",
        "（完整路徑請選「12. 顯示完整路徑」）",
    ]


def build_cb_header_lines(cb_db: Path, settings: Any, *, production: bool) -> list[str]:
    """複委託主選單路徑標題。"""
    from backend import cli as cli_mod

    mode = (
        "模式：正式複委託 DB（data/complex_brokerage.db）"
        if production
        else "模式：開發測試 DB（禁止正式 reserved 路徑）"
    )
    return [
        mode,
        f"CB DB：{cb_db.resolve()}",
        f"預設輸出：{cli_mod._cb_default_output_dir(settings)}",
        "（完整路徑請選「12. 顯示完整路徑」；Stage 2 前可能顯示尚未接入提示）",
    ]


# 供文件／測試引用
__all__ = [
    "build_cb_header_lines",
    "build_tw_header_lines",
    "menu_option_label",
    "render_unified_main_menu_lines",
    "run_product_main_menu",
]
