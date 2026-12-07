"""複委託 Excel Writer：重用 unique_output_path／Sheet 合法化；不重算財務。"""

from __future__ import annotations

import re
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from backend.complex_brokerage.reports.field_schema import CB_DETAIL_HEADERS, CB_SUMMARY_HEADERS
from backend.reports.detail_writer import unique_output_path
from backend.reports.stock_report_writer import sanitize_sheet_title

_INVALID_FILE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def _safe_filename_part(value: str) -> str:
    text = _INVALID_FILE.sub("_", (value or "").strip()) or "cb"
    return text[:80]


def _dec(value: Decimal | None) -> float | None:
    if value is None:
        return None
    return float(value)


def _safe_text(value: str | None) -> str | None:
    if value is None:
        return None
    if value and value[0] in ("=", "+", "-", "@"):
        return "'" + value
    return value


def _write_header_row(ws: Worksheet, headers: list[str], row: int = 1) -> None:
    for col, header in enumerate(headers, start=1):
        cell = ws.cell(row=row, column=col, value=header)
        cell.font = Font(bold=True)


def _write_detail_row(ws: Worksheet, r_idx: int, row: dict[str, Any]) -> None:
    values = [
        row.get("buy_date"),
        row.get("sell_date"),
        _safe_text(row.get("symbol")),
        _safe_text(row.get("name")),
        row.get("currency"),
        _safe_text(row.get("broker")),
        _safe_text(row.get("account")),
        _dec(row.get("buy_price")),
        row.get("buy_qty"),
        _dec(row.get("sell_price")),
        row.get("sell_qty"),
        _dec(row.get("buy_gross")),
        _dec(row.get("sell_gross")),
        _dec(row.get("commission")),
        _dec(row.get("trade_tax")),
        _dec(row.get("stamp_duty")),
        _dec(row.get("exchange_tax")),
        _dec(row.get("remittance_fee")),
        _dec(row.get("management_fee")),
        _dec(row.get("service_fee")),
        _dec(row.get("transaction_levy")),
        _dec(row.get("buy_cost")),
        _dec(row.get("sell_income")),
        _dec(row.get("pnl")),
        row.get("row_kind"),
        _safe_text(row.get("note")),
    ]
    for col, value in enumerate(values, start=1):
        cell = ws.cell(row=r_idx, column=col, value=value)
        if col == 3:  # 商品代號文字
            cell.number_format = "@"


def _write_meta(
    ws: Worksheet,
    *,
    title: str,
    meta: dict[str, Any],
) -> None:
    ws["A1"] = title
    ws["A1"].font = Font(bold=True)
    rows = [
        ("帳戶", meta.get("account_label", "")),
        ("券商", meta.get("broker", "")),
        ("as_of", meta.get("as_of", "")),
        ("report_year", meta.get("report_year", "")),
        ("run_id", meta.get("run_id", "")),
        ("run_current", meta.get("run_current", "")),
        ("overall_verdict", meta.get("overall_verdict", "")),
        ("完整性說明", meta.get("note", "")),
        ("警示", meta.get("warning", "")),
    ]
    for i, (k, v) in enumerate(rows, start=3):
        ws.cell(row=i, column=1, value=k)
        ws.cell(row=i, column=2, value="" if v is None else str(v))


def _write_summary_table(
    ws: Worksheet,
    start_row: int,
    summary_rows: list[dict[str, Any]],
) -> None:
    _write_header_row(ws, CB_SUMMARY_HEADERS, row=start_row)
    for i, item in enumerate(summary_rows, start=start_row + 1):
        values = [
            item.get("currency"),
            _dec(item.get("realized_pnl")),
            _dec(item.get("remaining_cost")),
            _dec(item.get("fee_total")),
            item.get("settled_qty"),
            item.get("unsold_qty"),
        ]
        for col, value in enumerate(values, start=1):
            ws.cell(row=i, column=col, value=value)


def _autosize(ws: Worksheet, ncols: int) -> None:
    for i in range(1, ncols + 1):
        ws.column_dimensions[get_column_letter(i)].width = 12


def write_cb_annual_xlsx(
    *,
    detail_rows: list[dict[str, Any]],
    summary_rows: list[dict[str, Any]],
    meta: dict[str, Any],
    output_dir: Path,
    report_year: int,
    when: datetime | None = None,
) -> Path:
    """寫入複委託年度報表（明細＋摘要）；防覆寫。"""
    output_dir.mkdir(parents=True, exist_ok=True)
    stamp = (when or datetime.now()).strftime("%Y-%m-%d_%H-%M-%S")
    as_of = meta.get("as_of") or ""
    final_path = unique_output_path(
        output_dir / f"複委託年度交易明細_{report_year}_{as_of}_{stamp}.xlsx"
    )
    tmp_path = final_path.with_suffix(".tmp.xlsx")

    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = "交易明細"
    _write_header_row(ws, CB_DETAIL_HEADERS)
    for r_idx, row in enumerate(detail_rows, start=2):
        _write_detail_row(ws, r_idx, row)
    last = max(1, len(detail_rows) + 1)
    ws.auto_filter.ref = f"A1:{get_column_letter(len(CB_DETAIL_HEADERS))}{last}"
    ws.freeze_panes = "A2"
    _autosize(ws, len(CB_DETAIL_HEADERS))

    sm = wb.create_sheet("摘要")
    _write_meta(sm, title="複委託年度交易摘要", meta=meta)
    _write_summary_table(sm, start_row=14, summary_rows=summary_rows)
    _autosize(sm, len(CB_SUMMARY_HEADERS))

    wb.save(tmp_path)
    tmp_path.replace(final_path)
    return final_path


def write_cb_stock_per_stock_xlsx(
    *,
    symbol: str,
    detail_rows: list[dict[str, Any]],
    summary_rows: list[dict[str, Any]],
    meta: dict[str, Any],
    output_dir: Path,
    when: datetime | None = None,
) -> Path:
    """每股一本複委託個股全歷史報表。"""
    output_dir.mkdir(parents=True, exist_ok=True)
    stamp = (when or datetime.now()).strftime("%Y-%m-%d_%H-%M-%S")
    sym_part = _safe_filename_part(symbol)
    final_path = unique_output_path(
        output_dir / f"複委託個股交易_{sym_part}_{stamp}.xlsx"
    )
    tmp_path = final_path.with_suffix(".tmp.xlsx")
    used: set[str] = set()

    wb = Workbook()
    sm = wb.active
    assert sm is not None
    sm.title = sanitize_sheet_title("個股摘要", used=used)
    _write_meta(sm, title=f"複委託個股摘要 — {symbol}", meta=meta)
    _write_summary_table(sm, start_row=14, summary_rows=summary_rows)

    det = wb.create_sheet(sanitize_sheet_title("交易明細", used=used))
    _write_header_row(det, CB_DETAIL_HEADERS)
    for r_idx, row in enumerate(detail_rows, start=2):
        _write_detail_row(det, r_idx, row)
    det.freeze_panes = "A2"
    _autosize(det, len(CB_DETAIL_HEADERS))
    _autosize(sm, len(CB_SUMMARY_HEADERS))

    wb.save(tmp_path)
    tmp_path.replace(final_path)
    return final_path


def write_cb_stock_merged_xlsx(
    *,
    by_symbol: dict[str, list[dict[str, Any]]],
    summary_rows: list[dict[str, Any]],
    meta: dict[str, Any],
    output_dir: Path,
    when: datetime | None = None,
) -> Path:
    """合併一本：彙總摘要＋每股票一 Sheet。"""
    output_dir.mkdir(parents=True, exist_ok=True)
    stamp = (when or datetime.now()).strftime("%Y-%m-%d_%H-%M-%S")
    final_path = unique_output_path(output_dir / f"複委託個股交易_合併_{stamp}.xlsx")
    tmp_path = final_path.with_suffix(".tmp.xlsx")
    used: set[str] = set()

    wb = Workbook()
    sm = wb.active
    assert sm is not None
    sm.title = sanitize_sheet_title("彙總摘要", used=used)
    _write_meta(sm, title="複委託個股彙總摘要", meta=meta)
    _write_summary_table(sm, start_row=14, summary_rows=summary_rows)
    _autosize(sm, len(CB_SUMMARY_HEADERS))

    for symbol in sorted(by_symbol):
        ws = wb.create_sheet(sanitize_sheet_title(symbol, used=used))
        _write_header_row(ws, CB_DETAIL_HEADERS)
        for r_idx, row in enumerate(by_symbol[symbol], start=2):
            _write_detail_row(ws, r_idx, row)
        ws.freeze_panes = "A2"
        _autosize(ws, len(CB_DETAIL_HEADERS))

    wb.save(tmp_path)
    tmp_path.replace(final_path)
    return final_path
