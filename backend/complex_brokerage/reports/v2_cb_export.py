"""FR-19 CB v2 匯出輔助：手續費拆分列、摘要、個股三 sheet／merged 雙簿。"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.complex_brokerage.db.models import CbTradeRow
from backend.complex_brokerage.reports.cb_fee_split import (
    fee_total_no_double_count,
    split_cb_commissions,
)
from backend.complex_brokerage.reports.field_schema_v2 import CB_DETAIL_HEADERS_V2
from backend.complex_brokerage.reports.v2_cb_writer import write_cb_detail_sheet_v2
from backend.reports.detail_writer import unique_output_path
from backend.reports.field_schema_v2 import RAW_TRADE_HEADERS_V2
from backend.reports.stock_report_writer import sanitize_sheet_title
from backend.reports.v2_summary import write_summary_sheet_v2


def detail_rows_to_v2(legacy_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """legacy 合成列 → v2（買賣手續費拆分；未知留白不以 0 取代）。"""
    out: list[dict[str, Any]] = []
    for row in legacy_rows:
        # 已結清列：commission 為買賣加總；改由來源欄若已有則用，否則無法拆 → 未區分
        buy_c = row.get("commission_buy")
        sell_c = row.get("commission_sell")
        undirected = row.get("commission_undirected")
        if buy_c is None and sell_c is None and undirected is None:
            # 現行 build_cb_detail_rows 將買賣手續費加總於 commission
            # 若同時有買入／賣出日 → 無法從加總還原 → 列未區分
            total_c = row.get("commission")
            if row.get("buy_date") is not None and row.get("sell_date") is not None:
                buy_c, sell_c, undirected = split_cb_commissions(
                    None, None, total_c if total_c is not None else None
                )
            elif row.get("buy_date") is not None:
                buy_c, sell_c, undirected = split_cb_commissions(total_c, None, None)
            elif row.get("sell_date") is not None:
                buy_c, sell_c, undirected = split_cb_commissions(None, total_c, None)
            else:
                buy_c, sell_c, undirected = split_cb_commissions(None, None, total_c)

        cost = row.get("buy_cost")
        pnl = row.get("pnl")
        rate = None
        if pnl is not None and cost is not None:
            c = cost if isinstance(cost, Decimal) else Decimal(str(cost))
            if c > 0:
                p = pnl if isinstance(pnl, Decimal) else Decimal(str(pnl))
                rate = p / c

        out.append(
            {
                **row,
                "commission_buy": buy_c,
                "commission_sell": sell_c,
                "commission_undirected": undirected,
                "profit_rate": rate,
                "settlement_date": row.get("settlement_date"),
                "settlement_net": row.get("settlement_net"),
            }
        )
    return out


def detail_rows_to_v2_from_fragments(
    *,
    buy_commission: Decimal | None,
    sell_commission: Decimal | None,
) -> tuple[Decimal | None, Decimal | None, Decimal | None]:
    """片段可辨識時直接拆分。"""
    return split_cb_commissions(buy_commission, sell_commission, None)


def build_cb_summary_v2(
    detail_rows: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """依券商／帳戶／幣別彙總 v2 摘要。"""
    buckets: dict[tuple[str, str, str], dict[str, Any]] = {}
    for row in detail_rows:
        key = (
            str(row.get("broker") or ""),
            str(row.get("account") or ""),
            str(row.get("currency") or ""),
        )
        b = buckets.setdefault(
            key,
            {
                "broker": key[0],
                "account": key[1],
                "currency": key[2],
                "buy_cost_total": Decimal(0),
                "settled_cost": Decimal(0),
                "unsettled_cost": Decimal(0),
                "settled_income": Decimal(0),
                "realized_pnl": Decimal(0),
                "settled_qty": 0,
                "unsettled_qty": 0,
                "buy_commission": Decimal(0),
                "sell_commission": Decimal(0),
                "undirected_commission": Decimal(0),
                "tax": Decimal(0),
                "stamp_duty": Decimal(0),
                "exchange_tax": Decimal(0),
                "remittance_fee": Decimal(0),
                "management_fee": Decimal(0),
                "service_fee": Decimal(0),
                "transaction_levy": Decimal(0),
                "_has_undirected": False,
            },
        )
        kind = row.get("row_kind")
        cost = row.get("buy_cost") or Decimal(0)
        if not isinstance(cost, Decimal):
            cost = Decimal(str(cost))
        b["buy_cost_total"] += cost
        qty = int(row.get("buy_qty") or row.get("sell_qty") or 0)
        if kind == "已結清":
            b["settled_cost"] += cost
            b["settled_qty"] += qty
            inc = row.get("sell_income") or Decimal(0)
            if not isinstance(inc, Decimal):
                inc = Decimal(str(inc))
            b["settled_income"] += inc
            pnl = row.get("pnl") or Decimal(0)
            if not isinstance(pnl, Decimal):
                pnl = Decimal(str(pnl))
            b["realized_pnl"] += pnl
        elif kind == "未結清":
            b["unsettled_cost"] += cost
            b["unsettled_qty"] += qty

        fee_map = (
            ("commission_buy", "buy_commission"),
            ("commission_sell", "sell_commission"),
            ("trade_tax", "tax"),
            ("stamp_duty", "stamp_duty"),
            ("exchange_tax", "exchange_tax"),
            ("remittance_fee", "remittance_fee"),
            ("management_fee", "management_fee"),
            ("service_fee", "service_fee"),
            ("transaction_levy", "transaction_levy"),
        )
        for src, dst in fee_map:
            val = row.get(src)
            if val is None:
                continue
            if not isinstance(val, Decimal):
                val = Decimal(str(val))
            b[dst] += val
        und_val = row.get("commission_undirected")
        if und_val is not None:
            b["_has_undirected"] = True
            if not isinstance(und_val, Decimal):
                und_val = Decimal(str(und_val))
            b["undirected_commission"] += und_val

    out: list[dict[str, Any]] = []
    for b in buckets.values():
        rate = None
        if b["settled_cost"] > 0:
            rate = b["realized_pnl"] / b["settled_cost"]
        undirected = b["undirected_commission"] if b["_has_undirected"] else None
        fee_total = fee_total_no_double_count(
            commission_buy=b["buy_commission"] or None,
            commission_sell=b["sell_commission"] or None,
            commission_undirected=undirected,
            other_fees=[
                b["tax"],
                b["stamp_duty"],
                b["exchange_tax"],
                b["remittance_fee"],
                b["management_fee"],
                b["service_fee"],
                b["transaction_levy"],
            ],
        )
        out.append(
            {
                "broker": b["broker"],
                "account": b["account"],
                "currency": b["currency"],
                "buy_cost_total": b["buy_cost_total"],
                "settled_cost": b["settled_cost"],
                "unsettled_cost": b["unsettled_cost"],
                "settled_income": b["settled_income"],
                "realized_pnl": b["realized_pnl"],
                "settled_profit_rate": rate,
                "settled_qty": b["settled_qty"],
                "unsettled_qty": b["unsettled_qty"],
                "buy_commission": b["buy_commission"],
                "sell_commission": b["sell_commission"],
                "undirected_commission": undirected,
                "tax": b["tax"],
                "stamp_duty": b["stamp_duty"],
                "exchange_tax": b["exchange_tax"],
                "remittance_fee": b["remittance_fee"],
                "management_fee": b["management_fee"],
                "service_fee": b["service_fee"],
                "transaction_levy": b["transaction_levy"],
                "fee_total": fee_total,
            }
        )
    return out


def load_cb_raw_trades(
    session: Session,
    account_id: str,
    *,
    symbols: set[str] | None = None,
    broker: str = "",
    account_label: str = "",
) -> list[dict[str, Any]]:
    """原始交易唯讀投影（不經 FIFO 拆分）。"""
    rows = list(
        session.scalars(
            select(CbTradeRow)
            .where(CbTradeRow.account_id == account_id)
            .order_by(CbTradeRow.trade_date, CbTradeRow.source_order, CbTradeRow.id)
        )
    )
    out: list[dict[str, Any]] = []
    for t in rows:
        if symbols is not None and t.symbol not in symbols:
            continue
        out.append(
            {
                "trade_date": t.trade_date,
                "symbol": t.symbol,
                "name": t.name,
                "side": t.side,
                "trade_type": t.trade_type,
                "currency": t.currency,
                "quantity": t.quantity,
                "unit_price": t.unit_price_txt,
                "gross_amount": t.gross_amount_txt,
                "commission": t.commission_txt,
                "trade_tax": t.trade_tax_txt,
                "interest": None,
                "broker": broker,
                "account": account_label,
                "trade_id": t.id,
                "settlement_date": t.settlement_date,
                "settlement_net": t.net_settlement_txt,
            }
        )
    return out


def _write_cb_raw(ws: Worksheet, trades: Sequence[dict[str, Any]]) -> None:
    for col, header in enumerate(RAW_TRADE_HEADERS_V2, start=1):
        cell = ws.cell(row=1, column=col, value=header)
        cell.font = Font(bold=True)
    for r_idx, t in enumerate(trades, start=2):
        values = [
            t.get("trade_date"),
            t.get("symbol"),
            t.get("name"),
            t.get("side"),
            t.get("trade_type"),
            t.get("currency"),
            t.get("quantity"),
            t.get("unit_price"),
            t.get("gross_amount"),
            t.get("commission"),
            t.get("trade_tax"),
            t.get("interest"),
            t.get("broker"),
            t.get("account"),
            t.get("trade_id"),
        ]
        for c_idx, value in enumerate(values, start=1):
            cell = ws.cell(row=r_idx, column=c_idx, value=value)
            if c_idx == 2:
                cell.number_format = "@"
            if c_idx in (8, 9, 10, 11) and value is not None:
                cell.number_format = "#,##0.00"
    last = max(1, len(trades) + 1)
    ws.auto_filter.ref = f"A1:{get_column_letter(len(RAW_TRADE_HEADERS_V2))}{last}"
    ws.freeze_panes = "A2"


def _save(wb: Workbook, path: Path) -> Path:
    unique = unique_output_path(path)
    tmp = unique.with_suffix(".tmp.xlsx")
    wb.save(tmp)
    tmp.replace(unique)
    return unique


def write_cb_annual_xlsx_v2(
    *,
    detail_rows: list[dict[str, Any]],
    summary_rows: list[dict[str, Any]],
    meta: dict[str, Any],
    output_dir: Path,
    report_year: int,
    when: datetime | None = None,
) -> Path:
    """CB 年度 v2。"""
    output_dir.mkdir(parents=True, exist_ok=True)
    stamp = (when or datetime.now()).strftime("%Y-%m-%d_%H-%M-%S")
    as_of = meta.get("as_of") or ""
    final_path = output_dir / f"複委託年度交易明細_v2_{report_year}_{as_of}_{stamp}.xlsx"
    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = "交易明細"
    write_cb_detail_sheet_v2(ws, detail_rows_to_v2(detail_rows))
    sm = wb.create_sheet("統計摘要")
    write_summary_sheet_v2(sm, summary_rows, product="CB")
    info = wb.create_sheet("報表資訊")
    info["A1"] = "report_version"
    info["B1"] = "v2"
    info["A2"] = "overall_verdict"
    info["B2"] = meta.get("overall_verdict", "")
    return _save(wb, final_path)


def write_cb_stock_per_stock_v2(
    *,
    symbol: str,
    detail_rows: list[dict[str, Any]],
    raw_trades: list[dict[str, Any]],
    summary_rows: list[dict[str, Any]],
    meta: dict[str, Any],
    output_dir: Path,
    when: datetime | None = None,
    export_id: str = "",
) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    stamp = (when or datetime.now()).strftime("%Y-%m-%d_%H-%M-%S")
    final_path = output_dir / f"複委託個股交易_v2_{symbol}_{stamp}.xlsx"
    wb = Workbook()
    used: set[str] = set()
    sm = wb.active
    assert sm is not None
    sm.title = sanitize_sheet_title("統計摘要", used=used)
    write_summary_sheet_v2(sm, summary_rows, product="CB")
    det = wb.create_sheet(sanitize_sheet_title("FIFO交易明細", used=used))
    write_cb_detail_sheet_v2(det, detail_rows_to_v2(detail_rows))
    raw = wb.create_sheet(sanitize_sheet_title("原始交易資料", used=used))
    _write_cb_raw(raw, raw_trades)
    info = wb.create_sheet(sanitize_sheet_title("報表資訊", used=used))
    info["A1"] = "export_id"
    info["B1"] = export_id or stamp
    info["A2"] = "symbol"
    info["B2"] = symbol
    _ = CB_DETAIL_HEADERS_V2  # schema anchor
    _ = meta
    return _save(wb, final_path)


def write_cb_stock_merged_v2_pair(
    *,
    by_symbol: dict[str, list[dict[str, Any]]],
    raw_by_symbol: dict[str, list[dict[str, Any]]],
    summary_rows: list[dict[str, Any]],
    output_dir: Path,
    as_of: date | None,
    when: datetime | None = None,
    export_id: str,
    symbols: Sequence[str],
) -> list[Path]:
    """CB merged v2 雙簿；失敗則清理已寫入檔。"""
    stamp = (when or datetime.now()).strftime("%Y-%m-%d_%H-%M-%S")
    as_of_s = as_of.isoformat() if as_of else "na"
    fifo_path = output_dir / f"複委託個股交易_合併_v2_FIFO_{as_of_s}_{stamp}.xlsx"
    raw_path = output_dir / f"複委託個股交易_合併_v2_原始交易_{as_of_s}_{stamp}.xlsx"
    written: list[Path] = []
    try:
        wb_f = Workbook()
        used: set[str] = set()
        first = True
        for sym in symbols:
            if first:
                ws = wb_f.active
                assert ws is not None
                ws.title = sanitize_sheet_title(sym, used=used)
                first = False
            else:
                ws = wb_f.create_sheet(sanitize_sheet_title(sym, used=used))
            write_cb_detail_sheet_v2(ws, detail_rows_to_v2(by_symbol.get(sym, [])))
        sm = wb_f.create_sheet(sanitize_sheet_title("統計摘要", used=used))
        write_summary_sheet_v2(sm, summary_rows, product="CB")
        info = wb_f.create_sheet(sanitize_sheet_title("報表資訊", used=used))
        info["A1"] = "kind"
        info["B1"] = "merged_FIFO"
        info["A2"] = "export_id"
        info["B2"] = export_id
        written.append(_save(wb_f, fifo_path))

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
            _write_cb_raw(ws, raw_by_symbol.get(sym, []))
        info_r = wb_r.create_sheet(sanitize_sheet_title("報表資訊", used=used_r))
        info_r["A1"] = "kind"
        info_r["B1"] = "merged_RAW"
        info_r["A2"] = "export_id"
        info_r["B2"] = export_id
        written.append(_save(wb_r, raw_path))
        return written
    except Exception:
        for path in written:
            try:
                path.unlink(missing_ok=True)
            except OSError:
                pass
        raise
