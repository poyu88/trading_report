"""複委託產品 Adapter：共通編號＋既有 CB 選單；契約外項明示 N/A 或 PENDING。"""

from __future__ import annotations

from pathlib import Path

from backend.cli_shell.adapters.base import AvailabilityInfo, DispatchResult
from backend.cli_shell.menu_catalog import ItemAvailability

# D-03：無核准契約 → N/A（不得重用 TW 模板冒充）。
_CB_NOT_APPLICABLE: dict[int, str] = {
    3: (
        "此功能不適用於複委託：尚無經核准的複委託交易模板契約。"
        "不得使用台股標準交易模板冒充。請改以選項 1 匯入永豐複委託 Excel。"
    ),
    8: (
        "此功能不適用於複委託：尚無經核准的複委託標準交易匯出契約。"
        "不得使用台股匯出格式冒充。"
    ),
}

# Stage 3：含 #13 產品備份；#3／#8 維持 N/A。
_CB_WIRED = frozenset({1, 2, 4, 5, 6, 7, 9, 10, 11, 12, 13, 0})


class CbProductAdapter:
    """複委託 Adapter（重用 ``backend.cli`` 既有／Stage 2～3 ``_menu_cb_*``）。"""

    product_code = "CB"
    product_title = "複委託交易管理"

    def __init__(self, cb_db: Path) -> None:
        self._cb_db = cb_db

    def availability(self, item_number: int) -> AvailabilityInfo:
        if item_number in _CB_NOT_APPLICABLE:
            return AvailabilityInfo(
                ItemAvailability.NOT_APPLICABLE,
                _CB_NOT_APPLICABLE[item_number],
            )
        if item_number in _CB_WIRED:
            return AvailabilityInfo(ItemAvailability.AVAILABLE)
        return AvailabilityInfo(
            ItemAvailability.PENDING,
            f"選項 {item_number} 尚未定義。",
        )

    def dispatch(self, item_number: int) -> DispatchResult:
        if item_number == 0:
            return DispatchResult.BACK

        info = self.availability(item_number)
        if info.status is ItemAvailability.NOT_APPLICABLE:
            print(info.message)
            return DispatchResult.NOT_APPLICABLE
        if info.status is ItemAvailability.PENDING:
            print(info.message)
            return DispatchResult.PENDING

        from backend import cli as cli_mod
        from backend.services.batch_workflow_service import load_workflow_settings

        settings = load_workflow_settings()
        cb_db = self._cb_db

        if item_number == 1:
            cli_mod._menu_cb_batch_import(cb_db, settings)
        elif item_number == 2:
            cli_mod._menu_cb_single_preview(settings)
        elif item_number == 4:
            cli_mod._menu_cb_trace(cb_db)
        elif item_number == 5:
            cli_mod._menu_cb_fifo(cb_db, settings)
        elif item_number == 6:
            cli_mod._menu_cb_finance_preview(cb_db, settings)
        elif item_number == 7:
            cli_mod._menu_cb_audit_exceptions(cb_db, settings)
        elif item_number == 9:
            cli_mod._menu_cb_annual_report(cb_db, settings)
        elif item_number == 10:
            cli_mod._menu_cb_stock_report(cb_db, settings)
        elif item_number == 11:
            cli_mod._menu_cb_settings(settings)
        elif item_number == 12:
            cli_mod._menu_cb_show_paths(cb_db, settings)
        elif item_number == 13:
            cli_mod._menu_cb_db_backup(cb_db, settings)
        else:
            print(f"未實作的選項：{item_number}")
            return DispatchResult.PENDING
        return DispatchResult.HANDLED
