"""永豐複委託列正規化與淨收付恒等式驗證。"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from backend.complex_brokerage.ingest.fees import FEE_KEYS, FEE_SOURCE_TO_KEY, compute_fee_total
from backend.domain.exceptions import ValidationError
from backend.ingest.normalizer import parse_decimal, parse_quantity


@dataclass
class CbNormalizedCandidate:
    """複委託正規化候選列。"""

    row_index: int
    excluded: bool = False
    exclude_reason: str | None = None
    error_code: str | None = None
    error_message: str | None = None
    symbol: str | None = None
    name: str | None = None
    trade_date: str | None = None
    side: str | None = None
    trade_type: str = "CASH"
    currency: str | None = None
    quantity: int = 0
    unit_price: Decimal = Decimal(0)
    gross_amount: Decimal = Decimal(0)
    fees: dict[str, Decimal] = field(default_factory=dict)
    fee_total: Decimal = Decimal(0)
    net_settlement: Decimal | None = None
    settlement_date: str | None = None
    settlement_method: str | None = None
    unit_price_txt: str = ""
    gross_amount_txt: str = ""
    fee_txt: dict[str, str] = field(default_factory=dict)
    net_settlement_txt: str = ""
    source_avg_product_delta: Decimal | None = None
    original: dict[str, Any] = field(default_factory=dict)


def _parse_trade_date_yyyymmdd(raw: str) -> str:
    text = raw.strip()
    if len(text) == 8 and text.isdigit():
        dt = datetime.strptime(text, "%Y%m%d").date()
        return dt.isoformat()
    # 亦接受已是 ISO
    if len(text) == 10 and text[4] == "-" and text[7] == "-":
        datetime.strptime(text, "%Y-%m-%d")
        return text
    raise ValueError(f"無法解析成交日：{raw!r}")


def _parse_optional_date(raw: str | None) -> str | None:
    if raw is None:
        return None
    text = str(raw).strip()
    if not text:
        return None
    return _parse_trade_date_yyyymmdd(text)


def _cell(original: dict[str, Any], *keys: str) -> str:
    for key in keys:
        if key in original and original[key] is not None:
            return str(original[key]).strip()
    return ""


def normalize_cb_row(
    row_index: int,
    original: dict[str, Any],
    *,
    side_map: dict[str, str],
) -> CbNormalizedCandidate:
    """將來源列正規化；空白列標 excluded；錯誤填 error_code。"""
    cand = CbNormalizedCandidate(row_index=row_index, original=dict(original))
    # 全空 → 排除（parser 通常已跳過；此為雙重保險）
    if not any(str(v).strip() for v in original.values() if v is not None):
        cand.excluded = True
        cand.exclude_reason = "空白列"
        return cand

    try:
        side_raw = _cell(original, "買賣")
        if side_raw not in side_map:
            cand.error_code = "INVALID_SIDE"
            cand.error_message = f"無法辨識買賣別：{side_raw!r}"
            return cand
        cand.side = side_map[side_raw]

        symbol = _cell(original, "市場")
        if not symbol:
            cand.error_code = "MISSING_SYMBOL"
            cand.error_message = "缺少市場／商品代號"
            return cand
        cand.symbol = symbol  # 保留前導零與後綴

        name_raw = original.get("商品")
        if name_raw is None or str(name_raw).strip() == "":
            cand.name = None
        else:
            cand.name = str(name_raw).strip()

        cand.trade_date = _parse_trade_date_yyyymmdd(_cell(original, "成交日"))
        cand.currency = _cell(original, "計價幣別")
        if not cand.currency:
            cand.error_code = "MISSING_CURRENCY"
            cand.error_message = "缺少計價幣別"
            return cand

        qty_raw = _cell(original, "成交量")
        cand.quantity = parse_quantity(qty_raw)

        price_raw = _cell(original, "成交均價")
        gross_raw = _cell(original, "成交價金")
        net_raw = _cell(original, "淨收付")
        cand.unit_price_txt = price_raw
        cand.gross_amount_txt = gross_raw
        cand.net_settlement_txt = net_raw
        cand.unit_price = parse_decimal(price_raw, "成交均價")
        cand.gross_amount = parse_decimal(gross_raw, "成交價金")
        cand.net_settlement = parse_decimal(net_raw, "淨收付")

        fees: dict[str, Decimal] = {}
        fee_txt: dict[str, str] = {}
        for src, key in FEE_SOURCE_TO_KEY.items():
            raw = _cell(original, src)
            if raw == "":
                raw = "0"
            fee_txt[key] = raw
            fees[key] = parse_decimal(raw, src)
        for key in FEE_KEYS:
            if key not in fees:
                fees[key] = Decimal(0)
                fee_txt[key] = "0"
        cand.fees = fees
        cand.fee_txt = fee_txt
        cand.fee_total = compute_fee_total(fees)

        cand.settlement_date = _parse_optional_date(
            None if original.get("交割日") is None else str(original.get("交割日"))
        )
        method_raw = original.get("交割方式")
        if method_raw is None or str(method_raw).strip() == "":
            cand.settlement_method = None
        else:
            cand.settlement_method = str(method_raw).strip()

        # 來源差（audit only；不覆蓋價金）
        cand.source_avg_product_delta = cand.gross_amount - (
            Decimal(cand.quantity) * cand.unit_price
        )

        # 淨收付恒等式（阻擋）
        assert cand.net_settlement is not None
        if cand.side == "BUY":
            expected = -(cand.gross_amount + cand.fee_total)
        else:
            expected = cand.gross_amount - cand.fee_total
        if cand.net_settlement != expected:
            cand.error_code = "NET_SETTLEMENT_MISMATCH"
            cand.error_message = (
                f"淨收付不符：got {cand.net_settlement} expected {expected}"
            )
            return cand

        cand.trade_type = "CASH"
        return cand
    except (ValueError, InvalidOperation, ValidationError) as exc:
        cand.error_code = (
            "VALIDATION_ERROR" if isinstance(exc, ValidationError) else "NORMALIZE_ERROR"
        )
        cand.error_message = str(exc)
        return cand
