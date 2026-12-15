"""FR-17 Stage 1：共同截止日跨年投影（TW／CB；合成測資）。

SOURCE: SYNTHETIC_CONTRACT
Formal TW／CB DB：NOT TOUCHED
Stage ID: fr17_stage1_cross_year_projection
"""

from __future__ import annotations

import inspect
import uuid
from datetime import date
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

import pytest
from openpyxl import load_workbook
from sqlalchemy import event, func, select

from backend.db.models import (
    Account,
    AllocationRun,
    Broker,
    FifoAllocation,
    ImportBatch,
    RawRow,
    ReconciliationIssueRow,
    TradeRow,
)
from backend.db.session import init_db, make_session_factory
from backend.domain.exceptions import TradingReportError
from backend.services.allocation_service import match_fifo_for_account


@pytest.fixture
def db_session(tmp_path: Path):
    db = tmp_path / "fr17_tw.db"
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
        filename="fr17.xls",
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
    gross = str(Decimal(price) * qty)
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
        gross_amount_txt=gross,
        commission_txt=commission,
        tax_txt=tax if side == "SELL" else "0",
        interest_txt="0",
        raw_payload_json="{}",
    )
    session.add_all([raw, trade])
    session.flush()
    return trade


def _counts(session) -> dict[str, int]:
    return {
        "trades": session.scalar(select(func.count()).select_from(TradeRow)) or 0,
        "runs": session.scalar(select(func.count()).select_from(AllocationRun)) or 0,
        "allocs": session.scalar(select(func.count()).select_from(FifoAllocation)) or 0,
        "issues": session.scalar(select(func.count()).select_from(ReconciliationIssueRow))
        or 0,
    }


# --- FR17-ASOF ---


def test_fr17_asof_shared_default_and_rejects_future() -> None:
    from backend.services.annual_report_service import (
        resolve_annual_as_of,
        resolve_shared_report_as_of,
    )

    today = date(2026, 6, 15)
    assert resolve_shared_report_as_of(None, today=today) == today
    assert resolve_shared_report_as_of(date(2026, 1, 1), today=today) == date(2026, 1, 1)
    # 跨年 as_of 允許（不再綁買入年年底）
    assert resolve_annual_as_of(2024, date(2026, 3, 1), today=today) == date(2026, 3, 1)
    assert resolve_annual_as_of(2024, None, today=today) == today
    with pytest.raises(TradingReportError, match="未來截止日"):
        resolve_shared_report_as_of(date(2026, 6, 16), today=today)
    with pytest.raises(TradingReportError, match="未來報表年度"):
        resolve_annual_as_of(2027, None, today=today)


def test_fr17_asof_batch_years_share_same_cutoff(db_session, tmp_path: Path) -> None:
    from backend.services.workflow_stage2_service import execute_annual_reports_for_years

    account, batch_id = _seed_account(db_session, label="BATCH")
    _add_trade(
        db_session,
        account=account,
        batch_id=batch_id,
        row_index=1,
        side="BUY",
        qty=10,
        price="100",
        day="2024-03-01",
    )
    _add_trade(
        db_session,
        account=account,
        batch_id=batch_id,
        row_index=2,
        side="BUY",
        qty=10,
        price="110",
        day="2025-04-01",
    )
    db_session.commit()
    match_fifo_for_account(db_session, account.id)
    db_session.commit()

    shared = date(2026, 5, 1)
    results, stop = execute_annual_reports_for_years(
        db_session,
        years=[2024, 2025],
        output_dir=tmp_path / "batch",
        account_label="BATCH",
        as_of=shared,
        today=date(2026, 6, 1),
    )
    assert stop == "none"
    assert len(results) == 2
    assert {r.as_of for r in results} == {shared}
    for r in results:
        assert r.status == "success"
        assert r.as_of == shared
        assert shared.isoformat() in r.output_path.name


# --- FR17-XSELL ---


def test_fr17_xsell_full_cross_year_settled_under_shared_asof(db_session) -> None:
    from backend.services.annual_report_service import project_annual_rows_for_account

    account, batch_id = _seed_account(db_session, label="XFULL")
    _add_trade(
        db_session,
        account=account,
        batch_id=batch_id,
        row_index=1,
        side="BUY",
        qty=10,
        price="100",
        day="2024-06-01",
    )
    _add_trade(
        db_session,
        account=account,
        batch_id=batch_id,
        row_index=2,
        side="SELL",
        qty=10,
        price="120",
        day="2025-08-01",
        tax="30",
    )
    db_session.commit()
    match_fifo_for_account(db_session, account.id)
    db_session.commit()

    as_of = date(2026, 1, 15)
    # 舊契約若用 2024-12-31 會把跨年賣出裁掉；FR-17 共同 as_of 應視為已結清
    y2024 = project_annual_rows_for_account(
        db_session,
        account_id=account.id,
        report_year=2024,
        as_of=as_of,
    )
    assert len(y2024.rows) == 1
    assert y2024.rows[0].sell_date == date(2025, 8, 1)
    assert y2024.rows[0].profit is not None
    assert y2024.lines[0].settled is True

    y2025 = project_annual_rows_for_account(
        db_session,
        account_id=account.id,
        report_year=2025,
        as_of=as_of,
    )
    assert y2025.rows == []  # 賣出歸原買入年，不重複


def test_fr17_xsell_partial_and_post_asof_not_recognized(db_session) -> None:
    from backend.services.annual_report_service import project_annual_rows_for_account

    account, batch_id = _seed_account(db_session, label="XPART")
    _add_trade(
        db_session,
        account=account,
        batch_id=batch_id,
        row_index=1,
        side="BUY",
        qty=10,
        price="100",
        day="2024-01-10",
    )
    _add_trade(
        db_session,
        account=account,
        batch_id=batch_id,
        row_index=2,
        side="SELL",
        qty=4,
        price="110",
        day="2025-02-01",
        tax="10",
    )
    _add_trade(
        db_session,
        account=account,
        batch_id=batch_id,
        row_index=3,
        side="SELL",
        qty=6,
        price="130",
        day="2026-07-01",
        tax="20",
    )
    db_session.commit()
    match_fifo_for_account(db_session, account.id)
    db_session.commit()

    as_of = date(2026, 6, 1)  # 第二筆賣出在截止日後
    proj = project_annual_rows_for_account(
        db_session,
        account_id=account.id,
        report_year=2024,
        as_of=as_of,
    )
    assert len(proj.rows) == 2  # 已結清 4 + 未結清 6
    settled = [r for r in proj.rows if r.sell_date is not None]
    unsold = [r for r in proj.rows if r.sell_date is None]
    assert len(settled) == 1 and settled[0].buy_qty == 4
    assert settled[0].sell_date == date(2025, 2, 1)
    assert len(unsold) == 1 and unsold[0].buy_qty == 6
    # 截止日後賣出不得提前認列
    assert all(
        r.sell_date is None or r.sell_date <= as_of for r in proj.rows
    )


# --- FR17-INV ---


def test_fr17_inv_remaining_cost_qty_conservation(db_session) -> None:
    from backend.services.annual_report_service import project_annual_rows_for_account

    account, batch_id = _seed_account(db_session, label="INV")
    _add_trade(
        db_session,
        account=account,
        batch_id=batch_id,
        row_index=1,
        side="BUY",
        qty=10,
        price="100",
        day="2024-05-01",
        commission="20",
    )
    _add_trade(
        db_session,
        account=account,
        batch_id=batch_id,
        row_index=2,
        side="SELL",
        qty=3,
        price="150",
        day="2025-09-01",
        tax="5",
    )
    db_session.commit()
    match_fifo_for_account(db_session, account.id)
    db_session.commit()

    as_of = date(2026, 3, 1)
    proj = project_annual_rows_for_account(
        db_session,
        account_id=account.id,
        report_year=2024,
        as_of=as_of,
    )
    buy_qty = sum(r.buy_qty for r in proj.rows)
    sell_qty = sum(r.sell_qty or 0 for r in proj.rows)
    assert buy_qty == 10
    assert sell_qty == 3
    costs = [r.cost for r in proj.rows]
    assert sum(costs) == sum(costs)  # 守恆：各片段成本加總＝買入總成本（含費一次）
    assert sum(costs) == Decimal(1020)  # 10*100 + 20


# --- FR17-GATE ---


def test_fr17_gate_blocking_before_year_filter_not_hidden(db_session) -> None:
    from backend.services.annual_report_service import project_annual_rows_for_account

    account, batch_id = _seed_account(db_session, label="GATE")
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
    sell = _add_trade(
        db_session,
        account=account,
        batch_id=batch_id,
        row_index=2,
        side="SELL",
        qty=10,
        price="100",
        day="2024-02-01",
        tax="10",
    )
    db_session.commit()
    match_fifo_for_account(db_session, account.id)
    db_session.commit()

    as_of = date(2026, 1, 1)
    with pytest.raises(TradingReportError, match="blocking|未配對|INSUFFICIENT"):
        project_annual_rows_for_account(
            db_session,
            account_id=account.id,
            report_year=2025,  # 無 2025 買入；不得因年篩隱藏 blocking
            as_of=as_of,
        )

    draft = project_annual_rows_for_account(
        db_session,
        account_id=account.id,
        report_year=2025,
        as_of=as_of,
        allow_partial=True,
    )
    assert draft.draft is True
    assert draft.exception_rows
    assert any(e.unattributed for e in draft.exception_rows)
    assert any("未歸屬" in e.message_zh for e in draft.exception_rows)
    _ = sell


def test_fr17_gate_stale_run_blocks(db_session) -> None:
    from backend.services.annual_report_service import project_annual_rows_for_account

    account, batch_id = _seed_account(db_session, label="STALE")
    _add_trade(
        db_session,
        account=account,
        batch_id=batch_id,
        row_index=1,
        side="BUY",
        qty=1,
        price="10",
        day="2024-01-01",
    )
    db_session.commit()
    match_fifo_for_account(db_session, account.id)
    db_session.commit()
    _add_trade(
        db_session,
        account=account,
        batch_id=batch_id,
        row_index=2,
        side="BUY",
        qty=1,
        price="11",
        day="2024-02-01",
    )
    db_session.commit()
    with pytest.raises(TradingReportError, match="過期|fingerprint|重新"):
        project_annual_rows_for_account(
            db_session,
            account_id=account.id,
            report_year=2024,
            as_of=date(2026, 1, 1),
        )


# --- FR17-SIDE ---


def test_fr17_side_tw_zero_db_writes(db_session, tmp_path: Path) -> None:
    from backend.services.annual_report_service import generate_annual_detail_report

    account, batch_id = _seed_account(db_session, label="SIDE")
    _add_trade(
        db_session,
        account=account,
        batch_id=batch_id,
        row_index=1,
        side="BUY",
        qty=2,
        price="50",
        day="2024-01-01",
    )
    db_session.commit()
    match_fifo_for_account(db_session, account.id)
    db_session.commit()
    before = _counts(db_session)

    writes: list[str] = []

    @event.listens_for(db_session.get_bind(), "before_cursor_execute")
    def _spy(conn, cursor, statement, parameters, context, executemany):
        s = statement.strip().upper()
        if s.startswith(("INSERT", "UPDATE", "DELETE")):
            writes.append(s.split()[0])

    generate_annual_detail_report(
        db_session,
        report_year=2024,
        as_of=date(2026, 1, 1),
        output_dir=tmp_path / "side",
        account_labels=["SIDE"],
        today=date(2026, 6, 1),
    )
    assert writes == []
    assert _counts(db_session) == before


# --- FR17-CB ---


@pytest.fixture
def cb_archive_tmp(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    archive = tmp_path / "cb_archive"
    monkeypatch.setenv("COMPLEX_BROKERAGE_SOURCE_ARCHIVE_DIR", str(archive))
    return archive


@pytest.fixture
def cb_db(tmp_path: Path) -> Path:
    from backend.complex_brokerage.db.session import upgrade_cb_db

    path = (tmp_path / "uat" / "complex_brokerage" / "fr17_cb.db").resolve()
    upgrade_cb_db(path)
    return path


def test_fr17_cb_shared_asof_not_year_end(
    cb_db: Path, tmp_path: Path, cb_archive_tmp: Path
) -> None:
    from backend.complex_brokerage.db.session import (
        create_cb_engine,
        make_cb_session_factory,
    )
    from backend.complex_brokerage.services.import_service import apply_cb_import
    from backend.complex_brokerage.services.match_service import match_cb_fifo_for_account
    from backend.complex_brokerage.services.report_export_service import (
        export_cb_annual_xlsx,
    )
    from tests.fr14_cb_fixtures import make_row, write_cb_xlsx

    engine = create_cb_engine(cb_db)
    Session = make_cb_session_factory(engine)
    with Session() as session:
        rows = [
            make_row(
                trade_date="20210301",
                market="Z.US",
                side="B",
                qty="10",
                avg="10",
                currency="USD",
            ),
            make_row(
                trade_date="20220601",
                market="Z.US",
                side="S",
                qty="10",
                avg="12",
                currency="USD",
            ),
        ]
        path = write_cb_xlsx(tmp_path / "fr17_cb.xlsx", rows)
        apply_cb_import(session, path, "永豐複委託", "fr17")
        session.commit()
        from backend.complex_brokerage.db.models import CbTradeRow

        acct = session.scalars(select(CbTradeRow)).first().account_id
        match_cb_fifo_for_account(session, acct)
        session.commit()

        out = export_cb_annual_xlsx(
            session,
            account_id=acct,
            report_year=2021,
            output_dir=tmp_path / "cb_out",
            today=date(2026, 6, 15),
        )
        # 預設共同 as_of＝today，檔名不得為 2021-12-31
        assert "2021-12-31" not in out.name
        assert "2026-06-15" in out.name
        wb = load_workbook(out)
        detail = wb[wb.sheetnames[0]]
        # 2021 買入、2022 賣出 → 在買入年報表應已結清（有賣出日）
        assert detail.max_row >= 2
        headers = [
            detail.cell(1, c).value for c in range(1, (detail.max_column or 1) + 1)
        ]
        sell_col = headers.index("賣出日期") + 1
        sell_dates = [
            detail.cell(r, sell_col).value
            for r in range(2, (detail.max_row or 1) + 1)
        ]
        assert any(sell_dates)


def test_fr17_cb_require_persisted_run_no_memory_fifo(
    cb_db: Path, tmp_path: Path, cb_archive_tmp: Path
) -> None:
    from backend.complex_brokerage.db.models import CbTradeRow
    from backend.complex_brokerage.db.session import (
        create_cb_engine,
        make_cb_session_factory,
    )
    from backend.complex_brokerage.finance import projection as proj_mod
    from backend.complex_brokerage.services.import_service import apply_cb_import
    from backend.complex_brokerage.services.report_export_service import (
        export_cb_annual_xlsx,
    )
    from tests.fr14_cb_fixtures import make_row, write_cb_xlsx

    engine = create_cb_engine(cb_db)
    Session = make_cb_session_factory(engine)
    with Session() as session:
        path = write_cb_xlsx(
            tmp_path / "fr17_norun.xlsx",
            [
                make_row(
                    trade_date="20210301",
                    market="Z.US",
                    side="B",
                    qty="2",
                    avg="10",
                    currency="USD",
                ),
            ],
        )
        apply_cb_import(session, path, "永豐複委託", "norun")
        session.commit()
        acct = session.scalars(select(CbTradeRow)).one().account_id

        with (
            patch.object(proj_mod, "run_fifo", side_effect=AssertionError("no mem fifo")),
            pytest.raises(TradingReportError, match="FIFO|Run|配對|執行"),
        ):
            export_cb_annual_xlsx(
                session,
                account_id=acct,
                report_year=2021,
                output_dir=tmp_path / "cb_norun",
                today=date(2026, 1, 1),
            )


def test_fr17_cb_export_source_forbids_run_fifo() -> None:
    import backend.complex_brokerage.services.report_export_service as exp
    from backend.complex_brokerage.finance import projection as proj_mod

    exp_src = inspect.getsource(exp.export_cb_annual_xlsx)
    assert "run_fifo" not in exp_src
    assert "require_persisted_run" in inspect.getsource(proj_mod.project_cb_finance_for_account)
    # 報表路徑必須要求持久化 Run
    assert "require_persisted_run=True" in exp_src or "require_persisted_run = True" in exp_src


def test_fr17_ann_source_no_fifo_engine() -> None:
    import backend.services.annual_report_service as mod

    src = inspect.getsource(mod)
    assert "run_fifo(" not in src
    assert "match_fifo_for_account(" not in src
