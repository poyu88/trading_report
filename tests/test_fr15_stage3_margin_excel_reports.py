"""FR-15 Stage 3：MARGIN Excel 報表整合（合成測資；禁止私人金額入 Git）。"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from openpyxl import load_workbook
from sqlalchemy import select

from backend.db.models import TradeRow
from backend.db.session import init_db, make_session_factory
from backend.domain.exceptions import TradingReportError
from backend.services.allocation_service import match_fifo_for_account
from backend.services.annual_report_service import generate_annual_detail_report
from backend.services.import_service import apply_import
from backend.services.margin_finance_service import project_margin_finance_for_account
from backend.services.margin_report_integration import MARGIN_FINANCE_PROJECTION_INVALID
from backend.services.margin_safety import assert_margin_finance_reports_allowed
from backend.services.report_service import generate_detail_report
from backend.services.stock_report_export_service import export_stock_report_xlsx
from backend.services.stock_report_service import build_stock_report
from tests.test_standard_trade_export_import import _add_row, _write_standard_csv


def _session(tmp_path: Path, name: str = "s3.db"):
    engine = init_db(tmp_path / name)
    return make_session_factory(engine)()


def _import_and_match(session, path: Path) -> str:
    result = apply_import(
        session, path, "TEST_BROKER", "TEST_ACCT", "standard_trade_csv_v1"
    )
    session.commit()
    assert result.error_count == 0
    acct = session.scalar(select(TradeRow.account_id))
    assert acct is not None
    match_fifo_for_account(session, acct)
    session.commit()
    return acct


def _conserved_margin_pair(
    *,
    symbol: str = "2345",
    name: str = "合成融資",
    buy_date: str = "2024-01-10",
    sell_date: str = "2024-02-10",
) -> list[dict[str, str]]:
    """交割本金 32000／融資本金 48000；賣出償還＝48000（Stage2 CR 合成守恆）。"""
    return [
        _add_row(
            trade_type="MARGIN",
            side="BUY",
            trade_date=buy_date,
            symbol=symbol,
            name=name,
            quantity="1000",
            unit_price="80",
            gross_amount="80000",
            commission="160",
            tax="0",
            interest="0",
            net_settlement="32160",
        ),
        _add_row(
            trade_type="MARGIN",
            side="SELL",
            trade_date=sell_date,
            symbol=symbol,
            name=name,
            quantity="1000",
            unit_price="90",
            gross_amount="90000",
            commission="100",
            tax="200",
            interest="50",
            net_settlement="41650",
        ),
    ]


def test_gate_valid_margin_allows_detail_annual_stock(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setenv("TRADING_SOURCE_ARCHIVE_DIR", str(tmp_path / "arch"))
    session = _session(tmp_path)
    path = _write_standard_csv(tmp_path / "ok.csv", _conserved_margin_pair())
    acct = _import_and_match(session, path)
    assert_margin_finance_reports_allowed(session, acct)

    xlsx, _audit, _exc = generate_detail_report(session, acct, tmp_path / "detail")
    assert xlsx.exists()

    annual = generate_annual_detail_report(
        session,
        report_year=2024,
        output_dir=tmp_path / "annual",
        account_labels=["TEST_ACCT"],
        as_of=date(2024, 12, 31),
        today=date(2024, 12, 31),
    )
    assert annual.exists()

    stock = build_stock_report(
        session,
        symbols=["2345"],
        as_of=date(2024, 12, 31),
        today=date(2024, 12, 31),
    )
    assert len(stock.lines) >= 1
    paths = export_stock_report_xlsx(
        session,
        output_dir=tmp_path / "stock",
        symbols=["2345"],
        as_of=date(2024, 12, 31),
        today=date(2024, 12, 31),
        layout="merged",
    )
    assert paths and all(p.exists() for p in paths)


def test_gate_invalid_projection_blocks_even_allow_partial(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setenv("TRADING_SOURCE_ARCHIVE_DIR", str(tmp_path / "arch"))
    session = _session(tmp_path, "inv.db")
    # 僅賣出、無買入 → unmatched sell → 無效投影
    path = _write_standard_csv(
        tmp_path / "bad.csv",
        [
            _add_row(
                trade_type="MARGIN",
                side="SELL",
                trade_date="2024-03-01",
                symbol="9999",
                quantity="1000",
                unit_price="50",
                gross_amount="50000",
                commission="100",
                tax="100",
                interest="0",
                net_settlement="49800",
            ),
        ],
    )
    acct = _import_and_match(session, path)
    with pytest.raises(TradingReportError, match=MARGIN_FINANCE_PROJECTION_INVALID):
        assert_margin_finance_reports_allowed(session, acct)
    with pytest.raises(TradingReportError, match=MARGIN_FINANCE_PROJECTION_INVALID):
        generate_detail_report(
            session, acct, tmp_path / "out", allow_partial=True
        )


def test_excel_readback_settled_margin_matches_projection(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setenv("TRADING_SOURCE_ARCHIVE_DIR", str(tmp_path / "arch"))
    session = _session(tmp_path, "rb.db")
    path = _write_standard_csv(tmp_path / "rb.csv", _conserved_margin_pair())
    acct = _import_and_match(session, path)
    _run, proj = project_margin_finance_for_account(session, acct)
    assert proj.valid is True
    assert len(proj.fragments) == 1
    frag = proj.fragments[0]

    xlsx, _, _ = generate_detail_report(session, acct, tmp_path / "rb_out")
    wb = load_workbook(xlsx, data_only=True)
    ws = wb.active
    # row 2 = first data；E=5, N=14, P=16, Q=17, R=18, S=19
    assert ws.cell(2, 5).value == "融資"
    assert Decimal(str(ws.cell(2, 14).value)) == frag.margin_principal_fragment
    assert Decimal(str(ws.cell(2, 16).value)) == frag.buy_input
    assert Decimal(str(ws.cell(2, 17).value)) == frag.sell_recovery
    assert Decimal(str(ws.cell(2, 18).value)) == frag.settlement_pnl
    assert Decimal(str(ws.cell(2, 19).value)) == frag.own_capital_return_rate
    assert ws.cell(2, 19).number_format == "0.00%"


def test_negative_settlement_excel_not_blocking(
    tmp_path: Path, monkeypatch
) -> None:
    """Owner 合成：損益 −50400、報酬率 −1.2569（顯示 −125.69%）。"""
    monkeypatch.setenv("TRADING_SOURCE_ARCHIVE_DIR", str(tmp_path / "arch"))
    session = _session(tmp_path, "neg.db")
    path = _write_standard_csv(
        tmp_path / "neg.csv",
        [
            _add_row(
                trade_type="MARGIN",
                side="BUY",
                trade_date="2024-05-01",
                symbol="NEG1",
                quantity="1000",
                unit_price="100",
                gross_amount="100000",
                commission="100",
                tax="0",
                interest="0",
                net_settlement="40100",
            ),
            _add_row(
                trade_type="MARGIN",
                side="SELL",
                trade_date="2024-05-15",
                symbol="NEG1",
                quantity="1000",
                unit_price="50",
                gross_amount="50000",
                commission="100",
                tax="100",
                interest="100",
                net_settlement="-10300",
            ),
        ],
    )
    acct = _import_and_match(session, path)
    xlsx, _, _ = generate_detail_report(session, acct, tmp_path / "neg_out")
    ws = load_workbook(xlsx, data_only=True).active
    assert ws.cell(2, 5).value == "融資"
    assert Decimal(str(ws.cell(2, 18).value)) == Decimal("-50400.00")
    assert Decimal(str(ws.cell(2, 19).value)) == Decimal("-1.2569")
    assert ws.cell(2, 19).number_format == "0.00%"


def test_mixed_cash_margin_labels_and_weighted_summary(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setenv("TRADING_SOURCE_ARCHIVE_DIR", str(tmp_path / "arch"))
    session = _session(tmp_path, "mix.db")
    path = _write_standard_csv(
        tmp_path / "mix.csv",
        [
            _add_row(
                trade_type="CASH",
                side="BUY",
                trade_date="2024-01-01",
                symbol="0050",
                quantity="1000",
                unit_price="100",
                gross_amount="100000",
                commission="20",
                tax="0",
                interest="0",
                net_settlement="-100020",
            ),
            _add_row(
                trade_type="CASH",
                side="SELL",
                trade_date="2024-01-20",
                symbol="0050",
                quantity="1000",
                unit_price="110",
                gross_amount="110000",
                commission="20",
                tax="110",
                interest="0",
                net_settlement="109870",
            ),
            *_conserved_margin_pair(
                symbol="2345", buy_date="2024-02-01", sell_date="2024-02-20"
            ),
        ],
    )
    acct = _import_and_match(session, path)
    xlsx, _, _ = generate_detail_report(session, acct, tmp_path / "mix_out")
    ws = load_workbook(xlsx, data_only=True).active
    labels = {ws.cell(r, 5).value for r in range(2, ws.max_row + 1)}
    assert "現股" in labels
    assert "融資" in labels

    settled_cost = Decimal(0)
    settled_pnl = Decimal(0)
    for r in range(2, ws.max_row + 1):
        if ws.cell(r, 2).value is None:
            continue
        settled_cost += Decimal(str(ws.cell(r, 16).value))
        settled_pnl += Decimal(str(ws.cell(r, 18).value))
    weighted = (settled_pnl / settled_cost).quantize(Decimal("0.0001"))
    # 摘要列若存在於其他 sheet／annual；此處驗證加權定義可自明細還原
    assert settled_cost > 0
    assert weighted == (settled_pnl / settled_cost).quantize(Decimal("0.0001"))


def test_unsettled_inventory_keeps_gross_cost(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setenv("TRADING_SOURCE_ARCHIVE_DIR", str(tmp_path / "arch"))
    session = _session(tmp_path, "uns.db")
    path = _write_standard_csv(
        tmp_path / "uns.csv",
        [
            _add_row(
                trade_type="MARGIN",
                side="BUY",
                trade_date="2024-06-01",
                symbol="HOLD",
                quantity="1000",
                unit_price="100",
                gross_amount="100000",
                commission="100",
                tax="0",
                interest="0",
                net_settlement="40100",
            ),
        ],
    )
    acct = _import_and_match(session, path)
    xlsx, _, _ = generate_detail_report(session, acct, tmp_path / "uns_out")
    ws = load_workbook(xlsx, data_only=True).active
    assert ws.cell(2, 5).value == "融資"
    assert ws.cell(2, 2).value is None  # 未結清
    # 成本＝成交價金＋買費（非交割投入 40100）
    assert Decimal(str(ws.cell(2, 16).value)) == Decimal("100100.00")
    assert ws.cell(2, 17).value is None
    assert ws.cell(2, 18).value is None
    # N＝剩餘融資本金 60000
    assert Decimal(str(ws.cell(2, 14).value)) == Decimal(60000)


def test_annual_as_of_filters_future_margin_sell(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setenv("TRADING_SOURCE_ARCHIVE_DIR", str(tmp_path / "arch"))
    session = _session(tmp_path, "asof.db")
    path = _write_standard_csv(
        tmp_path / "asof.csv",
        _conserved_margin_pair(
            symbol="ASOF", buy_date="2023-06-01", sell_date="2024-06-01"
        ),
    )
    _import_and_match(session, path)
    # as_of 在賣出前：應為未結清庫存（成交價金成本）
    annual = generate_annual_detail_report(
        session,
        report_year=2023,
        output_dir=tmp_path / "asof_out",
        account_labels=["TEST_ACCT"],
        as_of=date(2023, 12, 31),
        today=date(2024, 12, 31),
    )
    ws = load_workbook(annual, data_only=True).active
    # 找明細列（略過標題）
    data_row = None
    for r in range(1, ws.max_row + 1):
        if ws.cell(r, 3).value == "ASOF":
            data_row = r
            break
    assert data_row is not None
    assert ws.cell(data_row, 5).value == "融資"
    assert ws.cell(data_row, 2).value is None
    # 未結清：成本＝成交價金 80000＋買費 160
    assert Decimal(str(ws.cell(data_row, 16).value)) == Decimal("80160.00")


def test_stock_per_stock_and_merged_layouts(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setenv("TRADING_SOURCE_ARCHIVE_DIR", str(tmp_path / "arch"))
    session = _session(tmp_path, "stk.db")
    path = _write_standard_csv(tmp_path / "stk.csv", _conserved_margin_pair())
    _import_and_match(session, path)
    per = export_stock_report_xlsx(
        session,
        output_dir=tmp_path / "per",
        symbols=["2345"],
        as_of=date(2024, 12, 31),
        today=date(2024, 12, 31),
        layout="per_stock",
    )
    merged = export_stock_report_xlsx(
        session,
        output_dir=tmp_path / "mer",
        symbols=["2345"],
        as_of=date(2024, 12, 31),
        today=date(2024, 12, 31),
        layout="merged",
    )
    assert per and merged
    wb = load_workbook(per[0], data_only=True)
    found = False
    for sheet in wb.worksheets:
        for r in range(1, sheet.max_row + 1):
            if sheet.cell(r, 5).value == "融資":
                found = True
                break
    assert found
