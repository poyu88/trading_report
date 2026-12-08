"""FR-14 Stage 3：複委託 FIFO adapter（重用 run_fifo；合成 disposable DB）。

SOURCE: SYNTHETIC_CONTRACT
Formal TW／CB DB：NOT TOUCHED／NOT MIGRATED
不實作八費財務投影／尾差／Excel／完整 CLI。
"""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import func, inspect, select

from backend.complex_brokerage.db.models import (
    CbAllocationRun,
    CbFifoAllocation,
    CbTradeRow,
)
from backend.complex_brokerage.db.session import (
    create_cb_engine,
    make_cb_session_factory,
    upgrade_cb_db,
)
from backend.complex_brokerage.services.import_service import apply_cb_import
from backend.complex_brokerage.services.match_service import (
    cb_allocation_run_is_current,
    cb_quantity_conservation,
    cb_row_to_match_input,
    latest_cb_allocation_run,
    load_cb_match_inputs,
    match_cb_fifo_for_account,
)
from backend.config import ALGORITHM_VERSION
from backend.db.session import init_db as init_tw_db
from backend.domain.exceptions import TradingReportError
from backend.services.fifo_matcher import MATCH_TYPE_SAME_DAY, MATCH_TYPE_STANDARD, run_fifo
from tests.fr14_cb_fixtures import make_row, write_cb_xlsx

pytestmark = pytest.mark.usefixtures("cb_archive_tmp")


@pytest.fixture
def cb_archive_tmp(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    archive = tmp_path / "cb_archive"
    monkeypatch.setenv("COMPLEX_BROKERAGE_SOURCE_ARCHIVE_DIR", str(archive))
    return archive


@pytest.fixture
def cb_db(tmp_path: Path) -> Path:
    db_path = (tmp_path / "uat" / "complex_brokerage" / "stage3_fifo.db").resolve()
    upgrade_cb_db(db_path)
    return db_path


def _seed_xlsx(session, tmp_path: Path, rows: list, *, broker: str = "永豐複委託", account: str = "main"):
    import uuid

    path = write_cb_xlsx(tmp_path / f"seed_{account}_{uuid.uuid4().hex[:8]}.xlsx", rows)
    result = apply_cb_import(session, path, broker, account)
    session.commit()
    return result


def test_cb_alembic_creates_allocation_tables(cb_db: Path) -> None:
    engine = create_cb_engine(cb_db)
    names = set(inspect(engine).get_table_names())
    assert {
        "allocation_runs",
        "fifo_allocations",
        "reconciliation_issues",
        "cb_trades",
    } <= names
    assert "trades" not in names  # 台股表不在 CB DB


def test_adapter_maps_cb_trade_to_match_input_and_reuses_run_fifo(cb_db: Path, tmp_path: Path) -> None:
    engine = create_cb_engine(cb_db)
    Session = make_cb_session_factory(engine)
    with Session() as session:
        _seed_xlsx(
            session,
            tmp_path,
            [
                make_row(trade_date="20210301", market="AAA.US", side="B", qty="100", avg="10", currency="USD"),
                make_row(trade_date="20210302", market="AAA.US", side="S", qty="40", avg="12", currency="USD"),
            ],
        )
        trade = session.scalars(select(CbTradeRow).where(CbTradeRow.side == "BUY")).one()
        inp = cb_row_to_match_input(trade)
        assert inp.trade_type == "CASH"
        assert inp.symbol == "AAA.US"
        assert inp.currency == "USD"
        assert inp.source_order == trade.source_order
        assert inp.unit_price == Decimal(10)
        # 直接重用純函式（adapter 不得另建演算法）
        result = run_fifo("probe", [inp], [])
        assert result.allocations == []
        assert result.unsold[0].available == 100


def test_full_and_partial_match_with_remainder(cb_db: Path, tmp_path: Path) -> None:
    engine = create_cb_engine(cb_db)
    Session = make_cb_session_factory(engine)
    with Session() as session:
        _seed_xlsx(
            session,
            tmp_path,
            [
                make_row(trade_date="20210101", market="X.US", side="B", qty="100", avg="10", currency="USD"),
                make_row(trade_date="20210102", market="X.US", side="S", qty="30", avg="11", currency="USD"),
                make_row(trade_date="20210103", market="X.US", side="S", qty="70", avg="12", currency="USD"),
            ],
        )
        acct = session.scalars(select(CbTradeRow)).first().account_id
        run, result = match_cb_fifo_for_account(session, acct)
        session.commit()
        assert run.algorithm_version == ALGORITHM_VERSION
        assert run.account_id == acct
        assert result.blocking is False
        assert sum(a.quantity for a in result.allocations) == 100
        assert all(a.match_type == MATCH_TYPE_STANDARD for a in result.allocations)
        # 全數賣完 → unsold 空
        assert result.unsold == []
        cons = cb_quantity_conservation(
            list(session.scalars(select(CbTradeRow).where(CbTradeRow.account_id == acct))),
            list(session.scalars(select(CbFifoAllocation).where(CbFifoAllocation.run_id == run.id))),
        )
        assert cons["ok"] is True


def test_cross_year_and_same_day_two_pass(cb_db: Path, tmp_path: Path) -> None:
    engine = create_cb_engine(cb_db)
    Session = make_cb_session_factory(engine)
    with Session() as session:
        _seed_xlsx(
            session,
            tmp_path,
            [
                # 跨年 STANDARD
                make_row(trade_date="20201231", market="Y.US", side="B", qty="50", avg="5", currency="USD"),
                make_row(trade_date="20210101", market="Y.US", side="S", qty="50", avg="6", currency="USD"),
                # 同日 Two-Pass（庫存已清空）：Pass1 無法用開盤前庫存；Pass2 SAME_DAY
                make_row(trade_date="20210601", market="Y.US", side="S", qty="15", avg="7", currency="USD"),
                make_row(trade_date="20210601", market="Y.US", side="B", qty="15", avg="6.5", currency="USD"),
            ],
        )
        acct = session.scalars(select(CbTradeRow)).first().account_id
        run, result = match_cb_fifo_for_account(session, acct)
        session.commit()
        assert any(a.match_type == MATCH_TYPE_STANDARD for a in result.allocations)
        # 同日賣出應可由 Pass2 SAME_DAY 補沖
        assert any(a.match_type == MATCH_TYPE_SAME_DAY for a in result.allocations)
        assert result.blocking is False
        n_alloc = session.scalar(
            select(func.count()).select_from(CbFifoAllocation).where(CbFifoAllocation.run_id == run.id)
        )
        assert int(n_alloc) >= 2


def test_multi_account_symbol_currency_isolation(cb_db: Path, tmp_path: Path) -> None:
    engine = create_cb_engine(cb_db)
    Session = make_cb_session_factory(engine)
    with Session() as session:
        _seed_xlsx(
            session,
            tmp_path,
            [
                make_row(trade_date="20210301", market="Z.US", side="B", qty="100", avg="1", currency="USD"),
                make_row(trade_date="20210302", market="Z.US", side="S", qty="100", avg="2", currency="USD"),
            ],
            account="a1",
        )
        _seed_xlsx(
            session,
            tmp_path,
            [
                make_row(trade_date="20210301", market="Z.US", side="B", qty="50", avg="1", currency="HKD"),
            ],
            account="a2",
        )
        trades = list(session.scalars(select(CbTradeRow)))
        a1 = next(t.account_id for t in trades if t.currency == "USD")
        a2 = next(t.account_id for t in trades if t.currency == "HKD")
        run1, r1 = match_cb_fifo_for_account(session, a1)
        run2, r2 = match_cb_fifo_for_account(session, a2)
        session.commit()
        assert run1.id != run2.id
        assert sum(a.quantity for a in r1.allocations) == 100
        assert r2.allocations == []
        assert r2.unsold and r2.unsold[0].available == 50
        # 帳戶 a2 不得消耗 a1 的 BUY
        a2_buy_ids = {t.id for t in trades if t.account_id == a2 and t.side == "BUY"}
        for a in r1.allocations:
            assert a.buy_trade_id not in a2_buy_ids


def test_insufficient_buys_blocking_issue(cb_db: Path, tmp_path: Path) -> None:
    engine = create_cb_engine(cb_db)
    Session = make_cb_session_factory(engine)
    with Session() as session:
        _seed_xlsx(
            session,
            tmp_path,
            [make_row(trade_date="20210301", market="S.US", side="S", qty="10", avg="1", currency="USD")],
        )
        acct = session.scalars(select(CbTradeRow)).first().account_id
        run, result = match_cb_fifo_for_account(session, acct)
        session.commit()
        assert result.blocking is True
        assert any(i.issue_code == "INSUFFICIENT_PRIOR_BUYS" for i in result.issues)
        assert run.status == "completed_with_issues"


def test_allocation_persist_idempotent_fingerprint_and_validity(
    cb_db: Path, tmp_path: Path
) -> None:
    engine = create_cb_engine(cb_db)
    Session = make_cb_session_factory(engine)
    with Session() as session:
        _seed_xlsx(
            session,
            tmp_path,
            [
                make_row(trade_date="20210301", market="P.US", side="B", qty="20", avg="3", currency="USD"),
                make_row(trade_date="20210302", market="P.US", side="S", qty="5", avg="4", currency="USD"),
            ],
        )
        acct = session.scalars(select(CbTradeRow)).first().account_id
        run1, r1 = match_cb_fifo_for_account(session, acct)
        session.commit()
        assert cb_allocation_run_is_current(session, acct, run1) is True
        run2, r2 = match_cb_fifo_for_account(session, acct)
        session.commit()
        # 舊 run 不覆寫；同指紋可重現業務結果
        assert run1.id != run2.id
        assert run1.input_fingerprint == run2.input_fingerprint
        assert sum(a.quantity for a in r1.allocations) == sum(a.quantity for a in r2.allocations)
        assert latest_cb_allocation_run(session, acct).id == run2.id
        n_runs = session.scalar(select(func.count()).select_from(CbAllocationRun))
        assert int(n_runs) == 2


def test_fee_only_change_does_not_invalidate_run(cb_db: Path, tmp_path: Path) -> None:
    engine = create_cb_engine(cb_db)
    Session = make_cb_session_factory(engine)
    with Session() as session:
        _seed_xlsx(
            session,
            tmp_path,
            [
                make_row(
                    trade_date="20210301",
                    market="F.US",
                    side="B",
                    qty="10",
                    avg="2",
                    currency="USD",
                    fees={"手續費": "1"},
                ),
            ],
        )
        trade = session.scalars(select(CbTradeRow)).one()
        acct = trade.account_id
        run, _ = match_cb_fifo_for_account(session, acct)
        session.commit()
        fp_before = run.input_fingerprint
        trade.commission_txt = "99.99"
        trade.stamp_duty_txt = "7"
        session.commit()
        assert cb_allocation_run_is_current(session, acct, run) is True
        inputs = load_cb_match_inputs(session, acct)
        from backend.services.fifo_matcher import input_fingerprint

        assert input_fingerprint(inputs, []) == fp_before


def test_match_input_change_invalidates_run(cb_db: Path, tmp_path: Path) -> None:
    engine = create_cb_engine(cb_db)
    Session = make_cb_session_factory(engine)
    with Session() as session:
        _seed_xlsx(
            session,
            tmp_path,
            [make_row(trade_date="20210301", market="Q.US", side="B", qty="10", avg="2", currency="USD")],
        )
        trade = session.scalars(select(CbTradeRow)).one()
        acct = trade.account_id
        run, _ = match_cb_fifo_for_account(session, acct)
        session.commit()
        trade.quantity = 11
        session.commit()
        assert cb_allocation_run_is_current(session, acct, run) is False


def test_match_rejects_tw_session_bind(tmp_path: Path, cb_archive_tmp: Path) -> None:
    tw_path = (tmp_path / "uat" / "tw_fifo_bind" / "schema.db").resolve()
    tw_engine = init_tw_db(tw_path)
    from sqlalchemy.orm import sessionmaker

    TwSession = sessionmaker(bind=tw_engine, autoflush=False, autocommit=False, future=True)
    with TwSession() as session, pytest.raises(TradingReportError):
        match_cb_fifo_for_account(session, "any-account")


def test_private_sinopac_sample_fifo_gate(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """私人樣本配對：缺檔 skip；有檔則隔離 DB 配對並如實保留例外。"""
    from tests.private_fixtures import (
        PRIVATE_FIXTURE_UNAVAILABLE,
        PRIVATE_FIXTURES_DIR,
        private_fixture_unavailable_reason,
    )

    sample = PRIVATE_FIXTURES_DIR / "sinopac_complex_brokerage_2021_sample.xlsx"
    if not sample.is_file():
        reason = private_fixture_unavailable_reason(sample)
        assert PRIVATE_FIXTURE_UNAVAILABLE in reason
        pytest.skip(reason)

    archive = tmp_path / "cb_archive_private"
    monkeypatch.setenv("COMPLEX_BROKERAGE_SOURCE_ARCHIVE_DIR", str(archive))
    db_path = (tmp_path / "uat" / "complex_brokerage" / "fr14_s3_private_fifo.db").resolve()
    upgrade_cb_db(db_path)
    engine = create_cb_engine(db_path)
    Session = make_cb_session_factory(engine)
    with Session() as session:
        apply_cb_import(session, sample, "永豐複委託", "private2021")
        session.commit()
        acct = session.scalars(select(CbTradeRow)).first().account_id
        run, result = match_cb_fifo_for_account(session, acct)
        session.commit()
        assert run.algorithm_version == ALGORITHM_VERSION
        # 不得假設歷史完整：允許 blocking／INSUFFICIENT；須可追溯
        issue_codes = {i.issue_code for i in result.issues}
        n_trades = session.scalar(
            select(func.count()).select_from(CbTradeRow).where(CbTradeRow.account_id == acct)
        )
        assert int(n_trades) >= 1
        cons = cb_quantity_conservation(
            list(session.scalars(select(CbTradeRow).where(CbTradeRow.account_id == acct))),
            list(session.scalars(select(CbFifoAllocation).where(CbFifoAllocation.run_id == run.id))),
        )
        assert cons["ok"] is True
        # 記錄例外供 Completion Report（不斷言無例外）
        assert isinstance(issue_codes, set)
