"""FR-14 Stage 5：複委託 Excel 匯出（唯讀；安全閘；不重算財務／FIFO）。"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.complex_brokerage.db.models import CbAccount, CbBroker, CbTradeRow
from backend.complex_brokerage.finance.projection import (
    CbFeeBundle,
    CbFinanceProjection,
    CbProjectedFragment,
    project_cb_finance_for_account,
)
from backend.complex_brokerage.reports.cb_writer import (
    write_cb_annual_xlsx,
    write_cb_stock_merged_xlsx,
    write_cb_stock_per_stock_xlsx,
)
from backend.domain.exceptions import TradingReportError

LayoutMode = Literal["per_stock", "merged"]

_BLOCKING_EXPORT = frozenset({"REVIEW_REQUIRED", "BLOCKING"})


def assert_cb_export_allowed(overall_verdict: str, *, allow_partial: bool = False) -> None:
    """REVIEW／BLOCKING 不得匯出；Allow Partial 不得繞過。"""
    _ = allow_partial  # 明確忽略：契約禁止以此繞過
    if overall_verdict in _BLOCKING_EXPORT:
        raise TradingReportError(
            f"複委託匯出安全閘：overall_verdict={overall_verdict}；"
            "REVIEW REQUIRED／BLOCKING 確認完成前不得匯出，禁止 Allow Partial 繞過"
        )


def _fees_dict(fees: CbFeeBundle) -> dict[str, Decimal]:
    return {
        "commission": fees.commission,
        "trade_tax": fees.trade_tax,
        "stamp_duty": fees.stamp_duty,
        "exchange_tax": fees.exchange_tax,
        "remittance_fee": fees.remittance_fee,
        "management_fee": fees.management_fee,
        "service_fee": fees.service_fee,
        "transaction_levy": fees.transaction_levy,
    }


def _add_fees(a: dict[str, Decimal], b: dict[str, Decimal]) -> dict[str, Decimal]:
    return {k: a[k] + b[k] for k in a}


def _account_meta(session: Session, account_id: str) -> tuple[str, str]:
    acct = session.get(CbAccount, account_id)
    if acct is None:
        return "", ""
    broker = session.get(CbBroker, acct.broker_id)
    return (broker.name if broker else ""), acct.account_label


def _trade_name_map(session: Session, account_id: str) -> dict[str, str | None]:
    rows = session.scalars(
        select(CbTradeRow).where(CbTradeRow.account_id == account_id)
    )
    return {t.id: t.name for t in rows}


def build_cb_detail_rows(
    proj: CbFinanceProjection,
    *,
    broker: str,
    account_label: str,
    names: dict[str, str | None],
    report_year: int | None = None,
) -> list[dict[str, Any]]:
    """將 Stage 4 片段組成報表列（不重算價金／損益）。

    已結清：同 ``allocation_id`` 之 BUY＋SELL 合成一列。
    未結清／未配對：各自一列。
    ``report_year`` 若給定：以買入日（未結清／已結清）或賣出日（未配對賣）年份過濾。
    """
    matched_buy: dict[str, CbProjectedFragment] = {}
    matched_sell: dict[str, CbProjectedFragment] = {}
    others: list[CbProjectedFragment] = []
    for f in proj.fragments:
        if f.kind == "MATCHED" and f.allocation_id:
            if f.side == "BUY":
                matched_buy[f.allocation_id] = f
            else:
                matched_sell[f.allocation_id] = f
        else:
            others.append(f)

    rows: list[dict[str, Any]] = []
    for aid, sell in matched_sell.items():
        buy = matched_buy.get(aid)
        if buy is None:
            continue
        if report_year is not None and buy.trade_date.year != report_year:
            continue
        fees = _add_fees(_fees_dict(buy.fees), _fees_dict(sell.fees))
        rows.append(
            {
                "buy_date": buy.trade_date,
                "sell_date": sell.trade_date,
                "symbol": buy.symbol,
                "name": names.get(buy.trade_id) or names.get(sell.trade_id),
                "currency": buy.currency,
                "broker": broker,
                "account": account_label,
                "buy_price": buy.unit_price,
                "buy_qty": buy.quantity,
                "sell_price": sell.unit_price,
                "sell_qty": sell.quantity,
                "buy_gross": buy.gross,
                "sell_gross": sell.gross,
                **fees,
                # FR-19：可辨識買賣方向手續費（legacy 仍用加總 commission）
                "commission_buy": buy.fees.commission,
                "commission_sell": sell.fees.commission,
                "commission_undirected": None,
                "buy_cost": buy.buy_cost,
                "sell_income": sell.sell_income,
                "pnl": sell.pnl,
                "row_kind": "已結清",
                "note": sell.match_type or "",
            }
        )

    for f in others:
        if f.kind == "UNSOLD_BUY":
            if report_year is not None and f.trade_date.year != report_year:
                continue
            fees = _fees_dict(f.fees)
            rows.append(
                {
                    "buy_date": f.trade_date,
                    "sell_date": None,
                    "symbol": f.symbol,
                    "name": names.get(f.trade_id),
                    "currency": f.currency,
                    "broker": broker,
                    "account": account_label,
                    "buy_price": f.unit_price,
                    "buy_qty": f.quantity,
                    "sell_price": None,
                    "sell_qty": None,
                    "buy_gross": f.gross,
                    "sell_gross": None,
                    **fees,
                    "commission_buy": f.fees.commission,
                    "commission_sell": None,
                    "commission_undirected": None,
                    "buy_cost": f.buy_cost,
                    "sell_income": None,
                    "pnl": None,
                    "row_kind": "未結清",
                    "note": "",
                }
            )
        elif f.kind == "UNMATCHED_SELL":
            # FR-17：無買入年 → 未歸屬；不得因賣出年／報表年篩選而遺失
            fees = _fees_dict(f.fees)
            rows.append(
                {
                    "buy_date": None,
                    "sell_date": f.trade_date,
                    "symbol": f.symbol,
                    "name": names.get(f.trade_id),
                    "currency": f.currency,
                    "broker": broker,
                    "account": account_label,
                    "buy_price": None,
                    "buy_qty": None,
                    "sell_price": f.unit_price,
                    "sell_qty": f.quantity,
                    "buy_gross": None,
                    "sell_gross": f.gross,
                    **fees,
                    "commission_buy": None,
                    "commission_sell": f.fees.commission,
                    "commission_undirected": None,
                    "buy_cost": None,
                    "sell_income": f.sell_income,
                    "pnl": None,
                    "row_kind": "未配對賣出",
                    "note": "【未歸屬買入年度】",
                }
            )

    rows.sort(
        key=lambda r: (
            r.get("currency") or "",
            r.get("symbol") or "",
            r.get("buy_date") or date.min,
            r.get("sell_date") or date.min,
        )
    )
    return rows


def build_cb_summary_rows(
    proj: CbFinanceProjection,
    detail_rows: list[dict[str, Any]],
    *,
    from_details: bool = False,
) -> list[dict[str, Any]]:
    """依幣別彙總（禁止跨幣別加總）。

    ``from_details=False``（預設）：損益／剩餘成本／八費採 Stage 4 投影帳戶彙總。
    ``from_details=True``：由明細列加總（年度篩選／個股子集用）。
    """
    settled_qty: dict[str, int] = defaultdict(int)
    unsold_qty: dict[str, int] = defaultdict(int)
    pnl_d: dict[str, Decimal] = defaultdict(lambda: Decimal(0))
    rem_d: dict[str, Decimal] = defaultdict(lambda: Decimal(0))
    fee_d: dict[str, Decimal] = defaultdict(lambda: Decimal(0))
    fee_keys = (
        "commission",
        "trade_tax",
        "stamp_duty",
        "exchange_tax",
        "remittance_fee",
        "management_fee",
        "service_fee",
        "transaction_levy",
    )
    for r in detail_rows:
        ccy = str(r.get("currency") or "")
        if r.get("row_kind") == "已結清":
            settled_qty[ccy] += int(r.get("sell_qty") or 0)
            if r.get("pnl") is not None:
                pnl_d[ccy] += r["pnl"]
        elif r.get("row_kind") == "未結清":
            unsold_qty[ccy] += int(r.get("buy_qty") or 0)
            if r.get("buy_cost") is not None:
                rem_d[ccy] += r["buy_cost"]
        for k in fee_keys:
            fee_d[ccy] += r.get(k) or Decimal(0)

    if from_details:
        currencies = sorted(set(settled_qty) | set(unsold_qty) | set(pnl_d) | set(rem_d) | set(fee_d))
        return [
            {
                "currency": ccy,
                "realized_pnl": pnl_d.get(ccy, Decimal(0)),
                "remaining_cost": rem_d.get(ccy, Decimal(0)),
                "fee_total": fee_d.get(ccy, Decimal(0)),
                "settled_qty": settled_qty.get(ccy, 0),
                "unsold_qty": unsold_qty.get(ccy, 0),
            }
            for ccy in currencies
        ]

    currencies = sorted(
        set(proj.realized_pnl_by_currency)
        | set(proj.remaining_cost_by_currency)
        | set(proj.fee_total_by_currency)
        | set(settled_qty)
        | set(unsold_qty)
    )
    return [
        {
            "currency": ccy,
            "realized_pnl": proj.realized_pnl_by_currency.get(ccy, Decimal(0)),
            "remaining_cost": proj.remaining_cost_by_currency.get(ccy, Decimal(0)),
            "fee_total": proj.fee_total_by_currency.get(ccy, Decimal(0)),
            "settled_qty": settled_qty.get(ccy, 0),
            "unsold_qty": unsold_qty.get(ccy, 0),
        }
        for ccy in currencies
    ]


def _meta_from_proj(
    proj: CbFinanceProjection,
    *,
    broker: str,
    account_label: str,
    report_year: int | None,
    as_of: date | None,
) -> dict[str, Any]:
    warning = ""
    note = "; ".join(proj.notes) if proj.notes else ""
    if proj.overall_verdict == "PASS_WITH_WARNING":
        warning = "PASS WITH WARNING：可匯出；非 DRAFT"
    return {
        "broker": broker,
        "account_label": account_label,
        "as_of": as_of.isoformat() if as_of else "",
        "report_year": report_year if report_year is not None else "",
        "run_id": proj.run_id,
        "run_current": proj.run_current,
        "overall_verdict": proj.overall_verdict,
        "note": note,
        "warning": warning,
    }


def export_cb_annual_xlsx(
    session: Session,
    *,
    account_id: str,
    report_year: int,
    output_dir: Path,
    as_of: date | None = None,
    allow_partial: bool = False,
    when: datetime | None = None,
    today: date | None = None,
    report_version: str | None = None,
) -> Path:
    """匯出複委託年度交易報表（FR-17：共同 as_of；僅持久化有效 Run）。"""
    from backend.complex_brokerage.reports.v2_cb_export import (
        build_cb_summary_v2,
        write_cb_annual_xlsx_v2,
    )
    from backend.reports.report_version import ReportVersion, parse_report_version
    from backend.services.annual_report_service import (
        resolve_annual_as_of,
        resolve_shared_report_as_of,
    )

    version = parse_report_version(report_version)
    today_d = today or date.today()
    resolve_annual_as_of(report_year, as_of, today=today_d)  # 禁止未來報表年
    cutoff = resolve_shared_report_as_of(as_of, today=today_d)
    proj = project_cb_finance_for_account(
        session, account_id, as_of=cutoff, require_persisted_run=True
    )
    assert_cb_export_allowed(proj.overall_verdict, allow_partial=allow_partial)
    broker, label = _account_meta(session, account_id)
    names = _trade_name_map(session, account_id)
    details = build_cb_detail_rows(
        proj,
        broker=broker,
        account_label=label,
        names=names,
        report_year=report_year,
    )
    meta = _meta_from_proj(
        proj, broker=broker, account_label=label, report_year=report_year, as_of=cutoff
    )
    if version is ReportVersion.V2:
        return write_cb_annual_xlsx_v2(
            detail_rows=details,
            summary_rows=build_cb_summary_v2(details),
            meta=meta,
            output_dir=output_dir,
            report_year=report_year,
            when=when,
        )
    summary = build_cb_summary_rows(proj, details, from_details=True)
    return write_cb_annual_xlsx(
        detail_rows=details,
        summary_rows=summary,
        meta=meta,
        output_dir=output_dir,
        report_year=report_year,
        when=when,
    )


def export_cb_stock_xlsx(
    session: Session,
    *,
    account_id: str,
    output_dir: Path,
    symbols: list[str] | None = None,
    as_of: date | None = None,
    allow_partial: bool = False,
    layout: LayoutMode = "per_stock",
    when: datetime | None = None,
    report_version: str | None = None,
) -> list[Path]:
    """匯出複委託個股全歷史報表（``per_stock`` 或 ``merged``）。"""
    from backend.complex_brokerage.reports.v2_cb_export import (
        build_cb_summary_v2,
        load_cb_raw_trades,
        write_cb_stock_merged_v2_pair,
        write_cb_stock_per_stock_v2,
    )
    from backend.reports.report_version import ReportVersion, parse_report_version

    version = parse_report_version(report_version)
    proj = project_cb_finance_for_account(
        session, account_id, as_of=as_of, require_persisted_run=True
    )
    assert_cb_export_allowed(proj.overall_verdict, allow_partial=allow_partial)
    broker, label = _account_meta(session, account_id)
    names = _trade_name_map(session, account_id)
    details = build_cb_detail_rows(
        proj, broker=broker, account_label=label, names=names, report_year=None
    )
    if symbols:
        want = set(symbols)
        details = [r for r in details if r.get("symbol") in want]
    by_symbol: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in details:
        by_symbol[str(r["symbol"])].append(r)

    meta = _meta_from_proj(
        proj, broker=broker, account_label=label, report_year=None, as_of=as_of
    )

    if version is ReportVersion.V2:
        stamp = (when or datetime.now()).strftime("%Y-%m-%d_%H-%M-%S")
        export_id = f"cb-stock-{stamp}"
        raw_all = load_cb_raw_trades(
            session,
            account_id,
            symbols=set(by_symbol) if by_symbol else None,
            broker=broker,
            account_label=label,
        )
        raw_by: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for t in raw_all:
            raw_by[str(t["symbol"])].append(t)
        if layout == "merged":
            return write_cb_stock_merged_v2_pair(
                by_symbol=dict(by_symbol),
                raw_by_symbol=dict(raw_by),
                summary_rows=build_cb_summary_v2(details),
                output_dir=output_dir,
                as_of=as_of,
                when=when,
                export_id=export_id,
                symbols=sorted(by_symbol),
            )
        paths_v2: list[Path] = []
        for symbol in sorted(by_symbol):
            rows = by_symbol[symbol]
            paths_v2.append(
                write_cb_stock_per_stock_v2(
                    symbol=symbol,
                    detail_rows=rows,
                    raw_trades=raw_by.get(symbol, []),
                    summary_rows=build_cb_summary_v2(rows),
                    meta=meta,
                    output_dir=output_dir,
                    when=when,
                    export_id=f"{export_id}-{symbol}",
                )
            )
        return paths_v2

    if layout == "merged":
        summary = build_cb_summary_rows(proj, details, from_details=True)
        path = write_cb_stock_merged_xlsx(
            by_symbol=dict(by_symbol),
            summary_rows=summary,
            meta=meta,
            output_dir=output_dir,
            when=when,
        )
        return [path]

    paths: list[Path] = []
    for symbol in sorted(by_symbol):
        rows = by_symbol[symbol]
        summary = build_cb_summary_rows(proj, rows, from_details=True)
        paths.append(
            write_cb_stock_per_stock_xlsx(
                symbol=symbol,
                detail_rows=rows,
                summary_rows=summary,
                meta=meta,
                output_dir=output_dir,
                when=when,
            )
        )
    return paths
