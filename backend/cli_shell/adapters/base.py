"""產品 Adapter 介面。"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Protocol

from backend.cli_shell.menu_catalog import ItemAvailability


class DispatchResult(str, Enum):
    """選項分派結果。"""

    HANDLED = "handled"
    BACK = "back"
    NOT_APPLICABLE = "not_applicable"
    PENDING = "pending"


@dataclass(frozen=True, slots=True)
class AvailabilityInfo:
    """選項可用性說明。"""

    status: ItemAvailability
    message: str = ""


class ProductAdapter(Protocol):
    """產品專屬操作；Shell 不直接碰 DB／FIFO／財務。"""

    product_code: str
    product_title: str

    def availability(self, item_number: int) -> AvailabilityInfo:
        """回傳該編號在本產品的可用性。"""

    def dispatch(self, item_number: int) -> DispatchResult:
        """執行選項；0 應回傳 BACK。"""
