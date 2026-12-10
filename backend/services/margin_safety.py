"""FR-15：MARGIN 報表安全閘（Stage 3：有效投影可產檔；無效投影阻擋）。"""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.db.models import TradeRow

MARGIN_FINANCE_NOT_IMPLEMENTED = "MARGIN_FINANCE_NOT_IMPLEMENTED"
MARGIN_FINANCE_PROJECTION_INVALID = "MARGIN_FINANCE_PROJECTION_INVALID"


def count_margin_trades(session: Session, account_id: str) -> int:
    """回傳帳戶內 trade_type=MARGIN 的筆數。"""
    return int(
        session.scalar(
            select(func.count())
            .select_from(TradeRow)
            .where(
                TradeRow.account_id == account_id,
                TradeRow.trade_type == "MARGIN",
            )
        )
        or 0
    )


def count_margin_trades_for_symbol(
    session: Session, account_id: str, symbol: str
) -> int:
    """回傳帳戶＋代號內 trade_type=MARGIN 的筆數。"""
    return int(
        session.scalar(
            select(func.count())
            .select_from(TradeRow)
            .where(
                TradeRow.account_id == account_id,
                TradeRow.symbol == symbol,
                TradeRow.trade_type == "MARGIN",
            )
        )
        or 0
    )


def assert_margin_finance_reports_allowed(
    session: Session, account_id: str
) -> None:
    """帳戶含 MARGIN 時須有有效 Finance Projection；無效則 raise（Allow Partial 不可繞過）。

    Stage 3：廢除暫時「未實作」閘；改為要求有效投影。實際 overlay 由
    ``require_margin_overlay_for_account`` 載入。
    """
    from backend.services.margin_report_integration import (
        require_margin_overlay_for_account,
    )

    require_margin_overlay_for_account(session, account_id)


def assert_margin_finance_reports_allowed_for_symbol(
    session: Session, account_id: str, symbol: str
) -> None:
    """個股報表：帳戶＋代號含 MARGIN 時須有有效投影。"""
    if count_margin_trades_for_symbol(session, account_id, symbol) == 0:
        return
    from backend.services.margin_report_integration import (
        require_margin_overlay_for_account,
    )

    require_margin_overlay_for_account(session, account_id)
