"""FR-14 Stage 2 合成 Excel 建構（公開 CI；非私人樣本）。"""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path
from typing import Any

from openpyxl import Workbook

HEADERS = [
    "成交日",
    "市場",
    "商品",
    "買賣",
    "成交量",
    "成交均價",
    "成交價金",
    "手續費",
    "交易稅",
    "印花稅",
    "交所稅",
    "匯費",
    "管理費",
    "服務費",
    "交易徵費",
    "淨收付",
    "交割日",
    "計價幣別",
    "交割方式",
]


def _fee_sum(fees: dict[str, str]) -> Decimal:
    return sum((Decimal(fees.get(k, "0")) for k in (
        "手續費", "交易稅", "印花稅", "交所稅", "匯費", "管理費", "服務費", "交易徵費"
    )), Decimal(0))


def make_row(
    *,
    trade_date: str = "20210305",
    market: str = "00981.SEHK",
    name: str | None = "中芯國際",
    side: str = "B",
    qty: str = "500",
    avg: str = "26",
    gross: str | None = None,
    fees: dict[str, str] | None = None,
    net: str | None = None,
    settle_date: str = "20210308",
    currency: str = "HKD",
    settle_method: str | None = None,
) -> list[Any]:
    fee_map = {
        "手續費": "0",
        "交易稅": "0",
        "印花稅": "0",
        "交所稅": "0",
        "匯費": "0",
        "管理費": "0",
        "服務費": "0",
        "交易徵費": "0",
    }
    if fees:
        fee_map.update(fees)
    g = Decimal(gross) if gross is not None else Decimal(qty) * Decimal(avg)
    fee_total = _fee_sum(fee_map)
    if net is None:
        n = -(g + fee_total) if side == "B" else (g - fee_total)
    else:
        n = Decimal(net)
    return [
        trade_date,
        market,
        name,
        side,
        qty,
        avg,
        str(g),
        fee_map["手續費"],
        fee_map["交易稅"],
        fee_map["印花稅"],
        fee_map["交所稅"],
        fee_map["匯費"],
        fee_map["管理費"],
        fee_map["服務費"],
        fee_map["交易徵費"],
        str(n),
        settle_date,
        currency,
        settle_method,
    ]


def write_cb_xlsx(path: Path, rows: list[list[Any]], *, sheet: str = "對帳單") -> Path:
    wb = Workbook()
    ws = wb.active
    ws.title = sheet
    ws.append(HEADERS)
    for row in rows:
        ws.append(row)
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return path
