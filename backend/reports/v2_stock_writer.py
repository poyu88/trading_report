"""FR-19 TW 個股 v2：per_stock 三 sheet；merged 雙簿（FIFO／原始）。"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, datetime
from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from backend.reports.detail_writer import unique_output_path
from backend.reports.field_schema_v2 import RAW_TRADE_HEADERS_V2
from backend.reports.stock_report_writer import sanitize_sheet_title
from backend.reports.v2_detail_writer import write_tw_detail_sheet_v2
from backend.reports.v2_summary import write_summary_sheet_v2
from backend.services.stock_history_query import StockTradeRecord


def _save_wb(wb: Workbook, final_path: Path) -> Path:
    final_path.parent.mkdir(parents=True, exist_ok=True)
    unique = unique_output_path(final_path)
    tmp = unique.with_suffix(".tmp.xlsx")
    wb.save(tmp)
    tmp.replace(unique)
    return unique


def _write_raw_sheet(ws: Worksheet, trades: Sequence[StockTradeRecord]) -> None:
    for col, header in enumerate(RAW_TRADE_HEADERS_V2, start=1):
        cell = ws.cell(row=1, column=col, value=header)
        cell.font = Font(bold=True)
    for r_idx, trade in enumerate(trades, start=2):
        trade_date = trade.trade_date
        # StockTradeRecord.trade_date 為字串；仍輸出可讀值
        values = [
            trade_date,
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
            if c_idx == 7 and isinstance(value, int):
                pass  # keep numeric qty
    last = max(1, len(trades) + 1)
    ws.auto_filter.ref = f"A1:{get_column_letter(len(RAW_TRADE_HEADERS_V2))}{last}"
    ws.freeze_panes = "A2"
    for i in range(1, len(RAW_TRADE_HEADERS_V2) + 1):
        ws.column_dimensions[get_column_letter(i)].width = 12


def _write_meta(
    ws: Worksheet,
    *,
    kind: str,
    as_of: date,
    export_id: str,
    stamp: str,
    draft: bool,
    symbols: Sequence[str],
) -> None:
    ws["A1"] = "report_kind"
    ws["B1"] = kind
    ws["A2"] = "export_id"
    ws["B2"] = export_id
    ws["A3"] = "as_of"
    ws["B3"] = as_of.isoformat()
    ws["A4"] = "stamp"
    ws["B4"] = stamp
    ws["A5"] = "symbols"
    ws["B5"] = ",".join(symbols)
    ws["A6"] = "draft"
    ws["B6"] = "yes" if draft else "no"
    ws["A7"] = "note"
    ws["B7"] = "FR-19 v2；報表零 DB 寫入；未重跑 FIFO"


def write_tw_stock_per_stock_v2(
    *,
    symbol: str,
    fifo_lines: list[dict[str, Any]],
    raw_trades: Sequence[StockTradeRecord],
    summary_rows: list[dict[str, Any]],
    output_dir: Path,
    as_of: date,
    draft: bool = False,
    when: datetime | None = None,
    export_id: str = "",
) -> Path:
    """每股一本：統計摘要／FIFO 交易明細／原始交易資料。"""
    stamp = (when or datetime.now()).strftime("%Y-%m-%d_%H-%M-%S")
    prefix = "個股交易_v2_DRAFT_" if draft else "個股交易_v2_"
    final_path = output_dir / f"{prefix}{symbol}_{as_of.isoformat()}_{stamp}.xlsx"

    wb = Workbook()
    used: set[str] = set()
    sm = wb.active
    assert sm is not None
    sm.title = sanitize_sheet_title("統計摘要", used=used)
    write_summary_sheet_v2(sm, summary_rows, product="TW")

    fifo_ws = wb.create_sheet(sanitize_sheet_title("FIFO交易明細", used=used))
    write_tw_detail_sheet_v2(fifo_ws, fifo_lines)

    raw_ws = wb.create_sheet(sanitize_sheet_title("原始交易資料", used=used))
    _write_raw_sheet(raw_ws, list(raw_trades))

    meta = wb.create_sheet(sanitize_sheet_title("報表資訊", used=used))
    _write_meta(
        meta,
        kind="per_stock",
        as_of=as_of,
        export_id=export_id or stamp,
        stamp=stamp,
        draft=draft,
        symbols=[symbol],
    )
    return _save_wb(wb, final_path)


def write_tw_stock_merged_v2_pair(
    *,
    fifo_by_symbol: dict[str, list[dict[str, Any]]],
    trades_by_symbol: dict[str, list[StockTradeRecord]],
    summary_rows: list[dict[str, Any]],
    output_dir: Path,
    as_of: date,
    draft: bool = False,
    when: datetime | None = None,
    export_id: str,
    symbols: Sequence[str],
) -> list[Path]:
    """merged v2：FIFO 合併＋原始交易合併；雙簿皆成功才回傳。

    任一本失敗時刪除已寫入檔，並重新拋出例外（不得回報整組成功）。
    """
    stamp = (when or datetime.now()).strftime("%Y-%m-%d_%H-%M-%S")
    eid = export_id or stamp
    prefix = "個股交易_合併_v2_DRAFT_" if draft else "個股交易_合併_v2_"
    fifo_target = output_dir / f"{prefix}FIFO_{as_of.isoformat()}_{stamp}.xlsx"
    raw_target = output_dir / f"{prefix}原始交易_{as_of.isoformat()}_{stamp}.xlsx"

    written: list[Path] = []
    try:
        # FIFO book
        wb_f = Workbook()
        used_f: set[str] = set()
        first = True
        for sym in symbols:
            if first:
                ws = wb_f.active
                assert ws is not None
                ws.title = sanitize_sheet_title(sym, used=used_f)
                first = False
            else:
                ws = wb_f.create_sheet(sanitize_sheet_title(sym, used=used_f))
            write_tw_detail_sheet_v2(ws, fifo_by_symbol.get(sym, []))
        if summary_rows:
            sm = wb_f.create_sheet(sanitize_sheet_title("統計摘要", used=used_f))
            write_summary_sheet_v2(sm, summary_rows, product="TW")
        meta_f = wb_f.create_sheet(sanitize_sheet_title("報表資訊", used=used_f))
        _write_meta(
            meta_f,
            kind="merged_FIFO",
            as_of=as_of,
            export_id=eid,
            stamp=stamp,
            draft=draft,
            symbols=list(symbols),
        )
        written.append(_save_wb(wb_f, fifo_target))

        # RAW book
        wb_r = Workbook()
        used_r: set[str] = set()
        first = True
        for sym in symbols:
            if first:
                ws = wb_r.active
                assert ws is not None
                ws.title = sanitize_sheet_title(sym, used=used_r)
                first = False
            else:
                ws = wb_r.create_sheet(sanitize_sheet_title(sym, used=used_r))
            _write_raw_sheet(ws, trades_by_symbol.get(sym, []))
        meta_r = wb_r.create_sheet(sanitize_sheet_title("報表資訊", used=used_r))
        _write_meta(
            meta_r,
            kind="merged_RAW",
            as_of=as_of,
            export_id=eid,
            stamp=stamp,
            draft=draft,
            symbols=list(symbols),
        )
        written.append(_save_wb(wb_r, raw_target))
        return written
    except Exception:
        for path in written:
            try:
                path.unlink(missing_ok=True)
            except OSError:
                pass
        raise
