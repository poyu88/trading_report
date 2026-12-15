"""FR-19 Stage 2：選單版本入口、legacy 相容、v2 端到端／雙簿／raw。"""

from __future__ import annotations

import inspect
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from openpyxl import load_workbook

from backend.domain.models import DetailRow
from backend.reports.field_schema import HEADERS as LEGACY_TW_HEADERS
from backend.reports.field_schema_v2 import TW_DETAIL_HEADERS_V2
from backend.reports.report_version import (
    ReportVersion,
    parse_report_version,
    prompt_report_version,
)


def test_cli_default_report_version_is_legacy() -> None:
    from backend.cli import _build_parser

    parser = _build_parser()
    ns = parser.parse_args(
        ["report", "annual", "--year", "2024", "--all-accounts"]
    )
    assert getattr(ns, "report_version", None) == "legacy"
    ns2 = parser.parse_args(
        ["report", "stock", "--symbol", "0050", "--report-version", "v2"]
    )
    assert ns2.report_version == "v2"


def test_prompt_report_version_default_legacy_and_cancel() -> None:
    assert prompt_report_version(input_func=lambda _: "") is ReportVersion.LEGACY
    assert prompt_report_version(input_func=lambda _: "1") is ReportVersion.LEGACY
    assert prompt_report_version(input_func=lambda _: "2") is ReportVersion.V2
    assert prompt_report_version(input_func=lambda _: "0") is None
    assert prompt_report_version(input_func=lambda _: "x") is None


def test_menu_sources_prompt_and_pass_report_version() -> None:
    from backend import cli as cli_mod

    for name in (
        "_menu_annual_fifo_report",
        "_menu_stock_history_report",
        "_menu_cb_annual_report",
        "_menu_cb_stock_report",
    ):
        src = inspect.getsource(getattr(cli_mod, name))
        assert "prompt_report_version" in src
        assert "report_version=" in src or "report_version =" in src


def test_legacy_tw_headers_unchanged_vs_baseline_contract() -> None:
    """不得因 v2 破壞 A～W 契約。"""
    assert len(LEGACY_TW_HEADERS) == 23
    assert LEGACY_TW_HEADERS[21] == "大盤連動性"
    assert "大盤連動性" not in TW_DETAIL_HEADERS_V2
    from backend.complex_brokerage.reports.field_schema import CB_DETAIL_HEADERS
    from backend.complex_brokerage.reports.field_schema_v2 import CB_DETAIL_HEADERS_V2

    assert "手續費" in CB_DETAIL_HEADERS
    assert "手續費（未區分）" in CB_DETAIL_HEADERS_V2
    assert "融資金額" not in CB_DETAIL_HEADERS_V2


def test_legacy_detail_writer_still_aw(tmp_path: Path) -> None:
    from backend.reports.detail_writer import write_detail_xlsx

    row = DetailRow(
        buy_date=date(2024, 1, 1),
        sell_date=date(2024, 2, 1),
        symbol="0050",
        name="t",
        trade_type_label="現股",
        buy_price=Decimal(10),
        buy_qty=1,
        buy_commission=Decimal(1),
        sell_price=Decimal(11),
        sell_qty=1,
        sell_commission=Decimal(1),
        sell_tax=Decimal(1),
        interest=None,
        margin_amount=None,
        margin_annual_rate=None,
        cost=Decimal(11),
        income=Decimal(9),
        profit=Decimal(-2),
        profit_rate=Decimal(-2) / Decimal(11),
        actual_return_rate=Decimal(-2) / Decimal(11),
        broker="B",
        market_correlation=None,
        note=None,
    )
    path = write_detail_xlsx([row], tmp_path)
    ws = load_workbook(path).active
    assert [ws.cell(1, c).value for c in range(1, 24)] == LEGACY_TW_HEADERS
    assert "v2" not in path.name


def test_execute_annual_passes_report_version_keyword() -> None:
    src = inspect.getsource(
        __import__(
            "backend.services.workflow_stage2_service",
            fromlist=["execute_annual_reports_for_years"],
        ).execute_annual_reports_for_years
    )
    assert "report_version" in src
    assert "generate_annual_detail_report" in src


def test_v2_tw_annual_service_headers_and_blank(tmp_path: Path) -> None:
    from backend.reports.annual_writer import write_annual_xlsx_v2

    class Line:
        def __init__(self, row: DetailRow, settled: bool) -> None:
            self.row = row
            self.settled = settled
            self.account_label = "main"
            self.currency = "TWD"
            self.broker_name = "B"

    settled = DetailRow(
        buy_date=date(2024, 5, 1),
        sell_date=date(2025, 4, 1),
        symbol="0050",
        name="元大台灣50",
        trade_type_label="現股",
        buy_price=Decimal(100),
        buy_qty=4,
        buy_commission=Decimal(20),
        sell_price=Decimal(150),
        sell_qty=4,
        sell_commission=Decimal(0),
        sell_tax=Decimal(5),
        interest=None,
        margin_amount=None,
        margin_annual_rate=None,
        cost=Decimal(420),
        income=Decimal(595),
        profit=Decimal(175),
        profit_rate=Decimal(175) / Decimal(420),
        actual_return_rate=Decimal(175) / Decimal(420),
        broker="B",
        market_correlation=None,
        note="ok",
    )
    unsettled = DetailRow(
        buy_date=date(2024, 5, 1),
        sell_date=None,
        symbol="0050",
        name="元大台灣50",
        trade_type_label="現股",
        buy_price=Decimal(100),
        buy_qty=6,
        buy_commission=Decimal(0),
        sell_price=None,
        sell_qty=None,
        sell_commission=None,
        sell_tax=None,
        interest=None,
        margin_amount=None,
        margin_annual_rate=None,
        cost=Decimal(600),
        income=None,
        profit=None,
        profit_rate=None,
        actual_return_rate=None,
        broker="B",
        market_correlation=None,
        note="",
    )
    path = write_annual_xlsx_v2(
        [Line(settled, True), Line(unsettled, False)],
        summary_rows=[
            {
                "broker": "B",
                "account": "main",
                "currency": "TWD",
                "buy_cost_total": Decimal(1020),
                "settled_cost": Decimal(420),
                "unsettled_cost": Decimal(600),
                "settled_income": Decimal(595),
                "realized_pnl": Decimal(175),
                "settled_profit_rate": Decimal(175) / Decimal(420),
                "settled_qty": 4,
                "unsettled_qty": 6,
                "buy_commission": Decimal(20),
                "sell_commission": Decimal(0),
                "tax": Decimal(5),
                "interest": Decimal(0),
                "fee_total": Decimal(25),
            }
        ],
        meta={"allocation_run_ids": "r1", "integrity": "ok", "note": "t"},
        output_dir=tmp_path,
        report_year=2024,
        as_of=date(2026, 4, 15),
        when=datetime(2026, 4, 15, 12, 0, 0),
    )
    wb = load_workbook(path)
    det = wb["交易明細"]
    headers = [det.cell(1, c).value for c in range(1, len(TW_DETAIL_HEADERS_V2) + 1)]
    assert headers == TW_DETAIL_HEADERS_V2
    assert det.freeze_panes == "A2"
    assert det.auto_filter.ref is not None
    # unsettled blanks
    pr = headers.index("獲利率") + 1
    ar = headers.index("實際報酬率") + 1
    assert det.cell(3, pr).value is None
    assert det.cell(3, ar).value is None
    # conservation on settled
    assert det.cell(2, headers.index("成本") + 1).value == 420.0
    assert det.cell(2, headers.index("損益") + 1).value == 175.0
    sm = wb["統計摘要"]
    assert sm.cell(2, 3).value == "TWD"
    assert abs(float(sm.cell(2, 9).value) - (175 / 420)) < 1e-9


def test_v2_merged_dual_books_export_id_and_raw_not_fifo(tmp_path: Path) -> None:
    from backend.reports.v2_stock_writer import write_tw_stock_merged_v2_pair
    from backend.services.stock_history_query import StockTradeRecord

    when = datetime(2026, 4, 15, 12, 0, 0)
    as_of = date(2026, 4, 15)
    trade = StockTradeRecord(
        trade_id="B1",
        account_id="a1",
        broker_name="B",
        account_label="main",
        symbol="0050",
        name="n",
        trade_date="2024-01-10",
        trade_time=None,
        trade_sequence=None,
        side="BUY",
        trade_type="CASH",
        currency="TWD",
        quantity=10,
        unit_price_txt="100",
        gross_amount_txt="1000",
        commission_txt="20",
        tax_txt="0",
        interest_txt="0",
        net_settlement_txt=None,
        external_trade_id=None,
    )
    row = DetailRow(
        buy_date=date(2024, 1, 10),
        sell_date=None,
        symbol="0050",
        name="n",
        trade_type_label="現股",
        buy_price=Decimal(100),
        buy_qty=6,
        buy_commission=Decimal(0),
        sell_price=None,
        sell_qty=None,
        sell_commission=None,
        sell_tax=None,
        interest=None,
        margin_amount=None,
        margin_annual_rate=None,
        cost=Decimal(600),
        income=None,
        profit=None,
        profit_rate=None,
        actual_return_rate=None,
        broker="B",
        market_correlation=None,
        note="",
    )
    # pre-existing user file must survive failed second book
    keep = tmp_path / "使用者既有檔.xlsx"
    keep.write_bytes(b"keep")

    fifo_path, raw_path = write_tw_stock_merged_v2_pair(
        fifo_by_symbol={
            "0050": [
                {
                    "row": row,
                    "row_kind": "未結清",
                    "account": "main",
                    "currency": "TWD",
                    "broker": "B",
                }
            ]
        },
        trades_by_symbol={"0050": [trade]},
        summary_rows=[],
        output_dir=tmp_path,
        as_of=as_of,
        when=when,
        export_id="eid-stage2",
        symbols=["0050"],
    )
    assert "FIFO" in fifo_path.name
    assert "原始" in raw_path.name
    assert keep.exists() and keep.read_bytes() == b"keep"
    wb_f = load_workbook(fifo_path)
    wb_r = load_workbook(raw_path)
    assert wb_f["報表資訊"]["B2"].value == wb_r["報表資訊"]["B2"].value == "eid-stage2"
    assert wb_f["報表資訊"]["B3"].value == wb_r["報表資訊"]["B3"].value == as_of.isoformat()
    raw = wb_r["0050"]
    rh = [c.value for c in raw[1]]
    assert raw.cell(2, rh.index("股數") + 1).value == 10  # not FIFO fragment 6
    fifo = wb_f["0050"]
    fh = [c.value for c in fifo[1]]
    assert fifo.cell(2, fh.index("股數（買）") + 1).value == 6


def test_parse_report_version_rejects_unknown() -> None:
    import pytest

    with pytest.raises(ValueError):
        parse_report_version("v9")
