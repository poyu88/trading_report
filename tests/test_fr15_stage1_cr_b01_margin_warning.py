"""FR-15 Stage 1 ChatGPT CR-B01 Delta：MARGIN 略過須記 Warning；附帶 E2E／Migration。"""

from __future__ import annotations

import csv
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path

import pytest
from openpyxl import Workbook
from sqlalchemy import create_engine, select, text

from backend.db.models import ReconciliationIssueRow, TradeRow
from backend.db.session import init_db, make_session_factory
from backend.domain.exceptions import TradingReportError
from backend.services.allocation_service import match_fifo_for_account
from backend.services.fifo_matcher import MatchInputTrade, run_fifo
from backend.services.import_service import apply_import, preview_import
from backend.services.reconciliation import build_audit
from backend.services.report_service import generate_detail_report
from tests.esun_xlsx_fixtures import HEADERS as ESUN_HEADERS
from tests.test_standard_trade_export_import import _add_row, _write_standard_csv

ISSUE_MARGIN = "MARGIN_EXCLUDED_FROM_FIFO"


def _session_for(db_path: Path):
    engine = init_db(db_path)
    return make_session_factory(engine)()


def test_run_fifo_emits_warning_per_margin_trade_not_blocking() -> None:
    trades = [
        MatchInputTrade(
            trade_id="m1",
            account_id="a",
            symbol="2345",
            trade_date=date(2024, 1, 1),
            trade_time=None,
            trade_sequence=None,
            side="BUY",
            trade_type="MARGIN",
            currency="TWD",
            quantity=1000,
            unit_price=Decimal(100),
            source_order=1,
        ),
        MatchInputTrade(
            trade_id="m2",
            account_id="a",
            symbol="2345",
            trade_date=date(2024, 1, 2),
            trade_time=None,
            trade_sequence=None,
            side="SELL",
            trade_type="MARGIN",
            currency="TWD",
            quantity=1000,
            unit_price=Decimal(110),
            source_order=2,
        ),
        MatchInputTrade(
            trade_id="c1",
            account_id="a",
            symbol="0050",
            trade_date=date(2024, 1, 1),
            trade_time=None,
            trade_sequence=None,
            side="BUY",
            trade_type="CASH",
            currency="TWD",
            quantity=1000,
            unit_price=Decimal(10),
            source_order=3,
        ),
    ]
    result = run_fifo("run-cr-b01", trades)
    margin_issues = [i for i in result.issues if i.issue_code == ISSUE_MARGIN]
    assert len(margin_issues) == 2
    assert all(i.severity == "warning" for i in margin_issues)
    assert {i.trade_id for i in margin_issues} == {"m1", "m2"}
    assert all(i.detail.get("excluded_count") == 1 for i in margin_issues)
    assert result.blocking is False
    assert "c1" in {u.buy_trade_id for u in result.unsold}
    assert not any(a.buy_trade_id == "m1" for a in result.allocations)


def test_match_persists_warnings_and_audit_discloses_exclusion(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setenv("TRADING_SOURCE_ARCHIVE_DIR", str(tmp_path / "archive"))
    session = _session_for(tmp_path / "warn.db")
    path = _write_standard_csv(
        tmp_path / "mix.csv",
        [
            _add_row(trade_type="CASH", symbol="0050", net_settlement="-120520"),
            _add_row(
                trade_type="MARGIN",
                symbol="2345",
                unit_price="175",
                gross_amount="175000",
                commission="249",
                tax="0",
                interest="0",
                net_settlement="70249",
            ),
            _add_row(
                trade_type="MARGIN",
                trade_date="2024-02-01",
                symbol="2345",
                side="SELL",
                unit_price="162.5",
                gross_amount="162500",
                commission="231",
                tax="487",
                interest="12",
                net_settlement="56395",
            ),
        ],
    )
    apply_import(session, path, "TEST_BROKER", "TEST_ACCT", "standard_trade_csv_v1")
    session.commit()
    acct = session.scalar(select(TradeRow.account_id))
    assert acct is not None
    run, result = match_fifo_for_account(session, acct)
    session.commit()
    assert run.status == "completed_with_warnings"
    assert result.blocking is False
    assert sum(1 for i in result.issues if i.issue_code == ISSUE_MARGIN) == 2

    persisted = list(
        session.scalars(
            select(ReconciliationIssueRow).where(
                ReconciliationIssueRow.run_id == run.id,
                ReconciliationIssueRow.issue_code == ISSUE_MARGIN,
            )
        )
    )
    assert len(persisted) == 2
    assert all(p.severity == "warning" for p in persisted)

    audit = build_audit(session, acct, run.id)
    assert audit.issue_count >= 2
    assert audit.blocking_issue_count == 0
    assert audit.margin_excluded_count == 2
    codes = {i["code"] for i in audit.issues}
    assert ISSUE_MARGIN in codes


def test_report_guard_not_bypassed_by_allow_partial(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("TRADING_SOURCE_ARCHIVE_DIR", str(tmp_path / "archive"))
    session = _session_for(tmp_path / "guard.db")
    path = _write_standard_csv(
        tmp_path / "g.csv",
        [
            _add_row(trade_type="CASH"),
            _add_row(trade_type="MARGIN", symbol="2345", net_settlement="1"),
        ],
    )
    apply_import(session, path, "TEST_BROKER", "TEST_ACCT", "standard_trade_csv_v1")
    session.commit()
    acct = session.scalar(select(TradeRow.account_id))
    assert acct is not None
    match_fifo_for_account(session, acct)
    session.commit()
    with pytest.raises(TradingReportError, match="MARGIN_FINANCE_NOT_IMPLEMENTED"):
        generate_detail_report(
            session,
            acct,
            tmp_path / "out",
            allow_partial=True,
        )


def test_alembic_upgrade_preserves_existing_cash_trade(tmp_path: Path) -> None:
    """含既有交易之隔離庫 upgrade 後資料完整；可再寫入 MARGIN。"""
    from alembic.config import Config

    from alembic import command

    db_path = tmp_path / "preserve.db"
    url = f"sqlite:///{db_path.as_posix()}"
    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", url)
    command.upgrade(cfg, "c3d4e5f6a7b8")
    engine = create_engine(url)
    now = datetime.now(UTC)
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO brokers (id, name) VALUES ('b1', 'B1')"))
        conn.execute(
            text(
                "INSERT INTO accounts (id, broker_id, account_label) "
                "VALUES ('a1', 'b1', 'default')"
            )
        )
        conn.execute(
            text(
                "INSERT INTO import_batches "
                "(id, account_id, filename, file_sha256, profile_id, profile_version, "
                "imported_at_utc, status) VALUES "
                "('bat1', 'a1', 'cash.csv', 'sha-cash', 'standard_trade_csv_v1', 1, "
                ":ts, 'completed')"
            ),
            {"ts": now},
        )
        conn.execute(
            text(
                "INSERT INTO raw_rows "
                "(id, batch_id, sheet_name, row_index, raw_json, row_sha256, parse_status) "
                "VALUES ('r1', 'bat1', 'csv', 2, '{\"symbol\":\"0050\"}', 'row1', 'ok')"
            )
        )
        conn.execute(
            text(
                "INSERT INTO trades ("
                "id, raw_row_id, account_id, symbol, name, trade_date, side, trade_type, "
                "currency, quantity, unit_price_txt, gross_amount_txt, commission_txt, "
                "tax_txt, interest_txt, net_settlement_txt, raw_payload_json"
                ") VALUES ("
                "'t-cash', 'r1', 'a1', '0050', '合成ETF', '2024-01-01', 'BUY', 'CASH', "
                "'TWD', 1000, '120.5', '120500', '20', '0', '0', '-120520', '{}')"
            )
        )

    command.upgrade(cfg, "head")
    with engine.begin() as conn:
        row = conn.execute(
            text(
                "SELECT symbol, trade_type, quantity, unit_price_txt, gross_amount_txt, "
                "commission_txt, interest_txt, net_settlement_txt, name "
                "FROM trades WHERE id='t-cash'"
            )
        ).one()
        assert row == (
            "0050",
            "CASH",
            1000,
            "120.5",
            "120500",
            "20",
            "0",
            "-120520",
            "合成ETF",
        )
        assert conn.execute(text("SELECT count(*) FROM raw_rows")).scalar() == 1
        assert conn.execute(text("SELECT count(*) FROM import_batches")).scalar() == 1
        conn.execute(
            text(
                "INSERT INTO import_batches "
                "(id, account_id, filename, file_sha256, profile_id, profile_version, "
                "imported_at_utc, status) VALUES "
                "('bat2', 'a1', 'm.csv', 'sha-m', 'standard_trade_csv_v1', 2, "
                ":ts, 'completed')"
            ),
            {"ts": now},
        )
        conn.execute(
            text(
                "INSERT INTO raw_rows "
                "(id, batch_id, sheet_name, row_index, raw_json, row_sha256, parse_status) "
                "VALUES ('r2', 'bat2', 'csv', 2, '{}', 'row2', 'ok')"
            )
        )
        conn.execute(
            text(
                "INSERT INTO trades ("
                "id, raw_row_id, account_id, symbol, trade_date, side, trade_type, "
                "currency, quantity, unit_price_txt, gross_amount_txt, commission_txt, "
                "tax_txt, interest_txt, net_settlement_txt, raw_payload_json"
                ") VALUES ("
                "'t-m', 'r2', 'a1', '2345', '2024-02-01', 'BUY', 'MARGIN', 'TWD', "
                "1000, '175', '175000', '249', '0', '0', '70249', '{}')"
            )
        )
        n = conn.execute(
            text("SELECT count(*) FROM trades WHERE trade_type='MARGIN'")
        ).scalar()
        assert n == 1
        assert conn.execute(text("SELECT count(*) FROM trades")).scalar() == 2


def test_fubon_margin_e2e_preserves_amounts(tmp_path: Path, monkeypatch) -> None:
    from tests.test_fubon_import_a3_b2 import HEADERS

    monkeypatch.setenv("TRADING_SOURCE_ARCHIVE_DIR", str(tmp_path / "archive"))
    path = tmp_path / "fubon_margin.csv"
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(HEADERS)
        w.writerow(
            [
                "2024/3/5",
                "融資買進",
                "合成股(2345)",
                "1,000",
                "100",
                "100,000",
                "142",
                "0",
                "40142",
                "60000",
                "0",
                "0",
                "0",
                "0",
                "0",
                "-40,142.00",
                "新台幣",
            ]
        )
        w.writerow(
            [
                "2024/4/1",
                "融資賣出",
                "合成股(2345)",
                "1,000",
                "110",
                "110,000",
                "156",
                "330",
                "0",
                "0",
                "0",
                "0",
                "25",
                "0",
                "0",
                "49,489.00",
                "新台幣",
            ]
        )
    preview = preview_import(path, "fubon_csv_v1")
    assert preview.error_count == 0
    assert preview.trade_type_counts.get("MARGIN") == 2
    session = _session_for(tmp_path / "fubon.db")
    result = apply_import(session, path, "富邦", "default", "fubon_csv_v1")
    session.commit()
    assert result.error_count == 0
    trades = list(session.scalars(select(TradeRow).order_by(TradeRow.trade_date)))
    assert len(trades) == 2
    assert {t.trade_type for t in trades} == {"MARGIN"}
    buy, sell = trades
    assert buy.gross_amount_txt == "100000"
    assert buy.commission_txt == "142"
    assert buy.interest_txt == "0"
    assert buy.net_settlement_txt == "-40142"
    assert sell.gross_amount_txt == "110000"
    assert sell.tax_txt == "330"
    assert sell.interest_txt == "25"
    assert sell.net_settlement_txt == "49489"


def test_capital_csv_margin_e2e_preserves_amounts(tmp_path: Path, monkeypatch) -> None:
    from tests.test_capital_csv_import_a3_b2 import HEADERS

    monkeypatch.setenv("TRADING_SOURCE_ARCHIVE_DIR", str(tmp_path / "archive"))
    path = tmp_path / "capital_margin.csv"
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(HEADERS)
        w.writerow(
            [
                "2345 合成股",
                "2024/5/1",
                "融資買進",
                "臺幣",
                "50",
                "2,000",
                "100,000",
                "90",
                "0",
                "-40090",
                "60000",
                "40000",
                "0",
                "0",
                "0",
                "0",
                "0",
                "SYN",
            ]
        )
    session = _session_for(tmp_path / "cap.db")
    result = apply_import(session, path, "群益", "default", "capital_csv_v1")
    session.commit()
    assert result.error_count == 0
    trade = session.scalar(select(TradeRow))
    assert trade is not None
    assert trade.trade_type == "MARGIN"
    assert trade.gross_amount_txt == "100000"
    assert trade.commission_txt == "90"
    assert trade.interest_txt == "0"
    assert trade.net_settlement_txt == "-40090"


def test_statement_html_margin_e2e_preserves_amounts(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("TRADING_SOURCE_ARCHIVE_DIR", str(tmp_path / "archive"))
    html = """<html><body><table>
    <tr><td>商品</td><td>成交日</td><td>買賣別</td><td>幣別</td><td>成交價</td>
    <td>成交股數</td><td>成交金額</td><td>手續費</td><td>交易稅</td><td>淨收付</td>
    <td>融資金額/擔保價款</td><td>自備款/保證金</td><td>利息</td><td>融券手續費</td>
    <td>標借費</td><td>證所稅</td><td>健保費</td><td>下單來源別</td></tr>
    <tr><td>2345 合成</td><td>2024/06/01</td><td>融資買進</td><td>臺幣</td><td>80</td>
    <td>1000</td><td>80000</td><td>80</td><td>0</td><td>-32080</td>
    <td>48000</td><td>32000</td><td>0</td><td>0</td><td>0</td><td>0</td><td>0</td><td>T</td></tr>
    </table></body></html>"""
    path = tmp_path / "stmt_margin.xls"
    path.write_text(html, encoding="utf-8")
    session = _session_for(tmp_path / "stmt.db")
    result = apply_import(session, path, "群益", "default", "statement_html_v1")
    session.commit()
    assert result.error_count == 0
    trade = session.scalar(select(TradeRow))
    assert trade is not None
    assert trade.trade_type == "MARGIN"
    assert trade.gross_amount_txt == "80000"
    assert trade.commission_txt == "80"
    assert trade.interest_txt == "0"
    assert trade.net_settlement_txt == "-32080"


def test_sinopac_margin_e2e_preserves_amounts(tmp_path: Path, monkeypatch) -> None:
    from tests.test_sinopac_import_a3_b2 import HEADERS

    monkeypatch.setenv("TRADING_SOURCE_ARCHIVE_DIR", str(tmp_path / "archive"))
    path = tmp_path / "sinopac_m.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.title = "對帳單"
    ws.append(HEADERS)
    ws.append(
        [
            "2024/07/01",
            "2345 合成",
            "融資買進",
            1000,
            90,
            90000,
            128,
            0,
            36128,
            0,
            54000,
            36000,
            0,
            0,
            "SYN01",
            "TWD",
        ]
    )
    wb.save(path)
    session = _session_for(tmp_path / "sino.db")
    result = apply_import(session, path, "永豐", "default", "sinopac_xlsx_v1")
    session.commit()
    assert result.error_count == 0
    trade = session.scalar(select(TradeRow))
    assert trade is not None
    assert trade.trade_type == "MARGIN"
    assert trade.gross_amount_txt == "90000"
    assert trade.commission_txt == "128"
    assert trade.interest_txt == "0"
    # 應付 − 應收 → 淨收付
    assert trade.net_settlement_txt == "-36128"


def test_esun_margin_e2e_preserves_amounts(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("TRADING_SOURCE_ARCHIVE_DIR", str(tmp_path / "archive"))
    path = tmp_path / "esun_m.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.title = "工作表1"
    ws.append(ESUN_HEADERS)
    ws.append([date(2024, 8, 1)])
    ws.append(
        ["融資買進", "合成", 1000, 95, 95000, 135, 0, 0, 0, 0, 0, 38135, 0, 0]
    )
    ws.append(["", -2345])
    ws.append([date(2024, 8, 15)])
    ws.append(
        ["融資賣出", "合成", 1000, 100, 100000, 142, 300, 0, 0, 0, 18, 44540, 0, 0]
    )
    ws.append(["", -2345])
    wb.save(path)
    session = _session_for(tmp_path / "esun.db")
    result = apply_import(session, path, "玉山", "default", "esun_xlsx_v1")
    session.commit()
    assert result.error_count == 0
    trades = list(session.scalars(select(TradeRow).order_by(TradeRow.trade_date)))
    assert len(trades) == 2
    assert all(t.trade_type == "MARGIN" for t in trades)
    assert trades[0].gross_amount_txt == "95000"
    assert trades[0].commission_txt == "135"
    assert trades[0].net_settlement_txt == "38135"
    assert trades[1].interest_txt == "18"
    assert trades[1].tax_txt == "300"
    assert trades[1].net_settlement_txt == "44540"


def test_sinopac_unknown_abbrev_remains_gap(tmp_path: Path) -> None:
    from tests.test_sinopac_import_a3_b2 import HEADERS

    path = tmp_path / "sino_gap.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.title = "對帳單"
    ws.append(HEADERS)
    ws.append(
        [
            "2024/07/01",
            "2345 合成",
            "資買",
            1000,
            90,
            90000,
            128,
            0,
            36128,
            0,
            54000,
            36000,
            0,
            0,
            "SYN02",
            "TWD",
        ]
    )
    wb.save(path)
    preview = preview_import(path, "sinopac_xlsx_v1")
    assert preview.trade_count == 0
    assert preview.error_count == 1
