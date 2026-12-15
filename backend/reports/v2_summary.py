"""FR-19 共通統計摘要 v2（TW／CB；不平均逐筆報酬率）。"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Literal

from openpyxl.styles import Font
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from backend.complex_brokerage.reports.field_schema_v2 import CB_SUMMARY_HEADERS_V2
from backend.reports.field_schema_v2 import TW_SUMMARY_HEADERS_V2


def _f(value: object) -> float | None:
    if value is None:
        return None
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (int, float)):
        return float(value)
    return None


def write_summary_sheet_v2(
    ws: Worksheet,
    rows: list[dict[str, Any]],
    *,
    product: Literal["TW", "CB"] = "TW",
) -> None:
    """寫入摘要表頭與列。"""
    headers = TW_SUMMARY_HEADERS_V2 if product == "TW" else CB_SUMMARY_HEADERS_V2
    for col, header in enumerate(headers, start=1):
        cell = ws.cell(row=1, column=col, value=header)
        cell.font = Font(bold=True)

    for r_idx, item in enumerate(rows, start=2):
        if product == "TW":
            values = [
                item.get("broker"),
                item.get("account"),
                item.get("currency"),
                _f(item.get("buy_cost_total")),
                _f(item.get("settled_cost")),
                _f(item.get("unsettled_cost")),
                _f(item.get("settled_income")),
                _f(item.get("realized_pnl")),
                _f(item.get("settled_profit_rate")),
                item.get("settled_qty"),
                item.get("unsettled_qty"),
                _f(item.get("buy_commission")),
                _f(item.get("sell_commission")),
                _f(item.get("tax")),
                _f(item.get("interest")),
                _f(item.get("fee_total")),
            ]
            rate_col = 9
            money_cols = {4, 5, 6, 7, 8, 12, 13, 14, 15, 16}
        else:
            values = [
                item.get("broker"),
                item.get("account"),
                item.get("currency"),
                _f(item.get("buy_cost_total")),
                _f(item.get("settled_cost")),
                _f(item.get("unsettled_cost")),
                _f(item.get("settled_income")),
                _f(item.get("realized_pnl")),
                _f(item.get("settled_profit_rate")),
                item.get("settled_qty"),
                item.get("unsettled_qty"),
                _f(item.get("buy_commission")),
                _f(item.get("sell_commission")),
                _f(item.get("undirected_commission")),
                _f(item.get("tax")),
                _f(item.get("stamp_duty")),
                _f(item.get("exchange_tax")),
                _f(item.get("remittance_fee")),
                _f(item.get("management_fee")),
                _f(item.get("service_fee")),
                _f(item.get("transaction_levy")),
                _f(item.get("fee_total")),
            ]
            rate_col = 9
            money_cols = set(range(4, 9)) | set(range(12, 23))

        for c_idx, value in enumerate(values, start=1):
            cell = ws.cell(row=r_idx, column=c_idx, value=value)
            if c_idx in money_cols and value is not None:
                cell.number_format = "#,##0.00"
            if c_idx == rate_col and value is not None:
                cell.number_format = "0.00%"

    for i in range(1, len(headers) + 1):
        ws.column_dimensions[get_column_letter(i)].width = 14
    ws.freeze_panes = "A2"
    if rows:
        ws.auto_filter.ref = f"A1:{get_column_letter(len(headers))}{len(rows) + 1}"
