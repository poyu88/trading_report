"""FR-15 Stage 3 Owner UAT Delta：P／Q／R／S／T／O 共用欄位語意（真正合成測資）。"""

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
from backend.services.stock_report_export_service import export_stock_report_xlsx
from tests.test_fr15_stage3_margin_excel_reports import (
    _conserved_margin_pair,
    _import_and_match,
    _session,
)
from tests.test_standard_trade_export_import import _add_row, _write_standard_csv


def _cash_pair(
    *,
    symbol: str = "CASH1",
    buy_date: str = "2024-01-01",
    sell_date: str = "2024-01-20",
) -> list[dict[str, str]]:
    return [
        _add_row(
            trade_type="CASH",
            side="BUY",
            trade_date=buy_date,
            symbol=symbol,
            name="合成現股",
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
            trade_date=sell_date,
            symbol=symbol,
            name="合成現股",
            quantity="1000",
            unit_price="110",
            gross_amount="110000",
            commission="20",
            tax="110",
            interest="0",
            net_settlement="109870",
        ),
    ]


def _day_trade_pair(*, symbol: str = "DT01") -> list[dict[str, str]]:
    return [
        _add_row(
            trade_type="DAY_TRADE",
            side="BUY",
            trade_date="2024-04-10",
            symbol=symbol,
            name="合成現沖",
            quantity="1000",
            unit_price="50",
            gross_amount="50000",
            commission="50",
            tax="0",
            interest="0",
            net_settlement="-50050",
        ),
        _add_row(
            trade_type="DAY_TRADE",
            side="SELL",
            trade_date="2024-04-10",
            symbol=symbol,
            name="合成現沖",
            quantity="1000",
            unit_price="51.2",
            gross_amount="51200",
            commission="80",
            tax="100",
            interest="0",
            net_settlement="51020",
        ),
    ]


def _synthetic_margin_pair_with_accrual() -> list[dict[str, str]]:
    """獨立合成：交割本金 24000／融資本金 36000；計息 10 天；利息 200。

    P=60100；Q=69500；R=9400；N=36000；S=0.1564；T=0.3900；O=0.2028。
    """
    return [
        _add_row(
            trade_type="MARGIN",
            side="BUY",
            trade_date="2024-03-01",
            symbol="SYN_M",
            name="合成融資甲",
            quantity="1000",
            unit_price="60",
            gross_amount="60000",
            commission="100",
            tax="0",
            interest="0",
            net_settlement="24100",
        ),
        _add_row(
            trade_type="MARGIN",
            side="SELL",
            trade_date="2024-03-12",
            symbol="SYN_M",
            name="合成融資甲",
            quantity="1000",
            unit_price="70",
            gross_amount="70000",
            commission="100",
            tax="200",
            interest="200",
            # repay = 70000 - 500 - net = 36000 → net = 33500
            net_settlement="33500",
        ),
    ]


def test_interest_accrual_days_excludes_buy_sell_day() -> None:
    assert interest_accrual_days(date(2024, 3, 1), date(2024, 3, 12)) == 10
    assert interest_accrual_days(date(2024, 5, 1), date(2024, 5, 2)) == 0
    assert interest_accrual_days(date(2024, 5, 1), date(2024, 5, 1)) == -1


def test_margin_annual_rate_synthetic_formula() -> None:
    """合成：200／36000／10×365 → 20.28%。"""
    rate = compute_margin_annual_rate(
        Decimal(200),
        Decimal(36000),
        buy_date=date(2024, 3, 1),
        sell_date=date(2024, 3, 12),
    )
    assert rate == Decimal("0.2028")
    assert (
        compute_margin_annual_rate(
            Decimal(200), Decimal(0), buy_date=date(2024, 3, 1), sell_date=date(2024, 3, 12)
        )
        is None
    )
    assert (
        compute_margin_annual_rate(
            Decimal(200),
            Decimal(36000),
            buy_date=date(2024, 1, 1),
            sell_date=date(2024, 1, 2),
        )
        is None
    )


def test_settled_margin_pqrst_and_cross_validate(
    tmp_path: Path, monkeypatch
) -> None:
    """P／Q＝成交價金±費用；R＝Q−P＝settlement_pnl；P−N＝buy_input；T＝R/(P−N)。"""
    monkeypatch.setenv("TRADING_SOURCE_ARCHIVE_DIR", str(tmp_path / "arch"))
    session = _session(tmp_path, "pq.db")
    path = _write_standard_csv(
        tmp_path / "m.csv",
        _conserved_margin_pair(symbol="SYN_CV"),
    )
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


def test_margin_excel_exact_columns_synthetic(
    tmp_path: Path, monkeypatch
) -> None:
    """MARGIN Detail：M／N／O／P／Q／R／S／T 精確讀回（獨立合成預期）。"""
    monkeypatch.setenv("TRADING_SOURCE_ARCHIVE_DIR", str(tmp_path / "arch"))
    session = _session(tmp_path, "mcol.db")
    path = _write_standard_csv(
        tmp_path / "m.csv", _synthetic_margin_pair_with_accrual()
    )
    acct = _import_and_match(session, path)
    xlsx, _, _ = generate_detail_report(session, acct, tmp_path / "m_out")
    ws = load_workbook(xlsx, data_only=True).active
    assert ws.cell(2, 5).value == "融資"
    assert Decimal(str(ws.cell(2, 13).value)) == Decimal(200)
    assert Decimal(str(ws.cell(2, 14).value)) == Decimal(36000)
    assert Decimal(str(ws.cell(2, 15).value)) == Decimal("0.2028")
    assert ws.cell(2, 15).number_format == "0.00%"
    assert Decimal(str(ws.cell(2, 16).value)) == Decimal("60100.00")
    assert Decimal(str(ws.cell(2, 17).value)) == Decimal("69500.00")
    assert Decimal(str(ws.cell(2, 18).value)) == Decimal("9400.00")
    assert Decimal(str(ws.cell(2, 19).value)) == Decimal("0.1564")
    assert Decimal(str(ws.cell(2, 20).value)) == Decimal("0.3900")


def test_cash_excel_shared_columns_n_blank_s_equals_t(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setenv("TRADING_SOURCE_ARCHIVE_DIR", str(tmp_path / "arch"))
    session = _session(tmp_path, "cash.db")
    path = _write_standard_csv(tmp_path / "c.csv", _cash_pair())
    acct = _import_and_match(session, path)
    xlsx, _, _ = generate_detail_report(session, acct, tmp_path / "c_out")
    ws = load_workbook(xlsx, data_only=True).active
    assert ws.cell(2, 5).value == "現股"
    assert ws.cell(2, 14).value is None  # N 視為 0／空白
    assert ws.cell(2, 15).value is None  # O 留白
    assert Decimal(str(ws.cell(2, 16).value)) == Decimal("100020.00")
    assert Decimal(str(ws.cell(2, 17).value)) == Decimal("109870.00")
    assert Decimal(str(ws.cell(2, 18).value)) == Decimal("9850.00")
    s = Decimal(str(ws.cell(2, 19).value))
    t = Decimal(str(ws.cell(2, 20).value))
    assert s == t == Decimal("0.0985")


def test_day_trade_excel_shared_columns_n_blank_s_equals_t(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setenv("TRADING_SOURCE_ARCHIVE_DIR", str(tmp_path / "arch"))
    session = _session(tmp_path, "dt.db")
    path = _write_standard_csv(tmp_path / "d.csv", _day_trade_pair())
    acct = _import_and_match(session, path)
    xlsx, _, _ = generate_detail_report(session, acct, tmp_path / "d_out")
    ws = load_workbook(xlsx, data_only=True).active
    assert ws.cell(2, 5).value == "現沖"
    assert ws.cell(2, 14).value is None
    assert ws.cell(2, 15).value is None
    assert Decimal(str(ws.cell(2, 16).value)) == Decimal("50050.00")
    assert Decimal(str(ws.cell(2, 17).value)) == Decimal("51020.00")
    assert Decimal(str(ws.cell(2, 18).value)) == Decimal("970.00")
    assert Decimal(str(ws.cell(2, 19).value)) == Decimal(str(ws.cell(2, 20).value))


def test_zero_accrual_days_leaves_o_blank(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("TRADING_SOURCE_ARCHIVE_DIR", str(tmp_path / "arch"))
    session = _session(tmp_path, "zerod.db")
    rows = [
        _add_row(
            trade_type="MARGIN",
            side="BUY",
            trade_date="2024-06-01",
            symbol="SYN_Z",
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
            symbol="SYN_Z",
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
    assert ws.cell(2, 14).value is not None
    assert ws.cell(2, 15).value is None


def test_unsettled_margin_no_fiction_income_pnl_rates(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setenv("TRADING_SOURCE_ARCHIVE_DIR", str(tmp_path / "arch"))
    session = _session(tmp_path, "uns.db")
    path = _write_standard_csv(
        tmp_path / "u.csv",
        [
            _add_row(
                trade_type="MARGIN",
                side="BUY",
                trade_date="2024-07-01",
                symbol="SYN_U",
                quantity="1000",
                unit_price="100",
                gross_amount="100000",
                commission="100",
                net_settlement="40100",
            ),
        ],
    )
    acct = _import_and_match(session, path)
    xlsx, _, _ = generate_detail_report(session, acct, tmp_path / "u_out")
    ws = load_workbook(xlsx, data_only=True).active
    assert ws.cell(2, 5).value == "融資"
    assert ws.cell(2, 2).value is None
    assert Decimal(str(ws.cell(2, 16).value)) == Decimal("100100.00")
    assert ws.cell(2, 17).value is None
    assert ws.cell(2, 18).value is None
    assert ws.cell(2, 19).value is None
    assert ws.cell(2, 20).value is None
    assert ws.cell(2, 15).value is None


def test_mixed_annual_summary_uses_gross_cost_basis(
    tmp_path: Path, monkeypatch
) -> None:
    """摘要採成交價金成本基礎：ΣP=180180／ΣQ=199520／ΣR=19340／10.73%。"""
    monkeypatch.setenv("TRADING_SOURCE_ARCHIVE_DIR", str(tmp_path / "arch"))
    session = _session(tmp_path, "mix.db")
    rows = [
        *_cash_pair(symbol="CASH1"),
        *_conserved_margin_pair(
            symbol="SYN_M2", buy_date="2024-02-01", sell_date="2024-02-20"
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


def test_shared_column_semantics_detail_annual_stock_layouts(
    tmp_path: Path, monkeypatch
) -> None:
    """Detail／Annual／Stock per_stock／merged 共用 P／Q／R／S／T 語意。"""
    monkeypatch.setenv("TRADING_SOURCE_ARCHIVE_DIR", str(tmp_path / "arch"))
    session = _session(tmp_path, "share.db")
    path = _write_standard_csv(
        tmp_path / "s.csv", _synthetic_margin_pair_with_accrual()
    )
    acct = _import_and_match(session, path)

    def _assert_margin_row(ws, r: int) -> None:
        assert ws.cell(r, 5).value == "融資"
        assert Decimal(str(ws.cell(r, 16).value)) == Decimal("60100.00")
        assert Decimal(str(ws.cell(r, 17).value)) == Decimal("69500.00")
        assert Decimal(str(ws.cell(r, 18).value)) == Decimal("9400.00")
        assert Decimal(str(ws.cell(r, 19).value)) == Decimal("0.1564")
        assert Decimal(str(ws.cell(r, 20).value)) == Decimal("0.3900")

    detail, _, _ = generate_detail_report(session, acct, tmp_path / "detail")
    _assert_margin_row(load_workbook(detail, data_only=True).active, 2)

    annual = generate_annual_detail_report(
        session,
        report_year=2024,
        output_dir=tmp_path / "ann",
        account_labels=["TEST_ACCT"],
        as_of=date(2024, 12, 31),
        today=date(2024, 12, 31),
    )
    aws = load_workbook(annual, data_only=True).active
    found = False
    for r in range(1, aws.max_row + 1):
        if aws.cell(r, 3).value == "SYN_M" and aws.cell(r, 5).value == "融資":
            _assert_margin_row(aws, r)
            found = True
            break
    assert found

    per = export_stock_report_xlsx(
        session,
        output_dir=tmp_path / "per",
        symbols=["SYN_M"],
        as_of=date(2024, 12, 31),
        today=date(2024, 12, 31),
        layout="per_stock",
    )
    merged = export_stock_report_xlsx(
        session,
        output_dir=tmp_path / "mer",
        symbols=["SYN_M"],
        as_of=date(2024, 12, 31),
        today=date(2024, 12, 31),
        layout="merged",
    )
    for p in (per[0], merged[0]):
        wb = load_workbook(p, data_only=True)
        ok = False
        for sheet in wb.worksheets:
            for r in range(1, sheet.max_row + 1):
                if sheet.cell(r, 5).value == "融資" and sheet.cell(r, 16).value:
                    _assert_margin_row(sheet, r)
                    ok = True
                    break
            if ok:
                break
        assert ok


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
                symbol="SYN_N",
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
                symbol="SYN_N",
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
