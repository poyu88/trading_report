"""FR-19 TW v2 明細 Writer（重用 DetailRow 財務欄；不重算公式）。"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from backend.domain.models import DetailRow
from backend.reports.detail_writer import unique_output_path
from backend.reports.field_schema_v2 import TW_DETAIL_HEADERS_V2


def _safe_text(value: str | None) -> str | None:
    if value is None:
        return None
    if value and value[0] in ("=", "+", "-", "@"):
        return "'" + value
    return value


def _f(value: Decimal | None) -> float | None:
    if value is None:
        return None
    return float(value)


def _buy_gross(row: DetailRow) -> Decimal:
    return (row.buy_price * Decimal(row.buy_qty)).quantize(Decimal("0.01"))


def _sell_gross(row: DetailRow) -> Decimal | None:
    if row.sell_price is None or row.sell_qty is None:
        return None
    return (row.sell_price * Decimal(row.sell_qty)).quantize(Decimal("0.01"))


def write_tw_detail_row_cells_v2(
    ws: Worksheet,
    r_idx: int,
    *,
    row: DetailRow,
    row_kind: str,
    account: str,
    currency: str,
    broker: str | None = None,
) -> None:
    """寫入一列 TW v2 明細（數值維持 numeric）。"""
    values: list[object | None] = [
        row.buy_date,
        row.sell_date,
        _safe_text(row.symbol),
        _safe_text(row.name),
        row_kind,
        _safe_text(row.trade_type_label),
        _safe_text(broker if broker is not None else row.broker),
        _safe_text(account),
        _safe_text(currency),
        _f(row.buy_price),
        int(row.buy_qty),
        _f(_buy_gross(row)),
        _f(row.buy_commission),
        _f(row.sell_price),
        int(row.sell_qty) if row.sell_qty is not None else None,
        _f(_sell_gross(row)),
        _f(row.sell_commission),
        _f(row.sell_tax),
        _f(row.interest),
        _f(row.margin_amount),
        _f(row.margin_annual_rate),
        _f(row.cost),
        _f(row.income),
        _f(row.profit),
        _f(row.profit_rate),
        _f(row.actual_return_rate),
        _safe_text(row.note),
    ]
    money_idx = {10, 12, 13, 14, 16, 17, 18, 19, 20, 22, 23, 24}
    ratio_idx = {21, 25, 26}
    for c_idx, value in enumerate(values, start=1):
        cell = ws.cell(row=r_idx, column=c_idx, value=value)
        if c_idx in (1, 2) and isinstance(value, date):
            cell.number_format = "yyyy-mm-dd"
        if c_idx == 3:
            cell.number_format = "@"
        if c_idx in money_idx and value is not None:
            cell.number_format = "#,##0.00"
        if c_idx in ratio_idx and value is not None:
            cell.number_format = "0.00%"


def _style_detail_sheet(ws: Worksheet, nrows: int) -> None:
    for col, header in enumerate(TW_DETAIL_HEADERS_V2, start=1):
        cell = ws.cell(row=1, column=col, value=header)
        cell.font = Font(bold=True)
    last = max(1, nrows + 1)
    ncols = len(TW_DETAIL_HEADERS_V2)
    ws.auto_filter.ref = f"A1:{get_column_letter(ncols)}{last}"
    ws.freeze_panes = "A2"
    for i in range(1, ncols + 1):
        ws.column_dimensions[get_column_letter(i)].width = 12
    # 損益負值易辨識（不改數值型別）
    pnl_col = TW_DETAIL_HEADERS_V2.index("損益") + 1
    if nrows >= 1:
        red = PatternFill("solid", fgColor="FFC7CE")
        letter = get_column_letter(pnl_col)
        ws.conditional_formatting.add(
            f"{letter}2:{letter}{nrows + 1}",
            CellIsRule(operator="lessThan", formula=["0"], fill=red),
        )


def write_tw_detail_sheet_v2(ws: Worksheet, lines: list[dict[str, Any]]) -> None:
    """將 lines 寫入既有工作表（含表頭）。"""
    _style_detail_sheet(ws, len(lines))
    for r_idx, item in enumerate(lines, start=2):
        write_tw_detail_row_cells_v2(
            ws,
            r_idx,
            row=item["row"],
            row_kind=str(item["row_kind"]),
            account=str(item["account"]),
            currency=str(item["currency"]),
            broker=item.get("broker"),
        )


def write_tw_detail_xlsx_v2(
    lines: list[dict[str, Any]],
    output_dir: Path,
    *,
    draft: bool = False,
    when: datetime | None = None,
) -> Path:
    """寫入 TW v2 交易明細簿。"""
    output_dir.mkdir(parents=True, exist_ok=True)
    stamp = (when or datetime.now()).strftime("%Y-%m-%d_%H-%M-%S")
    prefix = "交易明細_v2_DRAFT_" if draft else "交易明細_v2_"
    final_path = unique_output_path(output_dir / f"{prefix}{stamp}.xlsx")
    tmp_path = final_path.with_suffix(".tmp.xlsx")

    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = "交易明細"
    write_tw_detail_sheet_v2(ws, lines)
    wb.save(tmp_path)
    tmp_path.replace(final_path)
    return final_path
