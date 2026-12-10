"""FR-15 Stage 1：MARGIN 契約／Schema／標準 CSV 與券商匯入／下游安全閘（合成測資）。"""

from __future__ import annotations

import csv
import sqlite3
from decimal import Decimal
from pathlib import Path

import pytest
from openpyxl import Workbook
from sqlalchemy import create_engine, select, text
from sqlalchemy.exc import IntegrityError

from backend.db.models import TradeRow
from backend.db.session import init_db, make_session_factory
from backend.domain.exceptions import TradingReportError
from backend.domain.models import TradeType
from backend.ingest.mapping import load_profile
from backend.ingest.normalizer import normalize_mapped_row
from backend.services.export_service import (
    STANDARD_TRADE_HEADERS,
    export_standard_trade_template_csv,
    export_standard_trades_csv,
)
from backend.services.fifo_matcher import MatchInputTrade, run_fifo
from backend.services.import_service import apply_import, preview_import
from backend.services.margin_safety import (
    assert_margin_finance_reports_allowed,
    count_margin_trades,
)
from tests.test_standard_trade_export_import import _add_row, _write_standard_csv


def _session_for(db_path: Path):
    engine = init_db(db_path)
    return make_session_factory(engine)()


def test_trade_type_literal_includes_margin() -> None:
    assert "MARGIN" in TradeType.__args__  # type: ignore[attr-defined]


def test_standard_csv_preview_accepts_margin(tmp_path: Path) -> None:
    path = _write_standard_csv(
        tmp_path / "margin_add.csv",
        [
            _add_row(
                trade_type="MARGIN",
                symbol="2345",
                side="BUY",
                quantity="1000",
                unit_price="100",
                gross_amount="100000",
                commission="249",
                tax="0",
                interest="0",
                net_settlement="40100",
            ),
            _add_row(
                trade_type="MARGIN",
                trade_date="2024-02-01",
                symbol="2345",
                side="SELL",
                quantity="1000",
                unit_price="110",
                gross_amount="110000",
                commission="231",
                tax="487",
                interest="25",
                net_settlement="49500",
            ),
        ],
    )
    preview = preview_import(path, "standard_trade_csv_v1")
    assert preview.error_count == 0
    assert preview.trade_count == 2
    assert preview.trade_type_counts.get("MARGIN") == 2
    assert preview.finance_totals is not None
    assert preview.finance_totals["interest"] == "25"


def test_standard_csv_apply_persists_margin_fields(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("TRADING_SOURCE_ARCHIVE_DIR", str(tmp_path / "archive"))
    db_path = tmp_path / "margin.db"
    session = _session_for(db_path)
    path = _write_standard_csv(
        tmp_path / "margin_apply.csv",
        [
            _add_row(
                account="",
                trade_type="MARGIN",
                symbol="2448",
                quantity="10000",
                unit_price="20",
                gross_amount="200000",
                commission="284",
                tax="0",
                interest="0",
                net_settlement="80000",
            )
        ],
    )
    result = apply_import(session, path, "TEST_BROKER", "default", "standard_trade_csv_v1")
    session.commit()
    assert result.error_count == 0
    assert result.trade_count == 1
    trade = session.scalar(select(TradeRow))
    assert trade is not None
    assert trade.trade_type == "MARGIN"
    assert trade.gross_amount_txt == "200000"
    assert trade.commission_txt == "284"
    assert trade.interest_txt == "0"
    assert trade.net_settlement_txt == "80000"
    assert trade.quantity == 10000


def test_template_roundtrip_supports_margin(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("TRADING_SOURCE_ARCHIVE_DIR", str(tmp_path / "archive"))
    template = tmp_path / "blank.csv"
    export_standard_trade_template_csv(template)
    filled = tmp_path / "filled.csv"
    row = _add_row(
        trade_type="MARGIN",
        interest="9",
        net_settlement="100",
        gross_amount="1000",
        unit_price="1",
        quantity="1000",
    )
    _write_standard_csv(filled, [row])
    db_path = tmp_path / "rt.db"
    session = _session_for(db_path)
    apply_import(session, filled, "TEST_BROKER", "TEST_ACCT", "standard_trade_csv_v1")
    session.commit()
    out = tmp_path / "exported.csv"
    n = export_standard_trades_csv(session, out, account_label="TEST_ACCT")
    assert n == 1
    with out.open(encoding="utf-8-sig", newline="") as fh:
        exported = list(csv.DictReader(fh))
    assert exported[0]["trade_type"] == "MARGIN"
    assert exported[0]["interest"] == "9"
    assert exported[0]["net_settlement"] == "100"
    assert list(exported[0].keys()) == list(STANDARD_TRADE_HEADERS)


def test_fifo_matches_margin_isolated_from_cash() -> None:
    """Stage 2：MARGIN 參與 FIFO；不得與 CASH 交叉；不再略過 Warning。"""
    from datetime import date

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
    result = run_fifo("run-margin-adapter", trades)
    assert result.blocking is False
    assert not any(i.issue_code == "MARGIN_EXCLUDED_FROM_FIFO" for i in result.issues)
    margin_allocs = [a for a in result.allocations if a.buy_trade_id == "m1"]
    assert len(margin_allocs) == 1
    assert margin_allocs[0].sell_trade_id == "m2"
    unsold_ids = {u.buy_trade_id for u in result.unsold}
    assert "c1" in unsold_ids
    assert "m1" not in unsold_ids


def test_report_guard_blocks_complete_report_when_margin_present(tmp_path: Path) -> None:
    session = _session_for(tmp_path / "guard.db")
    path = _write_standard_csv(
        tmp_path / "g.csv",
        [_add_row(trade_type="MARGIN", net_settlement="1")],
    )
    apply_import(session, path, "TEST_BROKER", "TEST_ACCT", "standard_trade_csv_v1")
    session.commit()
    acct_id = session.scalar(select(TradeRow.account_id))
    assert acct_id is not None
    assert count_margin_trades(session, acct_id) == 1
    # 尚無 AllocationRun → 投影無效（Stage 3 仍擋）
    with pytest.raises(TradingReportError, match="MARGIN_FINANCE_PROJECTION_INVALID"):
        assert_margin_finance_reports_allowed(session, acct_id)


def test_esun_profile_maps_margin_buy_sell() -> None:
    profile = load_profile("esun_xlsx_v1")
    assert profile.side_map.get("融資買進") == "BUY"
    assert profile.side_map.get("融資賣出") == "SELL"
    assert profile.trade_type_map.get("融資買進") == "MARGIN"
    assert profile.trade_type_map.get("融資賣出") == "MARGIN"
    buy = normalize_mapped_row(
        {
            "side_raw": "融資買進",
            "name": "合成名",
            "symbol": "2303",
            "trade_date": "2024/03/01",
            "quantity": "1000",
            "unit_price": "100",
            "gross_amount": "100000",
            "commission": "142",
            "tax": "0",
            "interest": "0",
            "net_settlement": "40100",
        },
        profile,
        {"交易類別": "融資買進"},
    )
    assert buy.error_code is None
    assert buy.side == "BUY"
    assert buy.trade_type == "MARGIN"
    assert buy.interest == Decimal(0)
    assert buy.net_settlement == Decimal(40100)


def test_esun_xlsx_imports_margin_row(tmp_path: Path) -> None:
    from datetime import date

    from tests.esun_xlsx_fixtures import HEADERS

    path = tmp_path / "esun_margin.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.title = "工作表1"
    ws.append(HEADERS)
    ws.append([date(2019, 11, 7)])
    ws.append(
        ["融資買進", "合成名", 1000, 80, 80000, 114, 0, 0, 0, 0, 0, 32114, 0, 0]
    )
    ws.append(["", -2303])
    wb.save(path)
    preview = preview_import(path, "esun_xlsx_v1")
    assert preview.error_count == 0
    assert preview.trade_count == 1
    assert preview.trade_type_counts.get("MARGIN") == 1


def test_fubon_capital_statement_profiles_map_margin() -> None:
    for pid in ("fubon_csv_v1", "capital_csv_v1", "statement_html_v1"):
        profile = load_profile(pid)
        assert profile.side_map.get("融資買進") == "BUY"
        assert profile.side_map.get("融資賣出") == "SELL"
        assert profile.trade_type_map.get("融資買進") == "MARGIN"
        assert profile.trade_type_map.get("融資賣出") == "MARGIN"


def test_sinopac_maps_explicit_margin_labels_not_short() -> None:
    profile = load_profile("sinopac_xlsx_v1")
    assert profile.side_map.get("融資買進") == "BUY"
    assert profile.side_map.get("融資賣出") == "SELL"
    assert profile.trade_type_map.get("融資買進") == "MARGIN"
    assert "融券" not in profile.side_map
    assert profile.side_map.get("資買") is None  # 無驗證樣本：不猜測


def test_new_db_check_allows_margin(tmp_path: Path) -> None:
    db_path = tmp_path / "ck.db"
    init_db(db_path)
    con = sqlite3.connect(db_path)
    row = con.execute(
        "select sql from sqlite_master where type='table' and name='trades'"
    ).fetchone()
    con.close()
    assert row is not None
    assert "MARGIN" in row[0]


def test_alembic_upgrade_allows_margin_insert(tmp_path: Path) -> None:
    """既有庫：升級至 head 後可寫入 MARGIN；升級前 CHECK 拒絕。"""
    from datetime import UTC, datetime

    from alembic.config import Config

    from alembic import command

    db_path = tmp_path / "mig.db"
    url = f"sqlite:///{db_path.as_posix()}"
    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", url)
    command.upgrade(cfg, "c3d4e5f6a7b8")
    engine = create_engine(url)
    now = datetime.now(UTC)

    def _seed(conn, *, suffix: str, trade_type: str) -> None:
        conn.execute(text(f"INSERT INTO brokers (id, name) VALUES ('b{suffix}', 'B{suffix}')"))
        conn.execute(
            text(
                "INSERT INTO accounts (id, broker_id, account_label) "
                f"VALUES ('a{suffix}', 'b{suffix}', 'default')"
            )
        )
        conn.execute(
            text(
                "INSERT INTO import_batches "
                "(id, account_id, filename, file_sha256, profile_id, profile_version, "
                "imported_at_utc, status) VALUES "
                f"('bat{suffix}', 'a{suffix}', 'x.csv', 'sha{suffix}', "
                "'standard_trade_csv_v1', 1, :ts, 'completed')"
            ),
            {"ts": now},
        )
        conn.execute(
            text(
                "INSERT INTO raw_rows "
                "(id, batch_id, sheet_name, row_index, raw_json, row_sha256, parse_status) "
                f"VALUES ('r{suffix}', 'bat{suffix}', 'csv', 2, '{{}}', 'row{suffix}', 'ok')"
            )
        )
        conn.execute(
            text(
                "INSERT INTO trades ("
                "id, raw_row_id, account_id, symbol, trade_date, side, trade_type, "
                "currency, quantity, unit_price_txt, gross_amount_txt, "
                "commission_txt, tax_txt, interest_txt, raw_payload_json"
                ") VALUES ("
                f"'t{suffix}', 'r{suffix}', 'a{suffix}', '0050', '2024-01-01', 'BUY', "
                f":tt, 'TWD', 1000, '1', '1000', '0', '0', '0', '{{}}')"
            ),
            {"tt": trade_type},
        )

    with pytest.raises(IntegrityError), engine.begin() as conn:
        _seed(conn, suffix="1", trade_type="MARGIN")

    command.upgrade(cfg, "head")
    with engine.begin() as conn:
        _seed(conn, suffix="2", trade_type="MARGIN")
        n = conn.execute(
            text("SELECT count(*) FROM trades WHERE trade_type='MARGIN'")
        ).scalar()
        assert n == 1
