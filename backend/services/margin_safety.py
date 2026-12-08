"""FR-15 Stage 1：MARGIN 下游安全閘（禁止誤當 CASH／誤稱完整融資財務報表）。"""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.db.models import TradeRow
from backend.domain.exceptions import TradingReportError

MARGIN_FINANCE_NOT_IMPLEMENTED = "MARGIN_FINANCE_NOT_IMPLEMENTED"


def count_margin_trades(session: Session, account_id: str) -> int:
    """回傳帳戶內 ``trade_type=MARGIN`` 筆數。"""
    return int(
        session.scalar(
            select(func.count())
            .select_from(TradeRow)
            .where(TradeRow.account_id == account_id, TradeRow.trade_type == "MARGIN")
        )
        or 0
    )


def assert_margin_finance_reports_allowed(session: Session, account_id: str) -> None:
    """Stage 1 未完成融資財務投影前，禁止輸出誤稱完整的財務報表。

    Args:
        session: DB session。
        account_id: 帳戶 ID。

    Raises:
        TradingReportError: 帳戶存在 MARGIN 交易且融資財務投影尚未實作。
    """
    n = count_margin_trades(session, account_id)
    if n > 0:
        raise TradingReportError(
            f"{MARGIN_FINANCE_NOT_IMPLEMENTED}：帳戶含 {n} 筆 MARGIN 交易；"
            "FR-15 Stage 1 僅支援入庫／安全隔離，尚未實作融資 FIFO Adapter／"
            "Finance Projection，不得輸出誤稱完整的財務報表。"
        )
