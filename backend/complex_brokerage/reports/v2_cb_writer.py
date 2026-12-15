"""FR-19 CB v2 明細／摘要寫入（不重算財務）。"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

from openpyxl.styles import Font
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from backend.complex_brokerage.reports.field_schema_v2 import CB_DETAIL_HEADERS_V2


def _safe_text(value: str | None) -> str | None:
    if value is None:
        return None
    if value and value[0] in ("=", "+", "-", "@"):
        return "'" + value
    return value


def _f(value: Decimal | float | None) -> float | None:
    if value is None:
        return None
    return float(value)


def write_cb_detail_sheet_v2(ws: Worksheet, rows: list[dict[str, Any]]) -> None:
    """寫入 CB v2 交易明細工作表。"""
    for col, header in enumerate(CB_DETAIL_HEADERS_V2, start=1):
        cell = ws.cell(row=1, column=col, value=header)
        cell.font = Font(bold=True)

    for r_idx, row in enumerate(rows, start=2):
        rate = row.get("profit_rate")
        if rate is None and row.get("pnl") is not None and row.get("buy_cost"):
            cost = row["buy_cost"]
            if isinstance(cost, Decimal) and cost > 0:
                rate = row["pnl"] / cost
            elif isinstance(cost, (int, float)) and float(cost) > 0:
                rate = Decimal(str(row["pnl"])) / Decimal(str(cost))
        values = [
            row.get("buy_date"),
            row.get("sell_date"),
            _safe_text(row.get("symbol")),
            _safe_text(row.get("name")),
            row.get("row_kind"),
            _safe_text(row.get("broker")),
            _safe_text(row.get("account")),
            row.get("currency"),
            _f(row.get("buy_price")),
            row.get("buy_qty"),
            _f(row.get("buy_gross")),
            _f(row.get("sell_price")),
            row.get("sell_qty"),
            _f(row.get("sell_gross")),
            _f(row.get("commission_buy")),
            _f(row.get("commission_sell")),
            _f(row.get("commission_undirected")),
            _f(row.get("trade_tax")),
            _f(row.get("stamp_duty")),
            _f(row.get("exchange_tax")),
            _f(row.get("remittance_fee")),
            _f(row.get("management_fee")),
            _f(row.get("service_fee")),
            _f(row.get("transaction_levy")),
            _f(row.get("buy_cost")),
            _f(row.get("sell_income")),
            _f(row.get("pnl")),
            _f(rate),
            row.get("settlement_date"),
            _f(row.get("settlement_net")),
            _safe_text(row.get("note")),
        ]
        for c_idx, value in enumerate(values, start=1):
            cell = ws.cell(row=r_idx, column=c_idx, value=value)
            if c_idx in (1, 2, 29) and isinstance(value, date):
                cell.number_format = "yyyy-mm-dd"
            if c_idx == 3:
                cell.number_format = "@"
            if c_idx in {
                9,
                11,
                12,
                14,
                15,
                16,
                17,
                18,
                19,
                20,
                21,
                22,
                23,
                24,
                25,
                26,
                27,
                30,
            } and value is not None:
                cell.number_format = "#,##0.00"
            if c_idx == 28 and value is not None:
                cell.number_format = "0.00%"

    ncols = len(CB_DETAIL_HEADERS_V2)
    last = max(1, len(rows) + 1)
    ws.auto_filter.ref = f"A1:{get_column_letter(ncols)}{last}"
    ws.freeze_panes = "A2"
    for i in range(1, ncols + 1):
        ws.column_dimensions[get_column_letter(i)].width = 12
