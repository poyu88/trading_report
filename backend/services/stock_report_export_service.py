"""FR-13 Stage 4：個股 Excel 匯出（唯讀呈現；重用 Stage 3／FR-12 Writer）。

禁止重跑 FIFO、重算財務公式或寫入交易 DB。
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, datetime
from pathlib import Path
from typing import Literal

from sqlalchemy.orm import Session

from backend.reports.stock_report_writer import (
    write_stock_report_merged_xlsx,
    write_stock_report_per_stock_xlsx,
)
from backend.services.stock_history_query import query_stock_history
from backend.services.stock_report_service import (
    StockReportLine,
    StockSummary,
    build_stock_report,
    resolve_stock_display_name,
)

LayoutMode = Literal["per_stock", "merged"]


def export_stock_report_xlsx(
    session: Session,
    *,
    output_dir: Path,
    symbols: Sequence[str] | None = None,
    as_of: date | None = None,
    today: date | None = None,
    allow_partial: bool = False,
    layout: LayoutMode = "per_stock",
    when: datetime | None = None,
) -> list[Path]:
    """匯出個股全歷史 Excel。

    Args:
        session: SQLAlchemy session（唯讀）。
        output_dir: 輸出目錄。
        symbols: 指定代號；``None``／空＝全部有交易代號。
        as_of: 截止日；預設 today。
        today: 可注入「今天」。
        allow_partial: 對齊 Stage 3／FR-12 DRAFT 語意。
        layout: ``per_stock``（預設每股一本）或 ``merged``（合併分 Sheet）。
        when: 檔名時間戳（測試可固定）。

    Returns:
        產生之 XLSX 路徑清單（``per_stock`` 可能多檔；``merged`` 單一元素）。

    Raises:
        TradingReportError: 轉傳 Stage 3 驗證失敗（含完整模式 blocking）。
    """
    result = build_stock_report(
        session,
        symbols=symbols,
        as_of=as_of,
        today=today,
        allow_partial=allow_partial,
    )
    output_dir.mkdir(parents=True, exist_ok=True)

    # 原始交易：重用 Stage 1 分離集合（不因 FIFO 展開重複）
    history = query_stock_history(session, symbols=list(result.symbols) or symbols)
    trades_by_symbol: dict[str, list] = {}
    for trade in history.trades:
        trades_by_symbol.setdefault(trade.symbol, []).append(trade)

    if layout == "merged":
        path = write_stock_report_merged_xlsx(
            result=result,
            trades_by_symbol=trades_by_symbol,
            output_dir=output_dir,
            when=when,
        )
        return [path]

    paths: list[Path] = []
    for symbol in result.symbols:
        lines: list[StockReportLine] = [
            ln for ln in result.lines if ln.row.symbol == symbol
        ]
        summaries: list[StockSummary] = [
            s for s in result.stock_summaries if s.symbol == symbol
        ]
        display_name = (
            summaries[0].display_name
            if summaries
            else resolve_stock_display_name(session, symbol)
        )
        paths.append(
            write_stock_report_per_stock_xlsx(
                symbol=symbol,
                display_name=display_name,
                result=result,
                lines=lines,
                trades=trades_by_symbol.get(symbol, []),
                summaries=summaries,
                output_dir=output_dir,
                when=when,
            )
        )
    return paths
