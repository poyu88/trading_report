"""FR-13 Stage 3：個股財務報表核心契約測（SH-02～04／08～15／19／21～25）。

SOURCE: SYNTHETIC_CONTRACT — 僅 disposable／tmp DB；非正式 DB。
"""

from __future__ import annotations

import hashlib
import inspect
import uuid
from datetime import date
from decimal import Decimal
from typing import Self

import pytest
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
    StockMaster,
    TradeRow,
)
from backend.db.session import init_db, make_session_factory
from backend.domain.exceptions import TradingReportError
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
        filename="fr13_s3.xls",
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
    symbol: str = "2330",
    commission: str = "20",
    tax: str = "0",
    currency: str = "TWD",
    trade_type: str = "CASH",
    name: str = "台積電",
    interest: str = "0",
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
        interest_txt=interest if side == "SELL" else "0",
        raw_payload_json="{}",
    )
    session.add_all([raw, trade])
    session.flush()
    return trade


def _add_opening(
    session,
    *,
    account: Account,
    symbol: str,
    qty: int,
    cost: str,
    buy_date: str,
    currency: str = "TWD",
) -> OpeningLotRow:
    lot = OpeningLotRow(
        id=str(uuid.uuid4()),
        account_id=account.id,
        symbol=symbol,
        currency=currency,
        buy_date=buy_date,
        quantity=qty,
        unit_cost_txt=cost,
        approval_note="synthetic approved",
        status="approved",
        source_reference="opening",
    )
    session.add(lot)
    session.flush()
    return lot


def _counts(session) -> dict[str, int]:
    return {
        "trades": session.scalar(select(func.count()).select_from(TradeRow)) or 0,
        "runs": session.scalar(select(func.count()).select_from(AllocationRun)) or 0,
        "allocs": session.scalar(select(func.count()).select_from(FifoAllocation)) or 0,
        "issues": session.scalar(select(func.count()).select_from(ReconciliationIssueRow)) or 0,
        "lots": session.scalar(select(func.count()).select_from(OpeningLotRow)) or 0,
        "reports": session.scalar(select(func.count()).select_from(ReportRun)) or 0,
        "masters": session.scalar(select(func.count()).select_from(StockMaster)) or 0,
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
                    TradeRow.unit_price_txt,
                    TradeRow.commission_txt,
                    TradeRow.tax_txt,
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
                    AllocationRun.algorithm_version,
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
    parts.append(
        repr(
            session.execute(
                select(
                    OpeningLotRow.id,
                    OpeningLotRow.symbol,
                    OpeningLotRow.quantity,
                    OpeningLotRow.status,
                ).order_by(OpeningLotRow.id)
            ).all()
        )
    )
    parts.append(
        repr(
            session.execute(
                select(
                    StockMaster.stock_id,
                    StockMaster.stock_name,
                    StockMaster.industry,
                ).order_by(StockMaster.stock_id)
            ).all()
        )
    )
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()


class _ForbidDbWrites:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine
        self.writes: list[str] = []

    def __enter__(self) -> Self:
        event.listen(self.engine, "before_cursor_execute", self._before)
        return self

    def __exit__(self, *args: object) -> None:
        event.remove(self.engine, "before_cursor_execute", self._before)

    def _before(self, conn, cursor, statement, parameters, context, executemany) -> None:
        head = statement.lstrip().split(None, 1)[0].upper() if statement else ""
        if head in {"INSERT", "UPDATE", "DELETE", "REPLACE"}:
            self.writes.append(statement)
            raise AssertionError(f"報表路徑禁止 DB 寫入：{statement[:200]}")


def _make_session(tmp_path):
    db_path = tmp_path / "fr13_stage3.db"
    engine = init_db(db_path)
    factory = make_session_factory(engine)
    return factory(), engine


def test_stage3_module_importable_for_red_baseline() -> None:
    """收集期應能找到 Stage 3 報表模組（RED：缺模組則失敗）。"""
    import backend.services.stock_report_service as mod

    assert hasattr(mod, "build_stock_report")
    assert hasattr(mod, "resolve_stock_display_name")


def test_sh02_cross_year_full_history_partial_remain(tmp_path) -> None:
    """SH-02／SH-08／SH-11：跨年全歷史；部分結清剩餘成本；損益留白。"""
    from backend.services.stock_report_service import build_stock_report

    session, _engine = _make_session(tmp_path)
    try:
        account, batch_id = _seed_account(session, label="S3A", broker_name="券商甲")
        _add_trade(
            session,
            account=account,
            batch_id=batch_id,
            row_index=1,
            side="BUY",
            qty=1000,
            price="100",
            day="2023-06-01",
            commission="20",
        )
        _add_trade(
            session,
            account=account,
            batch_id=batch_id,
            row_index=2,
            side="SELL",
            qty=400,
            price="120",
            day="2023-12-15",
            commission="18",
            tax="36",
        )
        _add_trade(
            session,
            account=account,
            batch_id=batch_id,
            row_index=3,
            side="SELL",
            qty=300,
            price="130",
            day="2024-03-01",
            commission="15",
            tax="30",
        )
        session.commit()
        match_fifo_for_account(session, account.id)
        session.commit()

        result = build_stock_report(
            session,
            symbols=["2330"],
            as_of=date(2024, 12, 31),
            today=date(2024, 12, 31),
        )
        assert result.symbols == ("2330",)
        assert result.draft is False
        settled = [ln for ln in result.lines if ln.settled]
        unsettled = [ln for ln in result.lines if not ln.settled]
        assert len(settled) == 2
        assert len(unsettled) == 1
        assert unsettled[0].row.buy_qty == 300
        assert unsettled[0].row.profit is None
        assert unsettled[0].row.income is None
        assert unsettled[0].row.sell_date is None
        assert all(ln.row.profit is not None for ln in settled)
        years = {ln.row.buy_date.year for ln in result.lines}
        assert years == {2023}
        sell_years = {ln.row.sell_date.year for ln in settled if ln.row.sell_date}
        assert sell_years == {2023, 2024}
        # 成本一致性：已結清＋未結清買成本合計＝買價金＋買費
        total_cost = sum((ln.row.cost for ln in result.lines), Decimal(0))
        assert total_cost == Decimal(100) * 1000 + Decimal(20)
    finally:
        session.close()


def test_sh03_one_buy_many_sells(tmp_path) -> None:
    """SH-03：一買多賣；買費僅出現一次。"""
    from backend.services.stock_report_service import build_stock_report

    session, _engine = _make_session(tmp_path)
    try:
        account, batch_id = _seed_account(session, label="S3B", broker_name="券商甲")
        _add_trade(
            session,
            account=account,
            batch_id=batch_id,
            row_index=1,
            side="BUY",
            qty=1000,
            price="50",
            day="2024-01-10",
            commission="25",
        )
        _add_trade(
            session,
            account=account,
            batch_id=batch_id,
            row_index=2,
            side="SELL",
            qty=400,
            price="55",
            day="2024-02-01",
            commission="10",
            tax="20",
        )
        _add_trade(
            session,
            account=account,
            batch_id=batch_id,
            row_index=3,
            side="SELL",
            qty=300,
            price="60",
            day="2024-03-01",
            commission="12",
            tax="24",
        )
        session.commit()
        match_fifo_for_account(session, account.id)
        session.commit()

        result = build_stock_report(
            session,
            symbols=["2330"],
            as_of=date(2024, 12, 31),
            today=date(2024, 12, 31),
        )
        buy_fees = [ln.row.buy_commission for ln in result.lines]
        assert sum(buy_fees) == Decimal(25)
        assert buy_fees.count(Decimal(25)) == 1
        settled_qty = sum(ln.row.buy_qty for ln in result.lines if ln.settled)
        unsettled_qty = sum(ln.row.buy_qty for ln in result.lines if not ln.settled)
        assert settled_qty == 700
        assert unsettled_qty == 300
    finally:
        session.close()


def test_sh04_many_buys_one_sell(tmp_path) -> None:
    """SH-04：多買一賣；賣費／稅僅一次。"""
    from backend.services.stock_report_service import build_stock_report

    session, _engine = _make_session(tmp_path)
    try:
        account, batch_id = _seed_account(session, label="S3C", broker_name="券商甲")
        _add_trade(
            session,
            account=account,
            batch_id=batch_id,
            row_index=1,
            side="BUY",
            qty=1000,
            price="100",
            day="2024-01-01",
            commission="20",
        )
        _add_trade(
            session,
            account=account,
            batch_id=batch_id,
            row_index=2,
            side="BUY",
            qty=500,
            price="110",
            day="2024-01-02",
            commission="10",
        )
        _add_trade(
            session,
            account=account,
            batch_id=batch_id,
            row_index=3,
            side="SELL",
            qty=1200,
            price="130",
            day="2024-02-01",
            commission="18",
            tax="36",
        )
        session.commit()
        match_fifo_for_account(session, account.id)
        session.commit()

        result = build_stock_report(
            session,
            symbols=["2330"],
            as_of=date(2024, 12, 31),
            today=date(2024, 12, 31),
        )
        sell_fees = [
            ln.row.sell_commission
            for ln in result.lines
            if ln.settled and ln.row.sell_commission is not None
        ]
        sell_taxes = [
            ln.row.sell_tax for ln in result.lines if ln.settled and ln.row.sell_tax is not None
        ]
        assert sum(sell_fees) == Decimal(18)
        assert sum(sell_taxes) == Decimal(36)
        unsettled = [ln for ln in result.lines if not ln.settled]
        assert len(unsettled) == 1
        assert unsettled[0].row.buy_qty == 300
        assert unsettled[0].row.profit is None
    finally:
        session.close()


def test_sh09_opening_lot_traceable(tmp_path) -> None:
    """SH-09：Opening Lot 進入明細並可追溯。"""
    from backend.services.stock_report_service import build_stock_report

    session, _engine = _make_session(tmp_path)
    try:
        account, batch_id = _seed_account(session, label="S3D", broker_name="券商甲")
        lot = _add_opening(
            session,
            account=account,
            symbol="2330",
            qty=500,
            cost="80",
            buy_date="2022-12-31",
        )
        _add_trade(
            session,
            account=account,
            batch_id=batch_id,
            row_index=1,
            side="SELL",
            qty=200,
            price="100",
            day="2023-01-10",
            commission="10",
            tax="20",
        )
        session.commit()
        match_fifo_for_account(session, account.id)
        session.commit()

        result = build_stock_report(
            session,
            symbols=["2330"],
            as_of=date(2023, 12, 31),
            today=date(2023, 12, 31),
        )
        assert any(ln.row.opening_lot_id == lot.id for ln in result.lines)
        settled = [ln for ln in result.lines if ln.settled]
        unsettled = [ln for ln in result.lines if not ln.settled]
        assert sum(ln.row.buy_qty for ln in settled) == 200
        assert sum(ln.row.buy_qty for ln in unsettled) == 300
    finally:
        session.close()


def test_sh10_sh12_sh22_allow_partial_and_stale_run(tmp_path) -> None:
    """SH-10／SH-12／SH-22：Allow Partial 例外；過期 run 仍拒；issues 非空。"""
    from backend.services.stock_report_service import build_stock_report

    session, _engine = _make_session(tmp_path)
    try:
        account, batch_id = _seed_account(session, label="S3E", broker_name="券商甲")
        # 無買進的賣出 → INSUFFICIENT_PRIOR_BUYS
        _add_trade(
            session,
            account=account,
            batch_id=batch_id,
            row_index=1,
            side="SELL",
            qty=100,
            price="50",
            day="2024-05-01",
            commission="5",
            tax="10",
        )
        session.commit()
        match_fifo_for_account(session, account.id)
        session.commit()

        with pytest.raises(TradingReportError, match="blocking|allow-partial|配對"):
            build_stock_report(
                session,
                symbols=["2330"],
                as_of=date(2024, 12, 31),
                today=date(2024, 12, 31),
                allow_partial=False,
            )

        draft = build_stock_report(
            session,
            symbols=["2330"],
            as_of=date(2024, 12, 31),
            today=date(2024, 12, 31),
            allow_partial=True,
        )
        assert draft.draft is True
        assert len(draft.exception_rows) >= 1
        assert any(e.issue_code == "INSUFFICIENT_PRIOR_BUYS" for e in draft.exception_rows)

        # 過期 fingerprint：新增交易後不重跑 FIFO
        _add_trade(
            session,
            account=account,
            batch_id=batch_id,
            row_index=2,
            side="BUY",
            qty=50,
            price="40",
            day="2024-06-01",
            commission="5",
        )
        session.commit()
        with pytest.raises(TradingReportError, match="過期|fingerprint|match fifo"):
            build_stock_report(
                session,
                symbols=["2330"],
                as_of=date(2024, 12, 31),
                today=date(2024, 12, 31),
                allow_partial=True,
            )
    finally:
        session.close()


def test_sh12_missing_run_rejected(tmp_path) -> None:
    """SH-12：缺少 AllocationRun 拒絕。"""
    from backend.services.stock_report_service import build_stock_report

    session, _engine = _make_session(tmp_path)
    try:
        account, batch_id = _seed_account(session, label="S3F", broker_name="券商甲")
        _add_trade(
            session,
            account=account,
            batch_id=batch_id,
            row_index=1,
            side="BUY",
            qty=100,
            price="10",
            day="2024-01-01",
        )
        session.commit()
        with pytest.raises(TradingReportError, match="AllocationRun|match fifo"):
            build_stock_report(
                session,
                symbols=["2330"],
                as_of=date(2024, 12, 31),
                today=date(2024, 12, 31),
            )
    finally:
        session.close()


def test_sh13_sh15_multi_currency_summary_consistency(tmp_path) -> None:
    """SH-13／SH-15：多幣別分開合計；摘要可由明細重算。"""
    from backend.services.stock_report_service import build_stock_report

    session, _engine = _make_session(tmp_path)
    try:
        account, batch_id = _seed_account(session, label="S3G", broker_name="券商甲")
        _add_trade(
            session,
            account=account,
            batch_id=batch_id,
            row_index=1,
            side="BUY",
            qty=100,
            price="100",
            day="2024-01-01",
            currency="TWD",
            commission="10",
        )
        _add_trade(
            session,
            account=account,
            batch_id=batch_id,
            row_index=2,
            side="SELL",
            qty=100,
            price="110",
            day="2024-02-01",
            currency="TWD",
            commission="10",
            tax="20",
        )
        _add_trade(
            session,
            account=account,
            batch_id=batch_id,
            row_index=3,
            side="BUY",
            qty=10,
            price="50",
            day="2024-01-05",
            currency="USD",
            commission="1",
            name="TSMC ADR",
            symbol="TSM",
        )
        session.commit()
        match_fifo_for_account(session, account.id)
        session.commit()

        result = build_stock_report(
            session,
            symbols=["2330", "TSM"],
            as_of=date(2024, 12, 31),
            today=date(2024, 12, 31),
        )
        currencies = {s.currency for s in result.currency_summaries}
        assert currencies == {"TWD", "USD"}
        # 不得出現跨幣別合計列
        assert all(s.currency in {"TWD", "USD"} for s in result.currency_summaries)

        for stock_sum in result.stock_summaries:
            lines = [
                ln
                for ln in result.lines
                if ln.row.symbol == stock_sum.symbol and ln.currency == stock_sum.currency
            ]
            settled_cost = sum((ln.row.cost for ln in lines if ln.settled), Decimal(0))
            unsettled_cost = sum((ln.row.cost for ln in lines if not ln.settled), Decimal(0))
            realized = sum(
                (ln.row.profit for ln in lines if ln.settled and ln.row.profit is not None),
                Decimal(0),
            )
            assert stock_sum.settled_cost == settled_cost
            assert stock_sum.unsettled_cost == unsettled_cost
            assert stock_sum.realized_pnl == realized
    finally:
        session.close()


def test_sh14_cross_account_isolation(tmp_path) -> None:
    """SH-14：跨帳戶同代號不互相消耗。"""
    from backend.services.stock_report_service import build_stock_report

    session, _engine = _make_session(tmp_path)
    try:
        a1, b1 = _seed_account(session, label="ACC1", broker_name="券商甲")
        a2, b2 = _seed_account(session, label="ACC2", broker_name="券商乙")
        _add_trade(
            session,
            account=a1,
            batch_id=b1,
            row_index=1,
            side="BUY",
            qty=1000,
            price="100",
            day="2024-01-01",
            commission="20",
        )
        _add_trade(
            session,
            account=a2,
            batch_id=b2,
            row_index=1,
            side="SELL",
            qty=500,
            price="120",
            day="2024-02-01",
            commission="10",
            tax="20",
        )
        session.commit()
        match_fifo_for_account(session, a1.id)
        match_fifo_for_account(session, a2.id)
        session.commit()

        # a2 無買進 → partial 才可出表
        with pytest.raises(TradingReportError):
            build_stock_report(
                session,
                symbols=["2330"],
                as_of=date(2024, 12, 31),
                today=date(2024, 12, 31),
                allow_partial=False,
            )

        # 僅查 a1 有完整配對的情境：另建乾淨帳戶對照
        session2, _ = _make_session(tmp_path / "iso")
        try:
            x1, xb1 = _seed_account(session2, label="X1", broker_name="甲")
            x2, xb2 = _seed_account(session2, label="X2", broker_name="乙")
            _add_trade(
                session2,
                account=x1,
                batch_id=xb1,
                row_index=1,
                side="BUY",
                qty=1000,
                price="100",
                day="2024-01-01",
            )
            _add_trade(
                session2,
                account=x1,
                batch_id=xb1,
                row_index=2,
                side="SELL",
                qty=400,
                price="110",
                day="2024-02-01",
                commission="10",
                tax="20",
            )
            _add_trade(
                session2,
                account=x2,
                batch_id=xb2,
                row_index=1,
                side="BUY",
                qty=200,
                price="90",
                day="2024-01-05",
            )
            session2.commit()
            match_fifo_for_account(session2, x1.id)
            match_fifo_for_account(session2, x2.id)
            session2.commit()

            result = build_stock_report(
                session2,
                symbols=["2330"],
                as_of=date(2024, 12, 31),
                today=date(2024, 12, 31),
            )
            labels = {ln.account_label for ln in result.lines}
            assert labels == {"X1", "X2"}
            x1_unsettled = sum(
                ln.row.buy_qty
                for ln in result.lines
                if ln.account_label == "X1" and not ln.settled
            )
            x2_unsettled = sum(
                ln.row.buy_qty
                for ln in result.lines
                if ln.account_label == "X2" and not ln.settled
            )
            assert x1_unsettled == 600
            assert x2_unsettled == 200
        finally:
            session2.close()
    finally:
        session.close()


def test_sh19_display_name_fallback(tmp_path) -> None:
    """SH-19：顯示名稱回退主檔 → 交易推導 → 代號。"""
    from backend.services.stock_report_service import (
        build_stock_report,
        resolve_stock_display_name,
    )

    session, _engine = _make_session(tmp_path)
    try:
        account, batch_id = _seed_account(session, label="S3H", broker_name="券商甲")
        _add_trade(
            session,
            account=account,
            batch_id=batch_id,
            row_index=1,
            side="BUY",
            qty=100,
            price="10",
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
            qty=50,
            price="20",
            day="2024-01-01",
            symbol="9999",
            name=None,
        )
        session.add(StockMaster(stock_id="0050", stock_name="官方名稱0050", industry=None))
        session.commit()
        match_fifo_for_account(session, account.id)
        session.commit()

        assert resolve_stock_display_name(session, "0050") == "官方名稱0050"
        assert resolve_stock_display_name(session, "9999") == "9999"

        result = build_stock_report(
            session,
            symbols=["0050", "9999"],
            as_of=date(2024, 12, 31),
            today=date(2024, 12, 31),
        )
        by_sym = {ln.row.symbol: ln.display_name for ln in result.lines}
        assert by_sym["0050"] == "官方名稱0050"
        assert by_sym["9999"] == "9999"
    finally:
        session.close()


def test_sh21_allocation_run_refs_include_status_account(tmp_path) -> None:
    """SH-21／IDCR-N01：allocation_runs 含 account_id／status。"""
    from backend.services.stock_report_service import build_stock_report

    session, _engine = _make_session(tmp_path)
    try:
        account, batch_id = _seed_account(session, label="S3I", broker_name="券商甲")
        _add_trade(
            session,
            account=account,
            batch_id=batch_id,
            row_index=1,
            side="BUY",
            qty=100,
            price="10",
            day="2024-01-01",
        )
        session.commit()
        match_fifo_for_account(session, account.id)
        session.commit()

        result = build_stock_report(
            session,
            symbols=["2330"],
            as_of=date(2024, 12, 31),
            today=date(2024, 12, 31),
        )
        assert len(result.allocation_runs) == 1
        ref = result.allocation_runs[0]
        assert ref.account_id == account.id
        assert ref.status
        assert ref.run_id
        assert ref.algorithm_version
        assert ref.input_fingerprint
    finally:
        session.close()


def test_sh23_sh24_no_fifo_zero_write(tmp_path) -> None:
    """SH-23／SH-24：不呼叫 FIFO；零寫入。"""
    import backend.services.stock_report_service as mod
    from backend.services.stock_report_service import build_stock_report

    assert "run_fifo" not in mod.build_stock_report.__code__.co_names
    assert "match_fifo_for_account" not in mod.build_stock_report.__code__.co_names
    src = inspect.getsource(mod)
    assert "run_fifo(" not in src
    assert "match_fifo_for_account(" not in src

    session, engine = _make_session(tmp_path)
    try:
        account, batch_id = _seed_account(session, label="S3J", broker_name="券商甲")
        _add_trade(
            session,
            account=account,
            batch_id=batch_id,
            row_index=1,
            side="BUY",
            qty=100,
            price="10",
            day="2024-01-01",
        )
        session.commit()
        match_fifo_for_account(session, account.id)
        session.commit()

        before_c = _counts(session)
        before_d = _content_digest(session)
        with _ForbidDbWrites(engine):
            build_stock_report(
                session,
                symbols=["2330"],
                as_of=date(2024, 12, 31),
                today=date(2024, 12, 31),
            )
        assert _counts(session) == before_c
        assert _content_digest(session) == before_d
    finally:
        session.close()


def test_sh25_all_symbols_and_master_only_empty(tmp_path) -> None:
    """SH-25／IDCR-S2-N04：全部有交易代號；主檔-only 不造假。"""
    from backend.services.stock_report_service import build_stock_report

    session, _engine = _make_session(tmp_path)
    try:
        account, batch_id = _seed_account(session, label="S3K", broker_name="券商甲")
        _add_trade(
            session,
            account=account,
            batch_id=batch_id,
            row_index=1,
            side="BUY",
            qty=10,
            price="10",
            day="2024-01-01",
            symbol="2330",
        )
        _add_trade(
            session,
            account=account,
            batch_id=batch_id,
            row_index=2,
            side="BUY",
            qty=20,
            price="20",
            day="2024-01-02",
            symbol="2317",
            name="鴻海",
        )
        session.add(StockMaster(stock_id="8888", stock_name="僅主檔", industry=None))
        session.commit()
        match_fifo_for_account(session, account.id)
        session.commit()

        all_result = build_stock_report(
            session,
            symbols=None,
            as_of=date(2024, 12, 31),
            today=date(2024, 12, 31),
        )
        assert set(all_result.symbols) == {"2317", "2330"}
        assert "8888" not in all_result.symbols
        assert all(ln.row.symbol != "8888" for ln in all_result.lines)

        master_only = build_stock_report(
            session,
            symbols=["8888"],
            as_of=date(2024, 12, 31),
            today=date(2024, 12, 31),
        )
        assert master_only.symbols == ("8888",)
        assert master_only.lines == ()
        assert master_only.stock_summaries == ()
    finally:
        session.close()
