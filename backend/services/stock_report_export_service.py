"""FR-13 Stage 4：個股 Excel 匯出（唯讀呈現；重用 Stage 3／FR-12 Writer）。

禁止重跑 FIFO、重算財務公式或寫入交易 DB。
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Literal

from sqlalchemy.orm import Session

from backend.reports.report_version import ReportVersion, parse_report_version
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


def _line_to_v2(line: StockReportLine) -> dict:
    return {
        "row": line.row,
        "row_kind": "已結清" if line.settled else "未結清",
        "account": line.account_label,
        "currency": line.currency,
        "broker": line.broker_name,
    }


def _stock_summary_to_v2(lines: list[StockReportLine]) -> list[dict]:
    """依券商／帳戶／幣別彙總（整體獲利率＝Σ損益/Σ成本）。"""
    buckets: dict[tuple[str, str, str], dict] = {}
    for line in lines:
        key = (line.broker_name, line.account_label, line.currency)
        b = buckets.setdefault(
            key,
            {
                "broker": line.broker_name,
                "account": line.account_label,
                "currency": line.currency,
                "buy_cost_total": Decimal(0),
                "settled_cost": Decimal(0),
                "unsettled_cost": Decimal(0),
                "settled_income": Decimal(0),
                "realized_pnl": Decimal(0),
                "settled_qty": 0,
                "unsettled_qty": 0,
                "buy_commission": Decimal(0),
                "sell_commission": Decimal(0),
                "tax": Decimal(0),
                "interest": Decimal(0),
            },
        )
        b["buy_cost_total"] += line.row.cost
        b["buy_commission"] += line.row.buy_commission
        if line.settled:
            b["settled_cost"] += line.row.cost
            b["settled_qty"] += int(line.row.buy_qty)
            if line.row.income is not None:
                b["settled_income"] += line.row.income
            if line.row.profit is not None:
                b["realized_pnl"] += line.row.profit
            if line.row.sell_commission is not None:
                b["sell_commission"] += line.row.sell_commission
            if line.row.sell_tax is not None:
                b["tax"] += line.row.sell_tax
            if line.row.interest is not None:
                b["interest"] += line.row.interest
        else:
            b["unsettled_cost"] += line.row.cost
            b["unsettled_qty"] += int(line.row.buy_qty)
    out: list[dict] = []
    for b in buckets.values():
        rate = None
        if b["settled_cost"] > 0:
            rate = b["realized_pnl"] / b["settled_cost"]
        b["settled_profit_rate"] = rate
        b["fee_total"] = (
            b["buy_commission"] + b["sell_commission"] + b["tax"] + b["interest"]
        )
        out.append(b)
    return out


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
    report_version: str | None = None,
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
        report_version: ``legacy``（預設）或 ``v2``。

    Returns:
        產生之 XLSX 路徑清單（``per_stock`` 可能多檔；``merged`` legacy 單一；
        ``merged`` v2 為 FIFO＋原始交易兩本）。

    Raises:
        TradingReportError: 轉傳 Stage 3 驗證失敗（含完整模式 blocking）。
    """
    version = parse_report_version(report_version)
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

    if version is ReportVersion.V2:
        from backend.reports.v2_stock_writer import (
            write_tw_stock_merged_v2_pair,
            write_tw_stock_per_stock_v2,
        )

        stamp = (when or datetime.now()).strftime("%Y-%m-%d_%H-%M-%S")
        export_id = f"tw-stock-{stamp}"
        if layout == "merged":
            fifo_by = {
                sym: [
                    _line_to_v2(ln)
                    for ln in result.lines
                    if ln.row.symbol == sym
                ]
                for sym in result.symbols
            }
            return write_tw_stock_merged_v2_pair(
                fifo_by_symbol=fifo_by,
                trades_by_symbol=trades_by_symbol,
                summary_rows=_stock_summary_to_v2(list(result.lines)),
                output_dir=output_dir,
                as_of=result.as_of,
                draft=result.draft,
                when=when,
                export_id=export_id,
                symbols=list(result.symbols),
            )

        paths: list[Path] = []
        for symbol in result.symbols:
            lines = [ln for ln in result.lines if ln.row.symbol == symbol]
            paths.append(
                write_tw_stock_per_stock_v2(
                    symbol=symbol,
                    fifo_lines=[_line_to_v2(ln) for ln in lines],
                    raw_trades=trades_by_symbol.get(symbol, []),
                    summary_rows=_stock_summary_to_v2(lines),
                    output_dir=output_dir,
                    as_of=result.as_of,
                    draft=result.draft,
                    when=when,
                    export_id=f"{export_id}-{symbol}",
                )
            )
        return paths

    if layout == "merged":
        path = write_stock_report_merged_xlsx(
            result=result,
            trades_by_symbol=trades_by_symbol,
            output_dir=output_dir,
            when=when,
        )
        return [path]

    paths = []
    for symbol in result.symbols:
        lines = [ln for ln in result.lines if ln.row.symbol == symbol]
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
