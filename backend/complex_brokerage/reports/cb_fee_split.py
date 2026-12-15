"""CB 手續費買賣方向拆分（不比例分攤；未知留白）。"""

from __future__ import annotations

from decimal import Decimal


def split_cb_commissions(
    buy_commission: Decimal | None,
    sell_commission: Decimal | None,
    undirected_commission: Decimal | None,
) -> tuple[Decimal | None, Decimal | None, Decimal | None]:
    """回傳（買／賣／未區分）手續費。

    可辨識方向時填入對應欄；無法辨識時僅填未區分。
    不以 0 取代未知；不得同時把同一金額填入買賣與未區分。
    """
    return buy_commission, sell_commission, undirected_commission


def fee_total_no_double_count(
    *,
    commission_buy: Decimal | None = None,
    commission_sell: Decimal | None = None,
    commission_undirected: Decimal | None = None,
    other_fees: list[Decimal | None] | None = None,
) -> Decimal:
    """費用合計：買賣手續費與未區分互斥加總＋其他費用。"""
    total = Decimal(0)
    for part in (commission_buy, commission_sell, commission_undirected):
        if part is not None:
            total += part
    for fee in other_fees or []:
        if fee is not None:
            total += fee
    return total
