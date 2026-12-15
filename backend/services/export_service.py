"""標準交易 CSV 匯出與空白模板（唯讀；不寫入 trades）。"""

from __future__ import annotations

import csv
import os
import tempfile
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from backend.db.models import Account, Broker, TradeRow
from backend.domain.exceptions import TradingReportError
from backend.domain.models import decimal_to_txt
from backend.services.standard_trade_csv import (
    ROW_ACTION_REFERENCE,
    STANDARD_TRADE_HEADERS,
)

# 測試與 CLI 可自本模組匯入表頭常數
__all__ = [
    "STANDARD_TRADE_HEADERS",
    "export_standard_trade_template_csv",
    "export_standard_trades_csv",
    "sanitize_csv_cell",
    "write_standard_trade_csv_rows",
]


def sanitize_csv_cell(value: str) -> str:
    """降低 CSV 公式注入風險，且不破壞合法負數／代號文字。

    僅對明顯公式前綴（``=``／``@``／Tab／CR）或無法解析為數字的
    ``+``／``-`` 前綴加上單引號；合法 Decimal 字串原樣保留。
    """
    if value == "":
        return ""
    first = value[0]
    if first in ("=", "@", "\t", "\r"):
        return "'" + value
    if first in ("+", "-"):
        try:
            Decimal(value.replace(",", "").replace("，", ""))
        except InvalidOperation:
            return "'" + value
    return value


def _atomic_write_csv(path: Path, rows: list[dict[str, str]]) -> None:
    """暫存寫入 → 驗證表頭 → 安全取代（NFR-10）。

    於 mkdir／mkstemp／open／replace 前套用 ``guard_operational_path``
   （開發拒正式根；正式拒開發工作區）。
    """
    from backend.config import guard_operational_path
    from backend.services.batch_workflow_service import production_cli_mode

    path = guard_operational_path(
        Path(path), production=production_cli_mode(), label="CSV 匯出"
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        prefix=path.stem + ".",
        suffix=path.suffix + ".tmp",
        dir=str(path.parent),
    )
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8-sig", newline="") as fh:
            writer = csv.DictWriter(
                fh,
                fieldnames=list(STANDARD_TRADE_HEADERS),
                extrasaction="ignore",
                quoting=csv.QUOTE_MINIMAL,
            )
            writer.writeheader()
            for row in rows:
                safe = {
                    h: sanitize_csv_cell(str(row.get(h, "") or ""))
                    for h in STANDARD_TRADE_HEADERS
                }
                writer.writerow(safe)
        with tmp_path.open("r", encoding="utf-8-sig", newline="") as fh:
            reader = csv.reader(fh)
            headers = next(reader)
        if headers != list(STANDARD_TRADE_HEADERS):
            raise TradingReportError(f"匯出驗證失敗：表頭不一致 {headers!r}")
        os.replace(tmp_path, path)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise


def write_standard_trade_csv_rows(path: Path, rows: list[dict[str, str]]) -> None:
    """寫入標準交換 CSV（測試／內部共用）。"""
    _atomic_write_csv(path, rows)


def export_standard_trade_template_csv(path: Path) -> Path:
    """匯出空白標準交易模板（僅表頭；無交易、無私人資料）。"""
    _atomic_write_csv(path, [])
    return path


def _txt_or_empty(value: str | None) -> str:
    if value is None:
        return ""
    return value


def _trade_to_exchange_row(
    trade: TradeRow,
    broker_name: str,
    account_label: str,
) -> dict[str, str]:
    """將 DB 交易轉為交換列；內部 PK／batch 不作為可匯入主鍵。"""
    return {
        "row_action": ROW_ACTION_REFERENCE,
        "broker": broker_name,
        "account": account_label,
        "trade_date": trade.trade_date,
        "trade_time": _txt_or_empty(trade.trade_time),
        "symbol": trade.symbol,
        "name": _txt_or_empty(trade.name),
        "side": trade.side,
        "trade_type": trade.trade_type,
        "quantity": str(trade.quantity),
        "unit_price": trade.unit_price_txt,
        "gross_amount": trade.gross_amount_txt,
        "commission": trade.commission_txt,
        "tax": trade.tax_txt,
        "interest": trade.interest_txt,
        "net_settlement": _txt_or_empty(trade.net_settlement_txt),
        "currency": trade.currency,
        "external_trade_id": _txt_or_empty(trade.external_trade_id),
    }


def export_standard_trades_csv(
    session: Session,
    path: Path,
    *,
    broker_name: str | None = None,
    account_label: str | None = None,
    symbol: str | None = None,
    trade_type: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
) -> int:
    """自核准隔離 DB 匯出標準化交易為 CSV（唯讀；固定排序）。

    Args:
        session: SQLAlchemy Session。
        path: 輸出 CSV 路徑。
        broker_name: 可選券商名稱過濾。
        account_label: 可選帳戶標籤過濾。
        symbol: 可選股票代號過濾。
        trade_type: 可選 ``CASH``／``DAY_TRADE``／``MARGIN``。
        date_from: 可選起日（含；ISO ``YYYY-MM-DD``）。
        date_to: 可選迄日（含；ISO ``YYYY-MM-DD``）。

    Returns:
        匯出列數。
    """
    stmt = (
        select(TradeRow)
        .join(Account, TradeRow.account_id == Account.id)
        .join(Broker, Account.broker_id == Broker.id)
        .options(joinedload(TradeRow.account).joinedload(Account.broker))
    )
    if account_label is not None:
        stmt = stmt.where(Account.account_label == account_label)
    if broker_name is not None:
        stmt = stmt.where(Broker.name == broker_name)
    if symbol is not None:
        stmt = stmt.where(TradeRow.symbol == symbol)
    if trade_type is not None:
        stmt = stmt.where(TradeRow.trade_type == trade_type)
    if date_from is not None:
        stmt = stmt.where(TradeRow.trade_date >= date_from)
    if date_to is not None:
        stmt = stmt.where(TradeRow.trade_date <= date_to)

    stmt = stmt.order_by(
        TradeRow.trade_date,
        TradeRow.trade_time,
        TradeRow.symbol,
        TradeRow.side,
        TradeRow.id,
    )
    trades = list(session.scalars(stmt).unique())
    rows: list[dict[str, str]] = []
    for trade in trades:
        acct = trade.account
        broker = acct.broker.name if acct and acct.broker else ""
        label = acct.account_label if acct else ""
        rows.append(_trade_to_exchange_row(trade, broker, label))
    _atomic_write_csv(path, rows)
    return len(rows)


def format_decimal_for_export(value: Decimal) -> str:
    """Decimal → 交換用字串。"""
    return decimal_to_txt(value)


def exchange_row_from_mapping(data: dict[str, Any]) -> dict[str, str]:
    """將任意對應轉成完整交換列（缺欄補空）。"""
    return {h: str(data.get(h, "") or "") for h in STANDARD_TRADE_HEADERS}
