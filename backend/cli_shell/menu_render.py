"""共用主選單呈現（單層＋三大視覺區塊）。"""

from __future__ import annotations

from backend.cli_shell.menu_catalog import MENU_ITEMS, SECTION_ORDER, MenuSection


def menu_option_label(num: int, title: str, *, width: int = 2) -> str:
    """主選單選項標籤：編號靠右對齊固定寬度。"""
    return f"{str(num).rjust(width)}. {title}"


def format_section_header(section: MenuSection) -> str:
    """區塊標題列（分隔線＋標題）。"""
    return f"── {section.value} ──────────────────────────"


def render_unified_main_menu_lines() -> list[str]:
    """產出共用主選單文字行（不含產品標題／路徑列）。"""
    lines: list[str] = []
    for section in SECTION_ORDER:
        lines.append(format_section_header(section))
        lines.append("")
        for item in MENU_ITEMS:
            if item.section is section:
                lines.append(menu_option_label(item.number, item.title))
        lines.append("")
    back = next(i for i in MENU_ITEMS if i.number == 0)
    lines.append(menu_option_label(back.number, back.title))
    return lines
