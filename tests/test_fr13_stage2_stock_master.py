"""FR-13 Stage 2：股票主檔 Schema／Upsert／名稱規則／查詢整合契約測。

SOURCE: SYNTHETIC_CONTRACT — 僅 disposable／tmp DB；非正式 DB。
"""

from __future__ import annotations

import uuid
from decimal import Decimal

import pytest
from sqlalchemy import event, func, inspect, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.db.models import (
    Account,
    AllocationRun,
    Broker,
    FifoAllocation,
    ImportBatch,
    RawRow,
    StockMaster,
    TradeRow,
)
from backend.db.session import init_db, make_session_factory
from backend.services import stock_history_query as shq
from backend.services import stock_master_service as sms
from backend.services.allocation_service import match_fifo_for_account


def _seed_account(session: Session, *, label: str, broker_name: str) -> tuple[Account, str]:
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
        filename="sm_test.xls",
        profile_id="statement_html_v1",
        profile_version=1,
        status="completed",
    )
    session.add_all([account, batch])
    session.flush()
    return account, batch.id


def _add_trade(
    session: Session,
    *,
    account: Account,
    batch_id: str,
    row_index: int,
    side: str,
    qty: int,
    price: str,
    day: str,
    symbol: str = "0050",
    name: str | None = "元大台灣50",
    commission: str = "20",
    tax: str = "0",
    trade_type: str = "CASH",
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


# ---------------------------------------------------------------------------
# L.1 Schema
# ---------------------------------------------------------------------------


def test_sm_schema_table_and_pk_types(tmp_path) -> None:
    """股票基本資料表建立；stock_id TEXT PK；name／industry 可空。"""
    engine = init_db(tmp_path / "sm_schema.db")
    insp = inspect(engine)
    assert "stock_master" in insp.get_table_names()
    cols = {c["name"]: c for c in insp.get_columns("stock_master")}
    assert set(cols) == {"stock_id", "stock_name", "industry"}
    assert cols["stock_id"]["primary_key"] == 1
    # SQLite 回報型別字串含 TEXT／VARCHAR
    assert "TEXT" in str(cols["stock_id"]["type"]).upper() or "CHAR" in str(
        cols["stock_id"]["type"]
    ).upper()
    assert cols["stock_name"]["nullable"] is True
    assert cols["industry"]["nullable"] is True
    fks = insp.get_foreign_keys("stock_master")
    assert fks == []
    trade_fks = insp.get_foreign_keys("trades")
    assert all(fk.get("referred_table") != "stock_master" for fk in trade_fks)


def test_sm_schema_rejects_null_blank_and_duplicate(tmp_path) -> None:
    """NULL／空白代號拒絕；重複 stock_id 約束；前置零保留。"""
    engine = init_db(tmp_path / "sm_constraints.db")
    factory = make_session_factory(engine)
    with factory() as session:
        session.add(StockMaster(stock_id="0050", stock_name="元大台灣50", industry=None))
        session.commit()

    with factory() as session:
        session.add(StockMaster(stock_id="0050", stock_name="dup", industry=None))
        with pytest.raises(IntegrityError):
            session.commit()
        session.rollback()

    with factory() as session:
        session.add(StockMaster(stock_id="", stock_name="bad", industry=None))
        with pytest.raises(IntegrityError):
            session.commit()
        session.rollback()

    with factory() as session:
        with pytest.raises(IntegrityError):
            session.execute(
                text(
                    "INSERT INTO stock_master (stock_id, stock_name, industry) "
                    "VALUES (NULL, 'x', NULL)"
                )
            )
            session.commit()
        session.rollback()

    with factory() as session:
        session.add(StockMaster(stock_id="006208", stock_name=None, industry=None))
        session.commit()
        row = session.get(StockMaster, "006208")
        assert row is not None
        assert row.stock_id == "006208"
        assert row.stock_name is None
        assert row.industry is None


# ---------------------------------------------------------------------------
# L.2 Initialization & Upsert + L.3 Name Rules
# ---------------------------------------------------------------------------


def test_sm_sync_single_and_multi_and_idempotent(tmp_path) -> None:
    """單股／多股初始建立；跨年／券商／帳戶整合；重複同步不重複新增。"""
    engine = init_db(tmp_path / "sm_sync.db")
    factory = make_session_factory(engine)
    with factory() as session:
        a1, b1 = _seed_account(session, label="main", broker_name="券商A")
        a2, b2 = _seed_account(session, label="sub", broker_name="券商B")
        _add_trade(
            session,
            account=a1,
            batch_id=b1,
            row_index=1,
            side="BUY",
            qty=1000,
            price="10",
            day="2023-01-01",
            symbol="2330",
            name="台積電舊名",
        )
        _add_trade(
            session,
            account=a2,
            batch_id=b2,
            row_index=1,
            side="BUY",
            qty=500,
            price="11",
            day="2024-06-01",
            symbol="2330",
            name="台灣積體電路",
        )
        _add_trade(
            session,
            account=a1,
            batch_id=b1,
            row_index=2,
            side="BUY",
            qty=100,
            price="50",
            day="2024-01-01",
            symbol="0050",
            name="元大台灣50",
        )
        session.commit()

        first = sms.sync_stock_master_from_trades(session)
        session.commit()
        assert first.created == 2
        assert first.updated == 0
        assert first.unchanged == 0
        assert session.scalar(select(func.count()).select_from(StockMaster)) == 2
        row = session.get(StockMaster, "2330")
        assert row is not None
        assert row.stock_name == "台灣積體電路"

        second = sms.sync_stock_master_from_trades(session)
        session.commit()
        assert second.created == 0
        assert second.updated == 0
        assert second.unchanged == 2
        assert session.scalar(select(func.count()).select_from(StockMaster)) == 2


def test_sm_name_rules_latest_day_and_deterministic_tiebreak(tmp_path) -> None:
    """最晚交易日名稱；同日衝突字典序；查詢順序無關。"""
    engine = init_db(tmp_path / "sm_names.db")
    factory = make_session_factory(engine)

    def _seed_and_sync(*, reverse_insert: bool) -> str | None:
        with factory() as session:
            session.execute(text("DELETE FROM trades"))
            session.execute(text("DELETE FROM raw_rows"))
            session.execute(text("DELETE FROM import_batches"))
            session.execute(text("DELETE FROM accounts"))
            session.execute(text("DELETE FROM brokers"))
            session.execute(text("DELETE FROM stock_master"))
            session.commit()

        with factory() as session:
            a1, b1 = _seed_account(session, label="a", broker_name="BA")
            a2, b2 = _seed_account(session, label="b", broker_name="BB")
            rows = [
                ("ZebraName", a1, b1, 1),
                ("AlphaName", a2, b2, 1),
            ]
            if reverse_insert:
                rows = list(reversed(rows))
            for name, account, batch_id, idx in rows:
                _add_trade(
                    session,
                    account=account,
                    batch_id=batch_id,
                    row_index=idx,
                    side="BUY",
                    qty=100,
                    price="10",
                    day="2024-05-01",
                    symbol="2344",
                    name=name,
                )
            session.commit()
            sms.sync_stock_master_from_trades(session)
            session.commit()
            row = session.get(StockMaster, "2344")
            return None if row is None else row.stock_name

    assert _seed_and_sync(reverse_insert=False) == "AlphaName"
    assert _seed_and_sync(reverse_insert=True) == "AlphaName"


def test_sm_upsert_protects_name_and_industry(tmp_path) -> None:
    """空白名稱不清除有效名稱；industry 不被同步清空；無名稱可留白。"""
    engine = init_db(tmp_path / "sm_protect.db")
    factory = make_session_factory(engine)
    with factory() as session:
        session.add(
            StockMaster(stock_id="6669", stock_name="緯穎", industry="電子")
        )
        session.add(StockMaster(stock_id="9999", stock_name=None, industry=None))
        a1, b1 = _seed_account(session, label="m", broker_name="B")
        _add_trade(
            session,
            account=a1,
            batch_id=b1,
            row_index=1,
            side="BUY",
            qty=10,
            price="1",
            day="2024-01-01",
            symbol="6669",
            name=None,
        )
        _add_trade(
            session,
            account=a1,
            batch_id=b1,
            row_index=2,
            side="BUY",
            qty=10,
            price="1",
            day="2024-01-02",
            symbol="9999",
            name=None,
        )
        _add_trade(
            session,
            account=a1,
            batch_id=b1,
            row_index=3,
            side="BUY",
            qty=10,
            price="1",
            day="2024-02-01",
            symbol="2881",
            name="富邦金",
        )
        session.commit()
        result = sms.sync_stock_master_from_trades(session)
        session.commit()
        assert result.created == 1  # 2881
        row6669 = session.get(StockMaster, "6669")
        assert row6669 is not None
        assert row6669.stock_name == "緯穎"
        assert row6669.industry == "電子"
        row9999 = session.get(StockMaster, "9999")
        assert row9999 is not None
        assert row9999.stock_name is None
        row2881 = session.get(StockMaster, "2881")
        assert row2881 is not None
        assert row2881.stock_name == "富邦金"


def test_sm_sync_new_symbol_after_import(tmp_path) -> None:
    """新股票匯入後可獨立同步建立主檔。"""
    engine = init_db(tmp_path / "sm_new.db")
    factory = make_session_factory(engine)
    with factory() as session:
        a1, b1 = _seed_account(session, label="m", broker_name="B")
        _add_trade(
            session,
            account=a1,
            batch_id=b1,
            row_index=1,
            side="BUY",
            qty=1,
            price="1",
            day="2024-01-01",
            symbol="0050",
            name="元大台灣50",
        )
        session.commit()
        sms.sync_stock_master_from_trades(session)
        session.commit()
        _add_trade(
            session,
            account=a1,
            batch_id=b1,
            row_index=2,
            side="BUY",
            qty=1,
            price="1",
            day="2024-02-01",
            symbol="006208",
            name="富邦台50",
        )
        session.commit()
        result = sms.sync_stock_master_from_trades(session)
        session.commit()
        assert result.created == 1
        assert session.get(StockMaster, "006208") is not None


def test_sm_sync_rollback_on_failure(tmp_path) -> None:
    """失敗時符合既有 Transaction／Rollback 契約。"""
    engine = init_db(tmp_path / "sm_rollback.db")
    factory = make_session_factory(engine)
    with factory() as session:
        a1, b1 = _seed_account(session, label="m", broker_name="B")
        _add_trade(
            session,
            account=a1,
            batch_id=b1,
            row_index=1,
            side="BUY",
            qty=1,
            price="1",
            day="2024-01-01",
            symbol="2330",
            name="台積電",
        )
        session.commit()

    with factory() as session:
        before = session.scalar(select(func.count()).select_from(StockMaster))
        assert before == 0

        def _boom(*_a, **_k):  # type: ignore[no-untyped-def]
            raise RuntimeError("forced sync failure")

        original = sms.derive_display_name_from_trades
        sms.derive_display_name_from_trades = _boom  # type: ignore[assignment]
        try:
            with pytest.raises(RuntimeError, match="forced sync failure"):
                sms.sync_stock_master_from_trades(session)
            session.rollback()
        finally:
            sms.derive_display_name_from_trades = original  # type: ignore[assignment]
        assert session.scalar(select(func.count()).select_from(StockMaster)) == 0


# ---------------------------------------------------------------------------
# L.3 Name Search + L.4 Query Integrity
# ---------------------------------------------------------------------------


def test_sm_name_search_master_and_history_union_dedupe(tmp_path) -> None:
    """主檔名稱 ∪ 歷史名稱搜尋；同代號去重；同名不同代號保留歧義。"""
    engine = init_db(tmp_path / "sm_search.db")
    factory = make_session_factory(engine)
    with factory() as session:
        a1, b1 = _seed_account(session, label="m", broker_name="B")
        _add_trade(
            session,
            account=a1,
            batch_id=b1,
            row_index=1,
            side="BUY",
            qty=1,
            price="1",
            day="2023-01-01",
            symbol="2330",
            name="台積電舊",
        )
        _add_trade(
            session,
            account=a1,
            batch_id=b1,
            row_index=2,
            side="BUY",
            qty=1,
            price="1",
            day="2024-01-01",
            symbol="2330",
            name="台灣積體電路",
        )
        _add_trade(
            session,
            account=a1,
            batch_id=b1,
            row_index=3,
            side="BUY",
            qty=1,
            price="1",
            day="2024-01-01",
            symbol="2454",
            name="聯發科",
        )
        session.commit()
        sms.sync_stock_master_from_trades(session)
        # 主檔顯示名更新後，刻意改成不含「舊」字的名稱；歷史仍可搜
        row = session.get(StockMaster, "2330")
        assert row is not None
        row.stock_name = "台積電"
        session.add(
            StockMaster(stock_id="2303", stock_name="聯發科別名測試", industry=None)
        )
        session.commit()

        hist = shq.resolve_symbols_by_name(session, "台積電舊")
        assert {h.symbol for h in hist.hits} == {"2330"}
        assert hist.is_ambiguous is False

        master = shq.resolve_symbols_by_name(session, "台積電")
        assert {h.symbol for h in master.hits} == {"2330"}

        # 同名關鍵字跨多代號
        ambi = shq.resolve_symbols_by_name(session, "聯發科")
        assert {h.symbol for h in ambi.hits} == {"2303", "2454"}
        assert ambi.is_ambiguous is True


def test_sm_query_with_and_without_master_no_dup_no_write(tmp_path) -> None:
    """有／無主檔皆可查；主檔缺產業；原始名稱不變；不重複；不寫入／不 FIFO。"""
    engine = init_db(tmp_path / "sm_query.db")
    factory = make_session_factory(engine)
    with factory() as session:
        a1, b1 = _seed_account(session, label="m", broker_name="B")
        buy = _add_trade(
            session,
            account=a1,
            batch_id=b1,
            row_index=1,
            side="BUY",
            qty=1000,
            price="10",
            day="2024-01-01",
            symbol="0050",
            name="元大台灣50",
        )
        sell = _add_trade(
            session,
            account=a1,
            batch_id=b1,
            row_index=2,
            side="SELL",
            qty=400,
            price="12",
            day="2024-02-01",
            symbol="0050",
            name="元大台灣50",
            tax="5",
        )
        session.commit()
        match_fifo_for_account(session, a1.id)
        session.commit()

        # 無主檔仍可查
        before = shq.query_stock_history(session, symbols=["0050"])
        assert len(before.trades) == 2
        assert len(before.fifo_links) >= 1
        assert before.stock_profiles == ()
        original_name = before.trades[0].name

        sms.sync_stock_master_from_trades(session)
        row = session.get(StockMaster, "0050")
        assert row is not None
        row.industry = None
        session.commit()

        writes: list[str] = []

        @event.listens_for(engine, "before_cursor_execute")
        def _capture(_conn, _cursor, statement, _params, _context, _executemany):  # type: ignore[no-untyped-def]
            sql = str(statement).lstrip().upper()
            if sql.startswith(("INSERT", "UPDATE", "DELETE", "REPLACE")):
                writes.append(sql.split()[0])

        after = shq.query_stock_history(session, symbols=["0050"])
        event.remove(engine, "before_cursor_execute", _capture)

        assert len(after.trades) == 2
        assert len(after.fifo_links) == len(before.fifo_links)
        assert {t.trade_id for t in after.trades} == {buy.id, sell.id}
        assert all(t.name == original_name for t in after.trades)
        assert len(after.stock_profiles) == 1
        profile = after.stock_profiles[0]
        assert profile.stock_id == "0050"
        assert profile.stock_name == "元大台灣50"
        assert profile.industry is None
        assert writes == []
        assert "run_fifo" not in shq.query_stock_history.__code__.co_names
        assert "match_fifo_for_account" not in shq.query_stock_history.__code__.co_names


def test_sm_query_preserves_fifo_and_missing_master(tmp_path) -> None:
    """主檔缺漏不吞交易；FIFO 配對結果不變。"""
    engine = init_db(tmp_path / "sm_fifo.db")
    factory = make_session_factory(engine)
    with factory() as session:
        a1, b1 = _seed_account(session, label="m", broker_name="B")
        _add_trade(
            session,
            account=a1,
            batch_id=b1,
            row_index=1,
            side="BUY",
            qty=1000,
            price="10",
            day="2024-01-01",
            symbol="2330",
            name="台積電",
        )
        _add_trade(
            session,
            account=a1,
            batch_id=b1,
            row_index=2,
            side="SELL",
            qty=1000,
            price="12",
            day="2024-02-01",
            symbol="2330",
            name="台積電",
            tax="10",
        )
        session.commit()
        match_fifo_for_account(session, a1.id)
        session.commit()
        alloc_count = session.scalar(select(func.count()).select_from(FifoAllocation))
        run_count = session.scalar(select(func.count()).select_from(AllocationRun))

        result = shq.query_stock_history(session, symbols=["2330"])
        assert len(result.trades) == 2
        assert len(result.fifo_links) == 1
        assert result.stock_profiles == ()
        assert session.scalar(select(func.count()).select_from(FifoAllocation)) == alloc_count
        assert session.scalar(select(func.count()).select_from(AllocationRun)) == run_count
