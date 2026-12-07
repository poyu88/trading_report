"""FR-14 Stage 5：複委託 Excel 報表（唯讀呈現 Stage 4 投影）。"""

from __future__ import annotations

from backend.complex_brokerage.reports.cb_writer import (
    write_cb_annual_xlsx,
    write_cb_stock_merged_xlsx,
    write_cb_stock_per_stock_xlsx,
)
from backend.complex_brokerage.reports.field_schema import CB_DETAIL_HEADERS, CB_SUMMARY_HEADERS

__all__ = [
    "CB_DETAIL_HEADERS",
    "CB_SUMMARY_HEADERS",
    "write_cb_annual_xlsx",
    "write_cb_stock_merged_xlsx",
    "write_cb_stock_per_stock_xlsx",
]
