"""FR-13 Stage 2：股票主檔初始化／Upsert（與報表唯讀查詢分離）。

從既有 trades 推導 ``stock_id``／顯示名；**不**覆寫原始 ``trades.name``；
**不**在查詢路徑自動建立主檔；**不**清空既有有效 industry。
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.db.models import StockMaster, TradeRow


@dataclass(frozen=True)
class StockMasterSyncResult:
    """主檔同步結果摘要。"""

    created: int
    updated: int
    unchanged: int
    stock_ids: tuple[str, ...]


def _normalize_name(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    return stripped if stripped else None


def derive_display_name_from_trades(trades: Iterable[TradeRow]) -> str | None:
    """依核准規則自交易列推導顯示名。

    規則：
        1. 取最晚 ``trade_date`` 之有效非空白名稱。
        2. 同日多名 → 字典序最小（確定性）。
        3. 無有效名稱 → ``None``。

    Args:
        trades: 同一 ``stock_id`` 的交易列集合。

    Returns:
        顯示名或 ``None``。
    """
    by_date: dict[str, set[str]] = {}
    for trade in trades:
        name = _normalize_name(trade.name)
        if name is None:
            continue
        by_date.setdefault(trade.trade_date, set()).add(name)
    if not by_date:
        return None
    latest_day = max(by_date)
    return min(by_date[latest_day])


def compute_display_names_by_stock_id(session: Session) -> dict[str, str | None]:
    """自全部 trades 計算各 stock_id 顯示名（確定性）。

    Args:
        session: SQLAlchemy session。

    Returns:
        ``stock_id → display_name``（可為 ``None``）。
    """
    rows = list(session.scalars(select(TradeRow)).all())
    by_symbol: dict[str, list[TradeRow]] = {}
    for trade in rows:
        symbol = (trade.symbol or "").strip()
        if not symbol:
            continue
        by_symbol.setdefault(symbol, []).append(trade)
    return {
        stock_id: derive_display_name_from_trades(trades)
        for stock_id, trades in sorted(by_symbol.items())
    }


def sync_stock_master_from_trades(session: Session) -> StockMasterSyncResult:
    """依 trades 初始化／Upsert 股票主檔（可重複執行）。

    契約：
        - 新 stock_id 建立一筆主檔。
        - 已存在不重複新增。
        - 有新的有效顯示名時更新 ``stock_name``；空白來源不清除既有有效名稱。
        - 既有有效 ``industry`` 不被本同步清空（本函式不寫入 industry）。
        - 呼叫端負責 commit／rollback。

    Args:
        session: SQLAlchemy session（寫入主檔；呼叫端控制交易邊界）。

    Returns:
        新增／更新／未變更計數與涉及之 stock_id。
    """
    desired = compute_display_names_by_stock_id(session)
    existing = {
        row.stock_id: row
        for row in session.scalars(select(StockMaster)).all()
    }

    created = 0
    updated = 0
    unchanged = 0
    touched: list[str] = []

    for stock_id, display_name in desired.items():
        touched.append(stock_id)
        row = existing.get(stock_id)
        if row is None:
            session.add(
                StockMaster(
                    stock_id=stock_id,
                    stock_name=display_name,
                    industry=None,
                )
            )
            created += 1
            continue

        name_changed = False
        if display_name is not None and row.stock_name != display_name:
            row.stock_name = display_name
            name_changed = True
        # display_name is None → 保留既有有效名稱（含 None）
        if name_changed:
            updated += 1
        else:
            unchanged += 1

    session.flush()
    return StockMasterSyncResult(
        created=created,
        updated=updated,
        unchanged=unchanged,
        stock_ids=tuple(touched),
    )
