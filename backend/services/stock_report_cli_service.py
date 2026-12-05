"""FR-13 Stage 5：個股 CLI／選單選股編排（重用 Stage 1 名稱解析；不重算財務）。"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Literal

from sqlalchemy.orm import Session

from backend.domain.exceptions import TradingReportError
from backend.services.stock_history_query import resolve_symbols_by_name

LayoutMode = Literal["per_stock", "merged"]


def validate_stock_cli_selection_flags(
    *,
    symbols: Sequence[str] | None,
    name: str | None,
    all_symbols: bool,
) -> None:
    """驗證選股旗標互斥：須擇一 ``symbol``／``name``／``all_symbols``。

    Raises:
        TradingReportError: 未選或同時多選。
    """
    has_symbols = bool(symbols)
    has_name = bool((name or "").strip())
    modes = sum((has_symbols, has_name, bool(all_symbols)))
    if modes == 0:
        raise TradingReportError(
            "請擇一指定選股：--symbol、--name 或 --all-symbols"
        )
    if modes > 1:
        raise TradingReportError(
            "選股參數互斥：--symbol、--name、--all-symbols 請擇一"
        )


def validate_stock_cli_layout(layout: str) -> LayoutMode:
    """驗證布局參數。

    Raises:
        TradingReportError: 非 ``per_stock``／``merged``。
    """
    value = (layout or "").strip().lower()
    if value not in {"per_stock", "merged"}:
        raise TradingReportError(
            f"無效布局 {layout!r}；僅支援 per_stock 或 merged"
        )
    return value  # type: ignore[return-value]


def resolve_stock_cli_symbols(
    session: Session,
    *,
    symbols: Sequence[str] | None = None,
    name: str | None = None,
    all_symbols: bool = False,
) -> tuple[str, ...] | None:
    """解析 CLI／選單選股結果。

    Args:
        session: SQLAlchemy session（唯讀）。
        symbols: 明確代號清單。
        name: 名稱關鍵字（重用 ``resolve_symbols_by_name``）。
        all_symbols: True 時回傳 ``None``（交給 Stage 4＝全部有交易代號）。

    Returns:
        代號 tuple；``None`` 表示全部有交易代號。

    Raises:
        TradingReportError: 旗標互斥、無有效代號、名稱無命中或歧義。
    """
    validate_stock_cli_selection_flags(
        symbols=symbols, name=name, all_symbols=all_symbols
    )
    if all_symbols:
        return None

    if name is not None and str(name).strip():
        result = resolve_symbols_by_name(session, str(name))
        if result.is_empty:
            raise TradingReportError(f"查無符合名稱：{name.strip()}")
        if result.is_ambiguous:
            hits = "、".join(h.symbol for h in result.hits)
            raise TradingReportError(
                f"名稱歧義，請改用 --symbol 指定代號：{hits}"
            )
        return (result.hits[0].symbol,)

    cleaned = [str(s).strip() for s in (symbols or ()) if s is not None and str(s).strip()]
    if not cleaned:
        raise TradingReportError("未提供有效股票代號")
    # 保留呼叫端順序去重；字串不 int 化（前導零）
    seen: set[str] = set()
    ordered: list[str] = []
    for sym in cleaned:
        if sym not in seen:
            seen.add(sym)
            ordered.append(sym)
    return tuple(ordered)
