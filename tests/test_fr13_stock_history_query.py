"""FR-13 Stage 1：個股全歷史唯讀查詢契約測（SH-01／05～07／16～18／20／29／31／32）。"""

from __future__ import annotations

import hashlib
import inspect
import uuid
from decimal import Decimal

from sqlalchemy import event, func, select
from sqlalchemy.engine import Engine

from backend.db.models import (
    Account,
    AllocationRun,
    Broker,
    FifoAllocation,
    ImportBatch,
    OpeningLotRow,
    RawRow,
    ReconciliationIssueRow,
    ReportRun,
    TradeRow,
)
from backend.db.session import init_db, make_session_factory
from backend.services import stock_history_query as shq
from backend.services.allocation_service import match_fifo_for_account


def _seed_account(session, *, label: str, broker_name: str) -> tuple[Account, str]:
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
        filename="sh_test.xls",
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
    currency: str = "TWD",
    trade_type: str = "CASH",
    name: str = "元大台灣50",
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
        name=name,
        trade_date=day,
        side=side,
        trade_type=trade_type,
        currency=currency,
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
        "issues": session.scalar(select(func.count()).select_from(ReconciliationIssueRow)) or 0,
        "lots": session.scalar(select(func.count()).select_from(OpeningLotRow)) or 0,
        "reports": session.scalar(select(func.count()).select_from(ReportRun)) or 0,
    }


def _content_digest(session) -> str:
    parts: list[str] = []
    parts.append(
        repr(
            session.execute(
                select(
                    TradeRow.id,
                    TradeRow.account_id,
                    TradeRow.symbol,
                    TradeRow.trade_date,
                    TradeRow.side,
                    TradeRow.quantity,
                ).order_by(TradeRow.id)
            ).all()
        )
    )
    parts.append(
        repr(
            session.execute(
                select(
                    AllocationRun.id,
                    AllocationRun.account_id,
                    AllocationRun.input_fingerprint,
                    AllocationRun.status,
                ).order_by(AllocationRun.id)
            ).all()
        )
    )
    parts.append(
        repr(
            session.execute(
                select(
                    FifoAllocation.id,
                    FifoAllocation.run_id,
                    FifoAllocation.buy_trade_id,
                    FifoAllocation.sell_trade_id,
                    FifoAllocation.allocated_quantity,
                ).order_by(FifoAllocation.id)
            ).all()
        )
    )
    parts.append(
        repr(
            session.execute(
                select(
                    ReconciliationIssueRow.id,
                    ReconciliationIssueRow.run_id,
                    ReconciliationIssueRow.trade_id,
                    ReconciliationIssueRow.issue_code,
                ).order_by(ReconciliationIssueRow.id)
            ).all()
        )
    )
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()


def _make_session(tmp_path):
    db_path = tmp_path / "fr13_stage1.db"
    engine = init_db(db_path)
    factory = make_session_factory(engine)
    return factory()


def test_sh01_single_buy_sell_links_fifo(tmp_path) -> None:
    """SH-01：單股單筆買賣可回傳交易並關聯 FIFO。"""
    session = _make_session(tmp_path)
    try:
        account, batch_id = _seed_account(session, label="A1", broker_name="券商甲")
        buy = _add_trade(
            session,
            account=account,
            batch_id=batch_id,
            row_index=1,
            side="BUY",
            qty=1000,
            price="100",
            day="2024-01-10",
            symbol="2330",
            name="台積電",
        )
        sell = _add_trade(
            session,
            account=account,
            batch_id=batch_id,
            row_index=2,
            side="SELL",
            qty=1000,
            price="110",
            day="2024-02-10",
            symbol="2330",
            name="台積電",
            tax="30",
        )
        session.commit()
        match_fifo_for_account(session, account_id=account.id)
        session.commit()

        result = shq.query_stock_history(session, symbols=["2330"])
        assert len(result.trades) == 2
        trade_ids = {t.trade_id for t in result.trades}
        assert trade_ids == {buy.id, sell.id}
        assert len(result.fifo_links) == 1
        link = result.fifo_links[0]
        assert link.buy_trade_id == buy.id
        assert link.sell_trade_id == sell.id
        assert link.allocated_quantity == 1000
        assert result.trades_without_fifo_link_ids == frozenset()
        assert len(result.allocation_runs) == 1
        assert result.allocation_runs[0].run_id == result.fifo_links[0].run_id
        assert result.allocation_runs[0].input_fingerprint
        assert result.allocation_runs[0].algorithm_version
    finally:
        session.close()


def test_sh05_cross_year_all_history(tmp_path) -> None:
    """SH-05：同代號跨年交易全部回傳。"""
    session = _make_session(tmp_path)
    try:
        account, batch_id = _seed_account(session, label="A1", broker_name="券商甲")
        _add_trade(
            session,
            account=account,
            batch_id=batch_id,
            row_index=1,
            side="BUY",
            qty=100,
            price="10",
            day="2023-06-01",
            symbol="2303",
            name="聯電",
        )
        _add_trade(
            session,
            account=account,
            batch_id=batch_id,
            row_index=2,
            side="BUY",
            qty=50,
            price="12",
            day="2025-03-01",
            symbol="2303",
            name="聯電",
        )
        session.commit()

        result = shq.query_stock_history(session, symbols=["2303"])
        dates = [t.trade_date for t in result.trades]
        assert dates == ["2023-06-01", "2025-03-01"]
    finally:
        session.close()


def test_sh06_sh07_cross_broker_account_traceable(tmp_path) -> None:
    """SH-06／SH-07：跨券商／帳戶整合顯示且可追溯來源。"""
    session = _make_session(tmp_path)
    try:
        a1, b1 = _seed_account(session, label="帳A", broker_name="富邦")
        a2, b2 = _seed_account(session, label="帳B", broker_name="玉山")
        _add_trade(
            session,
            account=a1,
            batch_id=b1,
            row_index=1,
            side="BUY",
            qty=10,
            price="100",
            day="2024-01-01",
            symbol="6669",
            name="緯穎",
        )
        _add_trade(
            session,
            account=a2,
            batch_id=b2,
            row_index=1,
            side="BUY",
            qty=20,
            price="101",
            day="2024-02-01",
            symbol="6669",
            name="緯穎",
        )
        session.commit()

        result = shq.query_stock_history(session, symbols=["6669"])
        assert len(result.trades) == 2
        by_broker = {(t.broker_name, t.account_label, t.quantity) for t in result.trades}
        assert by_broker == {("富邦", "帳A", 10), ("玉山", "帳B", 20)}
    finally:
        session.close()


def test_sh16_leading_zero_symbol_preserved(tmp_path) -> None:
    """SH-16：股票代號前導零保留。"""
    session = _make_session(tmp_path)
    try:
        account, batch_id = _seed_account(session, label="A1", broker_name="券商甲")
        _add_trade(
            session,
            account=account,
            batch_id=batch_id,
            row_index=1,
            side="BUY",
            qty=1000,
            price="100",
            day="2024-01-01",
            symbol="0050",
            name="元大台灣50",
        )
        _add_trade(
            session,
            account=account,
            batch_id=batch_id,
            row_index=2,
            side="BUY",
            qty=100,
            price="50",
            day="2024-01-02",
            symbol="006208",
            name="富邦台50",
        )
        session.commit()

        r50 = shq.query_stock_history(session, symbols=["0050"])
        assert len(r50.trades) == 1
        assert r50.trades[0].symbol == "0050"

        listed = shq.list_distinct_symbols(session)
        symbols = [item.symbol for item in listed]
        assert "0050" in symbols
        assert "006208" in symbols
        assert "50" not in symbols
    finally:
        session.close()


def test_sh17_sh18_name_search_and_ambiguity(tmp_path) -> None:
    """SH-17／SH-18：名稱搜尋與同名歧義。"""
    session = _make_session(tmp_path)
    try:
        account, batch_id = _seed_account(session, label="A1", broker_name="券商甲")
        _add_trade(
            session,
            account=account,
            batch_id=batch_id,
            row_index=1,
            side="BUY",
            qty=1,
            price="10",
            day="2024-01-01",
            symbol="AAA1",
            name="測試電子A",
        )
        _add_trade(
            session,
            account=account,
            batch_id=batch_id,
            row_index=2,
            side="BUY",
            qty=1,
            price="10",
            day="2024-01-02",
            symbol="BBB2",
            name="測試電子B",
        )
        _add_trade(
            session,
            account=account,
            batch_id=batch_id,
            row_index=3,
            side="BUY",
            qty=1,
            price="10",
            day="2024-01-03",
            symbol="CCC3",
            name="完全不同",
        )
        session.commit()

        single = shq.resolve_symbols_by_name(session, "電子A")
        assert single.is_empty is False
        assert single.is_ambiguous is False
        assert [h.symbol for h in single.hits] == ["AAA1"]

        multi = shq.resolve_symbols_by_name(session, "測試電子")
        assert multi.is_ambiguous is True
        assert {h.symbol for h in multi.hits} == {"AAA1", "BBB2"}

        none = shq.resolve_symbols_by_name(session, "不存在名稱")
        assert none.is_empty is True
        assert none.hits == ()
    finally:
        session.close()


def test_sh20_no_trade_duplication_from_partial_sells(tmp_path) -> None:
    """SH-20：部分賣出多段 FIFO 不造成原始交易重複。"""
    session = _make_session(tmp_path)
    try:
        account, batch_id = _seed_account(session, label="A1", broker_name="券商甲")
        buy = _add_trade(
            session,
            account=account,
            batch_id=batch_id,
            row_index=1,
            side="BUY",
            qty=1000,
            price="100",
            day="2024-01-01",
            symbol="2344",
            name="華邦電",
        )
        sell1 = _add_trade(
            session,
            account=account,
            batch_id=batch_id,
            row_index=2,
            side="SELL",
            qty=500,
            price="110",
            day="2024-02-01",
            symbol="2344",
            name="華邦電",
            tax="10",
        )
        sell2 = _add_trade(
            session,
            account=account,
            batch_id=batch_id,
            row_index=3,
            side="SELL",
            qty=300,
            price="120",
            day="2024-03-01",
            symbol="2344",
            name="華邦電",
            tax="10",
        )
        session.commit()
        match_fifo_for_account(session, account_id=account.id)
        session.commit()

        result = shq.query_stock_history(session, symbols=["2344"])
        trade_ids = [t.trade_id for t in result.trades]
        assert len(trade_ids) == len(set(trade_ids)) == 3
        assert len(result.fifo_links) == 2
        assert sum(link.allocated_quantity for link in result.fifo_links) == 800
        # Stage 1：僅標示「完全未出現在任何 FIFO 連結」的交易；部分賣出之 BUY 仍有連結。
        # 剩餘 200 股未結清語意屬 Stage 3，不得因 BUY 有連結而排除部分未結清可能性。
        linked = set()
        for link in result.fifo_links:
            if link.buy_trade_id:
                linked.add(link.buy_trade_id)
            linked.add(link.sell_trade_id)
        assert linked == {buy.id, sell1.id, sell2.id}
        assert buy.id not in result.trades_without_fifo_link_ids
        assert result.trades_without_fifo_link_ids == frozenset()
        assert buy.quantity == 1000
        assert sum(link.allocated_quantity for link in result.fifo_links) < buy.quantity
    finally:
        session.close()


def test_sh29_empty_symbol_and_all_symbols(tmp_path) -> None:
    """SH-29：無符合代號回空；symbols=None 回全部有交易代號。"""
    session = _make_session(tmp_path)
    try:
        account, batch_id = _seed_account(session, label="A1", broker_name="券商甲")
        _add_trade(
            session,
            account=account,
            batch_id=batch_id,
            row_index=1,
            side="BUY",
            qty=1,
            price="1",
            day="2024-01-01",
            symbol="1101",
            name="台泥",
        )
        session.commit()

        empty = shq.query_stock_history(session, symbols=["ZZZZ"])
        assert empty.trades == ()
        assert empty.fifo_links == ()
        assert empty.issues == ()

        all_rows = shq.query_stock_history(session, symbols=None)
        assert [t.symbol for t in all_rows.trades] == ["1101"]
    finally:
        session.close()


def test_sh31_query_path_does_not_call_fifo(tmp_path) -> None:
    """SH-31：查詢模組不依賴／不呼叫 FIFO 引擎。"""
    src = inspect.getsource(shq)
    assert "run_fifo" not in src
    assert "match_fifo_for_account" not in src
    assert "from backend.services.fifo_matcher" not in src
    assert "from backend.services.allocation_service" not in src


def test_sh32_query_is_read_only(tmp_path) -> None:
    """SH-32：查詢零 DB 寫入。"""
    session = _make_session(tmp_path)
    try:
        account, batch_id = _seed_account(session, label="A1", broker_name="券商甲")
        _add_trade(
            session,
            account=account,
            batch_id=batch_id,
            row_index=1,
            side="BUY",
            qty=10,
            price="10",
            day="2024-01-01",
            symbol="0050",
            name="元大台灣50",
        )
        session.commit()
        match_fifo_for_account(session, account_id=account.id)
        session.commit()

        before_counts = _counts(session)
        before_digest = _content_digest(session)

        write_attempts: list[str] = []

        @event.listens_for(session.bind, "before_cursor_execute")
        def _detect_writes(conn, cursor, statement, parameters, context, executemany):
            head = statement.lstrip().split(None, 1)[0].upper() if statement else ""
            if head in {"INSERT", "UPDATE", "DELETE", "REPLACE"}:
                write_attempts.append(statement)

        try:
            shq.list_distinct_symbols(session)
            shq.resolve_symbols_by_name(session, "元大")
            shq.query_stock_history(session, symbols=["0050"])
            shq.query_stock_history(session, symbols=None)
        finally:
            event.remove(session.bind, "before_cursor_execute", _detect_writes)

        assert write_attempts == []
        assert _counts(session) == before_counts
        assert _content_digest(session) == before_digest
        assert isinstance(session.bind, Engine)
    finally:
        session.close()


def test_trades_without_fifo_link_when_no_allocation_run(tmp_path) -> None:
    """無 AllocationRun 時全部交易列入無 FIFO 連結集合；≠ 未結清語意。"""
    session = _make_session(tmp_path)
    try:
        account, batch_id = _seed_account(session, label="A1", broker_name="券商甲")
        buy = _add_trade(
            session,
            account=account,
            batch_id=batch_id,
            row_index=1,
            side="BUY",
            qty=100,
            price="10",
            day="2024-01-01",
            symbol="2881",
            name="富邦金",
        )
        sell = _add_trade(
            session,
            account=account,
            batch_id=batch_id,
            row_index=2,
            side="SELL",
            qty=100,
            price="11",
            day="2024-02-01",
            symbol="2881",
            name="富邦金",
            tax="1",
        )
        session.commit()

        result = shq.query_stock_history(session, symbols=["2881"])
        assert len(result.trades) == 2
        assert result.fifo_links == ()
        assert result.allocation_runs == ()
        assert result.trades_without_fifo_link_ids == frozenset({buy.id, sell.id})
        # 無連結之 SELL 不得逕自解讀為一般未結清多頭；Stage 1 僅中性標示。
        assert sell.side == "SELL"
        assert sell.id in result.trades_without_fifo_link_ids
    finally:
        session.close()
