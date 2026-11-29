"""標準交易 CSV 交換格式常數（匯出／空白模板／匯入共用）。"""

from __future__ import annotations

# 固定欄位順序；匯出與空白模板必須一致。
# 不含 notes／其他費用：trades Schema 未持久化，本輪不 Migration。
STANDARD_TRADE_HEADERS: tuple[str, ...] = (
    "row_action",
    "broker",
    "account",
    "trade_date",
    "trade_time",
    "symbol",
    "name",
    "side",
    "trade_type",
    "quantity",
    "unit_price",
    "gross_amount",
    "commission",
    "tax",
    "interest",
    "net_settlement",
    "currency",
    "external_trade_id",
)

ROW_ACTION_REFERENCE = "REFERENCE"
ROW_ACTION_ADD = "ADD"
SUPPORTED_ROW_ACTIONS = frozenset({ROW_ACTION_REFERENCE, ROW_ACTION_ADD})

STANDARD_TRADE_PROFILE_ID = "standard_trade_csv_v1"
