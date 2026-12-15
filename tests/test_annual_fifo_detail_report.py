"""FR-12 Stage 1：年度 FIFO 明細報表契約測（ANN-01～ANN-20；TEST_ONLY）。"""

from __future__ import annotations

import hashlib
import inspect
import uuid
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Self
from unittest.mock import patch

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
    TradeRow,
)
from backend.db.session import init_db, make_session_factory
from backend.domain.exceptions import TradingReportError
from backend.reports.field_schema import HEADERS
from backend.services.allocation_service import match_fifo_for_account
from backend.services.fifo_matcher import MATCH_TYPE_SAME_DAY, MATCH_TYPE_STANDARD, run_fifo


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
        filename="ann_test.xls",
        profile_id="statement_html_v1",
        profile_version=1,
        status="completed",
    )
    session.add_all([account, batch])
    session.flush()
    return account, batch.id


def _as_date(value: object) -> date:
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    if hasattr(value, "date"):
        return value.date()  # datetime
    raise AssertionError(f"非日期：{value!r}")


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
    """受年報路徑影響之表內容指紋（不只筆數）。"""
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
                    TradeRow.gross_amount_txt,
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
                    AllocationRun.algorithm_version,
                    AllocationRun.input_fingerprint,
                    AllocationRun.status,
                    AllocationRun.started_at_utc,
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
                    FifoAllocation.sequence_no,
                    FifoAllocation.match_type,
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
                    ReconciliationIssueRow.severity,
                    ReconciliationIssueRow.detail_json,
                ).order_by(ReconciliationIssueRow.id)
            ).all()
        )
    )
    parts.append(
        repr(
            session.execute(
                select(
                    OpeningLotRow.id,
                    OpeningLotRow.account_id,
                    OpeningLotRow.symbol,
                    OpeningLotRow.buy_date,
                    OpeningLotRow.quantity,
                    OpeningLotRow.unit_cost_txt,
                    OpeningLotRow.status,
                ).order_by(OpeningLotRow.id)
            ).all()
        )
    )
    parts.append(
        repr(
            session.execute(
                select(
                    ReportRun.id,
                    ReportRun.allocation_run_id,
                    ReportRun.report_type,
                    ReportRun.file_path,
                    ReportRun.file_sha256,
                    ReportRun.status,
                ).order_by(ReportRun.id)
            ).all()
        )
    )
    return hashlib.sha256("\n".join(parts).encode()).hexdigest()


def _hash_allocs(session) -> str:
    rows = session.execute(
        select(
            FifoAllocation.id,
            FifoAllocation.run_id,
            FifoAllocation.buy_trade_id,
            FifoAllocation.sell_trade_id,
            FifoAllocation.allocated_quantity,
            FifoAllocation.sequence_no,
            FifoAllocation.match_type,
        ).order_by(FifoAllocation.id)
    ).all()
    return hashlib.sha256(repr(rows).encode()).hexdigest()


class _ForbidDbWrites:
    """SQL 執行監測：報表期間禁止 INSERT／UPDATE／DELETE／REPLACE。"""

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


def test_ann_module_importable_for_red_baseline() -> None:
    """收集期應能找到年報模組（RED：缺模組則失敗）。"""
    import backend.services.annual_report_service as mod

    assert hasattr(mod, "generate_annual_detail_report")
    assert hasattr(mod, "resolve_annual_as_of")


def test_ann_01_02_05_06_18_buy_year_asof_partial_blank(
    db_session, tmp_path: Path
) -> None:
    """ANN-01/02/05/06/18：買入年歸屬、截止日部分結清、費用落點、未結清留白。"""
    from backend.services.annual_report_service import generate_annual_detail_report

    account, batch_id = _seed_account(
        db_session, label="ANN_A", broker_name="TEST_BROKER_A"
    )
    _add_trade(
        db_session,
        account=account,
        batch_id=batch_id,
        row_index=1,
        side="BUY",
        qty=1000,
        price="10",
        day="2025-03-01",
        commission="20",
    )
    _add_trade(
        db_session,
        account=account,
        batch_id=batch_id,
        row_index=2,
        side="SELL",
        qty=600,
        price="12",
        day="2025-06-01",
        tax="30",
        commission="18",
    )
    _add_trade(
        db_session,
        account=account,
        batch_id=batch_id,
        row_index=3,
        side="SELL",
        qty=400,
        price="13",
        day="2026-02-01",
        tax="20",
        commission="15",
    )
    db_session.commit()
    match_fifo_for_account(db_session, account.id)
    db_session.commit()

    before = _counts(db_session)
    digest = _content_digest(db_session)
    out = tmp_path / "out_ann"
    engine = db_session.get_bind()
    assert isinstance(engine, Engine)
    with _ForbidDbWrites(engine):
        path = generate_annual_detail_report(
            db_session,
            report_year=2025,
            as_of=date(2025, 12, 31),
            output_dir=out,
            account_labels=["ANN_A"],
            today=date(2026, 6, 1),
        )
    db_session.rollback()
    assert before == _counts(db_session)
    assert digest == _content_digest(db_session)

    wb = load_workbook(path, data_only=False)
    detail = wb["交易明細"]
    assert [detail.cell(1, c).value for c in range(1, 24)] == HEADERS
    # 無底部合計關鍵字
    for r in range(2, (detail.max_row or 1) + 1):
        for c in range(1, 24):
            val = detail.cell(r, c).value
            if isinstance(val, str):
                assert "合計" not in val and "總合" not in val

    data_rows = list(range(2, (detail.max_row or 1) + 1))
    assert len(data_rows) == 2  # 600 已結清 + 400 未結清
    settled = None
    open_row = None
    for r in data_rows:
        sell_date = detail.cell(r, 2).value
        buy_qty = detail.cell(r, 7).value
        if sell_date is None:
            open_row = r
            assert buy_qty == 400
            # 真正空白
            assert detail.cell(r, 9).value is None  # 賣價
            assert detail.cell(r, 17).value is None  # 收入
            assert detail.cell(r, 18).value is None  # 損益
            assert detail.cell(r, 19).value is None  # 獲利率
            assert detail.cell(r, 16).value is not None  # 成本
            assert float(detail.cell(r, 16).value) > 0
        else:
            settled = r
            assert buy_qty == 600
            assert detail.cell(r, 18).value is not None
    assert settled is not None and open_row is not None
    # 代號文字前導零
    assert detail.cell(settled, 3).value == "0050"
    assert detail.cell(settled, 3).number_format == "@"
    # 買費應落在截止日片段第一列（已結清 600）
    assert float(detail.cell(settled, 8).value) == 20.0
    assert float(detail.cell(open_row, 8).value) == 0.0

    assert "年度摘要" in wb.sheetnames


def test_ann_04_asof_projection_matches_cutoff_fifo(db_session, tmp_path: Path) -> None:
    """ANN-04：歸檔 as-of 投影 ≡ 僅用 ≤as_of 交易 FIFO（測試可跑 FIFO；報表路徑不可）。"""
    from backend.services.annual_report_service import (
        generate_annual_detail_report,
        project_annual_rows_for_account,
    )

    account, batch_id = _seed_account(
        db_session, label="ANN_EQ", broker_name="TEST_EQ"
    )
    _add_trade(
        db_session,
        account=account,
        batch_id=batch_id,
        row_index=1,
        side="BUY",
        qty=1000,
        price="10",
        day="2025-01-10",
    )
    _add_trade(
        db_session,
        account=account,
        batch_id=batch_id,
        row_index=2,
        side="SELL",
        qty=400,
        price="11",
        day="2025-05-10",
        tax="10",
    )
    _add_trade(
        db_session,
        account=account,
        batch_id=batch_id,
        row_index=3,
        side="SELL",
        qty=600,
        price="12",
        day="2026-01-10",
        tax="15",
    )
    db_session.commit()
    match_fifo_for_account(db_session, account.id)
    db_session.commit()

    as_of = date(2025, 12, 31)
    archived = project_annual_rows_for_account(
        db_session, account_id=account.id, report_year=2025, as_of=as_of
    )

    # 獨立：僅 ≤as_of 交易重新 FIFO（TEST_ONLY 驗證路徑）
    from backend.domain.models import txt_to_decimal
    from backend.reports.detail_projector import (
        AllocationView,
        OpeningLotView,
        TradeView,
        project_detail_rows,
    )
    from backend.services.allocation_service import _opening_lots, _row_to_input
    from backend.services.report_service import _compute_unsold

    trade_rows = list(
        db_session.execute(
            select(TradeRow, RawRow.row_index)
            .join(RawRow, TradeRow.raw_row_id == RawRow.id)
            .where(TradeRow.account_id == account.id)
            .order_by(TradeRow.trade_date, RawRow.row_index, TradeRow.id)
        ).all()
    )
    inputs = [
        _row_to_input(r, source_order=row_index)
        for r, row_index in trade_rows
        if date.fromisoformat(r.trade_date) <= as_of
    ]
    lots = _opening_lots(db_session, account.id)
    result = run_fifo("eq-run", inputs, lots)
    # rebuild views from cutoff match
    all_trades = [r for r, _ in trade_rows]
    trade_views = [
        TradeView(
            trade_id=t.id,
            symbol=t.symbol,
            name=t.name,
            trade_date=date.fromisoformat(t.trade_date),
            side=t.side,
            quantity=t.quantity,
            unit_price=txt_to_decimal(t.unit_price_txt),
            gross_amount=txt_to_decimal(t.gross_amount_txt),
            commission=txt_to_decimal(t.commission_txt),
            tax=txt_to_decimal(t.tax_txt),
            interest=txt_to_decimal(t.interest_txt),
            broker_name="TEST_EQ",
            trade_type=t.trade_type,
        )
        for t in all_trades
        if date.fromisoformat(t.trade_date) <= as_of
    ]
    alloc_views = [
        AllocationView(
            allocation_id=a.allocation_id,
            buy_trade_id=a.buy_trade_id,
            opening_lot_id=a.opening_lot_id,
            sell_trade_id=a.sell_trade_id,
            quantity=a.quantity,
            sequence_no=a.sequence_no,
            match_type=a.match_type,
        )
        for a in result.allocations
    ]
    lot_views: list[OpeningLotView] = []
    unsold = _compute_unsold(trade_views, alloc_views, lot_views)
    cutoff_rows = [
        r
        for r in project_detail_rows(trade_views, alloc_views, unsold, lot_views)
        if r.buy_date.year == 2025
    ]

    assert len(archived.rows) == len(cutoff_rows)
    for a, b in zip(
        sorted(archived.rows, key=lambda r: (r.buy_qty, r.sell_date or date.max)),
        sorted(cutoff_rows, key=lambda r: (r.buy_qty, r.sell_date or date.max)),
        strict=True,
    ):
        assert a.buy_qty == b.buy_qty
        assert a.sell_date == b.sell_date
        assert a.cost == b.cost
        assert a.profit == b.profit

    # 正式匯出路徑不得呼叫 FIFO
    with (
        patch(
            "backend.services.allocation_service.match_fifo_for_account",
            side_effect=AssertionError("report must not match"),
        ),
        patch(
            "backend.services.fifo_matcher.run_fifo",
            side_effect=AssertionError("report must not run_fifo"),
        ),
    ):
        generate_annual_detail_report(
            db_session,
            report_year=2025,
            as_of=as_of,
            output_dir=tmp_path / "eq_out",
            account_labels=["ANN_EQ"],
            today=date(2026, 6, 1),
        )


def test_ann_03_year_prefilter_forbidden_vs_archived_projection(
    db_session, tmp_path: Path
) -> None:
    """ANN-03：前年度庫存優先被當年度賣出消耗；年報只納當年度 BUY 部位。

    獨立預期可區分：完整歸檔投影 vs 錯誤「先篩買入年再配」。
    """
    from backend.services.allocation_service import _row_to_input
    from backend.services.annual_report_service import generate_annual_detail_report

    account, batch_id = _seed_account(
        db_session, label="ANN03", broker_name="BR_ANN03"
    )
    buy_2024 = _add_trade(
        db_session,
        account=account,
        batch_id=batch_id,
        row_index=1,
        side="BUY",
        qty=1000,
        price="10",
        day="2024-06-01",
        commission="20",
        symbol="0050",
    )
    buy_2025 = _add_trade(
        db_session,
        account=account,
        batch_id=batch_id,
        row_index=2,
        side="BUY",
        qty=1000,
        price="20",
        day="2025-03-01",
        commission="25",
        symbol="0050",
    )
    sell_2025 = _add_trade(
        db_session,
        account=account,
        batch_id=batch_id,
        row_index=3,
        side="SELL",
        qty=1000,
        price="25",
        day="2025-09-01",
        tax="30",
        commission="18",
        symbol="0050",
    )
    db_session.commit()
    _run, result = match_fifo_for_account(db_session, account.id)
    db_session.commit()

    # 正確配對：賣出消耗 2024 庫存
    assert len(result.allocations) == 1
    assert result.allocations[0].buy_trade_id == buy_2024.id
    assert result.allocations[0].sell_trade_id == sell_2025.id
    assert result.allocations[0].quantity == 1000
    assert result.allocations[0].match_type == MATCH_TYPE_STANDARD

    path = generate_annual_detail_report(
        db_session,
        report_year=2025,
        as_of=date(2025, 12, 31),
        output_dir=tmp_path / "ann03",
        account_labels=["ANN03"],
        today=date(2026, 1, 1),
    )
    detail = load_workbook(path)["交易明細"]
    assert detail.max_row == 2
    # 僅 2025 BUY 未結清 1000@20；賣欄留白
    assert _as_date(detail.cell(2, 1).value) == date(2025, 3, 1)
    assert detail.cell(2, 7).value == 1000
    assert float(detail.cell(2, 6).value) == 20.0
    assert detail.cell(2, 2).value is None
    assert detail.cell(2, 18).value is None
    # 獨立成本：1000*20 + 買費 25
    assert float(detail.cell(2, 16).value) == 20025.0

    # 錯誤路徑：只取買入年=2025 的 BUY＋同年 SELL 再 FIFO → 會把 2025 買當成已結清
    trade_rows = list(
        db_session.execute(
            select(TradeRow, RawRow.row_index)
            .join(RawRow, TradeRow.raw_row_id == RawRow.id)
            .where(TradeRow.account_id == account.id)
            .order_by(TradeRow.trade_date, RawRow.row_index, TradeRow.id)
        ).all()
    )
    wrong_inputs = []
    for r, idx in trade_rows:
        if r.id == buy_2025.id or r.id == sell_2025.id:
            wrong_inputs.append(_row_to_input(r, source_order=idx))
    wrong = run_fifo("wrong-year-filter", wrong_inputs, [])
    assert len(wrong.allocations) == 1
    assert wrong.allocations[0].buy_trade_id == buy_2025.id
    assert wrong.allocations[0].quantity == 1000
    # 正確年報不得出現「已結清賣出」列（錯誤路徑會有）
    assert detail.cell(2, 2).value is None
    assert wrong.allocations[0].buy_trade_id != result.allocations[0].buy_trade_id


def test_ann_07_same_day_two_pass_preserved(db_session, tmp_path: Path) -> None:
    """ANN-07：明確觸發 Two-Pass 同日補沖；鎖配對來源／類型／財務。"""
    from backend.services.annual_report_service import generate_annual_detail_report

    account, batch_id = _seed_account(
        db_session, label="ANN_TP", broker_name="TEST_TP"
    )
    buy_prior = _add_trade(
        db_session,
        account=account,
        batch_id=batch_id,
        row_index=1,
        side="BUY",
        qty=600,
        price="10",
        day="2025-01-01",
        symbol="2330",
        commission="20",
    )
    sell = _add_trade(
        db_session,
        account=account,
        batch_id=batch_id,
        row_index=2,
        side="SELL",
        qty=1000,
        price="12",
        day="2025-03-20",
        symbol="2330",
        tax="10",
        commission="18",
    )
    buy_same = _add_trade(
        db_session,
        account=account,
        batch_id=batch_id,
        row_index=3,
        side="BUY",
        qty=400,
        price="11",
        day="2025-03-20",
        symbol="2330",
        commission="20",
    )
    db_session.commit()
    _run, result = match_fifo_for_account(db_session, account.id)
    db_session.commit()

    by_type: dict[str, int] = {}
    for a in result.allocations:
        by_type[a.match_type] = by_type.get(a.match_type, 0) + a.quantity
    assert by_type.get(MATCH_TYPE_STANDARD) == 600
    assert by_type.get(MATCH_TYPE_SAME_DAY) == 400
    pass1 = [a for a in result.allocations if a.match_type == MATCH_TYPE_STANDARD]
    pass2 = [a for a in result.allocations if a.match_type == MATCH_TYPE_SAME_DAY]
    assert len(pass1) == 1 and len(pass2) == 1
    assert pass1[0].buy_trade_id == buy_prior.id
    assert pass1[0].sell_trade_id == sell.id
    assert pass2[0].buy_trade_id == buy_same.id
    assert pass2[0].sell_trade_id == sell.id

    # 獨立財務預期（費用落點：買費在該 BUY 第一片段；賣費在該 SELL 第一片段＝Pass1）
    # Pass1：cost=600*10+20=6020；sell_gross=7200；income=7200-18-10=7172；profit=1152
    # Pass2：cost=400*11+20=4420；sell_gross=4800；income=4800；profit=380
    path = generate_annual_detail_report(
        db_session,
        report_year=2025,
        as_of=date(2025, 12, 31),
        output_dir=tmp_path / "tp",
        account_labels=["ANN_TP"],
        today=date(2026, 1, 1),
    )
    detail = load_workbook(path)["交易明細"]
    rows = []
    for r in range(2, (detail.max_row or 1) + 1):
        rows.append(
            {
                "buy_date": detail.cell(r, 1).value,
                "sell_date": detail.cell(r, 2).value,
                "buy_price": float(detail.cell(r, 6).value),
                "buy_qty": int(detail.cell(r, 7).value),
                "buy_fee": float(detail.cell(r, 8).value),
                "sell_fee": float(detail.cell(r, 11).value or 0),
                "tax": float(detail.cell(r, 12).value or 0),
                "cost": float(detail.cell(r, 16).value),
                "income": float(detail.cell(r, 17).value),
                "profit": float(detail.cell(r, 18).value),
                "note": detail.cell(r, 23).value,
            }
        )
    assert len(rows) == 2
    prior_row = next(x for x in rows if x["buy_qty"] == 600 and x["buy_price"] == 10.0)
    same_row = next(x for x in rows if x["buy_qty"] == 400 and x["buy_price"] == 11.0)
    assert _as_date(prior_row["buy_date"]) == date(2025, 1, 1)
    assert _as_date(same_row["buy_date"]) == date(2025, 3, 20)
    assert _as_date(prior_row["sell_date"]) == date(2025, 3, 20)
    assert _as_date(same_row["sell_date"]) == date(2025, 3, 20)
    assert prior_row["buy_fee"] == 20.0
    assert same_row["buy_fee"] == 20.0
    assert prior_row["sell_fee"] == 18.0 and prior_row["tax"] == 10.0
    assert same_row["sell_fee"] == 0.0 and same_row["tax"] == 0.0
    assert prior_row["cost"] == 6020.0
    assert same_row["cost"] == 4420.0
    assert prior_row["income"] == 7172.0
    assert same_row["income"] == 4800.0
    assert prior_row["profit"] == 1152.0
    assert same_row["profit"] == 380.0
    # 全數結清：備註不應誤標部分配對（契約允許 None）
    assert prior_row["note"] in (None, "")
    assert same_row["note"] in (None, "")


def test_ann_08_10_11_13_15_16_multi_account_freshness_zero_write(
    db_session, tmp_path: Path
) -> None:
    """ANN-08/10/11/13/15/16：多帳戶、過期拒絕、不回退、零寫入、重複匯出。"""
    from backend.services.annual_report_service import generate_annual_detail_report

    a1, b1 = _seed_account(db_session, label="A1", broker_name="BR_X1")
    a2, b2 = _seed_account(db_session, label="A2", broker_name="BR_X2")
    _add_trade(
        db_session, account=a1, batch_id=b1, row_index=1, side="BUY", qty=100, price="10", day="2025-01-01", symbol="1101"
    )
    _add_trade(
        db_session, account=a1, batch_id=b1, row_index=2, side="SELL", qty=100, price="11", day="2025-02-01", symbol="1101", tax="5"
    )
    _add_trade(
        db_session, account=a2, batch_id=b2, row_index=1, side="BUY", qty=200, price="20", day="2025-01-01", symbol="1101"
    )
    db_session.commit()
    match_fifo_for_account(db_session, a1.id)
    match_fifo_for_account(db_session, a2.id)
    db_session.commit()

    before = _counts(db_session)
    digest = _content_digest(db_session)
    out = tmp_path / "multi"
    engine = db_session.get_bind()
    assert isinstance(engine, Engine)
    with _ForbidDbWrites(engine):
        p1 = generate_annual_detail_report(
            db_session,
            report_year=2025,
            as_of=date(2025, 12, 31),
            output_dir=out,
            account_labels=["A1", "A2"],
            today=date(2026, 1, 1),
        )
        p2 = generate_annual_detail_report(
            db_session,
            report_year=2025,
            as_of=date(2025, 12, 31),
            output_dir=out,
            account_labels=["A1", "A2"],
            today=date(2026, 1, 1),
        )
    assert p1 != p2
    assert p1.exists() and p2.exists()
    assert before == _counts(db_session)
    assert digest == _content_digest(db_session)

    wb = load_workbook(p1)
    summary = wb["年度摘要"]
    text = " ".join(
        str(summary.cell(r, c).value or "")
        for r in range(1, (summary.max_row or 1) + 1)
        for c in range(1, (summary.max_column or 1) + 1)
    )
    assert "A1" in text and "A2" in text

    # 過期：新增交易後不重跑 FIFO
    _add_trade(
        db_session, account=a1, batch_id=b1, row_index=99, side="BUY", qty=50, price="9", day="2025-12-01", symbol="1216"
    )
    db_session.commit()
    # 再插入一個較舊無效 run 也不應被選用：最新仍是過期那次？實際上最新仍是舊 match，fingerprint 會因新 trade 過期
    with pytest.raises(TradingReportError, match="過期|fingerprint|配對"):
        generate_annual_detail_report(
            db_session,
            report_year=2025,
            as_of=date(2025, 12, 31),
            output_dir=tmp_path / "stale",
            account_labels=["A1"],
            today=date(2026, 1, 1),
        )


def test_ann_10_missing_run_rejected(db_session, tmp_path: Path) -> None:
    from backend.services.annual_report_service import generate_annual_detail_report

    account, batch_id = _seed_account(db_session, label="NO_RUN", broker_name="BR")
    _add_trade(
        db_session, account=account, batch_id=batch_id, row_index=1, side="BUY", qty=10, price="1", day="2025-01-01"
    )
    db_session.commit()
    with pytest.raises(TradingReportError, match="配對|AllocationRun|match fifo"):
        generate_annual_detail_report(
            db_session,
            report_year=2025,
            as_of=date(2025, 12, 31),
            output_dir=tmp_path / "norun",
            account_labels=["NO_RUN"],
            today=date(2026, 1, 1),
        )


def test_ann_11_does_not_fallback_older_run(db_session, tmp_path: Path) -> None:
    from backend.services.annual_report_service import generate_annual_detail_report

    account, batch_id = _seed_account(db_session, label="FB", broker_name="BR")
    _add_trade(
        db_session, account=account, batch_id=batch_id, row_index=1, side="BUY", qty=100, price="10", day="2025-01-01"
    )
    _add_trade(
        db_session, account=account, batch_id=batch_id, row_index=2, side="SELL", qty=100, price="11", day="2025-02-01", tax="1"
    )
    db_session.commit()
    match_fifo_for_account(db_session, account.id)
    db_session.commit()
    # 第二輪 match 後再弄髒最新 run 的 fingerprint
    run2, _ = match_fifo_for_account(db_session, account.id)
    db_session.commit()
    run2.input_fingerprint = "0" * 64
    db_session.commit()
    with pytest.raises(TradingReportError, match="過期|fingerprint|版本|有效"):
        generate_annual_detail_report(
            db_session,
            report_year=2025,
            as_of=date(2025, 12, 31),
            output_dir=tmp_path / "fb",
            account_labels=["FB"],
            today=date(2026, 1, 1),
        )


def test_ann_12_blocking_after_asof_does_not_taint(db_session, tmp_path: Path) -> None:
    """ANN-12：截止日後 SELL 的 blocking 不阻擋歷史年報。"""
    from backend.services.annual_report_service import generate_annual_detail_report

    account, batch_id = _seed_account(db_session, label="BLK", broker_name="BR")
    _add_trade(
        db_session, account=account, batch_id=batch_id, row_index=1, side="BUY", qty=100, price="10", day="2025-01-01"
    )
    _add_trade(
        db_session, account=account, batch_id=batch_id, row_index=2, side="SELL", qty=100, price="11", day="2025-06-01", tax="1"
    )
    # 2026 無庫存賣出 → blocking
    sell_future = _add_trade(
        db_session, account=account, batch_id=batch_id, row_index=3, side="SELL", qty=50, price="12", day="2026-03-01", tax="1"
    )
    db_session.commit()
    _run, result = match_fifo_for_account(db_session, account.id)
    db_session.commit()
    assert result.blocking
    path = generate_annual_detail_report(
        db_session,
        report_year=2025,
        as_of=date(2025, 12, 31),
        output_dir=tmp_path / "blk",
        account_labels=["BLK"],
        today=date(2026, 6, 1),
    )
    assert path.exists()
    # 若把未來 blocking 誤套到 2025 as_of 應失敗；此處應成功
    _ = sell_future


def test_ann_09_19_20_multicurrency_empty_year_illegal_asof(
    db_session, tmp_path: Path
) -> None:
    from backend.services.annual_report_service import (
        generate_annual_detail_report,
        resolve_annual_as_of,
    )

    account, batch_id = _seed_account(db_session, label="FX", broker_name="BR")
    _add_trade(
        db_session,
        account=account,
        batch_id=batch_id,
        row_index=1,
        side="BUY",
        qty=10,
        price="1",
        day="2024-01-01",
        currency="TWD",
        symbol="0050",
    )
    _add_trade(
        db_session,
        account=account,
        batch_id=batch_id,
        row_index=2,
        side="BUY",
        qty=10,
        price="1",
        day="2024-01-02",
        currency="USD",
        symbol="AAPL",
        name="Apple",
    )
    db_session.commit()
    match_fifo_for_account(db_session, account.id)
    db_session.commit()

    path = generate_annual_detail_report(
        db_session,
        report_year=2024,
        as_of=date(2024, 12, 31),
        output_dir=tmp_path / "fx",
        account_labels=["FX"],
        today=date(2026, 1, 1),
    )
    summary = load_workbook(path)["年度摘要"]
    blob = " ".join(
        str(summary.cell(r, c).value or "")
        for r in range(1, (summary.max_row or 1) + 1)
        for c in range(1, (summary.max_column or 1) + 1)
    )
    assert "TWD" in blob and "USD" in blob

    # 無 2025 買入列 → 僅表頭
    path2 = generate_annual_detail_report(
        db_session,
        report_year=2025,
        as_of=date(2025, 12, 31),
        output_dir=tmp_path / "empty",
        account_labels=["FX"],
        today=date(2026, 1, 1),
    )
    detail = load_workbook(path2)["交易明細"]
    assert detail.max_row == 1

    with pytest.raises(TradingReportError):
        resolve_annual_as_of(2027, None, today=date(2026, 12, 1))
    with pytest.raises(TradingReportError):
        resolve_annual_as_of(2025, date(2025, 12, 31), today=date(2025, 6, 1))  # as_of 晚於今天
    # FR-17：跨年共同 as_of 允許（不再綁定買入年年底）
    assert resolve_annual_as_of(2025, date(2026, 1, 1), today=date(2026, 6, 1)) == date(
        2026, 1, 1
    )


def test_ann_14_source_does_not_call_fifo_engine() -> None:
    import backend.services.annual_report_service as mod

    src = inspect.getsource(mod)
    assert "run_fifo(" not in src
    assert "match_fifo_for_account(" not in src


def test_ann_14_runtime_guard_fifo_not_called(db_session, tmp_path: Path) -> None:
    """OR-N02／ANN-14：完整報表執行路徑 Runtime Guard（實際呼叫點）。"""
    import backend.services.allocation_service as alloc_mod
    import backend.services.fifo_matcher as fifo_mod
    from backend.services.annual_report_service import generate_annual_detail_report

    account, batch_id = _seed_account(db_session, label="RTG", broker_name="BR_RTG")
    _add_trade(
        db_session,
        account=account,
        batch_id=batch_id,
        row_index=1,
        side="BUY",
        qty=100,
        price="10",
        day="2025-01-01",
    )
    _add_trade(
        db_session,
        account=account,
        batch_id=batch_id,
        row_index=2,
        side="SELL",
        qty=50,
        price="11",
        day="2025-06-01",
        tax="1",
    )
    db_session.commit()
    match_fifo_for_account(db_session, account.id)
    db_session.commit()

    def boom_run(*_a, **_k):
        raise AssertionError("run_fifo 於年報路徑被呼叫")

    def boom_match(*_a, **_k):
        raise AssertionError("match_fifo_for_account 於年報路徑被呼叫")

    # 針對模組內實際可被呼叫之綁定（含 allocation_service 對 run_fifo 的引用）
    with (
        patch.object(fifo_mod, "run_fifo", side_effect=boom_run),
        patch.object(alloc_mod, "run_fifo", side_effect=boom_run),
        patch.object(alloc_mod, "match_fifo_for_account", side_effect=boom_match),
    ):
        path = generate_annual_detail_report(
            db_session,
            report_year=2025,
            as_of=date(2025, 12, 31),
            output_dir=tmp_path / "rtg",
            account_labels=["RTG"],
            today=date(2026, 1, 1),
        )
    assert path.exists()


def test_ann_13_snapshot_single_trade_load_and_transaction(
    db_session, tmp_path: Path
) -> None:
    """OR-N03／ANN-13：指紋與投影共用同一快照載入；transaction 已開啟。"""
    import backend.services.annual_report_service as mod

    account, batch_id = _seed_account(db_session, label="SNAP", broker_name="BR_SNAP")
    _add_trade(
        db_session,
        account=account,
        batch_id=batch_id,
        row_index=1,
        side="BUY",
        qty=100,
        price="10",
        day="2025-01-01",
    )
    _add_trade(
        db_session,
        account=account,
        batch_id=batch_id,
        row_index=2,
        side="SELL",
        qty=40,
        price="11",
        day="2025-05-01",
        tax="1",
    )
    db_session.commit()
    match_fifo_for_account(db_session, account.id)
    db_session.commit()

    load_calls = {"trades": 0, "lots": 0}
    real_trades = mod._load_trade_rows_ordered
    real_lots = mod._opening_lot_rows

    def count_trades(session, account_id: str):
        load_calls["trades"] += 1
        return real_trades(session, account_id)

    def count_lots(session, account_id: str):
        load_calls["lots"] += 1
        return real_lots(session, account_id)

    with (
        patch.object(mod, "_load_trade_rows_ordered", side_effect=count_trades),
        patch.object(mod, "_opening_lot_rows", side_effect=count_lots),
    ):
        proj = mod.project_annual_rows_for_account(
            db_session,
            account_id=account.id,
            report_year=2025,
            as_of=date(2025, 12, 31),
        )
    assert load_calls["trades"] == 1
    assert load_calls["lots"] == 1
    assert proj.rows
    assert db_session.in_transaction() or db_session.get_transaction() is not None

    # load_valid 內指紋所用 trades 與回傳投影資料一致（同一 run）
    _acct, run, trades, allocs, openings, issues, deferred = mod.load_valid_allocation_snapshot(
        db_session, account_id=account.id, as_of=date(2025, 12, 31)
    )
    assert run.id == proj.run_id
    assert {t.id for t in trades}
    assert allocs
    assert isinstance(openings, list)
    assert isinstance(issues, list)
    assert deferred == []


def test_ann_17_report_detail_unaffected(db_session, tmp_path: Path) -> None:
    from backend.services.report_service import generate_detail_report

    account, batch_id = _seed_account(db_session, label="DET", broker_name="BR")
    _add_trade(
        db_session, account=account, batch_id=batch_id, row_index=1, side="BUY", qty=100, price="10", day="2025-01-01"
    )
    _add_trade(
        db_session, account=account, batch_id=batch_id, row_index=2, side="SELL", qty=100, price="11", day="2025-02-01", tax="1"
    )
    db_session.commit()
    match_fifo_for_account(db_session, account.id)
    db_session.commit()
    xlsx, audit, exc = generate_detail_report(
        db_session, account.id, tmp_path / "detail", allow_partial=False
    )
    db_session.commit()
    assert xlsx.exists() and audit.exists() and exc.exists()
    report_count = db_session.scalar(select(func.count()).select_from(ReportRun)) or 0
    assert report_count >= 1


def test_ann_cli_annual_and_isolation(tmp_path: Path) -> None:
    from backend.cli import main

    db_path = tmp_path / "uat" / "ann_cli.db"
    db_path.parent.mkdir(parents=True)
    engine = init_db(db_path)
    Session = make_session_factory(engine)
    session = Session()
    try:
        account, batch_id = _seed_account(session, label="CLI", broker_name="BR")
        _add_trade(
            session, account=account, batch_id=batch_id, row_index=1, side="BUY", qty=100, price="10", day="2025-01-01"
        )
        _add_trade(
            session, account=account, batch_id=batch_id, row_index=2, side="SELL", qty=50, price="11", day="2025-06-01", tax="1"
        )
        session.commit()
        match_fifo_for_account(session, account.id)
        session.commit()
    finally:
        session.close()

    out = tmp_path / "cli_out"
    code = main(
        [
            "--db",
            str(db_path),
            "report",
            "annual",
            "--year",
            "2025",
            "--account",
            "CLI",
            "--as-of",
            "2025-12-31",
            "--output-dir",
            str(out),
        ]
    )
    assert code == 0
    files = list(out.glob("*.xlsx"))
    assert files
    detail = load_workbook(files[0])["交易明細"]
    assert detail.max_row >= 2
    assert detail.cell(2, 7).value in (50, 100)

    # 拒絕正式 trading.db 路徑名稱（非 uat）
    bad = tmp_path / "trading.db"
    init_db(bad)
    code_bad = main(
        [
            "--db",
            str(bad),
            "report",
            "annual",
            "--year",
            "2025",
            "--account",
            "CLI",
            "--output-dir",
            str(out),
        ]
    )
    assert code_bad == 1


def test_ann_cli_scope_mutex_and_broker_all_accounts(tmp_path: Path, capsys) -> None:
    """CR-N03／N04：CLI 互斥、broker／all-accounts／無效範圍／阻擋。"""
    from backend.cli import main

    db_path = tmp_path / "uat" / "ann_cli_scope.db"
    db_path.parent.mkdir(parents=True)
    engine = init_db(db_path)
    Session = make_session_factory(engine)
    session = Session()
    try:
        a1, b1 = _seed_account(session, label="S1", broker_name="BROKER_OK")
        a2, b2 = _seed_account(session, label="S2", broker_name="BROKER_OK")
        a3, b3 = _seed_account(session, label="S3", broker_name="BROKER_OTHER")
        for acct, batch, qty in ((a1, b1, 100), (a2, b2, 200), (a3, b3, 300)):
            _add_trade(
                session,
                account=acct,
                batch_id=batch,
                row_index=1,
                side="BUY",
                qty=qty,
                price="10",
                day="2025-01-01",
                symbol="1101",
            )
        session.commit()
        match_fifo_for_account(session, a1.id)
        match_fifo_for_account(session, a2.id)
        match_fifo_for_account(session, a3.id)
        session.commit()
        # a3 弄髒 fingerprint → 選 all／含該戶時應擋
        run3 = session.scalar(
            select(AllocationRun)
            .where(AllocationRun.account_id == a3.id)
            .order_by(AllocationRun.started_at_utc.desc())
        )
        assert run3 is not None
        run3.input_fingerprint = "f" * 64
        session.commit()
        digest_before = _content_digest(session)
    finally:
        session.close()

    out = tmp_path / "cli_scope_out"

    # 非法混用：非零 exit、有錯誤訊息、不產檔、不寫 DB
    code_mix = main(
        [
            "--db",
            str(db_path),
            "report",
            "annual",
            "--year",
            "2025",
            "--account",
            "S1",
            "--broker",
            "BROKER_OK",
            "--as-of",
            "2025-12-31",
            "--output-dir",
            str(out),
        ]
    )
    captured = capsys.readouterr()
    assert code_mix == 2
    assert "擇一" in captured.err or "不可混用" in captured.err
    assert list(out.glob("*.xlsx")) == []

    code_mix2 = main(
        [
            "--db",
            str(db_path),
            "report",
            "annual",
            "--year",
            "2025",
            "--broker",
            "BROKER_OK",
            "--all-accounts",
            "--output-dir",
            str(out),
        ]
    )
    assert code_mix2 == 2
    assert list(out.glob("*.xlsx")) == []

    code_none = main(
        [
            "--db",
            str(db_path),
            "report",
            "annual",
            "--year",
            "2025",
            "--output-dir",
            str(out),
        ]
    )
    assert code_none == 2

    # 單一 account
    out_one = tmp_path / "cli_one"
    assert (
        main(
            [
                "--db",
                str(db_path),
                "report",
                "annual",
                "--year",
                "2025",
                "--account",
                "S1",
                "--as-of",
                "2025-12-31",
                "--output-dir",
                str(out_one),
            ]
        )
        == 0
    )
    wb1 = load_workbook(next(out_one.glob("*.xlsx")))
    assert "S1" in " ".join(
        str(wb1["年度摘要"].cell(r, c).value or "")
        for r in range(1, 20)
        for c in range(1, 10)
    )
    assert "S2" not in " ".join(
        str(wb1["年度摘要"].cell(r, c).value or "")
        for r in range(9, 20)
        for c in range(1, 10)
    )

    # broker 範圍（僅 BROKER_OK 兩戶均有效）
    out_br = tmp_path / "cli_broker"
    assert (
        main(
            [
                "--db",
                str(db_path),
                "report",
                "annual",
                "--year",
                "2025",
                "--broker",
                "BROKER_OK",
                "--as-of",
                "2025-12-31",
                "--output-dir",
                str(out_br),
            ]
        )
        == 0
    )
    summary_br = load_workbook(next(out_br.glob("*.xlsx")))["年度摘要"]
    blob_br = " ".join(
        str(summary_br.cell(r, c).value or "")
        for r in range(1, (summary_br.max_row or 1) + 1)
        for c in range(1, (summary_br.max_column or 1) + 1)
    )
    assert "S1" in blob_br and "S2" in blob_br
    assert "S3" not in blob_br

    # 不存在帳戶
    out_missing = tmp_path / "cli_missing"
    code_missing = main(
        [
            "--db",
            str(db_path),
            "report",
            "annual",
            "--year",
            "2025",
            "--account",
            "NO_SUCH",
            "--output-dir",
            str(out_missing),
        ]
    )
    err_missing = capsys.readouterr().err
    assert code_missing == 1
    assert "找不到" in err_missing or "帳戶" in err_missing
    assert list(out_missing.glob("*.xlsx")) == []

    # all-accounts 含無效 run → 阻擋
    out_all = tmp_path / "cli_all"
    code_all = main(
        [
            "--db",
            str(db_path),
            "report",
            "annual",
            "--year",
            "2025",
            "--all-accounts",
            "--as-of",
            "2025-12-31",
            "--output-dir",
            str(out_all),
        ]
    )
    err_all = capsys.readouterr().err
    assert code_all == 1
    assert "過期" in err_all or "fingerprint" in err_all or "配對" in err_all
    assert list(out_all.glob("*.xlsx")) == []

    session2 = Session()
    try:
        assert _content_digest(session2) == digest_before
    finally:
        session2.close()


def test_ann_writer_reuses_detail_row_helper() -> None:
    """CR-N05：annual_writer 重用 write_detail_row_cells。"""
    import backend.reports.annual_writer as aw

    src = inspect.getsource(aw)
    assert "write_detail_row_cells" in src
    assert "from backend.reports.detail_writer import" in src


def test_ann_21_allow_partial_exports_matched_and_exceptions(
    db_session, tmp_path: Path
) -> None:
    """ANN-21：完整模式仍擋；--allow-partial 保留正常配對並輸出例外說明。"""
    from backend.services.annual_report_service import generate_annual_detail_report

    account, batch_id = _seed_account(db_session, label="PART", broker_name="BR_PART")
    _add_trade(
        db_session,
        account=account,
        batch_id=batch_id,
        row_index=1,
        side="BUY",
        qty=100,
        price="10",
        day="2025-01-01",
        symbol="1101",
        commission="20",
    )
    _add_trade(
        db_session,
        account=account,
        batch_id=batch_id,
        row_index=2,
        side="SELL",
        qty=100,
        price="11",
        day="2025-02-01",
        symbol="1101",
        tax="5",
        commission="10",
    )
    # 無庫存賣出 → INSUFFICIENT_PRIOR_BUYS
    _add_trade(
        db_session,
        account=account,
        batch_id=batch_id,
        row_index=3,
        side="SELL",
        qty=50,
        price="12",
        day="2025-06-01",
        symbol="1101",
        tax="3",
        commission="8",
    )
    db_session.commit()
    _run, result = match_fifo_for_account(db_session, account.id)
    db_session.commit()
    assert result.blocking
    assert any(i.issue_code == "INSUFFICIENT_PRIOR_BUYS" for i in result.issues)

    with pytest.raises(TradingReportError, match="blocking|allow-partial|配對"):
        generate_annual_detail_report(
            db_session,
            report_year=2025,
            as_of=date(2025, 12, 31),
            output_dir=tmp_path / "full_block",
            account_labels=["PART"],
            today=date(2026, 1, 1),
            allow_partial=False,
        )

    digest = _content_digest(db_session)
    engine = db_session.get_bind()
    assert isinstance(engine, Engine)
    with _ForbidDbWrites(engine):
        path = generate_annual_detail_report(
            db_session,
            report_year=2025,
            as_of=date(2025, 12, 31),
            output_dir=tmp_path / "partial_ok",
            account_labels=["PART"],
            today=date(2026, 1, 1),
            allow_partial=True,
        )
    db_session.rollback()
    assert digest == _content_digest(db_session)
    assert "DRAFT" in path.name

    wb = load_workbook(path)
    assert "交易明細" in wb.sheetnames
    assert "年度摘要" in wb.sheetnames
    assert "FIFO例外明細" in wb.sheetnames
    detail = wb["交易明細"]
    # 正常配對 100 股不得因另一筆例外而消失
    assert (detail.max_row or 1) >= 2
    assert detail.cell(2, 7).value == 100
    assert detail.cell(2, 2).value is not None
    # 未配對 SELL 不得出現虛構買入列於主明細
    for r in range(2, (detail.max_row or 1) + 1):
        assert detail.cell(r, 7).value != 50 or detail.cell(r, 2).value is not None

    exc = wb["FIFO例外明細"]
    assert exc.max_row >= 2
    codes = {exc.cell(r, 8).value for r in range(2, (exc.max_row or 1) + 1)}
    assert "INSUFFICIENT_PRIOR_BUYS" in codes
    assert any(
        isinstance(exc.cell(r, 10).value, str) and "未配對" in str(exc.cell(r, 10).value)
        for r in range(2, (exc.max_row or 1) + 1)
    )
    summary = wb["年度摘要"]
    assert summary["B5"].value == "DRAFT_PARTIAL"
    assert "DRAFT" in str(summary["B6"].value)


def test_ann_21_allow_partial_still_rejects_stale_run(db_session, tmp_path: Path) -> None:
    """ANN-21：allow-partial 不得繞過過期 AllocationRun。"""
    from backend.services.annual_report_service import generate_annual_detail_report

    account, batch_id = _seed_account(db_session, label="STALE_P", broker_name="BR")
    _add_trade(
        db_session, account=account, batch_id=batch_id, row_index=1, side="BUY", qty=10, price="1", day="2025-01-01"
    )
    db_session.commit()
    run, _ = match_fifo_for_account(db_session, account.id)
    db_session.commit()
    run.input_fingerprint = "a" * 64
    db_session.commit()
    with pytest.raises(TradingReportError, match="過期|fingerprint"):
        generate_annual_detail_report(
            db_session,
            report_year=2025,
            as_of=date(2025, 12, 31),
            output_dir=tmp_path / "stale_p",
            account_labels=["STALE_P"],
            today=date(2026, 1, 1),
            allow_partial=True,
        )


def test_ann_cli_allow_partial_all_accounts(tmp_path: Path) -> None:
    """CLI：all-accounts + allow-partial 合併一本 DRAFT。"""
    from backend.cli import main

    db_path = tmp_path / "uat" / "ann_partial_cli.db"
    db_path.parent.mkdir(parents=True)
    engine = init_db(db_path)
    Session = make_session_factory(engine)
    session = Session()
    try:
        a1, b1 = _seed_account(session, label="P1", broker_name="BR_OK")
        a2, b2 = _seed_account(session, label="P2", broker_name="BR_BAD")
        _add_trade(
            session, account=a1, batch_id=b1, row_index=1, side="BUY", qty=100, price="10", day="2025-01-01"
        )
        _add_trade(
            session,
            account=a1,
            batch_id=b1,
            row_index=2,
            side="SELL",
            qty=100,
            price="11",
            day="2025-02-01",
            tax="1",
        )
        _add_trade(
            session, account=a2, batch_id=b2, row_index=1, side="BUY", qty=50, price="10", day="2025-01-01"
        )
        _add_trade(
            session,
            account=a2,
            batch_id=b2,
            row_index=2,
            side="SELL",
            qty=80,
            price="12",
            day="2025-03-01",
            tax="1",
        )
        session.commit()
        match_fifo_for_account(session, a1.id)
        match_fifo_for_account(session, a2.id)
        session.commit()
    finally:
        session.close()

    out = tmp_path / "cli_partial"
    code_full = main(
        [
            "--db",
            str(db_path),
            "report",
            "annual",
            "--year",
            "2025",
            "--all-accounts",
            "--as-of",
            "2025-12-31",
            "--output-dir",
            str(out / "full"),
        ]
    )
    assert code_full == 1
    assert list((out / "full").glob("*.xlsx")) == []

    code = main(
        [
            "--db",
            str(db_path),
            "report",
            "annual",
            "--year",
            "2025",
            "--all-accounts",
            "--allow-partial",
            "--as-of",
            "2025-12-31",
            "--output-dir",
            str(out / "partial"),
        ]
    )
    assert code == 0
    files = list((out / "partial").glob("*.xlsx"))
    assert len(files) == 1
    assert "DRAFT" in files[0].name
    wb = load_workbook(files[0])
    blob = " ".join(
        str(wb["年度摘要"].cell(r, c).value or "")
        for r in range(1, 20)
        for c in range(1, 10)
    )
    assert "P1" in blob and "P2" in blob
    assert wb["FIFO例外明細"].max_row >= 2
