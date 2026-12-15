"""FR-19 Stage 1：Excel legacy／v2 契約（TDD）。

覆蓋：legacy 相容、v2 欄序、費用損益守恆、融資實際報酬率、
多幣別摘要、CB 未區分手續費、原始交易唯一性、未結清／零成本留白。
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from openpyxl import load_workbook

from backend.domain.models import DetailRow
from backend.reports.field_schema import HEADERS as LEGACY_HEADERS
from backend.reports.report_version import ReportVersion, parse_report_version


def _legacy_row(**overrides: object) -> DetailRow:
    base = {
        "buy_date": date(2024, 5, 1),
        "sell_date": date(2025, 4, 1),
        "symbol": "0050",
        "name": "元大台灣50",
        "trade_type_label": "現股",
        "buy_price": Decimal(100),
        "buy_qty": 4,
        "buy_commission": Decimal(20),
        "sell_price": Decimal(150),
        "sell_qty": 4,
        "sell_commission": Decimal(0),
        "sell_tax": Decimal(5),
        "interest": None,
        "margin_amount": None,
        "margin_annual_rate": None,
        "cost": Decimal(420),
        "income": Decimal(595),
        "profit": Decimal(175),
        "profit_rate": Decimal("0.4167"),
        "actual_return_rate": Decimal("0.4167"),
        "broker": "示例券商",
        "market_correlation": None,
        "note": "跨年",
    }
    base.update(overrides)
    return DetailRow(**base)  # type: ignore[arg-type]


# --- report version ---


def test_parse_report_version_default_legacy() -> None:
    assert parse_report_version(None) == ReportVersion.LEGACY
    assert parse_report_version("legacy") == ReportVersion.LEGACY
    assert parse_report_version("v2") == ReportVersion.V2
    with pytest.raises(ValueError):
        parse_report_version("v3")


# --- TW legacy compatibility ---


def test_tw_legacy_detail_headers_unchanged(tmp_path: Path) -> None:
    from backend.reports.detail_writer import write_detail_xlsx

    path = write_detail_xlsx([_legacy_row()], tmp_path)
    ws = load_workbook(path).active
    assert [ws.cell(1, c).value for c in range(1, 24)] == LEGACY_HEADERS
    assert "大盤連動性" in LEGACY_HEADERS
    assert LEGACY_HEADERS.index("大盤連動性") == 21  # V


# --- TW v2 detail ---


def test_tw_v2_detail_headers_and_values(tmp_path: Path) -> None:
    from backend.reports.field_schema_v2 import TW_DETAIL_HEADERS_V2
    from backend.reports.v2_detail_writer import write_tw_detail_xlsx_v2

    assert "大盤連動性" not in TW_DETAIL_HEADERS_V2
    assert TW_DETAIL_HEADERS_V2[:9] == [
        "買入日期",
        "賣出日期",
        "股票代號",
        "商品名稱",
        "列類型",
        "類別",
        "券商",
        "帳戶",
        "幣別",
    ]
    assert "買入成交價金" in TW_DETAIL_HEADERS_V2
    assert "賣出成交價金" in TW_DETAIL_HEADERS_V2

    path = write_tw_detail_xlsx_v2(
        [
            {
                "row": _legacy_row(),
                "row_kind": "已結清",
                "account": "main",
                "currency": "TWD",
            }
        ],
        tmp_path,
        when=__import__("datetime").datetime(2026, 4, 15, 12, 0, 0),
    )
    ws = load_workbook(path).active
    headers = [ws.cell(1, c).value for c in range(1, len(TW_DETAIL_HEADERS_V2) + 1)]
    assert headers == TW_DETAIL_HEADERS_V2
    assert ws.cell(2, headers.index("列類型") + 1).value == "已結清"
    assert ws.cell(2, headers.index("帳戶") + 1).value == "main"
    assert ws.cell(2, headers.index("幣別") + 1).value == "TWD"
    assert ws.cell(2, headers.index("買入成交價金") + 1).value == 400.0
    assert ws.cell(2, headers.index("賣出成交價金") + 1).value == 600.0
    assert ws.cell(2, headers.index("成本") + 1).value == 420.0
    assert ws.cell(2, headers.index("損益") + 1).value == 175.0
    # numeric not text
    assert isinstance(ws.cell(2, headers.index("成本") + 1).value, (int, float))
    # freeze + filter
    assert ws.freeze_panes == "A2"
    assert ws.auto_filter.ref is not None


def test_tw_v2_margin_actual_return_and_blank_rules(tmp_path: Path) -> None:
    from backend.reports.field_schema_v2 import TW_DETAIL_HEADERS_V2
    from backend.reports.v2_detail_writer import write_tw_detail_xlsx_v2

    # MARGIN：T＝R/(P−N)；P=520 N=400 R=-31 → -31/120
    margin = _legacy_row(
        symbol="2330",
        trade_type_label="融資",
        buy_price=Decimal(500),
        buy_qty=1,
        buy_commission=Decimal(20),
        sell_price=Decimal(510),
        sell_qty=1,
        sell_commission=Decimal(20),
        sell_tax=Decimal(1),
        interest=Decimal(0),
        margin_amount=Decimal(400),
        cost=Decimal(520),
        income=Decimal(489),
        profit=Decimal(-31),
        profit_rate=(Decimal(-31) / Decimal(520)),
        actual_return_rate=(Decimal(-31) / Decimal(120)),
    )
    unsettled = _legacy_row(
        sell_date=None,
        sell_price=None,
        sell_qty=None,
        sell_commission=None,
        sell_tax=None,
        cost=Decimal(600),
        income=None,
        profit=None,
        profit_rate=None,
        actual_return_rate=None,
        buy_qty=6,
        buy_commission=Decimal(0),
    )
    zero_cost = _legacy_row(
        cost=Decimal(0),
        income=Decimal(10),
        profit=Decimal(10),
        profit_rate=None,
        actual_return_rate=None,
        buy_commission=Decimal(0),
        buy_qty=0,
        buy_price=Decimal(0),
        sell_qty=0,
        sell_price=Decimal(0),
        sell_commission=Decimal(0),
        sell_tax=Decimal(0),
    )
    path = write_tw_detail_xlsx_v2(
        [
            {"row": margin, "row_kind": "已結清", "account": "main", "currency": "TWD"},
            {"row": unsettled, "row_kind": "未結清", "account": "main", "currency": "TWD"},
            {"row": zero_cost, "row_kind": "已結清", "account": "main", "currency": "TWD"},
        ],
        tmp_path,
    )
    ws = load_workbook(path).active
    h = [ws.cell(1, c).value for c in range(1, len(TW_DETAIL_HEADERS_V2) + 1)]
    ar_col = h.index("實際報酬率") + 1
    pr_col = h.index("獲利率") + 1
    # margin actual return ≈ -31/120
    assert abs(float(ws.cell(2, ar_col).value) - (-31 / 120)) < 1e-6
    assert ws.cell(3, ar_col).value is None  # unsettled blank
    assert ws.cell(3, pr_col).value is None
    assert ws.cell(4, pr_col).value is None  # zero cost blank
    assert ws.cell(4, ar_col).value is None


def test_tw_v2_summary_overall_rate_not_average(tmp_path: Path) -> None:
    from openpyxl import Workbook

    from backend.reports.field_schema_v2 import TW_SUMMARY_HEADERS_V2
    from backend.reports.v2_summary import write_summary_sheet_v2

    wb = Workbook()
    ws = wb.active
    assert ws is not None
    # two settled legs: pnl 100 cost 400 rate 25%; pnl 50 cost 100 rate 50%
    # overall = 150/500 = 30% ≠ average 37.5%
    write_summary_sheet_v2(
        ws,
        [
            {
                "broker": "B",
                "account": "a",
                "currency": "TWD",
                "buy_cost_total": Decimal(500),
                "settled_cost": Decimal(500),
                "unsettled_cost": Decimal(0),
                "settled_income": Decimal(650),
                "realized_pnl": Decimal(150),
                "settled_profit_rate": Decimal(150) / Decimal(500),
                "settled_qty": 5,
                "unsettled_qty": 0,
                "buy_commission": Decimal(20),
                "sell_commission": Decimal(10),
                "tax": Decimal(5),
                "interest": Decimal(0),
                "fee_total": Decimal(35),
            }
        ],
        product="TW",
    )
    h = [ws.cell(1, c).value for c in range(1, len(TW_SUMMARY_HEADERS_V2) + 1)]
    assert h[0:3] == ["券商", "帳戶", "幣別"]
    rate = ws.cell(2, h.index("已結清整體獲利率") + 1).value
    assert abs(float(rate) - 0.3) < 1e-9


def test_multi_currency_summary_separate_rows(tmp_path: Path) -> None:
    from openpyxl import Workbook

    from backend.reports.v2_summary import write_summary_sheet_v2

    wb = Workbook()
    ws = wb.active
    assert ws is not None
    write_summary_sheet_v2(
        ws,
        [
            {
                "broker": "CB",
                "account": "usd",
                "currency": "USD",
                "buy_cost_total": Decimal(101),
                "settled_cost": Decimal(101),
                "unsettled_cost": Decimal(0),
                "settled_income": Decimal(119),
                "realized_pnl": Decimal(18),
                "settled_profit_rate": Decimal(18) / Decimal(101),
                "settled_qty": 10,
                "unsettled_qty": 0,
                "buy_commission": Decimal(1),
                "sell_commission": Decimal(1),
                "tax": Decimal(0),
                "interest": None,
                "stamp_duty": Decimal(0),
                "exchange_tax": Decimal(0),
                "remittance_fee": Decimal(0),
                "management_fee": Decimal(0),
                "service_fee": Decimal(0),
                "transaction_levy": Decimal(0),
                "undirected_commission": None,
                "fee_total": Decimal(2),
            },
            {
                "broker": "CB",
                "account": "hkd",
                "currency": "HKD",
                "buy_cost_total": Decimal(502),
                "settled_cost": Decimal(0),
                "unsettled_cost": Decimal(502),
                "settled_income": Decimal(0),
                "realized_pnl": Decimal(0),
                "settled_profit_rate": None,
                "settled_qty": 0,
                "unsettled_qty": 100,
                "buy_commission": Decimal(2),
                "sell_commission": Decimal(0),
                "tax": Decimal(0),
                "interest": None,
                "stamp_duty": Decimal(1),
                "exchange_tax": Decimal(0),
                "remittance_fee": Decimal(0),
                "management_fee": Decimal(0),
                "service_fee": Decimal(0),
                "transaction_levy": Decimal(0),
                "undirected_commission": None,
                "fee_total": Decimal(3),
            },
        ],
        product="CB",
    )
    assert ws.cell(2, 3).value == "USD"
    assert ws.cell(3, 3).value == "HKD"
    assert ws.cell(3, 9).value is None  # zero settled cost → blank rate


# --- CB fees ---


def test_cb_split_commission_directed_and_undirected() -> None:
    from backend.complex_brokerage.reports.cb_fee_split import split_cb_commissions

    buy, sell, undirected = split_cb_commissions(
        buy_commission=Decimal("1.5"),
        sell_commission=Decimal("2.5"),
        undirected_commission=None,
    )
    assert buy == Decimal("1.5")
    assert sell == Decimal("2.5")
    assert undirected is None

    buy, sell, undirected = split_cb_commissions(
        buy_commission=None,
        sell_commission=None,
        undirected_commission=Decimal(3),
    )
    assert buy is None and sell is None and undirected == Decimal(3)

    # must not invent zeros for unknown
    buy, sell, undirected = split_cb_commissions(None, None, None)
    assert buy is None and sell is None and undirected is None


def test_cb_v2_detail_no_margin_columns_and_fee_columns(tmp_path: Path) -> None:
    from openpyxl import Workbook

    from backend.complex_brokerage.reports.field_schema_v2 import CB_DETAIL_HEADERS_V2
    from backend.complex_brokerage.reports.v2_cb_writer import write_cb_detail_sheet_v2

    assert "融資金額" not in CB_DETAIL_HEADERS_V2
    assert "融資年息" not in CB_DETAIL_HEADERS_V2
    for fee in (
        "手續費（買）",
        "手續費（賣）",
        "手續費（未區分）",
        "交易稅",
        "印花稅",
        "交所稅",
        "匯費",
        "管理費",
        "服務費",
        "交易徵費",
    ):
        assert fee in CB_DETAIL_HEADERS_V2

    wb = Workbook()
    ws = wb.active
    assert ws is not None
    write_cb_detail_sheet_v2(
        ws,
        [
            {
                "buy_date": date(2021, 3, 1),
                "sell_date": date(2022, 6, 1),
                "symbol": "AAPL.US",
                "name": "Apple",
                "row_kind": "已結清",
                "broker": "永豐複委託",
                "account": "cbusd",
                "currency": "USD",
                "buy_price": Decimal(10),
                "buy_qty": 10,
                "buy_gross": Decimal(100),
                "sell_price": Decimal(12),
                "sell_qty": 10,
                "sell_gross": Decimal(120),
                "commission_buy": Decimal(1),
                "commission_sell": Decimal(1),
                "commission_undirected": None,
                "trade_tax": Decimal(0),
                "stamp_duty": Decimal(0),
                "exchange_tax": Decimal(0),
                "remittance_fee": Decimal(0),
                "management_fee": Decimal(0),
                "service_fee": Decimal(0),
                "transaction_levy": Decimal(0),
                "buy_cost": Decimal(101),
                "sell_income": Decimal(119),
                "pnl": Decimal(18),
                "profit_rate": Decimal(18) / Decimal(101),
                "settlement_date": date(2022, 6, 3),
                "settlement_net": Decimal(119),
                "note": "",
            },
            {
                "buy_date": date(2021, 3, 1),
                "sell_date": None,
                "symbol": "XYZ.US",
                "name": "X",
                "row_kind": "未結清",
                "broker": "永豐複委託",
                "account": "cbusd",
                "currency": "USD",
                "buy_price": Decimal(5),
                "buy_qty": 2,
                "buy_gross": Decimal(10),
                "sell_price": None,
                "sell_qty": None,
                "sell_gross": None,
                "commission_buy": None,
                "commission_sell": None,
                "commission_undirected": Decimal("0.5"),
                "trade_tax": None,
                "stamp_duty": None,
                "exchange_tax": None,
                "remittance_fee": None,
                "management_fee": None,
                "service_fee": None,
                "transaction_levy": None,
                "buy_cost": Decimal("10.5"),
                "sell_income": None,
                "pnl": None,
                "profit_rate": None,
                "settlement_date": None,
                "settlement_net": None,
                "note": "手續費未區分",
            },
        ],
    )
    h = [ws.cell(1, c).value for c in range(1, len(CB_DETAIL_HEADERS_V2) + 1)]
    assert ws.cell(2, h.index("手續費（買）") + 1).value == 1.0
    assert ws.cell(2, h.index("手續費（賣）") + 1).value == 1.0
    assert ws.cell(2, h.index("手續費（未區分）") + 1).value is None
    assert ws.cell(3, h.index("手續費（未區分）") + 1).value == 0.5
    assert ws.cell(3, h.index("手續費（買）") + 1).value is None
    assert ws.cell(3, h.index("獲利率") + 1).value is None


# --- raw uniqueness / merged dual books ---


def _raw_trade(**kw: object) -> object:
    from backend.services.stock_history_query import StockTradeRecord

    base = {
        "account_id": "acc1",
        "trade_time": None,
        "trade_sequence": None,
        "net_settlement_txt": None,
        "external_trade_id": None,
    }
    base.update(kw)
    return StockTradeRecord(**base)  # type: ignore[arg-type]


def test_stock_v2_per_stock_three_sheets_and_raw_unsplit(tmp_path: Path) -> None:
    from backend.reports.v2_stock_writer import write_tw_stock_per_stock_v2

    trades = [
        _raw_trade(
            trade_id="B1",
            trade_date="2024-01-10",
            symbol="0050",
            name="元大台灣50",
            side="BUY",
            trade_type="CASH",
            currency="TWD",
            quantity=10,
            unit_price_txt="100",
            gross_amount_txt="1000",
            commission_txt="20",
            tax_txt="0",
            interest_txt="0",
            broker_name="示例券商",
            account_label="main",
        ),
        _raw_trade(
            trade_id="S1",
            trade_date="2025-03-01",
            symbol="0050",
            name="元大台灣50",
            side="SELL",
            trade_type="CASH",
            currency="TWD",
            quantity=4,
            unit_price_txt="120",
            gross_amount_txt="480",
            commission_txt="10",
            tax_txt="2",
            interest_txt="0",
            broker_name="示例券商",
            account_label="main",
        ),
    ]
    fifo_lines = [
        {
            "row": _legacy_row(buy_qty=4, cost=Decimal(420), note=""),
            "row_kind": "已結清",
            "account": "main",
            "currency": "TWD",
            "broker": "示例券商",
        },
        {
            "row": _legacy_row(
                sell_date=None,
                buy_qty=6,
                buy_commission=Decimal(0),
                sell_price=None,
                sell_qty=None,
                sell_commission=None,
                sell_tax=None,
                cost=Decimal(600),
                income=None,
                profit=None,
                profit_rate=None,
                actual_return_rate=None,
                note="",
            ),
            "row_kind": "未結清",
            "account": "main",
            "currency": "TWD",
            "broker": "示例券商",
        },
    ]
    summary = [
        {
            "broker": "示例券商",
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
            "sell_commission": Decimal(10),
            "tax": Decimal(2),
            "interest": Decimal(0),
            "fee_total": Decimal(32),
        }
    ]
    path = write_tw_stock_per_stock_v2(
        symbol="0050",
        fifo_lines=fifo_lines,
        raw_trades=trades,
        summary_rows=summary,
        output_dir=tmp_path,
        as_of=date(2026, 4, 15),
        draft=False,
        when=__import__("datetime").datetime(2026, 4, 15, 12, 0, 0),
        export_id="exp001",
    )
    wb = load_workbook(path)
    assert set(wb.sheetnames) >= {"統計摘要", "FIFO交易明細", "原始交易資料"}
    raw = wb["原始交易資料"]
    rh = [c.value for c in raw[1]]
    assert raw.cell(2, rh.index("股數") + 1).value == 10
    assert raw.cell(3, rh.index("股數") + 1).value == 4
    fifo = wb["FIFO交易明細"]
    fh = [c.value for c in fifo[1]]
    assert fifo.cell(2, fh.index("股數（買）") + 1).value == 4
    assert fifo.cell(3, fh.index("股數（買）") + 1).value == 6


def test_stock_v2_merged_dual_books_same_stamp(tmp_path: Path) -> None:
    from backend.reports.v2_stock_writer import write_tw_stock_merged_v2_pair

    when = __import__("datetime").datetime(2026, 4, 15, 12, 0, 0)
    as_of = date(2026, 4, 15)
    trades_by = {
        "0050": [
            _raw_trade(
                trade_id="B1",
                trade_date="2024-01-10",
                symbol="0050",
                name="元大台灣50",
                side="BUY",
                trade_type="CASH",
                currency="TWD",
                quantity=10,
                unit_price_txt="100",
                gross_amount_txt="1000",
                commission_txt="20",
                tax_txt="0",
                interest_txt="0",
                broker_name="示例券商",
                account_label="main",
            )
        ],
        "2330": [
            _raw_trade(
                trade_id="B2",
                trade_date="2024-02-01",
                symbol="2330",
                name="台積電",
                side="BUY",
                trade_type="CASH",
                currency="TWD",
                quantity=1,
                unit_price_txt="500",
                gross_amount_txt="500",
                commission_txt="20",
                tax_txt="0",
                interest_txt="0",
                broker_name="示例券商",
                account_label="main",
            )
        ],
    }
    fifo_by = {
        "0050": [
            {
                "row": _legacy_row(),
                "row_kind": "已結清",
                "account": "main",
                "currency": "TWD",
                "broker": "示例券商",
            }
        ],
        "2330": [
            {
                "row": _legacy_row(symbol="2330", name="台積電"),
                "row_kind": "已結清",
                "account": "main",
                "currency": "TWD",
                "broker": "示例券商",
            }
        ],
    }
    paths = write_tw_stock_merged_v2_pair(
        fifo_by_symbol=fifo_by,
        trades_by_symbol=trades_by,
        summary_rows=[],
        output_dir=tmp_path,
        as_of=as_of,
        draft=False,
        when=when,
        export_id="exp002",
        symbols=["0050", "2330"],
    )
    assert len(paths) == 2
    fifo_path, raw_path = paths
    assert "FIFO" in fifo_path.name
    assert "原始" in raw_path.name
    assert as_of.isoformat() in fifo_path.name and as_of.isoformat() in raw_path.name
    stamp = when.strftime("%Y-%m-%d_%H-%M-%S")
    assert stamp in fifo_path.name and stamp in raw_path.name
    wb_f = load_workbook(fifo_path)
    wb_r = load_workbook(raw_path)
    assert "0050" in wb_f.sheetnames and "2330" in wb_f.sheetnames
    assert "0050" in wb_r.sheetnames and "2330" in wb_r.sheetnames
    assert wb_f["報表資訊"]["B2"].value == wb_r["報表資訊"]["B2"].value == "exp002"


def test_merged_v2_atomic_failure_no_partial_success(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from backend.reports import v2_stock_writer as mod

    when = __import__("datetime").datetime(2026, 4, 15, 12, 0, 0)
    calls = {"n": 0}
    real_save = mod._save_wb

    def flaky_save(wb, path):
        calls["n"] += 1
        if calls["n"] == 2:
            raise OSError("disk full")
        return real_save(wb, path)

    monkeypatch.setattr(mod, "_save_wb", flaky_save)
    with pytest.raises(OSError):
        mod.write_tw_stock_merged_v2_pair(
            fifo_by_symbol={
                "0050": [
                    {
                        "row": _legacy_row(),
                        "row_kind": "已結清",
                        "account": "main",
                        "currency": "TWD",
                        "broker": "B",
                    }
                ]
            },
            trades_by_symbol={
                "0050": [
                    _raw_trade(
                        trade_id="B1",
                        trade_date="2024-01-10",
                        symbol="0050",
                        name="n",
                        side="BUY",
                        trade_type="CASH",
                        currency="TWD",
                        quantity=1,
                        unit_price_txt="1",
                        gross_amount_txt="1",
                        commission_txt="0",
                        tax_txt="0",
                        interest_txt="0",
                        broker_name="B",
                        account_label="main",
                    )
                ]
            },
            summary_rows=[],
            output_dir=tmp_path,
            as_of=date(2026, 4, 15),
            draft=False,
            when=when,
            export_id="exp_fail",
            symbols=["0050"],
        )
    remaining = list(tmp_path.glob("*.xlsx"))
    assert remaining == []


def test_fee_pnl_conservation_v2_writer(tmp_path: Path) -> None:
    """費用與損益不因 v2 欄位重排而改變。"""
    from backend.reports.field_schema_v2 import TW_DETAIL_HEADERS_V2
    from backend.reports.v2_detail_writer import write_tw_detail_xlsx_v2

    row = _legacy_row()
    path = write_tw_detail_xlsx_v2(
        [{"row": row, "row_kind": "已結清", "account": "main", "currency": "TWD"}],
        tmp_path,
    )
    ws = load_workbook(path).active
    h = [ws.cell(1, c).value for c in range(1, len(TW_DETAIL_HEADERS_V2) + 1)]
    assert Decimal(str(ws.cell(2, h.index("成本") + 1).value)) == row.cost
    assert Decimal(str(ws.cell(2, h.index("收入") + 1).value)) == row.income
    assert Decimal(str(ws.cell(2, h.index("損益") + 1).value)) == row.profit
    assert Decimal(str(ws.cell(2, h.index("手續費（買）") + 1).value)) == row.buy_commission
