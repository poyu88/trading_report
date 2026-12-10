"""FR-15 Stage 3：將 Stage 2 MARGIN Finance Projection 接到報表 DetailRow（Writer 不重算）。"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session

from backend.db.models import AllocationRun, TradeRow
from backend.domain.exceptions import TradingReportError
from backend.domain.models import Allocation, LotRemaining, txt_to_decimal
from backend.services.margin_finance import (
    MarginFinanceProjection,
    MarginFragmentProjection,
    MarginTradeAmounts,
    project_margin_finance,
)
from backend.services.margin_finance_service import (
    _trade_to_amounts,
    assert_run_usable_for_margin_finance,
    project_margin_finance_for_account,
)
from backend.services.margin_safety import count_margin_trades

MARGIN_FINANCE_PROJECTION_INVALID = "MARGIN_FINANCE_PROJECTION_INVALID"


@dataclass(frozen=True)
class MarginReportOverlay:
    """報表用 MARGIN 覆寫資料（已由 Stage 2 算完）。"""

    by_alloc: dict[str, MarginFragmentProjection]
    remaining_by_buy: dict[str, dict[str, Any]]


def overlay_from_projection(proj: MarginFinanceProjection) -> MarginReportOverlay:
    """自有效 Projection 建立 allocation／剩餘對照。"""
    by_alloc = {f.allocation_id: f for f in proj.fragments}
    remaining: dict[str, dict[str, Any]] = {}
    for rem in proj.remaining_lots:
        tid = rem.get("buy_trade_id")
        if tid:
            remaining[str(tid)] = rem
    return MarginReportOverlay(by_alloc=by_alloc, remaining_by_buy=remaining)


def _raise_invalid(proj: MarginFinanceProjection, *, context: str) -> None:
    codes = [i.issue_code for i in proj.issues if i.severity == "blocking"]
    detail = "; ".join(codes) if codes else "unknown"
    raise TradingReportError(
        f"{MARGIN_FINANCE_PROJECTION_INVALID}：{context}；"
        f"blocking={detail}；不得以 Allow Partial 繞過無效融資財務投影"
    )


def ensure_run_usable_for_margin_reports(
    session: Session,
    run: AllocationRun,
    account_id: str,
    *,
    context: str,
) -> None:
    """重用 Stage 2 Run 狀態／指紋／版本／舊 Run 閘；失敗則 raise（不可 Allow Partial 繞過）。"""
    bad = assert_run_usable_for_margin_finance(session, run, account_id)
    if bad is None:
        return
    raise TradingReportError(
        f"{MARGIN_FINANCE_PROJECTION_INVALID}：{context}；"
        f"blocking={bad.issue_code}；不得以 Allow Partial 繞過無效融資財務投影"
    )


def require_margin_overlay_for_account(
    session: Session,
    account_id: str,
    *,
    run_id: str | None = None,
) -> MarginReportOverlay | None:
    """帳戶含 MARGIN 時回傳有效 overlay；無 MARGIN 回傳 None；無效則 raise。"""
    if count_margin_trades(session, account_id) == 0:
        return None
    _run, proj = project_margin_finance_for_account(
        session, account_id, run_id=run_id
    )
    if not proj.valid:
        _raise_invalid(proj, context=f"account_id={account_id}")
    return overlay_from_projection(proj)


def trades_to_margin_amounts(rows: Sequence[TradeRow]) -> dict[str, MarginTradeAmounts]:
    """TradeRow → MarginTradeAmounts（含非 MARGIN；投影函式會自行過濾）。"""
    return {t.id: _trade_to_amounts(t) for t in rows}


def require_margin_overlay_from_inputs(
    amounts: Mapping[str, MarginTradeAmounts],
    allocations: Sequence[Allocation],
    *,
    unsold: Sequence[LotRemaining] | None,
    context: str,
) -> MarginReportOverlay | None:
    """對已過濾之 Allocation／unsold 做純投影；無 MARGIN 金額則 None。"""
    has_margin = any(a.trade_type == "MARGIN" for a in amounts.values())
    if not has_margin:
        return None
    margin_allocs = [
        a
        for a in allocations
        if a.buy_trade_id
        and a.buy_trade_id in amounts
        and amounts[a.buy_trade_id].trade_type == "MARGIN"
    ]
    # 即使無已配對片段，仍可能有未售 MARGIN 買入需核對
    proj = project_margin_finance(margin_allocs, amounts, unsold=unsold)
    if not proj.valid:
        _raise_invalid(proj, context=context)
    return overlay_from_projection(proj)


def remaining_margin_amount(rem: Mapping[str, Any] | None) -> Decimal | None:
    if not rem:
        return None
    raw = rem.get("remaining_margin_principal")
    if raw is None or str(raw).strip() == "":
        return None
    return txt_to_decimal(str(raw))


def allocation_views_to_domain(
    run_id: str,
    views: Sequence[Any],
) -> list[Allocation]:
    """AllocationView／相容物件 → domain Allocation。"""
    out: list[Allocation] = []
    for a in views:
        out.append(
            Allocation(
                run_id=run_id,
                allocation_id=a.allocation_id,
                buy_trade_id=a.buy_trade_id,
                opening_lot_id=a.opening_lot_id,
                sell_trade_id=a.sell_trade_id,
                quantity=a.quantity,
                sequence_no=a.sequence_no,
                match_type=getattr(a, "match_type", None) or "STANDARD_FIFO",
            )
        )
    return out
