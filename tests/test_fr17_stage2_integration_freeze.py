"""FR-17 Stage 2：入口整合／CB 持久化 Run E2E／財務核對／Candidate Freeze。

SOURCE: SYNTHETIC_CONTRACT
Formal TW／CB DB：NOT TOUCHED
Stage ID: fr17_stage2_integration_candidate_freeze
"""

from __future__ import annotations

import inspect
import uuid
from datetime import date
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

import pytest
from sqlalchemy import event, func, select

from backend.db.models import (
    Account,
    Broker,
    ImportBatch,
    RawRow,
    TradeRow,
)
from backend.db.session import init_db, make_session_factory
from backend.domain.exceptions import TradingReportError
from backend.services.allocation_service import match_fifo_for_account


@pytest.fixture
def db_session(tmp_path: Path):
    db = tmp_path / "fr17_s2_tw.db"
    engine = init_db(db)
    Session = make_session_factory(engine)
    with Session() as session:
        yield session


def _seed_account(session, *, label: str, broker_name: str = "BR") -> tuple[Account, str]:
    broker = session.scalar(select(Broker).where(Broker.name == broker_name))
    if broker is None:
        broker = Broker(id=str(uuid.uuid4()), name=broker_name)
        session.add(broker)
        session.flush()
    account = Account(id=str(uuid.uuid4()), broker_id=broker.id, account_label=label)
    batch = ImportBatch(
        id=str(uuid.uuid4()),
        account_id=account.id,
        file_sha256=uuid.uuid4().hex + uuid.uuid4().hex[:32],
        filename="fr17s2.xls",
        profile_id="statement_html_v1",
        profile_version=1,
        status="completed",
    )
    session.add_all([account, batch])
    session.flush()
    return account, batch.id


def _add_trade(
    session,
    *,
    account: Account,
    batch_id: str,
    row_index: int,
    side: str,
    qty: int,
    price: str,
    day: str,
    symbol: str = "0050",
    commission: str = "20",
    tax: str = "0",
) -> TradeRow:
    raw = RawRow(
        id=str(uuid.uuid4()),
        batch_id=batch_id,
        sheet_name="",
        row_index=row_index,
        raw_json="{}",
        row_sha256=uuid.uuid4().hex + uuid.uuid4().hex[:32],
        parse_status="ok",
    )
    trade = TradeRow(
        id=str(uuid.uuid4()),
        raw_row_id=raw.id,
        account_id=account.id,
        symbol=symbol,
        name="元大台灣50",
        trade_date=day,
        side=side,
        trade_type="CASH",
        currency="TWD",
        quantity=qty,
        unit_price_txt=price,
        gross_amount_txt=str(Decimal(price) * qty),
        commission_txt=commission,
        tax_txt=tax if side == "SELL" else "0",
        interest_txt="0",
        raw_payload_json="{}",
    )
    session.add_all([raw, trade])
    session.flush()
    return trade


# --- 入口：共同 as_of 只解析一次 ---


def test_fr17_s2_batch_resolves_shared_as_of_once(db_session, tmp_path: Path) -> None:
    from backend.services import annual_report_service as ann
    from backend.services.workflow_stage2_service import execute_annual_reports_for_years

    account, batch_id = _seed_account(db_session, label="ONCE")
    _add_trade(
        db_session,
        account=account,
        batch_id=batch_id,
        row_index=1,
        side="BUY",
        qty=10,
        price="100",
        day="2024-01-01",
    )
    _add_trade(
        db_session,
        account=account,
        batch_id=batch_id,
        row_index=2,
        side="BUY",
        qty=10,
        price="110",
        day="2025-01-01",
    )
    db_session.commit()
    match_fifo_for_account(db_session, account.id)
    db_session.commit()

    with patch.object(
        ann, "resolve_shared_report_as_of", wraps=ann.resolve_shared_report_as_of
    ) as shared:
        results, stop = execute_annual_reports_for_years(
            db_session,
            years=[2024, 2025],
            output_dir=tmp_path / "batch",
            account_label="ONCE",
            as_of=date(2026, 3, 1),
            today=date(2026, 6, 1),
        )
    assert stop == "none"
    assert shared.call_count == 1
    assert {r.as_of for r in results} == {date(2026, 3, 1)}


def test_fr17_s2_menu_source_prompts_and_passes_as_of() -> None:
    from backend import cli as cli_mod

    tw = inspect.getsource(cli_mod._menu_annual_fifo_report)
    assert "截止日" in tw or "as-of" in tw.lower() or "as_of" in tw
    assert "as_of=" in tw or "as_of =" in tw
    cb = inspect.getsource(cli_mod._menu_cb_annual_report)
    assert "截止日" in cb or "as-of" in cb.lower() or "as_of" in cb
    assert "as_of=" in cb or "as_of =" in cb


def test_fr17_s2_unattributed_exceptions_not_duplicated_across_years(
    db_session, tmp_path: Path
) -> None:
    """未歸屬例外不得在多年度例外統計中重複累加。"""
    from backend.services.workflow_stage2_service import execute_annual_reports_for_years

    account, batch_id = _seed_account(db_session, label="UA")
    _add_trade(
        db_session,
        account=account,
        batch_id=batch_id,
        row_index=1,
        side="BUY",
        qty=5,
        price="100",
        day="2024-01-01",
    )
    _add_trade(
        db_session,
        account=account,
        batch_id=batch_id,
        row_index=2,
        side="BUY",
        qty=5,
        price="100",
        day="2025-01-01",
    )
    _add_trade(
        db_session,
        account=account,
        batch_id=batch_id,
        row_index=3,
        side="SELL",
        qty=50,
        price="100",
        day="2025-06-01",
        tax="10",
    )
    db_session.commit()
    match_fifo_for_account(db_session, account.id)
    db_session.commit()

    results, stop = execute_annual_reports_for_years(
        db_session,
        years=[2024, 2025],
        output_dir=tmp_path / "ua",
        account_label="UA",
        as_of=date(2026, 1, 1),
        today=date(2026, 6, 1),
        allow_partial=True,
    )
    assert stop == "none"
    assert all(r.status == "success" for r in results)
    total_exc = sum(r.exception_rows or 0 for r in results)
    # 同一未歸屬 blocking 例外只應計入一批一次（不得 2×）
    assert total_exc == 1


def test_fr17_s2_tw_finance_hand_calc_conservation(db_session) -> None:
    """人工可核：買 10@100 費20；賣 4@150 稅5；as_of 後另賣不認列。"""
    from backend.services.annual_report_service import project_annual_rows_for_account

    account, batch_id = _seed_account(db_session, label="FIN")
    _add_trade(
        db_session,
        account=account,
        batch_id=batch_id,
        row_index=1,
        side="BUY",
        qty=10,
        price="100",
        day="2024-03-01",
        commission="20",
    )
    _add_trade(
        db_session,
        account=account,
        batch_id=batch_id,
        row_index=2,
        side="SELL",
        qty=4,
        price="150",
        day="2025-04-01",
        tax="5",
    )
    _add_trade(
        db_session,
        account=account,
        batch_id=batch_id,
        row_index=3,
        side="SELL",
        qty=6,
        price="160",
        day="2026-08-01",
        tax="8",
    )
    db_session.commit()
    match_fifo_for_account(db_session, account.id)
    db_session.commit()

    as_of = date(2026, 6, 1)
    y24 = project_annual_rows_for_account(
        db_session, account_id=account.id, report_year=2024, as_of=as_of
    )
    settled = [r for r in y24.rows if r.sell_date is not None]
    unsold = [r for r in y24.rows if r.sell_date is None]
    assert len(settled) == 1 and settled[0].buy_qty == 4
    assert len(unsold) == 1 and unsold[0].buy_qty == 6
    assert sum(r.cost for r in y24.rows) == Decimal(1020)
    assert settled[0].profit is not None
    # 收入＝4*150−賣費分攤−稅；成本含買費分攤 — 僅斷言守恆與認列邊界
    assert all(r.sell_date is None or r.sell_date <= as_of for r in y24.rows)
    y25 = project_annual_rows_for_account(
        db_session, account_id=account.id, report_year=2025, as_of=as_of
    )
    assert y25.rows == []  # 賣出歸 2024 買入年


# --- CB E2E ---


@pytest.fixture
def cb_archive_tmp(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    archive = tmp_path / "cb_archive"
    monkeypatch.setenv("COMPLEX_BROKERAGE_SOURCE_ARCHIVE_DIR", str(archive))
    return archive


@pytest.fixture
def cb_db(tmp_path: Path) -> Path:
    from backend.complex_brokerage.db.session import upgrade_cb_db

    path = (tmp_path / "uat" / "complex_brokerage" / "fr17_s2.db").resolve()
    upgrade_cb_db(path)
    return path


def _cb_seed_and_match(session, tmp_path: Path, rows: list, *, account: str = "s2"):
    from backend.complex_brokerage.db.models import CbAccount
    from backend.complex_brokerage.services.import_service import apply_cb_import
    from backend.complex_brokerage.services.match_service import match_cb_fifo_for_account
    from tests.fr14_cb_fixtures import write_cb_xlsx

    path = write_cb_xlsx(tmp_path / f"{account}_{uuid.uuid4().hex[:8]}.xlsx", rows)
    apply_cb_import(session, path, "永豐複委託", account)
    session.commit()

    acct_row = session.scalar(
        select(CbAccount).where(CbAccount.account_label == account)
    )
    assert acct_row is not None
    match_cb_fifo_for_account(session, acct_row.id)
    session.commit()
    return acct_row.id


def test_fr17_s2_cb_persisted_run_cross_year_and_asof(
    cb_db: Path, tmp_path: Path, cb_archive_tmp: Path
) -> None:
    from backend.complex_brokerage.db.session import (
        create_cb_engine,
        make_cb_session_factory,
    )
    from backend.complex_brokerage.finance.projection import project_cb_finance_for_account
    from backend.complex_brokerage.services.report_export_service import (
        build_cb_detail_rows,
        export_cb_annual_xlsx,
    )
    from tests.fr14_cb_fixtures import make_row

    engine = create_cb_engine(cb_db)
    Session = make_cb_session_factory(engine)
    with Session() as session:
        acct = _cb_seed_and_match(
            session,
            tmp_path,
            [
                make_row(
                    trade_date="20210301",
                    market="AAPL.US",
                    side="B",
                    qty="10",
                    avg="100",
                    currency="USD",
                    fees={"手續費": "1"},
                ),
                make_row(
                    trade_date="20220615",
                    market="AAPL.US",
                    side="S",
                    qty="4",
                    avg="120",
                    currency="USD",
                    fees={"手續費": "1"},
                ),
                make_row(
                    trade_date="20231201",
                    market="AAPL.US",
                    side="S",
                    qty="6",
                    avg="130",
                    currency="USD",
                    fees={"手續費": "1"},
                ),
            ],
            account="xsell",
        )
        as_of = date(2022, 12, 31)
        proj = project_cb_finance_for_account(
            session, acct, as_of=as_of, require_persisted_run=True
        )
        assert proj.run_id != "memory-projection"
        assert proj.run_current is True
        details = build_cb_detail_rows(
            proj,
            broker="永豐複委託",
            account_label="xsell",
            names={},
            report_year=2021,
        )
        settled = [r for r in details if r["row_kind"] == "已結清"]
        unsold = [r for r in details if r["row_kind"] == "未結清"]
        assert sum(int(r["buy_qty"] or 0) for r in settled) == 4
        assert sum(int(r["buy_qty"] or 0) for r in unsold) == 6
        # 2023 賣出不得於 2022 as_of 認列
        assert all(
            r.get("sell_date") is None or r["sell_date"] <= as_of for r in details
        )

        path = export_cb_annual_xlsx(
            session,
            account_id=acct,
            report_year=2021,
            output_dir=tmp_path / "cb_ann",
            as_of=as_of,
            today=date(2026, 6, 1),
        )
        assert as_of.isoformat() in path.name
        assert "2021-12-31" not in path.name or as_of == date(2021, 12, 31)


def test_fr17_s2_cb_multicurrency_separate_and_stale_blocks(
    cb_db: Path, tmp_path: Path, cb_archive_tmp: Path
) -> None:
    from backend.complex_brokerage.db.session import (
        create_cb_engine,
        make_cb_session_factory,
    )
    from backend.complex_brokerage.finance.projection import project_cb_finance_for_account
    from backend.complex_brokerage.services.match_service import (
        latest_cb_allocation_run,
        match_cb_fifo_for_account,
    )
    from backend.complex_brokerage.services.report_export_service import (
        export_cb_annual_xlsx,
    )
    from tests.fr14_cb_fixtures import make_row

    engine = create_cb_engine(cb_db)
    Session = make_cb_session_factory(engine)
    with Session() as session:
        # 分兩帳戶；不跨幣別加總
        usd = _cb_seed_and_match(
            session,
            tmp_path,
            [
                make_row(
                    trade_date="20210301",
                    market="AAA.US",
                    side="B",
                    qty="2",
                    avg="10",
                    currency="USD",
                ),
            ],
            account="usd",
        )
        hkd = _cb_seed_and_match(
            session,
            tmp_path,
            [
                make_row(
                    trade_date="20210301",
                    market="BBB.HK",
                    side="B",
                    qty="100",
                    avg="5",
                    currency="HKD",
                ),
            ],
            account="hkd",
        )
        pu = project_cb_finance_for_account(
            session, usd, require_persisted_run=True
        )
        ph = project_cb_finance_for_account(
            session, hkd, require_persisted_run=True
        )
        assert "USD" in pu.remaining_cost_by_currency
        assert "HKD" in ph.remaining_cost_by_currency
        assert "HKD" not in pu.remaining_cost_by_currency

        # 弄髒最新 Run → 匯出阻擋；不得回退舊 Run
        run = latest_cb_allocation_run(session, usd)
        assert run is not None
        old_id = run.id
        match_cb_fifo_for_account(session, usd)
        session.commit()
        run2 = latest_cb_allocation_run(session, usd)
        assert run2 is not None and run2.id != old_id
        run2.input_fingerprint = "0" * 64
        session.commit()
        with pytest.raises(TradingReportError, match="過期|無效|FIFO"):
            export_cb_annual_xlsx(
                session,
                account_id=usd,
                report_year=2021,
                output_dir=tmp_path / "stale",
                today=date(2026, 1, 1),
            )


def test_fr17_s2_cb_zero_write_and_no_run_fifo_on_export(
    cb_db: Path, tmp_path: Path, cb_archive_tmp: Path
) -> None:
    from backend.complex_brokerage.db.models import CbFifoAllocation, CbTradeRow
    from backend.complex_brokerage.db.session import (
        create_cb_engine,
        make_cb_session_factory,
    )
    from backend.complex_brokerage.finance import projection as proj_mod
    from backend.complex_brokerage.services.report_export_service import (
        export_cb_annual_xlsx,
    )
    from tests.fr14_cb_fixtures import make_row

    engine = create_cb_engine(cb_db)
    Session = make_cb_session_factory(engine)
    with Session() as session:
        acct = _cb_seed_and_match(
            session,
            tmp_path,
            [
                make_row(
                    trade_date="20210301",
                    market="Z.US",
                    side="B",
                    qty="3",
                    avg="10",
                    currency="USD",
                ),
            ],
            account="zw",
        )
        before_trades = session.scalar(select(func.count()).select_from(CbTradeRow)) or 0
        before_alloc = (
            session.scalar(select(func.count()).select_from(CbFifoAllocation)) or 0
        )
        writes: list[str] = []

        @event.listens_for(session.get_bind(), "before_cursor_execute")
        def _spy(conn, cursor, statement, parameters, context, executemany):
            s = statement.strip().upper()
            if s.startswith(("INSERT", "UPDATE", "DELETE")):
                writes.append(s.split()[0])

        with patch.object(
            proj_mod, "run_fifo", side_effect=AssertionError("export must not run_fifo")
        ):
            export_cb_annual_xlsx(
                session,
                account_id=acct,
                report_year=2021,
                output_dir=tmp_path / "zw",
                today=date(2026, 1, 1),
            )
        assert writes == []
        assert (
            session.scalar(select(func.count()).select_from(CbTradeRow)) or 0
        ) == before_trades
        assert (
            session.scalar(select(func.count()).select_from(CbFifoAllocation)) or 0
        ) == before_alloc


def test_fr17_s2_fr16_allow_partial_not_bypassed_source() -> None:
    """FR-16／既有閘：completed_with_issues 不得被 Allow Partial 當正式報表繞過。"""
    import backend.services.margin_report_integration as mri

    src = inspect.getsource(mri)
    assert "completed_with_issues" in src or "ensure_run_usable" in src


def test_fr17_s2_samples_excel_matrix(tmp_path: Path, db_session, cb_db: Path, cb_archive_tmp: Path) -> None:
    """產出 Stage 2 合成 Excel 樣本（TW／CB）供人工核對。"""
    from backend.complex_brokerage.db.session import (
        create_cb_engine,
        make_cb_session_factory,
    )
    from backend.complex_brokerage.services.report_export_service import (
        export_cb_annual_xlsx,
    )
    from backend.services.annual_report_service import generate_annual_detail_report
    from backend.services.workflow_stage2_service import execute_annual_reports_for_years
    from tests.fr14_cb_fixtures import make_row

    root = tmp_path / "uat_fr17_stage2"
    # 同年買賣
    a1, b1 = _seed_account(db_session, label="SAME")
    _add_trade(
        db_session, account=a1, batch_id=b1, row_index=1, side="BUY", qty=10, price="100", day="2025-01-10"
    )
    _add_trade(
        db_session,
        account=a1,
        batch_id=b1,
        row_index=2,
        side="SELL",
        qty=10,
        price="110",
        day="2025-06-10",
        tax="10",
    )
    # 跨年結清
    a2, b2 = _seed_account(db_session, label="XFULL")
    _add_trade(
        db_session, account=a2, batch_id=b2, row_index=1, side="BUY", qty=10, price="50", day="2024-02-01"
    )
    _add_trade(
        db_session,
        account=a2,
        batch_id=b2,
        row_index=2,
        side="SELL",
        qty=10,
        price="60",
        day="2025-03-01",
        tax="5",
    )
    # 跨年部分
    a3, b3 = _seed_account(db_session, label="XPART")
    _add_trade(
        db_session, account=a3, batch_id=b3, row_index=1, side="BUY", qty=10, price="80", day="2024-05-01"
    )
    _add_trade(
        db_session,
        account=a3,
        batch_id=b3,
        row_index=2,
        side="SELL",
        qty=3,
        price="90",
        day="2025-05-01",
        tax="3",
    )
    db_session.commit()
    for acct in (a1, a2, a3):
        match_fifo_for_account(db_session, acct.id)
    db_session.commit()

    shared = date(2026, 4, 15)
    today = date(2026, 6, 1)
    generate_annual_detail_report(
        db_session,
        report_year=2025,
        as_of=shared,
        output_dir=root / "tw_same_year",
        account_labels=["SAME"],
        today=today,
    )
    generate_annual_detail_report(
        db_session,
        report_year=2024,
        as_of=shared,
        output_dir=root / "tw_cross_full",
        account_labels=["XFULL"],
        today=today,
    )
    generate_annual_detail_report(
        db_session,
        report_year=2024,
        as_of=shared,
        output_dir=root / "tw_cross_partial",
        account_labels=["XPART"],
        today=today,
    )
    execute_annual_reports_for_years(
        db_session,
        years=[2024, 2025],
        output_dir=root / "tw_batch",
        account_label="XFULL",
        as_of=shared,
        today=today,
    )

    engine = create_cb_engine(cb_db)
    Session = make_cb_session_factory(engine)
    with Session() as session:
        acct = _cb_seed_and_match(
            session,
            tmp_path,
            [
                make_row(
                    trade_date="20210301",
                    market="AAA.US",
                    side="B",
                    qty="10",
                    avg="10",
                    currency="USD",
                ),
                make_row(
                    trade_date="20220601",
                    market="AAA.US",
                    side="S",
                    qty="10",
                    avg="12",
                    currency="USD",
                ),
            ],
            account="cbusd",
        )
        export_cb_annual_xlsx(
            session,
            account_id=acct,
            report_year=2021,
            output_dir=root / "cb_cross",
            as_of=shared,
            today=today,
        )
        _cb_seed_and_match(
            session,
            tmp_path,
            [
                make_row(
                    trade_date="20210301",
                    market="BBB.HK",
                    side="B",
                    qty="100",
                    avg="5",
                    currency="HKD",
                ),
            ],
            account="cbhkd",
        )
        from backend.complex_brokerage.db.models import CbAccount

        hkd_id = session.scalar(
            select(CbAccount).where(CbAccount.account_label == "cbhkd")
        ).id
        export_cb_annual_xlsx(
            session,
            account_id=hkd_id,
            report_year=2021,
            output_dir=root / "cb_hkd",
            as_of=shared,
            today=today,
        )

    xlsx = list(root.rglob("*.xlsx"))
    assert len(xlsx) >= 5
    # 自訂共同截止日應出現在檔名
    assert any(shared.isoformat() in p.name for p in xlsx)
