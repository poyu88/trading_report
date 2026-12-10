"""FR-15 Stage 2：自 DB／有效 Allocation 產生 MARGIN Finance Projection（唯讀）。"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.config import ALGORITHM_VERSION
from backend.db.models import (
    AllocationRun,
    FifoAllocation,
    OpeningLotRow,
    RawRow,
    ReconciliationIssueRow,
    TradeRow,
)
from backend.domain.models import (
    Allocation,
    LotRemaining,
    OpeningLot,
    ReconciliationIssue,
    txt_to_decimal,
)
from backend.services.allocation_service import _row_to_input
from backend.services.fifo_matcher import (
    ISSUE_MARGIN_EXCLUDED_FROM_FIFO,
    input_fingerprint,
)
from backend.services.margin_finance import (
    ISSUE_MARGIN_STAGE1_EXCLUSION_RUN,
    MarginFinanceProjection,
    MarginTradeAmounts,
    project_margin_finance,
)


def _trade_to_amounts(row: TradeRow) -> MarginTradeAmounts:
    net_raw = row.net_settlement_txt
    if net_raw is None or str(net_raw).strip() == "":
        net: Decimal | None = None
    else:
        net = txt_to_decimal(str(net_raw))
    return MarginTradeAmounts(
        trade_id=row.id,
        side=row.side,
        trade_type=row.trade_type,
        symbol=row.symbol,
        quantity=int(row.quantity),
        unit_price=txt_to_decimal(row.unit_price_txt),
        gross_amount=txt_to_decimal(row.gross_amount_txt),
        commission=txt_to_decimal(row.commission_txt),
        tax=txt_to_decimal(row.tax_txt),
        interest=txt_to_decimal(row.interest_txt),
        net_settlement=net,
    )


def _load_fingerprint_inputs(
    session: Session, account_id: str
) -> tuple[list, list[OpeningLot]]:
    """與 match_fifo_for_account／annual_report 一致：source_order＝RawRow.row_index。"""
    trade_rows = list(
        session.execute(
            select(TradeRow, RawRow.row_index)
            .join(RawRow, TradeRow.raw_row_id == RawRow.id)
            .where(TradeRow.account_id == account_id)
            .order_by(TradeRow.trade_date, RawRow.row_index, TradeRow.id)
        ).all()
    )
    # 與 allocation_service.match_fifo_for_account 相同：source_order 為 row_index
    inputs = [_row_to_input(r, source_order=row_index) for r, row_index in trade_rows]
    lots = [
        OpeningLot(
            lot_id=o.id,
            account_id=o.account_id,
            symbol=o.symbol,
            currency=o.currency,
            buy_date=date.fromisoformat(o.buy_date),
            quantity=o.quantity,
            unit_cost=txt_to_decimal(o.unit_cost_txt),
            approval_note=o.approval_note,
            source_reference=o.source_reference,
        )
        for o in session.scalars(
            select(OpeningLotRow).where(
                OpeningLotRow.account_id == account_id,
                OpeningLotRow.status == "approved",
            )
        )
    ]
    return inputs, lots


def run_has_stage1_margin_exclusion(session: Session, run_id: str) -> bool:
    """Stage 1 排除 MARGIN 的歷史 Run（Evidence 保留；不得當有效完整配對）。"""
    row = session.scalar(
        select(ReconciliationIssueRow.id).where(
            ReconciliationIssueRow.run_id == run_id,
            ReconciliationIssueRow.issue_code == ISSUE_MARGIN_EXCLUDED_FROM_FIFO,
        )
    )
    return row is not None


_USABLE_ALLOCATION_RUN_STATUSES = frozenset({"completed", "completed_with_warnings"})


def assert_run_usable_for_margin_finance(
    session: Session, run: AllocationRun, account_id: str
) -> ReconciliationIssue | None:
    """檢查 Run 是否可供 Stage 2 本金投影；否則回傳 blocking issue（不刪歷史）。"""
    if run.account_id != account_id:
        return ReconciliationIssue(
            issue_code="MARGIN_RUN_ACCOUNT_MISMATCH",
            severity="blocking",
            detail={"run_id": run.id, "account_id": account_id},
        )
    if run.status not in _USABLE_ALLOCATION_RUN_STATUSES:
        return ReconciliationIssue(
            issue_code="MARGIN_RUN_STATUS_NOT_USABLE",
            severity="blocking",
            detail={
                "run_id": run.id,
                "status": run.status,
                "usable": sorted(_USABLE_ALLOCATION_RUN_STATUSES),
                "message": (
                    "AllocationRun 未完成或不合法，不得作為有效完整配對；"
                    "請重新執行 FIFO（不刪除歷史 Evidence）"
                ),
            },
        )
    if run.algorithm_version != ALGORITHM_VERSION:
        return ReconciliationIssue(
            issue_code="MARGIN_RUN_STALE_ALGORITHM",
            severity="blocking",
            detail={
                "run_id": run.id,
                "run_version": run.algorithm_version,
                "current": ALGORITHM_VERSION,
                "message": "請重新執行 FIFO 配對",
            },
        )
    inputs, lots = _load_fingerprint_inputs(session, account_id)
    expected = input_fingerprint(inputs, lots)
    if run.input_fingerprint != expected:
        return ReconciliationIssue(
            issue_code="MARGIN_RUN_STALE_FINGERPRINT",
            severity="blocking",
            detail={
                "run_id": run.id,
                "message": "配對已過期；請重新執行 FIFO 配對",
            },
        )
    if run_has_stage1_margin_exclusion(session, run.id):
        return ReconciliationIssue(
            issue_code=ISSUE_MARGIN_STAGE1_EXCLUSION_RUN,
            severity="blocking",
            detail={
                "run_id": run.id,
                "message": (
                    "此 AllocationRun 含 Stage 1 MARGIN_EXCLUDED_FROM_FIFO；"
                    "不得視為 Stage 2 有效完整配對；請重新執行 FIFO（不刪除歷史 Evidence）"
                ),
            },
        )
    return None


def _reconstruct_unsold(
    trades: dict[str, MarginTradeAmounts],
    allocations: list[Allocation],
) -> list[LotRemaining]:
    buy_qty = {
        t.trade_id: t.quantity
        for t in trades.values()
        if t.trade_type == "MARGIN" and t.side == "BUY"
    }
    sold: dict[str, int] = {}
    for a in allocations:
        if a.buy_trade_id:
            sold[a.buy_trade_id] = sold.get(a.buy_trade_id, 0) + a.quantity
    unsold: list[LotRemaining] = []
    for tid, qty in buy_qty.items():
        rem = qty - sold.get(tid, 0)
        if rem > 0:
            t = trades[tid]
            unsold.append(
                LotRemaining(
                    buy_trade_id=tid,
                    opening_lot_id=None,
                    available=rem,
                    trade_date=date.min,
                    unit_price=t.unit_price,
                    provenance_order=0,
                )
            )
    return unsold


def project_margin_finance_for_account(
    session: Session,
    account_id: str,
    *,
    run_id: str | None = None,
) -> tuple[AllocationRun | None, MarginFinanceProjection]:
    """唯讀：自有效 AllocationRun＋trades 產生 MARGIN Finance Projection。

    Side Effects:
        無 DB 寫入；不刪除歷史 Run／Issues。
    """
    if run_id:
        run = session.get(AllocationRun, run_id)
    else:
        run = session.scalar(
            select(AllocationRun)
            .where(AllocationRun.account_id == account_id)
            .order_by(AllocationRun.started_at_utc.desc())
        )

    out = MarginFinanceProjection()
    if run is None:
        out.issues.append(
            ReconciliationIssue(
                issue_code="MARGIN_NO_ALLOCATION_RUN",
                severity="blocking",
                detail={
                    "account_id": account_id,
                    "message": "尚無 AllocationRun；請先 FIFO",
                },
            )
        )
        return None, out

    bad = assert_run_usable_for_margin_finance(session, run, account_id)
    if bad:
        out.issues.append(bad)
        return run, out

    trade_rows = list(
        session.scalars(select(TradeRow).where(TradeRow.account_id == account_id))
    )
    amounts = {t.id: _trade_to_amounts(t) for t in trade_rows}
    alloc_rows = list(
        session.scalars(
            select(FifoAllocation)
            .where(FifoAllocation.run_id == run.id)
            .order_by(FifoAllocation.sequence_no)
        )
    )
    domain_allocs = [
        Allocation(
            run_id=a.run_id,
            allocation_id=a.id,
            buy_trade_id=a.buy_trade_id,
            opening_lot_id=a.opening_lot_id,
            sell_trade_id=a.sell_trade_id,
            quantity=a.allocated_quantity,
            sequence_no=a.sequence_no,
            match_type=a.match_type,
        )
        for a in alloc_rows
    ]
    unsold = _reconstruct_unsold(amounts, domain_allocs)
    proj = project_margin_finance(domain_allocs, amounts, unsold=unsold)
    return run, proj
