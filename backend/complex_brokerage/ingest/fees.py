"""八費鍵名與衍生合計（Decimal）。"""

from __future__ import annotations

from decimal import Decimal

# 來源中文欄 → 正規化鍵
FEE_SOURCE_TO_KEY: dict[str, str] = {
    "手續費": "commission",
    "交易稅": "trade_tax",
    "印花稅": "stamp_duty",
    "交所稅": "exchange_tax",
    "匯費": "remittance_fee",
    "管理費": "management_fee",
    "服務費": "service_fee",
    "交易徵費": "transaction_levy",
}

FEE_KEYS: tuple[str, ...] = (
    "commission",
    "trade_tax",
    "stamp_duty",
    "exchange_tax",
    "remittance_fee",
    "management_fee",
    "service_fee",
    "transaction_levy",
)


def compute_fee_total(fees: dict[str, Decimal]) -> Decimal:
    """加總八項來源費用（皆須已解析為 Decimal）。"""
    total = Decimal(0)
    for key in FEE_KEYS:
        total += fees[key]
    return total
