"""FR-13 Stage 4：個股 Excel 匯出契約測（SH-26～28／30／33～37）。

SOURCE: SYNTHETIC_CONTRACT — 僅 disposable／tmp DB；非正式 DB。
"""

from __future__ import annotations

import hashlib
import inspect
import uuid
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Self

import pytest
from openpyxl import load_workbook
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
        filename="fr13_s4.xls",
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
    name: str = "台積電",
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
        name=name,
        trade_date=day,
        side=side,
        trade_type="CASH",
        currency=currency,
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
    parts = [
        repr(
            session.execute(
                select(
                    TradeRow.id,
                    TradeRow.symbol,
                    TradeRow.quantity,
                    TradeRow.unit_price_txt,
                ).order_by(TradeRow.id)
            ).all()
        ),
        repr(
            session.execute(
                select(
                    AllocationRun.id,
                    AllocationRun.input_fingerprint,
                    AllocationRun.status,
                ).order_by(AllocationRun.id)
            ).all()
        ),
        repr(
            session.execute(
                select(
                    FifoAllocation.id,
                    FifoAllocation.allocated_quantity,
                ).order_by(FifoAllocation.id)
            ).all()
        ),
    ]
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


def _make_session(tmp_path: Path):
    db_path = tmp_path / "fr13_stage4.db"
    engine = init_db(db_path)
    return make_session_factory(engine)(), engine


def _seed_partial_clear(session) -> Account:
    account, batch_id = _seed_account(session, label="S4A", broker_name="券商甲")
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
        symbol="2330",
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
        symbol="2330",
    )
    _add_trade(
        session,
        account=account,
        batch_id=batch_id,
        row_index=3,
        side="BUY",
        qty=100,
        price="10",
        day="2024-01-01",
        commission="5",
        symbol="0050",
        name="元大台灣50",
    )
    session.add(StockMaster(stock_id="2330", stock_name="台積電", industry=None))
    session.commit()
    match_fifo_for_account(session, account.id)
    session.commit()
    return account


def test_stage4_module_importable_for_red_baseline() -> None:
    """收集期應能找到 Stage 4 匯出模組（RED：缺模組則失敗）。"""
    import backend.services.stock_report_export_service as mod

    assert hasattr(mod, "export_stock_report_xlsx")


def test_sh26_per_stock_workbook_layout(tmp_path: Path) -> None:
    """SH-26：預設每股一本；必要工作表齊全。"""
    from backend.services.stock_report_export_service import export_stock_report_xlsx

    session, _engine = _make_session(tmp_path)
    try:
        _seed_partial_clear(session)
        out = tmp_path / "out_per"
        paths = export_stock_report_xlsx(
            session,
            output_dir=out,
            symbols=["2330", "0050"],
            as_of=date(2024, 12, 31),
            today=date(2024, 12, 31),
            layout="per_stock",
        )
        assert len(paths) == 2
        assert all(p.exists() for p in paths)
        names = {p.name for p in paths}
        assert any("2330" in n for n in names)
        assert any("0050" in n for n in names)
        wb = load_workbook(next(p for p in paths if "2330" in p.name), data_only=False)
        for sheet in ("個股摘要", "原始交易", "已結清明細", "未結清明細", "FIFO例外明細"):
            assert sheet in wb.sheetnames
    finally:
        session.close()


def test_sh27_merged_sheets_per_symbol(tmp_path: Path) -> None:
    """SH-27：合併一本；每股票一 Sheet；不遺漏。"""
    from backend.services.stock_report_export_service import export_stock_report_xlsx

    session, _engine = _make_session(tmp_path)
    try:
        _seed_partial_clear(session)
        paths = export_stock_report_xlsx(
            session,
            output_dir=tmp_path / "out_merged",
            symbols=["2330", "0050"],
            as_of=date(2024, 12, 31),
            today=date(2024, 12, 31),
            layout="merged",
        )
        assert len(paths) == 1
        wb = load_workbook(paths[0], data_only=False)
        assert "彙總摘要" in wb.sheetnames
        assert "原始交易" in wb.sheetnames
        assert "FIFO例外明細" in wb.sheetnames
        assert "2330" in wb.sheetnames
        assert "0050" in wb.sheetnames
    finally:
        session.close()


def test_sh28_sh30_values_match_stage3_and_blank_unsettled(tmp_path: Path) -> None:
    """SH-28／SH-30：Excel 數值≡Stage3；未結清損益真正空白。"""
    from backend.services.stock_report_export_service import export_stock_report_xlsx
    from backend.services.stock_report_service import build_stock_report

    session, _engine = _make_session(tmp_path)
    try:
        _seed_partial_clear(session)
        model = build_stock_report(
            session,
            symbols=["2330"],
            as_of=date(2024, 12, 31),
            today=date(2024, 12, 31),
        )
        paths = export_stock_report_xlsx(
            session,
            output_dir=tmp_path / "out_val",
            symbols=["2330"],
            as_of=date(2024, 12, 31),
            today=date(2024, 12, 31),
            layout="per_stock",
        )
        wb = load_workbook(paths[0], data_only=False)
        settled_ws = wb["已結清明細"]
        unsettled_ws = wb["未結清明細"]
        settled_model = [ln for ln in model.lines if ln.settled]
        unsettled_model = [ln for ln in model.lines if not ln.settled]
        assert settled_ws.max_row - 1 == len(settled_model)
        assert unsettled_ws.max_row - 1 == len(unsettled_model)

        # 成本 P=16、損益 R=18（1-based）
        excel_costs = [
            Decimal(str(settled_ws.cell(r, 16).value))
            for r in range(2, settled_ws.max_row + 1)
        ]
        model_costs = [ln.row.cost for ln in settled_model]
        assert excel_costs == model_costs

        for r in range(2, unsettled_ws.max_row + 1):
            profit_cell = unsettled_ws.cell(r, 18)
            income_cell = unsettled_ws.cell(r, 17)
            sell_date_cell = unsettled_ws.cell(r, 2)
            assert profit_cell.value is None
            assert income_cell.value is None
            assert sell_date_cell.value is None
            assert profit_cell.value is None
            assert profit_cell.value != 0
            assert profit_cell.value != "0"
    finally:
        session.close()


def test_sh33_allow_partial_draft_and_exceptions(tmp_path: Path) -> None:
    """SH-33：Allow Partial → DRAFT 檔名＋例外列；完整模式擋。"""
    from backend.services.stock_report_export_service import export_stock_report_xlsx

    session, _engine = _make_session(tmp_path)
    try:
        account, batch_id = _seed_account(session, label="S4E", broker_name="券商乙")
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
            symbol="2330",
        )
        session.commit()
        match_fifo_for_account(session, account.id)
        session.commit()

        with pytest.raises(TradingReportError):
            export_stock_report_xlsx(
                session,
                output_dir=tmp_path / "blocked",
                symbols=["2330"],
                as_of=date(2024, 12, 31),
                today=date(2024, 12, 31),
                allow_partial=False,
            )

        paths = export_stock_report_xlsx(
            session,
            output_dir=tmp_path / "draft",
            symbols=["2330"],
            as_of=date(2024, 12, 31),
            today=date(2024, 12, 31),
            allow_partial=True,
            layout="per_stock",
        )
        assert len(paths) == 1
        assert "DRAFT" in paths[0].name
        wb = load_workbook(paths[0], data_only=False)
        exc = wb["FIFO例外明細"]
        assert exc.max_row >= 2
    finally:
        session.close()


def test_sh34_leading_zero_text(tmp_path: Path) -> None:
    """SH-34：代號前導零以文字保留。"""
    from backend.services.stock_report_export_service import export_stock_report_xlsx

    session, _engine = _make_session(tmp_path)
    try:
        _seed_partial_clear(session)
        paths = export_stock_report_xlsx(
            session,
            output_dir=tmp_path / "zero",
            symbols=["0050"],
            as_of=date(2024, 12, 31),
            today=date(2024, 12, 31),
            layout="per_stock",
        )
        wb = load_workbook(paths[0], data_only=False)
        ws = wb["未結清明細"]
        cell = ws.cell(2, 3)
        assert str(cell.value) == "0050"
        assert cell.number_format == "@"
    finally:
        session.close()


def test_sh35_no_overwrite(tmp_path: Path) -> None:
    """SH-35：連續匯出不覆寫。"""
    from backend.services.stock_report_export_service import export_stock_report_xlsx

    session, _engine = _make_session(tmp_path)
    try:
        _seed_partial_clear(session)
        out = tmp_path / "nowrite"
        # 固定 when 以逼出同名衝突
        from datetime import datetime

        when = datetime(2024, 12, 31, 12, 0, 0)
        p1 = export_stock_report_xlsx(
            session,
            output_dir=out,
            symbols=["2330"],
            as_of=date(2024, 12, 31),
            today=date(2024, 12, 31),
            layout="per_stock",
            when=when,
        )[0]
        p1.write_bytes(p1.read_bytes() + b"marker")
        size1 = p1.stat().st_size
        p2 = export_stock_report_xlsx(
            session,
            output_dir=out,
            symbols=["2330"],
            as_of=date(2024, 12, 31),
            today=date(2024, 12, 31),
            layout="per_stock",
            when=when,
        )[0]
        assert p1 != p2
        assert p1.exists()
        assert p1.stat().st_size == size1
        assert p2.exists()
    finally:
        session.close()


def test_sh36_zero_write_no_fifo(tmp_path: Path) -> None:
    """SH-36：匯出零寫入且不呼叫 FIFO。"""
    import backend.services.stock_report_export_service as mod
    from backend.services.stock_report_export_service import export_stock_report_xlsx

    src = inspect.getsource(mod)
    assert "run_fifo(" not in src
    assert "match_fifo_for_account(" not in src

    session, engine = _make_session(tmp_path)
    try:
        _seed_partial_clear(session)
        before_c = _counts(session)
        before_d = _content_digest(session)
        with _ForbidDbWrites(engine):
            export_stock_report_xlsx(
                session,
                output_dir=tmp_path / "zw",
                symbols=["2330"],
                as_of=date(2024, 12, 31),
                today=date(2024, 12, 31),
            )
        assert _counts(session) == before_c
        assert _content_digest(session) == before_d
    finally:
        session.close()


def test_sh37_multi_currency_summary_rows(tmp_path: Path) -> None:
    """SH-37：多幣別分列；無跨幣別合計。"""
    from backend.services.stock_report_export_service import export_stock_report_xlsx

    session, _engine = _make_session(tmp_path)
    try:
        account, batch_id = _seed_account(session, label="S4C", broker_name="券商丙")
        _add_trade(
            session,
            account=account,
            batch_id=batch_id,
            row_index=1,
            side="BUY",
            qty=10,
            price="100",
            day="2024-01-01",
            currency="TWD",
            symbol="2330",
        )
        _add_trade(
            session,
            account=account,
            batch_id=batch_id,
            row_index=2,
            side="BUY",
            qty=5,
            price="50",
            day="2024-01-02",
            currency="USD",
            symbol="TSM",
            name="TSMC",
        )
        session.commit()
        match_fifo_for_account(session, account.id)
        session.commit()

        paths = export_stock_report_xlsx(
            session,
            output_dir=tmp_path / "ccy",
            symbols=["2330", "TSM"],
            as_of=date(2024, 12, 31),
            today=date(2024, 12, 31),
            layout="merged",
        )
        wb = load_workbook(paths[0], data_only=False)
        summary = wb["彙總摘要"]
        texts = []
        for row in summary.iter_rows(values_only=True):
            texts.extend(str(c) for c in row if c is not None)
        joined = " ".join(texts)
        assert "TWD" in joined
        assert "USD" in joined
        assert "跨幣別" not in joined
    finally:
        session.close()
