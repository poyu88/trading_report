"""FR-16 Stage 1：同日 MARGIN 虛擬排序解析（純函式；禁止 DB／持久副作用）。

重用 ``run_fifo`` 與 ``project_margin_finance``；不引入新本金公式。
推定結果為財務契約推定，不得宣稱為已證實之真實成交順序。
"""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date
from decimal import Decimal
from itertools import permutations, product
from typing import Any, Literal

from backend.domain.models import LotRemaining
from backend.services.fifo_matcher import MatchInputTrade, MatchResult, run_fifo
from backend.services.margin_finance import (
    MarginFinanceProjection,
    MarginTradeAmounts,
    project_margin_finance,
)

ISSUE_MARGIN_SAME_DAY_ORDER_AMBIGUOUS = "MARGIN_SAME_DAY_ORDER_AMBIGUOUS"
ISSUE_MARGIN_SAME_DAY_ORDER_UNRESOLVED = "MARGIN_SAME_DAY_ORDER_UNRESOLVED"
ISSUE_MARGIN_SAME_DAY_ORDER_SEARCH_LIMIT = "MARGIN_SAME_DAY_ORDER_SEARCH_LIMIT"

INFERENCE_DISCLAIMER = (
    "本結果為依股數配對與 FR-15 財務守恆契約所得之虛擬排序推定，"
    "不得宣稱為已證實的真實成交順序。"
)

Status = Literal[
    "unique",
    "ambiguous",
    "unresolved",
    "search_limit",
    "no_ambiguity",
]

DEFAULT_MAX_MOVABLE_PER_DAY = 8
DEFAULT_MAX_CANDIDATES = 10_000
FR16_ORDER_VERSION = "fr16_margin_order_v1"


def build_fr16_fingerprint_extra(
    amounts: Mapping[str, MarginTradeAmounts],
    resolutions: Sequence[MarginSameDayOrderResult],
) -> dict[str, Any]:
    """供 ``input_fingerprint(..., extra=)``：融資金額＋解析摘要（不含持久欄位覆寫）。"""
    amount_rows = [
        {
            "trade_id": tid,
            "side": a.side,
            "symbol": a.symbol,
            "qty": a.quantity,
            "gross": str(a.gross_amount),
            "commission": str(a.commission),
            "tax": str(a.tax),
            "interest": str(a.interest),
            "net": None if a.net_settlement is None else str(a.net_settlement),
        }
        for tid, a in sorted(amounts.items(), key=lambda x: x[0])
    ]
    groups = [
        {
            "account_id": r.account_id,
            "symbol": r.symbol,
            "currency": r.currency,
            "status": r.status,
            "issue_code": r.issue_code,
            "candidates_evaluated": r.candidates_evaluated,
            "candidates_planned": r.candidates_planned,
            "valid_economic_solutions": r.valid_economic_solutions,
            "virtual_source_orders": dict(sorted((r.virtual_source_orders or {}).items())),
        }
        for r in sorted(
            resolutions, key=lambda x: (x.account_id, x.symbol, x.currency)
        )
    ]
    return {
        "fr16_margin_same_day_order_version": FR16_ORDER_VERSION,
        "margin_amounts": amount_rows,
        "resolution_groups": groups,
        "inference_disclaimer": INFERENCE_DISCLAIMER,
    }


def fr16_blocking_issues_from_resolutions(
    resolutions: Sequence[MarginSameDayOrderResult],
) -> list:
    """將多解／無解／超限轉為 blocking ``ReconciliationIssue``。"""
    from backend.domain.models import ReconciliationIssue

    out: list[ReconciliationIssue] = []
    for r in resolutions:
        if r.status not in {"ambiguous", "unresolved", "search_limit"}:
            continue
        code = r.issue_code or ISSUE_MARGIN_SAME_DAY_ORDER_UNRESOLVED
        out.append(
            ReconciliationIssue(
                issue_code=code,
                severity="blocking",
                trade_id=None,
                detail={
                    "symbol": r.symbol,
                    "currency": r.currency,
                    "account_id": r.account_id,
                    "status": r.status,
                    "trade_dates": list(r.involved_trade_dates),
                    "candidates_evaluated": r.candidates_evaluated,
                    "candidates_planned": r.candidates_planned,
                    "valid_economic_solutions": r.valid_economic_solutions,
                    "message": (
                        "同日融資虛擬排序無法唯一推定；"
                        "不得作為有效完整配對／正式融資報表依據"
                    ),
                    "inference_disclaimer": INFERENCE_DISCLAIMER,
                    "next_step": (
                        "請補上明確成交時間或交易序號後重新匯入並重跑 FIFO；"
                        "請勿直接以 SQL 改寫排序"
                    ),
                },
            )
        )
    return out


def merge_virtual_source_orders(
    resolutions: Sequence[MarginSameDayOrderResult],
) -> dict[str, int]:
    """僅合併 ``unique`` 組之虛擬序；失敗組不套用。"""
    merged: dict[str, int] = {}
    for r in resolutions:
        if r.status == "unique" and r.virtual_source_orders:
            merged.update(r.virtual_source_orders)
    return merged


@dataclass(frozen=True)
class MarginSameDayOrderResult:
    """單一隔離鍵（帳戶／標的／幣別）之解析結果。"""

    account_id: str
    symbol: str
    currency: str
    status: Status
    issue_code: str | None
    virtual_source_orders: dict[str, int] | None
    candidates_evaluated: int
    candidates_planned: int
    valid_economic_solutions: int
    inference_disclaimer: str
    baseline_finance_valid: bool | None
    economic_fingerprint: tuple[Any, ...] | None
    involved_trade_dates: tuple[str, ...] = ()


def is_movable_margin_trade(trade: MatchInputTrade) -> bool:
    """可動＝MARGIN 且缺 ``trade_time`` 與 ``trade_sequence``。"""
    if trade.trade_type != "MARGIN":
        return False
    return trade.trade_time is None and trade.trade_sequence is None


def economic_fingerprint(
    match: MatchResult,
    projection: MarginFinanceProjection,
) -> tuple[Any, ...]:
    """完整投影指紋（含費用第一片段落點；供診斷／相異證明）。"""
    return (
        _pairing_multiset(match),
        _principal_allocation(projection),
        _remaining_capitals(projection),
        _fragment_finance_detail(projection),
    )


def economic_solution_key(
    match: MatchResult,
    projection: MarginFinanceProjection,
) -> tuple[Any, ...]:
    """唯一性用經濟解鍵：配對＋本金分配＋剩餘＋合計損益（不含費用落點序）。

    排列不同但本金／合計財務相同 → 同一經濟解。費用第一片段落點差異不單獨拆解。
    """
    total_pnl = sum((f.settlement_pnl for f in projection.fragments), start=Decimal(0))
    total_buy_input = sum((f.buy_input for f in projection.fragments), start=Decimal(0))
    total_sell_recovery = sum(
        (f.sell_recovery for f in projection.fragments), start=Decimal(0)
    )
    return (
        _pairing_multiset(match),
        _principal_allocation(projection),
        _remaining_capitals(projection),
        str(total_pnl),
        str(total_buy_input),
        str(total_sell_recovery),
    )


def _pairing_multiset(match: MatchResult) -> tuple[Any, ...]:
    return tuple(
        sorted(
            (a.buy_trade_id, a.sell_trade_id, a.quantity)
            for a in match.allocations
            if a.buy_trade_id is not None
        )
    )


def _principal_allocation(projection: MarginFinanceProjection) -> tuple[Any, ...]:
    return tuple(
        sorted(
            (
                f.buy_trade_id,
                f.sell_trade_id,
                f.quantity,
                str(f.margin_principal_fragment),
                str(f.delivery_principal_fragment),
            )
            for f in projection.fragments
        )
    )


def _remaining_capitals(projection: MarginFinanceProjection) -> tuple[Any, ...]:
    return tuple(
        sorted(
            (
                str(r.get("buy_trade_id")),
                int(r.get("quantity", 0)),
                str(r.get("remaining_margin_principal")),
                str(r.get("remaining_delivery_principal")),
                str(r.get("remaining_gross")),
            )
            for r in projection.remaining_lots
        )
    )


def _fragment_finance_detail(projection: MarginFinanceProjection) -> tuple[Any, ...]:
    return tuple(
        sorted(
            (
                f.buy_trade_id,
                f.sell_trade_id,
                f.quantity,
                str(f.buy_input),
                str(f.sell_recovery),
                str(f.settlement_pnl),
                str(f.buy_commission),
                str(f.sell_commission),
                str(f.sell_tax),
                str(f.interest),
            )
            for f in projection.fragments
        )
    )


def resolve_margin_same_day_orders(
    trades: Sequence[MatchInputTrade],
    amounts: Mapping[str, MarginTradeAmounts],
    *,
    max_movable_per_day: int = DEFAULT_MAX_MOVABLE_PER_DAY,
    max_candidates: int = DEFAULT_MAX_CANDIDATES,
) -> list[MarginSameDayOrderResult]:
    """依帳戶／標的／幣別隔離解析；各組互不交叉。"""
    groups: dict[tuple[str, str, str], list[MatchInputTrade]] = defaultdict(list)
    for t in trades:
        if t.trade_type != "MARGIN":
            continue
        groups[(t.account_id, t.symbol, t.currency)].append(t)

    results: list[MarginSameDayOrderResult] = []
    for key in sorted(groups.keys()):
        account_id, symbol, currency = key
        group_trades = groups[key]
        group_amounts = {
            tid: amounts[tid]
            for tid in (t.trade_id for t in group_trades)
            if tid in amounts
        }
        results.append(
            _resolve_one_group(
                group_trades,
                group_amounts,
                account_id=account_id,
                symbol=symbol,
                currency=currency,
                max_movable_per_day=max_movable_per_day,
                max_candidates=max_candidates,
            )
        )
    return results


def resolve_margin_same_day_order(
    trades: Sequence[MatchInputTrade],
    amounts: Mapping[str, MarginTradeAmounts],
    *,
    max_movable_per_day: int = DEFAULT_MAX_MOVABLE_PER_DAY,
    max_candidates: int = DEFAULT_MAX_CANDIDATES,
) -> MarginSameDayOrderResult:
    """解析單一隔離組（輸入應僅含一組帳戶／標的／幣別之 MARGIN）。

    若輸入含多組，回傳第一組結果；完整多組請用 ``resolve_margin_same_day_orders``。
    """
    results = resolve_margin_same_day_orders(
        trades,
        amounts,
        max_movable_per_day=max_movable_per_day,
        max_candidates=max_candidates,
    )
    if not results:
        return MarginSameDayOrderResult(
            account_id="",
            symbol="",
            currency="",
            status="no_ambiguity",
            issue_code=None,
            virtual_source_orders=None,
            candidates_evaluated=0,
            candidates_planned=0,
            valid_economic_solutions=0,
            inference_disclaimer=INFERENCE_DISCLAIMER,
            baseline_finance_valid=None,
            economic_fingerprint=None,
        )
    return results[0]


def _resolve_one_group(
    trades: Sequence[MatchInputTrade],
    amounts: Mapping[str, MarginTradeAmounts],
    *,
    account_id: str,
    symbol: str,
    currency: str,
    max_movable_per_day: int,
    max_candidates: int,
) -> MarginSameDayOrderResult:
    by_day: dict[date, list[MatchInputTrade]] = defaultdict(list)
    for t in trades:
        by_day[t.trade_date].append(t)

    day_side_movables: dict[date, tuple[list[str], list[str]]] = {}
    for day, day_trades in by_day.items():
        buys = sorted(
            (t.trade_id for t in day_trades if t.side == "BUY" and is_movable_margin_trade(t)),
        )
        sells = sorted(
            (
                t.trade_id
                for t in day_trades
                if t.side == "SELL" and is_movable_margin_trade(t)
            ),
        )
        day_side_movables[day] = (buys, sells)

    day_keys = sorted(day_side_movables.keys())
    dates_iso = tuple(d.isoformat() for d in day_keys)

    # 單日可動總數（買+賣）上限
    for day, (buys, sells) in day_side_movables.items():
        if len(buys) + len(sells) > max_movable_per_day:
            return _limit_result(
                account_id,
                symbol,
                currency,
                planned=0,
                evaluated=0,
                involved_trade_dates=dates_iso,
            )

    # 各日：買側排列數 × 賣側排列數；無歧義日貢獻 1
    per_day_counts: list[int] = []
    for day in day_keys:
        buys, sells = day_side_movables[day]
        n = math.factorial(len(buys)) * math.factorial(len(sells))
        per_day_counts.append(max(n, 1))

    planned = 1
    for n in per_day_counts:
        planned *= n
        if planned > max_candidates:
            return _limit_result(
                account_id,
                symbol,
                currency,
                planned=planned,
                evaluated=0,
                involved_trade_dates=dates_iso,
            )

    substantive = any(
        len(buys) >= 2 or len(sells) >= 2 for buys, sells in day_side_movables.values()
    )

    baseline_orders = {t.trade_id: t.source_order for t in trades}
    baseline_eval = _evaluate_candidate(trades, amounts, baseline_orders)

    if not substantive:
        return MarginSameDayOrderResult(
            account_id=account_id,
            symbol=symbol,
            currency=currency,
            status="no_ambiguity",
            issue_code=None,
            virtual_source_orders=None,
            candidates_evaluated=1,
            candidates_planned=1,
            valid_economic_solutions=1 if baseline_eval[0] else 0,
            inference_disclaimer=INFERENCE_DISCLAIMER,
            baseline_finance_valid=baseline_eval[0],
            economic_fingerprint=baseline_eval[1] if baseline_eval[0] else None,
            involved_trade_dates=dates_iso,
        )

    # 建立各日買／賣排列空間（決定性：trade_id 已排序）
    day_perm_spaces: list[tuple[date, list[tuple[tuple[str, ...], tuple[str, ...]]]]] = []
    for day in day_keys:
        buys, sells = day_side_movables[day]
        buy_perms: list[tuple[str, ...]]
        sell_perms: list[tuple[str, ...]]
        buy_perms = list(permutations(buys)) if buys else [()]
        sell_perms = list(permutations(sells)) if sells else [()]
        combos = [(bp, sp) for bp in buy_perms for sp in sell_perms]
        day_perm_spaces.append((day, combos))

    # 再次確認 planned
    planned_check = 1
    for _day, combos in day_perm_spaces:
        planned_check *= len(combos)
    if planned_check > max_candidates:
        return _limit_result(
            account_id,
            symbol,
            currency,
            planned=planned_check,
            evaluated=0,
            involved_trade_dates=dates_iso,
        )

    combo_lists = [combos for _day, combos in day_perm_spaces]
    solutions: dict[tuple[Any, ...], dict[str, int]] = {}
    evaluated = 0

    for combo_tuple in product(*combo_lists):
        evaluated += 1
        if evaluated > max_candidates:
            return _limit_result(
                account_id,
                symbol,
                currency,
                planned=planned_check,
                evaluated=evaluated - 1,
                involved_trade_dates=dates_iso,
            )
        virtual: dict[str, int] = {}
        # 為可動交易分配虛擬 source_order（同日同側遞增；跨側分離無妨）
        rank = 0
        for (day, _combos), (buy_perm, sell_perm) in zip(
            day_perm_spaces, combo_tuple, strict=True
        ):
            for tid in buy_perm:
                virtual[tid] = rank
                rank += 1
            for tid in sell_perm:
                virtual[tid] = rank
                rank += 1

        ok, solution_key = _evaluate_candidate(trades, amounts, virtual)
        if not ok or solution_key is None:
            continue
        if solution_key not in solutions:
            solutions[solution_key] = dict(virtual)

    n_sol = len(solutions)
    if n_sol == 0:
        return MarginSameDayOrderResult(
            account_id=account_id,
            symbol=symbol,
            currency=currency,
            status="unresolved",
            issue_code=ISSUE_MARGIN_SAME_DAY_ORDER_UNRESOLVED,
            virtual_source_orders=None,
            candidates_evaluated=evaluated,
            candidates_planned=planned_check,
            valid_economic_solutions=0,
            inference_disclaimer=INFERENCE_DISCLAIMER,
            baseline_finance_valid=baseline_eval[0],
            economic_fingerprint=None,
            involved_trade_dates=dates_iso,
        )
    if n_sol > 1:
        return MarginSameDayOrderResult(
            account_id=account_id,
            symbol=symbol,
            currency=currency,
            status="ambiguous",
            issue_code=ISSUE_MARGIN_SAME_DAY_ORDER_AMBIGUOUS,
            virtual_source_orders=None,
            candidates_evaluated=evaluated,
            candidates_planned=planned_check,
            valid_economic_solutions=n_sol,
            inference_disclaimer=INFERENCE_DISCLAIMER,
            baseline_finance_valid=baseline_eval[0],
            economic_fingerprint=None,
            involved_trade_dates=dates_iso,
        )

    only_fp, only_virtual = next(iter(solutions.items()))
    return MarginSameDayOrderResult(
        account_id=account_id,
        symbol=symbol,
        currency=currency,
        status="unique",
        issue_code=None,
        virtual_source_orders=only_virtual,
        candidates_evaluated=evaluated,
        candidates_planned=planned_check,
        valid_economic_solutions=1,
        inference_disclaimer=INFERENCE_DISCLAIMER,
        baseline_finance_valid=baseline_eval[0],
        economic_fingerprint=only_fp,
        involved_trade_dates=dates_iso,
    )


def _limit_result(
    account_id: str,
    symbol: str,
    currency: str,
    *,
    planned: int,
    evaluated: int,
    involved_trade_dates: tuple[str, ...] = (),
) -> MarginSameDayOrderResult:
    return MarginSameDayOrderResult(
        account_id=account_id,
        symbol=symbol,
        currency=currency,
        status="search_limit",
        issue_code=ISSUE_MARGIN_SAME_DAY_ORDER_SEARCH_LIMIT,
        virtual_source_orders=None,
        candidates_evaluated=evaluated,
        candidates_planned=planned,
        valid_economic_solutions=0,
        inference_disclaimer=INFERENCE_DISCLAIMER,
        baseline_finance_valid=None,
        economic_fingerprint=None,
        involved_trade_dates=involved_trade_dates,
    )


def _evaluate_candidate(
    trades: Sequence[MatchInputTrade],
    amounts: Mapping[str, MarginTradeAmounts],
    virtual_orders: Mapping[str, int],
) -> tuple[bool, tuple[Any, ...] | None]:
    """以虛擬 source_order 評估；不修改呼叫端傳入之 trades。"""
    applied = [
        replace(t, source_order=virtual_orders[t.trade_id])
        if t.trade_id in virtual_orders
        else t
        for t in trades
    ]
    match = run_fifo("fr16-resolve", applied)
    if match.blocking:
        return False, None
    unsold: list[LotRemaining] = list(match.unsold)
    projection = project_margin_finance(match.allocations, amounts, unsold=unsold)
    if not projection.valid:
        return False, None
    return True, economic_solution_key(match, projection)
