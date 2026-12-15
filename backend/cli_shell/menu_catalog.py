"""FR-18 共用主選單定義（單一權威；TW／CB 共用編號）。"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class MenuSection(str, Enum):
    """主選單視覺分組（非巢狀子選單）。"""

    IMPORT = "交易資料匯入管理"
    EXPORT = "交易資料匯出及報表管理"
    SYSTEM = "系統設定及維護"


class ItemAvailability(str, Enum):
    """選項可用性（不得將尚待實作誤標為 N/A）。"""

    AVAILABLE = "available"
    NOT_APPLICABLE = "not_applicable"
    PENDING = "pending"


@dataclass(frozen=True, slots=True)
class MenuItem:
    """單層主選單一項。"""

    number: int
    title: str
    section: MenuSection | None
    """None 表示返回／離開列（不屬三大區塊）。"""


# Owner D-01 核准編號與標題（單一權威清單）。
MENU_ITEMS: tuple[MenuItem, ...] = (
    MenuItem(1, "批次匯入交易資料", MenuSection.IMPORT),
    MenuItem(2, "單一檔案預覽", MenuSection.IMPORT),
    MenuItem(3, "產生交易模板", MenuSection.IMPORT),
    MenuItem(4, "查詢匯入來源", MenuSection.IMPORT),
    MenuItem(5, "FIFO 配對更新", MenuSection.EXPORT),
    MenuItem(6, "財務投影與驗證", MenuSection.EXPORT),
    MenuItem(7, "對帳異常查詢", MenuSection.EXPORT),
    MenuItem(8, "匯出交易資料", MenuSection.EXPORT),
    MenuItem(9, "年度交易報表", MenuSection.EXPORT),
    MenuItem(10, "個股全歷史報表", MenuSection.EXPORT),
    MenuItem(11, "設定預設值", MenuSection.SYSTEM),
    MenuItem(12, "顯示完整路徑", MenuSection.SYSTEM),
    MenuItem(13, "資料庫備份", MenuSection.SYSTEM),
    MenuItem(0, "返回產品選擇", None),
)

MENU_BY_NUMBER: dict[int, MenuItem] = {item.number: item for item in MENU_ITEMS}

SECTION_ORDER: tuple[MenuSection, ...] = (
    MenuSection.IMPORT,
    MenuSection.EXPORT,
    MenuSection.SYSTEM,
)


def product_menu_titles(*, product: str) -> dict[int, str]:
    """回傳產品主選單編號→標題（兩產品一致）。"""
    _ = product
    return {item.number: item.title for item in MENU_ITEMS}


def items_in_section(section: MenuSection) -> tuple[MenuItem, ...]:
    """依區塊列出選項（不含 0）。"""
    return tuple(i for i in MENU_ITEMS if i.section is section)
