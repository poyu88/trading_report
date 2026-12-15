"""FR-12 年度報表 XLSX：明細（A～W）＋年度摘要＋FIFO 例外工作表。"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter

from backend.domain.models import DetailRow
from backend.reports.detail_writer import unique_output_path, write_detail_row_cells
from backend.reports.field_schema import HEADERS

SUMMARY_HEADERS = [
    "券商",
    "帳戶",
    "幣別",
    "買入總成本",
    "已結清成本",
    "未結清成本",
    "已結清收入",
    "已實現損益",
    "已結清整體獲利率",
    "買入手續費",
    "賣出手續費",
    "交易稅",
    "利息",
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


def write_annual_xlsx(
    rows: list[DetailRow],
    *,
    summary_rows: list[dict[str, Any]],
    meta: dict[str, Any],
    output_dir: Path,
    report_year: int,
    as_of: date,
    when: datetime | None = None,
    draft: bool = False,
    exception_rows: list[Any] | None = None,
) -> Path:
    """寫入年度明細、摘要與例外；明細列重用 ``write_detail_row_cells``；防覆寫。"""
    output_dir.mkdir(parents=True, exist_ok=True)
    stamp = (when or datetime.now()).strftime("%Y-%m-%d_%H-%M-%S")
    prefix = "年度交易明細_DRAFT_" if draft else "年度交易明細_"
    final_path = unique_output_path(
        output_dir / f"{prefix}{report_year}_{as_of.isoformat()}_{stamp}.xlsx"
    )
    tmp_path = final_path.with_suffix(".tmp.xlsx")

    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = "交易明細"
    for col, header in enumerate(HEADERS, start=1):
        cell = ws.cell(row=1, column=col, value=header)
        cell.font = Font(bold=True)
    for r_idx, row in enumerate(rows, start=2):
        write_detail_row_cells(ws, r_idx, row)
    ws.auto_filter.ref = f"A1:W{max(1, len(rows) + 1)}"
    ws.freeze_panes = "A2"
    for i, w in enumerate(
        [12, 12, 10, 12, 8, 10, 10, 10, 10, 10, 10, 10, 8, 10, 10, 12, 12, 10, 10, 10, 10, 10, 16],
        start=1,
    ):
        ws.column_dimensions[get_column_letter(i)].width = w

    sm = wb.create_sheet("年度摘要")
    sm["A1"] = "報表年度"
    sm["B1"] = report_year
    sm["A2"] = "截止日"
    sm["B2"] = as_of.isoformat()
    sm["A3"] = "演算法版本"
    sm["B3"] = str(meta.get("algorithm_version", ""))
    sm["A4"] = "AllocationRun"
    sm["B4"] = str(meta.get("allocation_run_ids", ""))
    sm["A5"] = "完整性"
    sm["B5"] = str(meta.get("integrity", ""))
    sm["A6"] = "說明"
    sm["B6"] = str(meta.get("note", ""))
    sm["A7"] = "例外筆數"
    sm["B7"] = int(meta.get("exception_count") or 0)
    sm["A8"] = "未配對賣出股數合計"
    sm["B8"] = int(meta.get("unmatched_sell_qty") or 0)
    if draft:
        sm["A9"] = "狀態標示"
        sm["B9"] = "DRAFT／資料不完整：摘要非完整財務結論；請一併檢視 FIFO例外明細"

    header_row = 11
    for col, header in enumerate(SUMMARY_HEADERS, start=1):
        cell = sm.cell(row=header_row, column=col, value=header)
        cell.font = Font(bold=True)

    for i, item in enumerate(summary_rows, start=header_row + 1):
        rate = item.get("settled_profit_rate")
        values = [
            item.get("broker"),
            item.get("account"),
            item.get("currency"),
            float(item["buy_cost_total"])
            if isinstance(item["buy_cost_total"], Decimal)
            else item["buy_cost_total"],
            float(item["settled_cost"])
            if isinstance(item["settled_cost"], Decimal)
            else item["settled_cost"],
            float(item["unsettled_cost"])
            if isinstance(item["unsettled_cost"], Decimal)
            else item["unsettled_cost"],
            float(item["settled_income"])
            if isinstance(item["settled_income"], Decimal)
            else item["settled_income"],
            float(item["realized_pnl"])
            if isinstance(item["realized_pnl"], Decimal)
            else item["realized_pnl"],
            float(rate) if isinstance(rate, Decimal) else rate,
            float(item["buy_commission"])
            if isinstance(item["buy_commission"], Decimal)
            else item["buy_commission"],
            float(item["sell_commission"])
            if isinstance(item["sell_commission"], Decimal)
            else item["sell_commission"],
            float(item["tax"]) if isinstance(item["tax"], Decimal) else item["tax"],
            float(item["interest"])
            if isinstance(item["interest"], Decimal)
            else item["interest"],
        ]
        for c_idx, value in enumerate(values, start=1):
            cell = sm.cell(row=i, column=c_idx, value=value)
            if c_idx >= 4 and c_idx != 9 and value is not None:
                cell.number_format = "#,##0.00"
            if c_idx == 9 and value is not None:
                cell.number_format = "0.00%"

    exc = wb.create_sheet("FIFO例外明細")
    for col, header in enumerate(EXCEPTION_HEADERS, start=1):
        cell = exc.cell(row=1, column=col, value=header)
        cell.font = Font(bold=True)
    for r_idx, row in enumerate(exception_rows or [], start=2):
        values = [
            getattr(row, "broker_name", None),
            getattr(row, "account_label", None),
            getattr(row, "trade_date", None),
            getattr(row, "symbol", None),
            getattr(row, "side", None),
            getattr(row, "matched_quantity", None),
            getattr(row, "unmatched_quantity", None),
            getattr(row, "issue_code", None),
            getattr(row, "severity", None),
            getattr(row, "message_zh", None),
            getattr(row, "trade_id", None),
            getattr(row, "run_id", None),
            getattr(row, "detail_json", None),
        ]
        for c_idx, value in enumerate(values, start=1):
            cell = exc.cell(row=r_idx, column=c_idx, value=value)
            if c_idx == 3 and isinstance(value, date):
                cell.number_format = "yyyy-mm-dd"
            if c_idx == 4:
                cell.number_format = "@"

    wb.save(tmp_path)
    tmp_path.replace(final_path)
    return final_path


def write_annual_xlsx_v2(
    lines: list[Any],
    *,
    summary_rows: list[dict[str, Any]],
    meta: dict[str, Any],
    output_dir: Path,
    report_year: int,
    as_of: date,
    when: datetime | None = None,
    draft: bool = False,
    exception_rows: list[Any] | None = None,
) -> Path:
    """FR-19 年度報表 v2：明細用核准欄序；摘要含股數／費用合計。"""
    from backend.reports.v2_detail_writer import write_tw_detail_sheet_v2
    from backend.reports.v2_summary import write_summary_sheet_v2

    output_dir.mkdir(parents=True, exist_ok=True)
    stamp = (when or datetime.now()).strftime("%Y-%m-%d_%H-%M-%S")
    prefix = "年度交易明細_v2_DRAFT_" if draft else "年度交易明細_v2_"
    final_path = unique_output_path(
        output_dir / f"{prefix}{report_year}_{as_of.isoformat()}_{stamp}.xlsx"
    )
    tmp_path = final_path.with_suffix(".tmp.xlsx")

    detail_lines: list[dict[str, Any]] = []
    for line in lines:
        detail_lines.append(
            {
                "row": line.row,
                "row_kind": "已結清" if line.settled else "未結清",
                "account": line.account_label,
                "currency": line.currency,
                "broker": line.broker_name,
            }
        )

    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = "交易明細"
    write_tw_detail_sheet_v2(ws, detail_lines)

    sm = wb.create_sheet("年度摘要")
    sm["A1"] = "報表年度"
    sm["B1"] = report_year
    sm["A2"] = "截止日"
    sm["B2"] = as_of.isoformat()
    sm["A3"] = "報表版本"
    sm["B3"] = "v2"
    sm["A4"] = "AllocationRun"
    sm["B4"] = str(meta.get("allocation_run_ids", ""))
    sm["A5"] = "完整性"
    sm["B5"] = str(meta.get("integrity", ""))
    sm["A6"] = "說明"
    sm["B6"] = str(meta.get("note", ""))
    if draft:
        sm["A7"] = "狀態標示"
        sm["B7"] = "DRAFT／資料不完整：摘要非完整財務結論；請一併檢視 FIFO例外明細"

    # 摘要表從第 11 列起（與 legacy 對齊閱讀習慣）
    # write_summary_sheet_v2 寫在 row1；改寫到獨立區塊
    sum_ws = wb.create_sheet("統計摘要")
    write_summary_sheet_v2(sum_ws, summary_rows, product="TW")

    exc = wb.create_sheet("FIFO例外明細")
    for col, header in enumerate(EXCEPTION_HEADERS, start=1):
        cell = exc.cell(row=1, column=col, value=header)
        cell.font = Font(bold=True)
    for r_idx, row in enumerate(exception_rows or [], start=2):
        values = [
            getattr(row, "broker_name", None),
            getattr(row, "account_label", None),
            getattr(row, "trade_date", None),
            getattr(row, "symbol", None),
            getattr(row, "side", None),
            getattr(row, "matched_quantity", None),
            getattr(row, "unmatched_quantity", None),
            getattr(row, "issue_code", None),
            getattr(row, "severity", None),
            getattr(row, "message_zh", None),
            getattr(row, "trade_id", None),
            getattr(row, "run_id", None),
            getattr(row, "detail_json", None),
        ]
        for c_idx, value in enumerate(values, start=1):
            cell = exc.cell(row=r_idx, column=c_idx, value=value)
            if c_idx == 3 and isinstance(value, date):
                cell.number_format = "yyyy-mm-dd"
            if c_idx == 4:
                cell.number_format = "@"

    wb.save(tmp_path)
    tmp_path.replace(final_path)
    return final_path
