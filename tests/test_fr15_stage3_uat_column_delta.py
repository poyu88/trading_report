"""FR-15 Stage 3 Owner UAT Delta：P／Q／R／S／T／O 欄位語意（合成測資）。"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path

from openpyxl import load_workbook

from backend.services.annual_report_service import generate_annual_detail_report
from backend.services.margin_finance_service import project_margin_finance_for_account
from backend.services.margin_report_integration import (
    compute_margin_annual_rate,
    interest_accrual_days,
)
from backend.services.report_service import generate_detail_report
from tests.test_fr15_stage3_margin_excel_reports import (
    _conserved_margin_pair,
    _import_and_match,
    _session,
)
from tests.test_standard_trade_export_import import _add_row, _write_standard_csv


def test_interest_accrual_days_excludes_buy_sell_day() -> None:
    assert interest_accrual_days(date(2019, 11, 7), date(2019, 11, 28)) == 20
    assert interest_accrual_days(date(2024, 5, 1), date(2024, 5, 2)) == 0
    assert interest_accrual_days(date(2024, 5, 1), date(2024, 5, 1)) == -1


def test_margin_annual_rate_zibang_equivalent_formula() -> None:
    """智邦等價：387／105000／20×365 → 6.73%。"""
    rate = compute_margin_annual_rate(
        Decimal(387),
        Decimal(105000),
        buy_date=date(2019, 11, 7),
        sell_date=date(2019, 11, 28),
    )
    assert rate == Decimal("0.0673")
    assert compute_margin_annual_rate(Decimal(387), Decimal(0), buy_date=date(2019, 11, 7), sell_date=date(2019, 11, 28)) is None
    assert compute_margin_annual_rate(
        Decimal(387), Decimal(105000), buy_date=date(2024, 1, 1), sell_date=date(2024, 1, 2)
    ) is None


def test_settled_margin_pqrst_and_cross_validate(
    tmp_path: Path, monkeypatch
) -> None:
    """P／Q＝成交價金±費用；R＝Q−P＝settlement_pnl；P−N＝buy_input；T＝R/(P−N)。"""
    monkeypatch.setenv("TRADING_SOURCE_ARCHIVE_DIR", str(tmp_path / "arch"))
    session = _session(tmp_path, "pq.db")
    path = _write_standard_csv(tmp_path / "m.csv", _conserved_margin_pair())
    acct = _import_and_match(session, path)
    _run, proj = project_margin_finance_for_account(session, acct)
    frag = proj.fragments[0]

    xlsx, _, _ = generate_detail_report(session, acct, tmp_path / "out")
    ws = load_workbook(xlsx, data_only=True).active
    p = Decimal(str(ws.cell(2, 16).value))
    q = Decimal(str(ws.cell(2, 17).value))
    r = Decimal(str(ws.cell(2, 18).value))
    s = Decimal(str(ws.cell(2, 19).value))
    t = Decimal(str(ws.cell(2, 20).value))
    n = Decimal(str(ws.cell(2, 14).value))
    assert p == frag.buy_gross_fragment + frag.buy_commission
    assert q == (
        frag.sell_gross_fragment
        - frag.sell_commission
        - frag.sell_tax
        - frag.interest
    )
    assert r == frag.settlement_pnl
    assert p - n == frag.buy_input
    assert q - n == frag.sell_recovery
    assert s == (r / p).quantize(Decimal("0.0001"))
    assert t == frag.own_capital_return_rate
    assert ws.cell(2, 20).number_format == "0.00%"


def test_zibang_equivalent_synthetic_excel_columns(
    tmp_path: Path, monkeypatch
) -> None:
    """合成等價智邦：M／N／O／P／Q／R／S／T。"""
    monkeypatch.setenv("TRADING_SOURCE_ARCHIVE_DIR", str(tmp_path / "arch"))
    session = _session(tmp_path, "zb.db")
    # 買 2019-11-07／賣 2019-11-28 → 計息 20 天；成交／交割對齊私人樣本結構
    rows = [
        _add_row(
            trade_type="MARGIN",
            side="BUY",
            trade_date="2019-11-07",
            symbol="2345",
            name="合成智邦",
            quantity="1000",
            unit_price="175",
            gross_amount="175000",
            commission="249",
            tax="0",
            interest="0",
            net_settlement="70249",
        ),
        _add_row(
            trade_type="MARGIN",
            side="SELL",
            trade_date="2019-11-28",
            symbol="2345",
            name="合成智邦",
            quantity="1000",
            unit_price="162.5",
            gross_amount="162500",
            commission="231",
            tax="487",
            interest="387",
            # repay = 162500 - 231 - 487 - 387 - net = 105000 → net = 56395
            net_settlement="56395",
        ),
    ]
    path = _write_standard_csv(tmp_path / "zb.csv", rows)
    acct = _import_and_match(session, path)
    xlsx, _, _ = generate_detail_report(session, acct, tmp_path / "zb_out")
    ws = load_workbook(xlsx, data_only=True).active
    assert ws.cell(2, 5).value == "融資"
    assert Decimal(str(ws.cell(2, 13).value)) == Decimal(387)
    assert Decimal(str(ws.cell(2, 14).value)) == Decimal(105000)
    assert Decimal(str(ws.cell(2, 15).value)) == Decimal("0.0673")
    assert ws.cell(2, 15).number_format == "0.00%"
    assert Decimal(str(ws.cell(2, 16).value)) == Decimal(175249)
    assert Decimal(str(ws.cell(2, 17).value)) == Decimal(161395)
    assert Decimal(str(ws.cell(2, 18).value)) == Decimal("-13854.00")
    assert Decimal(str(ws.cell(2, 19).value)) == Decimal("-0.0791")
    assert Decimal(str(ws.cell(2, 20).value)) == Decimal("-0.1972")


def test_cash_s_equals_t(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("TRADING_SOURCE_ARCHIVE_DIR", str(tmp_path / "arch"))
    session = _session(tmp_path, "cash.db")
    path = _write_standard_csv(
        tmp_path / "c.csv",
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
                net_settlement="109870",
            ),
        ],
    )
    acct = _import_and_match(session, path)
    xlsx, _, _ = generate_detail_report(session, acct, tmp_path / "c_out")
    ws = load_workbook(xlsx, data_only=True).active
    assert ws.cell(2, 5).value == "現股"
    assert ws.cell(2, 14).value is None
    assert ws.cell(2, 15).value is None
    assert Decimal(str(ws.cell(2, 19).value)) == Decimal(str(ws.cell(2, 20).value))


def test_zero_accrual_days_leaves_o_blank(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("TRADING_SOURCE_ARCHIVE_DIR", str(tmp_path / "arch"))
    session = _session(tmp_path, "zerod.db")
    # 隔日賣出 → 計息天數 0 → O 留白
    rows = [
        _add_row(
            trade_type="MARGIN",
            side="BUY",
            trade_date="2024-06-01",
            symbol="ZERO",
            quantity="1000",
            unit_price="80",
            gross_amount="80000",
            commission="160",
            net_settlement="32160",
        ),
        _add_row(
            trade_type="MARGIN",
            side="SELL",
            trade_date="2024-06-02",
            symbol="ZERO",
            quantity="1000",
            unit_price="90",
            gross_amount="90000",
            commission="100",
            tax="200",
            interest="50",
            net_settlement="41650",
        ),
    ]
    path = _write_standard_csv(tmp_path / "z.csv", rows)
    acct = _import_and_match(session, path)
    xlsx, _, _ = generate_detail_report(session, acct, tmp_path / "z_out")
    ws = load_workbook(xlsx, data_only=True).active
    assert ws.cell(2, 14).value is not None  # N 有值
    assert ws.cell(2, 15).value is None  # O 留白


def test_mixed_annual_summary_uses_gross_cost_basis(
    tmp_path: Path, monkeypatch
) -> None:
    """摘要採成交價金成本基礎：ΣP=180180／ΣQ=199520／ΣR=19340／10.73%。"""
    monkeypatch.setenv("TRADING_SOURCE_ARCHIVE_DIR", str(tmp_path / "arch"))
    session = _session(tmp_path, "mix.db")
    rows = [
        _add_row(
            trade_type="CASH",
            side="BUY",
            trade_date="2024-01-01",
            symbol="0050",
            quantity="1000",
            unit_price="100",
            gross_amount="100000",
            commission="20",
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
            net_settlement="109870",
        ),
        *_conserved_margin_pair(
            symbol="2345", buy_date="2024-02-01", sell_date="2024-02-20"
        ),
    ]
    path = _write_standard_csv(tmp_path / "mix.csv", rows)
    _import_and_match(session, path)
    annual = generate_annual_detail_report(
        session,
        report_year=2024,
        output_dir=tmp_path / "ann",
        account_labels=["TEST_ACCT"],
        as_of=date(2024, 12, 31),
        today=date(2024, 12, 31),
    )
    sm = load_workbook(annual, data_only=True)["年度摘要"]
    assert Decimal(str(sm.cell(12, 5).value)) == Decimal("180180.00")
    assert Decimal(str(sm.cell(12, 7).value)) == Decimal("199520.00")
    assert Decimal(str(sm.cell(12, 8).value)) == Decimal("19340.00")
    assert Decimal(str(sm.cell(12, 9).value)) == Decimal("0.1073")


def test_negative_settlement_s_gross_t_own_capital(
    tmp_path: Path, monkeypatch
) -> None:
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
    assert Decimal(str(ws.cell(2, 16).value)) == Decimal("100100.00")
    assert Decimal(str(ws.cell(2, 17).value)) == Decimal("49700.00")
    assert Decimal(str(ws.cell(2, 18).value)) == Decimal("-50400.00")
    assert Decimal(str(ws.cell(2, 19).value)) == Decimal("-0.5035")
    assert Decimal(str(ws.cell(2, 20).value)) == Decimal("-1.2569")
