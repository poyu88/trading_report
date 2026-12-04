"""FR-13 Stage 4：個股報表 XLSX Writer（重用 detail A～W 寫入；不重算財務）。"""

from __future__ import annotations

import re
from dataclasses import replace
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, Literal

from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from backend.reports.detail_writer import unique_output_path, write_detail_row_cells
from backend.reports.field_schema import HEADERS
from backend.services.annual_report_service import AnnualExceptionRow
from backend.services.stock_history_query import StockTradeRecord
from backend.services.stock_report_service import (
    CurrencySummary,
    StockReportLine,
    StockReportResult,
    StockSummary,
)

LayoutMode = Literal["per_stock", "merged"]

_INVALID_SHEET_CHARS = re.compile(r'[\\/*?:\[\]]')

RAW_HEADERS = [
    "交易日期",
    "股票代號",
    "原始名稱",
    "方向",
    "類型",
    "幣別",
    "股數",
    "單價",
    "成交價金",
    "手續費",
    "交易稅",
    "利息",
    "券商",
    "帳戶",
    "trade_id",
]

STOCK_SUMMARY_HEADERS = [
    "股票代號",
    "顯示名稱",
    "幣別",
    "買入總成本",
    "已結清成本",
    "未結清成本",
    "已結清收入",
    "已實現損益",
    "已結清股數",
    "未結清股數",
    "買入手續費",
    "賣出手續費",
    "交易稅",
    "利息",
]

ACCOUNT_HEADERS = [
    "股票代號",
    "券商",
    "帳戶",
    "幣別",
    "run_id",
]

EXCEPTION_HEADERS = [
    "券商",
    "帳戶",
    "交易日期",
    "股票代號",
    "方向",
    "已配對數量",
    "未配對數量",
    "錯誤代碼",
    "嚴重度",
    "中文說明",
    "trade_id",
    "run_id",
    "detail_json",
]


def sanitize_sheet_title(title: str, *, used: set[str]) -> str:
    """Excel Sheet 名合法化：去非法字元、截斷 31、避免重名。"""
    cleaned = _INVALID_SHEET_CHARS.sub("_", (title or "").strip()) or "Sheet"
    cleaned = cleaned[:31]
    base = cleaned
    n = 1
    while cleaned in used:
        suffix = f"_{n}"
        cleaned = (base[: 31 - len(suffix)] + suffix)[:31]
        n += 1
    used.add(cleaned)
    return cleaned


def _safe_filename_part(value: str) -> str:
    text = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", value.strip()) or "stock"
    return text[:80]


def _dec_or_float(value: Decimal | float | None) -> float | int | None:
    if value is None:
        return None
    if isinstance(value, Decimal):
        return float(value)
    return value


def _write_meta_block(
    ws: Worksheet,
    *,
    meta: dict[str, Any],
    start_row: int = 1,
) -> int:
    rows = [
        ("截止日", meta.get("as_of", "")),
        ("演算法版本", meta.get("algorithm_version", "")),
        ("AllocationRun", meta.get("allocation_run_ids", "")),
        ("完整性", meta.get("integrity", "")),
        ("說明", meta.get("note", "")),
        ("例外筆數", meta.get("exception_count", 0)),
        ("布局", meta.get("layout", "")),
        ("股票代號", meta.get("symbol", "")),
        ("顯示名稱", meta.get("display_name", "")),
    ]
    if meta.get("draft"):
        rows.append(("狀態標示", "DRAFT／資料不完整：摘要非完整財務結論；請一併檢視 FIFO例外明細"))
    for offset, (label, value) in enumerate(rows):
        ws.cell(row=start_row + offset, column=1, value=label)
        ws.cell(row=start_row + offset, column=2, value=value)
    return start_row + len(rows) + 1


def _write_summary_table(
    ws: Worksheet,
    *,
    start_row: int,
    summaries: list[StockSummary] | list[CurrencySummary],
    kind: Literal["stock", "currency"],
) -> int:
    headers = STOCK_SUMMARY_HEADERS if kind == "stock" else [
        "幣別",
        "買入總成本",
        "已結清成本",
        "未結清成本",
        "已結清收入",
        "已實現損益",
        "已結清股數",
        "未結清股數",
        "買入手續費",
        "賣出手續費",
        "交易稅",
        "利息",
    ]
    for col, header in enumerate(headers, start=1):
        cell = ws.cell(row=start_row, column=col, value=header)
        cell.font = Font(bold=True)
    for i, item in enumerate(summaries, start=start_row + 1):
        if kind == "stock":
            assert isinstance(item, StockSummary)
            values = [
                item.symbol,
                item.display_name,
                item.currency,
                _dec_or_float(item.buy_cost_total),
                _dec_or_float(item.settled_cost),
                _dec_or_float(item.unsettled_cost),
                _dec_or_float(item.settled_income),
                _dec_or_float(item.realized_pnl),
                item.settled_qty,
                item.unsettled_qty,
                _dec_or_float(item.buy_commission),
                _dec_or_float(item.sell_commission),
                _dec_or_float(item.tax),
                _dec_or_float(item.interest),
            ]
        else:
            assert isinstance(item, CurrencySummary)
            values = [
                item.currency,
                _dec_or_float(item.buy_cost_total),
                _dec_or_float(item.settled_cost),
                _dec_or_float(item.unsettled_cost),
                _dec_or_float(item.settled_income),
                _dec_or_float(item.realized_pnl),
                item.settled_qty,
                item.unsettled_qty,
                _dec_or_float(item.buy_commission),
                _dec_or_float(item.sell_commission),
                _dec_or_float(item.tax),
                _dec_or_float(item.interest),
            ]
        for c_idx, value in enumerate(values, start=1):
            cell = ws.cell(row=i, column=c_idx, value=value)
            if kind == "stock" and c_idx == 1:
                cell.number_format = "@"
            money_start = 4 if kind == "stock" else 2
            qty_cols = {9, 10} if kind == "stock" else {7, 8}
            if c_idx >= money_start and c_idx not in qty_cols and value is not None:
                cell.number_format = "#,##0.00"
    return start_row + 1 + len(summaries) + 1


def _write_account_table(
    ws: Worksheet,
    *,
    start_row: int,
    lines: list[StockReportLine],
) -> int:
    for col, header in enumerate(ACCOUNT_HEADERS, start=1):
        cell = ws.cell(row=start_row, column=col, value=header)
        cell.font = Font(bold=True)
    seen: set[tuple[str, str, str, str, str]] = set()
    rows: list[tuple[str, str, str, str, str]] = []
    for line in lines:
        key = (
            line.row.symbol,
            line.broker_name,
            line.account_label,
            line.currency,
            line.run_id,
        )
        if key not in seen:
            seen.add(key)
            rows.append(key)
    for i, row in enumerate(sorted(rows), start=start_row + 1):
        for c_idx, value in enumerate(row, start=1):
            cell = ws.cell(row=i, column=c_idx, value=value)
            if c_idx == 1:
                cell.number_format = "@"
    return start_row + 1 + len(rows) + 1


def _write_raw_trades(ws: Worksheet, trades: list[StockTradeRecord]) -> None:
    for col, header in enumerate(RAW_HEADERS, start=1):
        cell = ws.cell(row=1, column=col, value=header)
        cell.font = Font(bold=True)
    for r_idx, trade in enumerate(trades, start=2):
        values = [
            trade.trade_date,
            trade.symbol,
            trade.name,
            trade.side,
            trade.trade_type,
            trade.currency,
            trade.quantity,
            trade.unit_price_txt,
            trade.gross_amount_txt,
            trade.commission_txt,
            trade.tax_txt,
            trade.interest_txt,
            trade.broker_name,
            trade.account_label,
            trade.trade_id,
        ]
        for c_idx, value in enumerate(values, start=1):
            cell = ws.cell(row=r_idx, column=c_idx, value=value)
            if c_idx == 2:
                cell.number_format = "@"


def _write_detail_sheet(ws: Worksheet, lines: list[StockReportLine]) -> None:
    for col, header in enumerate(HEADERS, start=1):
        cell = ws.cell(row=1, column=col, value=header)
        cell.font = Font(bold=True)
    for r_idx, line in enumerate(lines, start=2):
        # 呈現用顯示名稱；不改 Stage 3 模型本體
        row = replace(line.row, name=line.display_name)
        write_detail_row_cells(ws, r_idx, row)
    ws.auto_filter.ref = f"A1:W{max(1, len(lines) + 1)}"
    ws.freeze_panes = "A2"
    for i, w in enumerate(
        [12, 12, 10, 12, 8, 10, 10, 10, 10, 10, 10, 10, 8, 10, 10, 12, 12, 10, 10, 10, 10, 10, 16],
        start=1,
    ):
        ws.column_dimensions[get_column_letter(i)].width = w


def _write_exceptions(ws: Worksheet, rows: list[AnnualExceptionRow]) -> None:
    for col, header in enumerate(EXCEPTION_HEADERS, start=1):
        cell = ws.cell(row=1, column=col, value=header)
        cell.font = Font(bold=True)
    for r_idx, row in enumerate(rows, start=2):
        values = [
            row.broker_name,
            row.account_label,
            row.trade_date,
            row.symbol,
            row.side,
            row.matched_quantity,
            row.unmatched_quantity,
            row.issue_code,
            row.severity,
            row.message_zh,
            row.trade_id,
            row.run_id,
            row.detail_json,
        ]
        for c_idx, value in enumerate(values, start=1):
            cell = ws.cell(row=r_idx, column=c_idx, value=value)
            if c_idx == 3 and isinstance(value, date):
                cell.number_format = "yyyy-mm-dd"
            if c_idx == 4:
                cell.number_format = "@"


def _base_meta(result: StockReportResult, *, layout: str) -> dict[str, Any]:
    run_ids = ",".join(ref.run_id for ref in result.allocation_runs)
    if result.draft:
        integrity = "DRAFT_PARTIAL"
        note = (
            "DRAFT／資料不完整：投影自已歸檔 AllocationRun；含適用之未配對例外；"
            "摘要非完整財務結論；報表未執行 FIFO；零 DB 寫入"
        )
    else:
        integrity = "ok"
        note = "投影自已歸檔 AllocationRun；報表未執行 FIFO；零 DB 寫入"
    return {
        "as_of": result.as_of.isoformat(),
        "algorithm_version": (
            result.allocation_runs[0].algorithm_version if result.allocation_runs else ""
        ),
        "allocation_run_ids": run_ids,
        "integrity": integrity,
        "note": note,
        "exception_count": len(result.exception_rows),
        "layout": layout,
        "draft": result.draft,
    }


def _save_workbook(wb: Workbook, final_path: Path) -> Path:
    final_path.parent.mkdir(parents=True, exist_ok=True)
    unique = unique_output_path(final_path)
    tmp_path = unique.with_suffix(".tmp.xlsx")
    wb.save(tmp_path)
    tmp_path.replace(unique)
    return unique


def write_stock_report_per_stock_xlsx(
    *,
    symbol: str,
    display_name: str,
    result: StockReportResult,
    lines: list[StockReportLine],
    trades: list[StockTradeRecord],
    summaries: list[StockSummary],
    output_dir: Path,
    when: datetime | None = None,
) -> Path:
    """寫入單股多工作表簿。"""
    stamp = (when or datetime.now()).strftime("%Y-%m-%d_%H-%M-%S")
    prefix = "個股交易_DRAFT_" if result.draft else "個股交易_"
    safe_symbol = _safe_filename_part(symbol)
    final_path = output_dir / (
        f"{prefix}{safe_symbol}_{result.as_of.isoformat()}_{stamp}.xlsx"
    )

    wb = Workbook()
    used: set[str] = set()
    summary_ws = wb.active
    assert summary_ws is not None
    summary_ws.title = sanitize_sheet_title("個股摘要", used=used)
    meta = _base_meta(result, layout="per_stock")
    meta["symbol"] = symbol
    meta["display_name"] = display_name
    next_row = _write_meta_block(summary_ws, meta=meta)
    summary_ws.cell(row=next_row, column=1, value="【個股財務摘要】").font = Font(bold=True)
    next_row = _write_summary_table(
        summary_ws, start_row=next_row + 1, summaries=summaries, kind="stock"
    )
    summary_ws.cell(row=next_row, column=1, value="【帳戶追溯】").font = Font(bold=True)
    _write_account_table(summary_ws, start_row=next_row + 1, lines=lines)

    raw_ws = wb.create_sheet(sanitize_sheet_title("原始交易", used=used))
    _write_raw_trades(raw_ws, trades)

    settled = [ln for ln in lines if ln.settled]
    unsettled = [ln for ln in lines if not ln.settled]
    settled_ws = wb.create_sheet(sanitize_sheet_title("已結清明細", used=used))
    _write_detail_sheet(settled_ws, settled)
    unsettled_ws = wb.create_sheet(sanitize_sheet_title("未結清明細", used=used))
    _write_detail_sheet(unsettled_ws, unsettled)

    exc_ws = wb.create_sheet(sanitize_sheet_title("FIFO例外明細", used=used))
    symbol_exceptions = [e for e in result.exception_rows if e.symbol == symbol]
    _write_exceptions(exc_ws, list(symbol_exceptions))

    return _save_workbook(wb, final_path)


def write_stock_report_merged_xlsx(
    *,
    result: StockReportResult,
    trades_by_symbol: dict[str, list[StockTradeRecord]],
    output_dir: Path,
    when: datetime | None = None,
) -> Path:
    """寫入合併簿：彙總＋每股票一 Sheet＋原始交易＋例外。"""
    stamp = (when or datetime.now()).strftime("%Y-%m-%d_%H-%M-%S")
    prefix = "個股交易_合併_DRAFT_" if result.draft else "個股交易_合併_"
    final_path = output_dir / f"{prefix}{result.as_of.isoformat()}_{stamp}.xlsx"

    wb = Workbook()
    used: set[str] = set()
    summary_ws = wb.active
    assert summary_ws is not None
    summary_ws.title = sanitize_sheet_title("彙總摘要", used=used)
    meta = _base_meta(result, layout="merged")
    meta["symbol"] = ",".join(result.symbols)
    meta["display_name"] = ""
    next_row = _write_meta_block(summary_ws, meta=meta)
    summary_ws.cell(row=next_row, column=1, value="【個股財務摘要】").font = Font(bold=True)
    next_row = _write_summary_table(
        summary_ws,
        start_row=next_row + 1,
        summaries=list(result.stock_summaries),
        kind="stock",
    )
    summary_ws.cell(row=next_row, column=1, value="【依幣別摘要】").font = Font(bold=True)
    next_row = _write_summary_table(
        summary_ws,
        start_row=next_row + 1,
        summaries=list(result.currency_summaries),
        kind="currency",
    )
    summary_ws.cell(row=next_row, column=1, value="【帳戶追溯】").font = Font(bold=True)
    _write_account_table(summary_ws, start_row=next_row + 1, lines=list(result.lines))

    for symbol in result.symbols:
        sheet_name = sanitize_sheet_title(symbol, used=used)
        ws = wb.create_sheet(sheet_name)
        symbol_lines = [ln for ln in result.lines if ln.row.symbol == symbol]
        _write_detail_sheet(ws, symbol_lines)

    raw_ws = wb.create_sheet(sanitize_sheet_title("原始交易", used=used))
    all_trades: list[StockTradeRecord] = []
    for symbol in result.symbols:
        all_trades.extend(trades_by_symbol.get(symbol, []))
    _write_raw_trades(raw_ws, all_trades)

    exc_ws = wb.create_sheet(sanitize_sheet_title("FIFO例外明細", used=used))
    _write_exceptions(exc_ws, list(result.exception_rows))

    return _save_workbook(wb, final_path)
