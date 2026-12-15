"""台股產品 Adapter：將共通編號路由至既有 TW 選單處理。"""

from __future__ import annotations

from pathlib import Path

from backend.cli_shell.adapters.base import AvailabilityInfo, DispatchResult
from backend.cli_shell.menu_catalog import ItemAvailability

_TW_WIRED = frozenset({1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 0})


class TwProductAdapter:
    """台股 Adapter（重用 ``backend.cli`` 既有 ``_menu_*``）。"""

    product_code = "TW"
    product_title = "台股交易管理"

    def __init__(self, db_path: Path) -> None:
        self._db_path = db_path

    def availability(self, item_number: int) -> AvailabilityInfo:
        if item_number in _TW_WIRED:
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
        db_path = self._db_path

        if item_number == 1:
            cli_mod._menu_batch_import(db_path, settings)
        elif item_number == 2:
            cli_mod._menu_single_preview(settings)
        elif item_number == 3:
            cli_mod._menu_export_template(settings)
        elif item_number == 4:
            cli_mod._menu_trace(db_path)
        elif item_number == 5:
            cli_mod._menu_fifo_match_update(db_path, settings)
        elif item_number == 6:
            cli_mod._menu_tw_finance_preview(db_path, settings)
        elif item_number == 7:
            cli_mod._menu_tw_audit_exceptions(db_path, settings)
        elif item_number == 8:
            cli_mod._menu_export_trades(db_path, settings)
        elif item_number == 9:
            cli_mod._menu_annual_fifo_report(db_path, settings)
        elif item_number == 10:
            cli_mod._menu_stock_history_report(db_path, settings)
        elif item_number == 11:
            cli_mod._menu_settings(settings)
        elif item_number == 12:
            print()
            print(f"DB：{db_path.resolve()}")
            print(f"來源：{Path(settings.input_dir).resolve()}")
            print(f"輸出：{Path(settings.output_dir).resolve()}")
            print()
            cli_mod._tw_wait_return()
        elif item_number == 13:
            cli_mod._menu_tw_db_backup(db_path, settings)
        else:
            print(f"未實作的選項：{item_number}")
            return DispatchResult.PENDING
        return DispatchResult.HANDLED
