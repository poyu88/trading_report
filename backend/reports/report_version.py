"""FR-19 報表版本：legacy（A～W）／v2（核准欄位）。"""

from __future__ import annotations

from collections.abc import Callable
from enum import Enum


class ReportVersion(str, Enum):
    """報表匯出版本。"""

    LEGACY = "legacy"
    V2 = "v2"


def parse_report_version(value: str | None) -> ReportVersion:
    """解析報表版本；``None``／空＝legacy（過渡預設）。"""
    if value is None or str(value).strip() == "":
        return ReportVersion.LEGACY
    key = str(value).strip().lower()
    if key == ReportVersion.LEGACY.value:
        return ReportVersion.LEGACY
    if key == ReportVersion.V2.value:
        return ReportVersion.V2
    raise ValueError(f"不支援的報表版本：{value}（僅 legacy／v2）")


def prompt_report_version(
    *,
    input_func: Callable[[str], str] | None = None,
    print_func: Callable[..., None] | None = None,
) -> ReportVersion | None:
    """互動選單選擇報表版本。

    Returns:
        ``ReportVersion``；使用者選 0 取消時回傳 ``None``。
        Enter／1＝legacy（預設）；2＝v2。

    Note:
        ``input``／``print`` 於呼叫時解析，以便測試 monkeypatch ``builtins.input``。
    """
    _input = input if input_func is None else input_func
    _print = print if print_func is None else print_func
    _print()
    _print("報表版本（FR-19）")
    _print()
    _print("1. legacy（預設；舊版欄位／相容格式）")
    _print("2. v2（新版完整欄位；個股 merged 輸出 FIFO／原始雙簿）")
    _print("0. 返回上一層")
    _print()
    pick = _input("請輸入選項：").strip()
    if pick == "0":
        return None
    if pick in {"", "1"}:
        return ReportVersion.LEGACY
    if pick == "2":
        return ReportVersion.V2
    _print("輸入無效，已返回。")
    return None
