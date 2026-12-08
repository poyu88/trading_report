"""將映射後的原始欄位正規化為 canonical 交易。"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from backend.domain.exceptions import ValidationError
from backend.ingest.mapping import MappingProfile
from backend.services.standard_trade_csv import STANDARD_TRADE_PROFILE_ID


@dataclass
class NormalizedCandidate:
    symbol: str
    name: str | None
    trade_date: date
    side: str
    trade_type: str
    currency: str
    quantity: int
    unit_price: Decimal
    gross_amount: Decimal
    commission: Decimal
    tax: Decimal
    interest: Decimal
    net_settlement: Decimal | None
    raw: dict[str, Any]
    excluded: bool = False
    exclude_reason: str | None = None
    error_code: str | None = None
    error_message: str | None = None
    is_reference: bool = False
    trade_time: str | None = None
    external_trade_id: str | None = None


_SYMBOL_NAME_RE = re.compile(r"^\s*([A-Za-z0-9]+)\s+(.+?)\s*$")
# 富邦等：名稱(代號)，例如「精誠(6214)」
_NAME_PAREN_SYMBOL_RE = re.compile(r"^\s*(.+?)\s*\(([A-Za-z0-9]+)\)\s*$")


def parse_decimal(text: str, field_name: str) -> Decimal:
    cleaned = text.strip().replace(",", "").replace("，", "")
    if cleaned == "":
        return Decimal(0)
    try:
        return Decimal(cleaned)
    except InvalidOperation as exc:
        raise ValidationError(f"{field_name} 不是合法數字：{text!r}") from exc


def parse_quantity(text: str) -> int:
    value = parse_decimal(text, "成交股數")
    if value != value.to_integral_value() or value <= 0:
        raise ValidationError(f"成交股數必須為正整數：{text!r}")
    return int(value)


def parse_trade_date(text: str, formats: list[str]) -> date:
    raw = text.strip()
    for fmt in formats:
        try:
            return datetime.strptime(raw, fmt).date()
        except ValueError:
            continue
    raise ValidationError(f"無法解析成交日：{text!r}")


def split_symbol_and_name(text: str) -> tuple[str, str | None]:
    """拆解商品欄：``代號 名稱``（群益）或 ``名稱(代號)``（富邦）。"""
    raw = text.strip()
    match = _SYMBOL_NAME_RE.match(raw)
    if match:
        return match.group(1), match.group(2)
    paren = _NAME_PAREN_SYMBOL_RE.match(raw)
    if paren:
        return paren.group(2), paren.group(1)
    # 只有代號
    if re.fullmatch(r"[A-Za-z0-9]+", raw):
        return raw, None
    raise ValidationError(f"無法拆解商品欄：{text!r}")


def should_exclude(first_cell: str, profile: MappingProfile) -> str | None:
    text = first_cell.strip()
    for prefix in profile.exclude_row_prefixes:
        if text.startswith(prefix):
            return f"排除列：{prefix}"
    return None


def normalize_mapped_row(
    mapped: dict[str, str],
    profile: MappingProfile,
    original_cells: dict[str, str],
) -> NormalizedCandidate:
    """將 profile 對應後的列轉成標準化候選（含排除／錯誤碼）。

    Args:
        mapped: profile ``column_map`` 目標欄 → 字串值。
        profile: 對帳單 mapping profile。
        original_cells: 來源表頭 → 原始儲存格（供排除列判斷與 raw 保留）。

    Returns:
        ``NormalizedCandidate``；可能 ``excluded`` 或帶 ``error_code``，
        金額欄位為 Decimal，股數為 int。
    """
    first_value = next(iter(original_cells.values()), "")
    exclude_reason = should_exclude(first_value, profile)
    if exclude_reason:
        return NormalizedCandidate(
            symbol="",
            name=None,
            trade_date=date.min,
            side="",
            trade_type="CASH",
            currency="",
            quantity=0,
            unit_price=Decimal(0),
            gross_amount=Decimal(0),
            commission=Decimal(0),
            tax=Decimal(0),
            interest=Decimal(0),
            net_settlement=None,
            raw=dict(original_cells),
            excluded=True,
            exclude_reason=exclude_reason,
        )

    side_raw_early = mapped.get("side_raw", "").strip()
    trade_date_early = mapped.get("trade_date", "").strip()
    is_standard_template = profile.profile_id == STANDARD_TRADE_PROFILE_ID
    if is_standard_template:
        # 只要任一交換欄位（除 row_action）有內容，row_action 缺失就必須報錯。
        trade_signal = any(
            k != "row_action" and (str(v).strip() != "")
            for k, v in mapped.items()
        )
    else:
        trade_signal = (
            (mapped.get("symbol_and_name") or mapped.get("symbol") or "").strip()
            or (mapped.get("quantity") or "").strip()
            or (mapped.get("gross_amount") or "").strip()
            or (mapped.get("unit_price") or "").strip()
            or side_raw_early
            or trade_date_early
        )

    # 標準模板 row_action：僅當 profile 映射含此欄時啟用（券商 Profile 不受影響）。
    if "row_action" in mapped:
        action = mapped.get("row_action", "").strip().upper()
        if not action:
            if not trade_signal:
                return NormalizedCandidate(
                    symbol="",
                    name=None,
                    trade_date=date.min,
                    side="",
                    trade_type="CASH",
                    currency="",
                    quantity=0,
                    unit_price=Decimal(0),
                    gross_amount=Decimal(0),
                    commission=Decimal(0),
                    tax=Decimal(0),
                    interest=Decimal(0),
                    net_settlement=None,
                    raw=dict(original_cells),
                    excluded=True,
                    exclude_reason="排除列：空白列",
                )
            return NormalizedCandidate(
                symbol="",
                name=None,
                trade_date=date.min,
                side="",
                trade_type="CASH",
                currency="",
                quantity=0,
                unit_price=Decimal(0),
                gross_amount=Decimal(0),
                commission=Decimal(0),
                tax=Decimal(0),
                interest=Decimal(0),
                net_settlement=None,
                raw=dict(original_cells),
                error_code="MISSING_ROW_ACTION",
                error_message="MISSING_ROW_ACTION：具交易特徵但缺少 row_action（不得預設為新增）",
            )
        if action == "REFERENCE":
            return NormalizedCandidate(
                symbol=(mapped.get("symbol") or "").strip(),
                name=(mapped.get("name") or None),
                trade_date=date.min,
                side=side_raw_early,
                trade_type=(mapped.get("trade_type") or "CASH").strip() or "CASH",
                currency="",
                quantity=0,
                unit_price=Decimal(0),
                gross_amount=Decimal(0),
                commission=Decimal(0),
                tax=Decimal(0),
                interest=Decimal(0),
                net_settlement=None,
                raw=dict(original_cells),
                excluded=True,
                exclude_reason="參考列：REFERENCE（不寫入 trades）",
                is_reference=True,
            )
        if action != "ADD":
            return NormalizedCandidate(
                symbol=(mapped.get("symbol") or "").strip(),
                name=None,
                trade_date=date.min,
                side="",
                trade_type="CASH",
                currency="",
                quantity=0,
                unit_price=Decimal(0),
                gross_amount=Decimal(0),
                commission=Decimal(0),
                tax=Decimal(0),
                interest=Decimal(0),
                net_settlement=None,
                raw=dict(original_cells),
                error_code="UNSUPPORTED_ROW_ACTION",
                error_message=f"UNSUPPORTED_ROW_ACTION：不支援 row_action={action!r}（本輪僅 ADD／REFERENCE）",
            )
        # standard_trade_csv_v1：ADD 必填先驗，避免被預設值／fallback 繞過。
        if is_standard_template:
            required_for_add = {
                "trade_date": "trade_date",
                "symbol": "symbol",
                "side_raw": "side",
                "trade_type": "trade_type",
                "quantity": "quantity",
                "unit_price": "unit_price",
                "gross_amount": "gross_amount",
                "currency_raw": "currency",
            }
            missing = [
                display
                for key, display in required_for_add.items()
                if str(mapped.get(key, "")).strip() == ""
            ]
            if missing:
                return NormalizedCandidate(
                    symbol=(mapped.get("symbol") or "").strip(),
                    name=(mapped.get("name") or None),
                    trade_date=date.min,
                    side="",
                    trade_type="CASH",
                    currency="",
                    quantity=0,
                    unit_price=Decimal(0),
                    gross_amount=Decimal(0),
                    commission=Decimal(0),
                    tax=Decimal(0),
                    interest=Decimal(0),
                    net_settlement=None,
                    raw=dict(original_cells),
                    error_code="VALIDATION_ERROR",
                    error_message=f"缺少 ADD 必填欄位：{', '.join(missing)}",
                )

    # 副表頭／空列：無成交日且無交易類別，且無交易特徵 → 排除。
    # 若仍有商品／股數／價金／單價等特徵 → 不得靜默排除，交後續 ERROR／驗證。
    if not side_raw_early and not trade_date_early and not trade_signal:
        return NormalizedCandidate(
            symbol="",
            name=None,
            trade_date=date.min,
            side="",
            trade_type="CASH",
            currency="",
            quantity=0,
            unit_price=Decimal(0),
            gross_amount=Decimal(0),
            commission=Decimal(0),
            tax=Decimal(0),
            interest=Decimal(0),
            net_settlement=None,
            raw=dict(original_cells),
            excluded=True,
            exclude_reason="排除列：無成交日與交易類別",
        )

    try:
        symbol_src = mapped.get("symbol_and_name") or mapped.get("symbol") or ""
        if "symbol_and_name" in mapped:
            symbol, name = split_symbol_and_name(symbol_src)
        else:
            symbol = symbol_src.strip()
            name = mapped.get("name")
            if not symbol:
                raise ValidationError("缺少股票代號")

        side_raw = side_raw_early
        unsupported_code = profile.unsupported_sides.get(side_raw)
        if unsupported_code:
            return NormalizedCandidate(
                symbol=symbol,
                name=name,
                trade_date=date.min,
                side="",
                trade_type="CASH",
                currency="",
                quantity=0,
                unit_price=Decimal(0),
                gross_amount=Decimal(0),
                commission=Decimal(0),
                tax=Decimal(0),
                interest=Decimal(0),
                net_settlement=None,
                raw=dict(original_cells),
                error_code=unsupported_code,
                error_message=f"{unsupported_code}：未支援買賣別 {side_raw!r}（不進現股 FIFO）",
            )

        side = profile.side_map.get(side_raw)
        if side not in ("BUY", "SELL"):
            return NormalizedCandidate(
                symbol=symbol,
                name=name,
                trade_date=date.min,
                side="",
                trade_type="CASH",
                currency="",
                quantity=0,
                unit_price=Decimal(0),
                gross_amount=Decimal(0),
                commission=Decimal(0),
                tax=Decimal(0),
                interest=Decimal(0),
                net_settlement=None,
                raw=dict(original_cells),
                error_code="UNSUPPORTED_TRADE_TYPE",
                error_message=f"未支援買賣別：{side_raw!r}",
            )

        currency_raw = mapped.get("currency_raw", "").strip()
        currency = profile.currency_map.get(currency_raw) if currency_raw else None
        if not currency and profile.default_currency and not is_standard_template:
            currency = profile.default_currency
        if not currency:
            raise ValidationError(f"未知幣別：{currency_raw!r}")

        trade_date = parse_trade_date(mapped.get("trade_date", ""), profile.date_formats)
        quantity = parse_quantity(mapped.get("quantity", ""))
        unit_price = parse_decimal(mapped.get("unit_price", ""), "成交價")
        if unit_price <= 0:
            raise ValidationError(f"成交價必須 > 0：{unit_price}")
        gross_amount = parse_decimal(mapped.get("gross_amount", ""), "成交金額")
        commission = parse_decimal(mapped.get("commission", "0"), "手續費")
        tax = parse_decimal(mapped.get("tax", "0"), "交易稅")
        interest = parse_decimal(mapped.get("interest", "0"), "利息")
        net_raw = mapped.get("net_settlement")
        if net_raw not in (None, ""):
            net_settlement = parse_decimal(net_raw, "淨收付")
        elif "payable_amount" in mapped or "receivable_amount" in mapped:
            # 永豐等：應付／應收分欄 → 淨收付 = 應收 − 應付（買進為負、賣出為正）
            payable = parse_decimal(mapped.get("payable_amount", "0"), "應付金額")
            receivable = parse_decimal(mapped.get("receivable_amount", "0"), "應收金額")
            if payable < 0 or receivable < 0:
                raise ValidationError("應付／應收金額不得為負")
            net_settlement = receivable - payable
        else:
            net_settlement = None

        if commission < 0 or tax < 0 or interest < 0 or gross_amount < 0:
            raise ValidationError("金額／費用不得為負")

        trade_type_raw = mapped.get("trade_type", "").strip()
        if trade_type_raw:
            trade_type = trade_type_raw
        elif not is_standard_template:
            trade_type = profile.trade_type_map.get(side_raw, "CASH")
        else:
            raise ValidationError("缺少 ADD 必填欄位：trade_type")
        if trade_type not in ("CASH", "DAY_TRADE", "MARGIN"):
            raise ValidationError(f"未知交易類型：{trade_type!r}")

        trade_time_raw = mapped.get("trade_time", "").strip()
        trade_time = trade_time_raw or None
        external_id_raw = mapped.get("external_trade_id", "").strip()
        external_trade_id = external_id_raw or None

        return NormalizedCandidate(
            symbol=symbol,
            name=name,
            trade_date=trade_date,
            side=side,
            trade_type=trade_type,
            currency=currency,
            quantity=quantity,
            unit_price=unit_price,
            gross_amount=gross_amount,
            commission=commission,
            tax=tax,
            interest=interest,
            net_settlement=net_settlement,
            raw=dict(original_cells),
            trade_time=trade_time,
            external_trade_id=external_trade_id,
        )
    except ValidationError as exc:
        return NormalizedCandidate(
            symbol="",
            name=None,
            trade_date=date.min,
            side="",
            trade_type="CASH",
            currency="",
            quantity=0,
            unit_price=Decimal(0),
            gross_amount=Decimal(0),
            commission=Decimal(0),
            tax=Decimal(0),
            interest=Decimal(0),
            net_settlement=None,
            raw=dict(original_cells),
            error_code="VALIDATION_ERROR",
            error_message=str(exc),
        )
