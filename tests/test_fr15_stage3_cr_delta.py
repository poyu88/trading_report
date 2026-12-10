"""FR-15 Stage 3 ChatGPT CR Delta：Run 閘／交割等價／摘要讀回（合成測資）。"""

from __future__ import annotations

import json
import uuid
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from openpyxl import load_workbook
from sqlalchemy import select

from backend.db.models import AllocationRun, ReconciliationIssueRow
from backend.domain.exceptions import TradingReportError
from backend.services.annual_report_service import generate_annual_detail_report
from backend.services.fifo_matcher import ISSUE_MARGIN_EXCLUDED_FROM_FIFO
from backend.services.margin_report_integration import MARGIN_FINANCE_PROJECTION_INVALID
from backend.services.report_finance import compute_cost, compute_income, q2
from backend.services.report_service import generate_detail_report
from backend.services.stock_report_export_service import export_stock_report_xlsx
from backend.services.stock_report_service import build_stock_report
from tests.test_fr15_stage3_margin_excel_reports import (
    _conserved_margin_pair,
    _import_and_match,
    _session,
)
from tests.test_standard_trade_export_import import _add_row, _write_standard_csv


def _mixed_cash_margin_rows() -> list[dict[str, str]]:
    return [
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
    ]


def _read_annual_summary_row(path: Path) -> dict[str, Decimal | None]:
    sm = load_workbook(path, data_only=True)["年度摘要"]
    # header row 11；資料列 12
    return {
        "settled_cost": Decimal(str(sm.cell(12, 5).value)),
        "settled_income": Decimal(str(sm.cell(12, 7).value)),
        "realized_pnl": Decimal(str(sm.cell(12, 8).value)),
        "settled_profit_rate": Decimal(str(sm.cell(12, 9).value)),
    }


def test_cr_b01_illegal_run_status_blocks_all_three_reports(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setenv("TRADING_SOURCE_ARCHIVE_DIR", str(tmp_path / "arch"))
    session = _session(tmp_path, "bad_status.db")
    path = _write_standard_csv(tmp_path / "m.csv", _conserved_margin_pair())
    acct = _import_and_match(session, path)
    run = session.scalar(
        select(AllocationRun)
        .where(AllocationRun.account_id == acct)
        .order_by(AllocationRun.started_at_utc.desc())
    )
    assert run is not None
    run.status = "completed_with_issues"
    session.commit()

    with pytest.raises(TradingReportError, match=MARGIN_FINANCE_PROJECTION_INVALID):
        generate_detail_report(session, acct, tmp_path / "d", allow_partial=True)
    with pytest.raises(TradingReportError, match=MARGIN_FINANCE_PROJECTION_INVALID):
        generate_annual_detail_report(
            session,
            report_year=2024,
            output_dir=tmp_path / "a",
            account_labels=["TEST_ACCT"],
            as_of=date(2024, 12, 31),
            today=date(2024, 12, 31),
            allow_partial=True,
        )
    with pytest.raises(TradingReportError, match=MARGIN_FINANCE_PROJECTION_INVALID):
        build_stock_report(
            session,
            symbols=["2345"],
            as_of=date(2024, 12, 31),
            today=date(2024, 12, 31),
            allow_partial=True,
        )


def test_cr_b01_running_status_blocks_annual_stock(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setenv("TRADING_SOURCE_ARCHIVE_DIR", str(tmp_path / "arch"))
    session = _session(tmp_path, "running.db")
    path = _write_standard_csv(tmp_path / "m.csv", _conserved_margin_pair())
    acct = _import_and_match(session, path)
    run = session.scalar(
        select(AllocationRun)
        .where(AllocationRun.account_id == acct)
        .order_by(AllocationRun.started_at_utc.desc())
    )
    assert run is not None
    run.status = "running"
    session.commit()

    with pytest.raises(
        TradingReportError, match="MARGIN_RUN_STATUS_NOT_USABLE|MARGIN_FINANCE_PROJECTION_INVALID"
    ):
        generate_annual_detail_report(
            session,
            report_year=2024,
            output_dir=tmp_path / "a",
            account_labels=["TEST_ACCT"],
            as_of=date(2024, 12, 31),
            today=date(2024, 12, 31),
            allow_partial=True,
        )
    with pytest.raises(
        TradingReportError, match="MARGIN_RUN_STATUS_NOT_USABLE|MARGIN_FINANCE_PROJECTION_INVALID"
    ):
        build_stock_report(
            session,
            symbols=["2345"],
            as_of=date(2024, 12, 31),
            today=date(2024, 12, 31),
            allow_partial=True,
        )


def test_cr_b01_stage1_exclusion_run_blocks_reports(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setenv("TRADING_SOURCE_ARCHIVE_DIR", str(tmp_path / "arch"))
    session = _session(tmp_path, "s1excl.db")
    path = _write_standard_csv(tmp_path / "m.csv", _conserved_margin_pair())
    acct = _import_and_match(session, path)
    run = session.scalar(
        select(AllocationRun)
        .where(AllocationRun.account_id == acct)
        .order_by(AllocationRun.started_at_utc.desc())
    )
    assert run is not None
    session.add(
        ReconciliationIssueRow(
            id=str(uuid.uuid4()),
            run_id=run.id,
            issue_code=ISSUE_MARGIN_EXCLUDED_FROM_FIFO,
            severity="warning",
            detail_json=json.dumps({"excluded_count": 2}, ensure_ascii=False),
        )
    )
    session.commit()

    with pytest.raises(TradingReportError, match=MARGIN_FINANCE_PROJECTION_INVALID):
        generate_detail_report(session, acct, tmp_path / "d", allow_partial=True)
    with pytest.raises(TradingReportError, match=MARGIN_FINANCE_PROJECTION_INVALID):
        generate_annual_detail_report(
            session,
            report_year=2024,
            output_dir=tmp_path / "a",
            account_labels=["TEST_ACCT"],
            as_of=date(2024, 12, 31),
            today=date(2024, 12, 31),
            allow_partial=True,
        )
    with pytest.raises(TradingReportError, match=MARGIN_FINANCE_PROJECTION_INVALID):
        build_stock_report(
            session,
            symbols=["2345"],
            as_of=date(2024, 12, 31),
            today=date(2024, 12, 31),
            allow_partial=True,
        )


def test_cr_b02_cash_day_trade_settlement_equivalence_reuse() -> None:
    """Owner 裁示：若現股／現沖公式結果與來源交割金額等價，沿用既有計算、不重寫。"""
    # 完整單筆現股：買出淨額為負支出、賣出為正收入
    buy_gross, buy_fee = Decimal(100000), Decimal(20)
    sell_gross = Decimal(110000)
    sell_fee, sell_tax, sell_int = Decimal(20), Decimal(110), Decimal(0)
    buy_net = Decimal(-100020)
    sell_net = Decimal(109870)
    cost = compute_cost(buy_gross, buy_fee)
    income = compute_income(
        sell_gross,
        sell_commission=sell_fee,
        sell_tax=sell_tax,
        sell_interest=sell_int,
    )
    assert cost == -buy_net
    assert income == sell_net
    assert q2(income - cost) == sell_net - (-buy_net)

    # 現沖同公式（正負號依來源）
    dt_buy_net = Decimal(-50050)
    dt_sell_net = Decimal(51020)
    dt_cost = compute_cost(Decimal(50000), Decimal(50))
    dt_income = compute_income(
        Decimal(51200),
        sell_commission=Decimal(80),
        sell_tax=Decimal(100),
        sell_interest=Decimal(0),
    )
    assert dt_cost == -dt_buy_net
    assert dt_income == dt_sell_net

    # 多片段：費用落於第一片段；片段成本加總＝買方交割支出絕對值
    buy_parts = [Decimal(40000), Decimal(60000)]
    fee_parts = [Decimal(20), Decimal(0)]
    assert sum(
        compute_cost(g, f) for g, f in zip(buy_parts, fee_parts, strict=True)
    ) == -buy_net
    sell_parts = [Decimal(44000), Decimal(66000)]
    sell_fee_parts = [Decimal(20), Decimal(0)]
    sell_tax_parts = [Decimal(110), Decimal(0)]
    assert sum(
        compute_income(g, sell_commission=f, sell_tax=t, sell_interest=Decimal(0))
        for g, f, t in zip(sell_parts, sell_fee_parts, sell_tax_parts, strict=True)
    ) == sell_net


def test_mixed_annual_summary_readback_expected_totals(
    tmp_path: Path, monkeypatch
) -> None:
    """摘要採成交價金成本：投入 180180／回收 199520／損益 19340／10.73%。"""
    monkeypatch.setenv("TRADING_SOURCE_ARCHIVE_DIR", str(tmp_path / "arch"))
    session = _session(tmp_path, "mix_sum.db")
    path = _write_standard_csv(tmp_path / "mix.csv", _mixed_cash_margin_rows())
    _import_and_match(session, path)
    annual = generate_annual_detail_report(
        session,
        report_year=2024,
        output_dir=tmp_path / "ann",
        account_labels=["TEST_ACCT"],
        as_of=date(2024, 12, 31),
        today=date(2024, 12, 31),
    )
    summary = _read_annual_summary_row(annual)
    assert summary["settled_cost"] == Decimal("180180.00")
    assert summary["settled_income"] == Decimal("199520.00")
    assert summary["realized_pnl"] == Decimal("19340.00")
    assert summary["settled_profit_rate"] == Decimal("0.1073")


def test_detail_annual_stock_layouts_readback_finance_fields(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setenv("TRADING_SOURCE_ARCHIVE_DIR", str(tmp_path / "arch"))
    session = _session(tmp_path, "layouts.db")
    path = _write_standard_csv(tmp_path / "m.csv", _conserved_margin_pair())
    acct = _import_and_match(session, path)

    detail, _, _ = generate_detail_report(session, acct, tmp_path / "detail")
    dws = load_workbook(detail, data_only=True).active
    assert dws.cell(2, 5).value == "融資"
    assert dws.cell(2, 16).value is not None
    assert dws.cell(2, 17).value is not None
    assert dws.cell(2, 18).value is not None
    assert dws.cell(2, 19).value is not None
    assert dws.cell(2, 14).value is not None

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
        if aws.cell(r, 5).value == "融資":
            assert aws.cell(r, 16).value is not None
            assert aws.cell(r, 18).value is not None
            found = True
            break
    assert found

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
    for p in (per[0], merged[0]):
        wb = load_workbook(p, data_only=True)
        ok = False
        for sheet in wb.worksheets:
            for r in range(1, sheet.max_row + 1):
                if sheet.cell(r, 5).value == "融資":
                    assert sheet.cell(r, 16).value is not None
                    assert sheet.cell(r, 17).value is not None
                    ok = True
                    break
            if ok:
                break
        assert ok


def test_partial_settle_multi_fragment_cross_year_asof(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setenv("TRADING_SOURCE_ARCHIVE_DIR", str(tmp_path / "arch"))
    session = _session(tmp_path, "partial.db")
    # 買 1000；分兩段賣 400／600；買年 2023、賣跨 2023／2024
    # 本金守恆：交割 40100／融資本金 60000；兩段賣償還加總＝60000
    rows = [
        _add_row(
            trade_type="MARGIN",
            side="BUY",
            trade_date="2023-06-01",
            symbol="PART",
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
            trade_date="2023-12-15",
            symbol="PART",
            quantity="400",
            unit_price="110",
            gross_amount="44000",
            commission="40",
            tax="40",
            interest="20",
            # repay = 44000-100-net；取 net 使 repay=24000（40% of 60000）
            net_settlement="19900",
        ),
        _add_row(
            trade_type="MARGIN",
            side="SELL",
            trade_date="2024-02-01",
            symbol="PART",
            quantity="600",
            unit_price="110",
            gross_amount="66000",
            commission="60",
            tax="60",
            interest="30",
            # repay = 66000-150-net = 36000 → net = 29850
            net_settlement="29850",
        ),
    ]
    path = _write_standard_csv(tmp_path / "p.csv", rows)
    acct = _import_and_match(session, path)

    # as_of 於第一段賣後、第二段前：應有已結清片段＋剩餘庫存
    annual_2023 = generate_annual_detail_report(
        session,
        report_year=2023,
        output_dir=tmp_path / "y2023",
        account_labels=["TEST_ACCT"],
        as_of=date(2023, 12, 31),
        today=date(2024, 12, 31),
    )
    ws = load_workbook(annual_2023, data_only=True).active
    settled = unsettled = 0
    for r in range(1, ws.max_row + 1):
        if ws.cell(r, 3).value != "PART":
            continue
        if ws.cell(r, 2).value is None:
            unsettled += 1
            # 剩餘庫存仍為成交價金口徑
            assert Decimal(str(ws.cell(r, 16).value)) > Decimal(40100)
        else:
            settled += 1
            assert ws.cell(r, 5).value == "融資"
            assert ws.cell(r, 18).value is not None
    assert settled >= 1
    assert unsettled >= 1

    # 全結清後 Detail 應有兩已結清片段
    detail, _, _ = generate_detail_report(session, acct, tmp_path / "full")
    dws = load_workbook(detail, data_only=True).active
    margin_settled = [
        r
        for r in range(2, dws.max_row + 1)
        if dws.cell(r, 5).value == "融資" and dws.cell(r, 2).value is not None
    ]
    assert len(margin_settled) == 2
