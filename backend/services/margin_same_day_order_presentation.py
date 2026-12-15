"""FR-16 Stage 3：同日融資順序推定／錯誤之繁中呈現（CLI stderr／選單）。

不重算財務；僅格式化既有 issue／config 稽核欄位。
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from typing import Any

from backend.domain.models import ReconciliationIssue
from backend.services.margin_same_day_order import (
    INFERENCE_DISCLAIMER,
    ISSUE_MARGIN_SAME_DAY_ORDER_AMBIGUOUS,
    ISSUE_MARGIN_SAME_DAY_ORDER_SEARCH_LIMIT,
    ISSUE_MARGIN_SAME_DAY_ORDER_UNRESOLVED,
)

_FR16_ISSUE_CODES = frozenset(
    {
        ISSUE_MARGIN_SAME_DAY_ORDER_AMBIGUOUS,
        ISSUE_MARGIN_SAME_DAY_ORDER_UNRESOLVED,
        ISSUE_MARGIN_SAME_DAY_ORDER_SEARCH_LIMIT,
    }
)

_REASON: dict[str, str] = {
    ISSUE_MARGIN_SAME_DAY_ORDER_AMBIGUOUS: (
        "同日融資可動交易存在多組不同的有效經濟解，系統無法唯一推定配對順序。"
    ),
    ISSUE_MARGIN_SAME_DAY_ORDER_UNRESOLVED: (
        "在核准搜尋範圍內，找不到符合 FR-15 財務守恆契約的同日融資配對順序。"
    ),
    ISSUE_MARGIN_SAME_DAY_ORDER_SEARCH_LIMIT: (
        "可動交易筆數或候選組合超過核准搜尋上限，尚未完成唯一性判定，"
        "因此不採用任何部分搜尋結果。"
    ),
}

_NEXT_STEP: dict[str, str] = {
    ISSUE_MARGIN_SAME_DAY_ORDER_AMBIGUOUS: (
        "請於標準回填 CSV 補上可信的成交時間或交易序號後重新匯入並重跑 FIFO；"
        "請勿直接以 SQL 改寫排序。"
    ),
    ISSUE_MARGIN_SAME_DAY_ORDER_UNRESOLVED: (
        "請核對同日融資買賣之交割／費稅息是否完整且一致，或補上明確成交時間／序號後重跑；"
        "請勿直接以 SQL 改寫排序。"
    ),
    ISSUE_MARGIN_SAME_DAY_ORDER_SEARCH_LIMIT: (
        "請將同日可動融資筆數拆批、或為部分交易補上明確成交時間／序號以縮小搜尋範圍後重跑；"
        "請勿直接以 SQL 改寫排序。"
    ),
}


def is_fr16_order_issue_code(code: str | None) -> bool:
    """是否為 FR-16 同日融資順序 blocking 碼。"""
    return code in _FR16_ISSUE_CODES


def parse_fr16_config(config_json: str | Mapping[str, Any] | None) -> dict[str, Any] | None:
    """自 AllocationRun.config_json 取出 ``fr16_margin_same_day_order`` 區塊。"""
    if config_json is None:
        return None
    if isinstance(config_json, Mapping):
        raw: Any = config_json
    else:
        try:
            raw = json.loads(config_json)
        except (TypeError, json.JSONDecodeError):
            return None
    if not isinstance(raw, dict):
        return None
    block = raw.get("fr16_margin_same_day_order")
    return block if isinstance(block, dict) else None


def fr16_issue_codes_from_issues(
    issues: Sequence[ReconciliationIssue] | Sequence[Mapping[str, Any]],
) -> tuple[str, ...]:
    """自 MatchResult.issues 或列印用結構收集 FR-16 issue codes（去重、穩定排序）。"""
    codes: set[str] = set()
    for item in issues:
        if isinstance(item, ReconciliationIssue):
            code = item.issue_code
        else:
            code = str(item.get("issue_code", ""))
        if is_fr16_order_issue_code(code):
            codes.add(code)
    return tuple(sorted(codes))


def format_fr16_blocking_diagnosis(
    *,
    issue_code: str,
    detail: Mapping[str, Any] | None = None,
) -> str:
    """單一 FR-16 blocking 之繁中診斷（含下一步；不得建議改 SQL）。"""
    detail = detail or {}
    symbol = str(detail.get("symbol") or "（未標示）")
    currency = str(detail.get("currency") or "")
    evaluated = detail.get("candidates_evaluated")
    planned = detail.get("candidates_planned")
    solutions = detail.get("valid_economic_solutions")
    principal_delta = detail.get("principal_delta")
    trade_dates = detail.get("trade_dates") or detail.get("involved_trade_dates") or []

    reason = _REASON.get(issue_code, "同日融資順序解析失敗。")
    next_step = _NEXT_STEP.get(
        issue_code,
        "請補上明確成交時間或交易序號後重新匯入並重跑 FIFO；請勿直接以 SQL 改寫排序。",
    )

    date_part = ""
    if isinstance(trade_dates, (list, tuple)) and trade_dates:
        date_part = "／交易日：" + "、".join(str(d) for d in trade_dates)

    lines = [
        f"融資同日順序無法完成（{issue_code}）",
        f"股票：{symbol}"
        + (f"／幣別：{currency}" if currency else "")
        + date_part,
        f"原因：{reason}",
    ]
    if principal_delta is not None and str(principal_delta).strip() != "":
        lines.append(f"本金差額：{principal_delta}")
    if evaluated is not None or planned is not None:
        lines.append(
            "搜尋摘要：已評估 "
            f"{evaluated if evaluated is not None else '—'}／計畫 "
            f"{planned if planned is not None else '—'} 組候選"
            + (
                f"；有效經濟解 {solutions} 組"
                if solutions is not None
                else ""
            )
        )
    lines.append(f"建議下一步：{next_step}")
    lines.append(f"限制：{INFERENCE_DISCLAIMER}")
    return "\n".join(lines)


def format_fr16_success_lines(fr16_config: Mapping[str, Any]) -> list[str]:
    """唯一推定成功時之 stderr／選單說明（僅 status=unique 且曾套用虛擬序）。"""
    if not fr16_config.get("applied_virtual_orders"):
        return []
    groups = fr16_config.get("groups") or []
    lines: list[str] = []
    for g in groups:
        if not isinstance(g, dict) or g.get("status") != "unique":
            continue
        symbol = str(g.get("symbol") or "（未標示）")
        evaluated = g.get("candidates_evaluated")
        planned = g.get("candidates_planned")
        solutions = g.get("valid_economic_solutions")
        virt = g.get("virtual_source_orders") or {}
        trade_dates = g.get("trade_dates") or []
        date_part = (
            "、".join(str(d) for d in trade_dates)
            if isinstance(trade_dates, (list, tuple)) and trade_dates
            else "（未標示）"
        )
        lines.append(
            f"說明：股票 {symbol}／交易日 {date_part} "
            "已依財務契約完成唯一推定配對順序。"
        )
        lines.append(
            "財務推定結果：唯一有效經濟解"
            + (f"（{solutions}）" if solutions is not None else "")
            + f"；虛擬序套用 {len(virt)} 筆可動交易。"
        )
        lines.append(
            f"候選搜尋摘要：已評估 {evaluated}／計畫 {planned} 組候選。"
        )
        lines.append(
            "推定依據：股數配對＋FR-15 財務守恆契約；"
            f"{INFERENCE_DISCLAIMER}"
        )
    return lines


def format_fr16_stderr_messages(
    *,
    fr16_config: Mapping[str, Any] | None,
    issues: Sequence[ReconciliationIssue],
    margin_trade_count: int,
    margin_excluded_count: int,
) -> list[str]:
    """非互動 match fifo 之 stderr 訊息列（不含 JSON）。

    - FR-16 blocking → 診斷
    - 唯一推定 → 成功說明＋限制
    - 否則沿用「已納入／歷史排除」精簡提示；無 MARGIN 不輸出
    """
    out: list[str] = []
    fr16_issues = [i for i in issues if is_fr16_order_issue_code(i.issue_code)]
    if fr16_issues:
        for issue in fr16_issues:
            out.append(
                format_fr16_blocking_diagnosis(
                    issue_code=issue.issue_code, detail=issue.detail
                )
            )
        return out

    if fr16_config:
        success = format_fr16_success_lines(fr16_config)
        if success:
            out.extend(success)
            return out

    if margin_excluded_count > 0:
        out.append(
            "說明：偵測到歷史 Stage1 融資排除 Warning；"
            "現行融資應重配後參與 FIFO（非配對失敗）。"
        )
    elif margin_trade_count > 0:
        out.append("說明：本帳戶融資交易已納入本次 FIFO 配對（未排除）。")
    return out


def summarize_fr16_json_fields(
    *,
    fr16_config: Mapping[str, Any] | None,
    issues: Sequence[ReconciliationIssue],
) -> dict[str, Any]:
    """供非互動 stdout JSON 之機器可讀 FR-16 欄位（英文鍵；無中文）。"""
    codes = list(fr16_issue_codes_from_issues(issues))
    status = "none"
    if codes:
        status = codes[0] if len(codes) == 1 else "mixed_blocking"
    elif fr16_config and fr16_config.get("applied_virtual_orders"):
        status = "unique_applied"
    elif fr16_config and (fr16_config.get("groups") or []):
        statuses = {
            str(g.get("status"))
            for g in (fr16_config.get("groups") or [])
            if isinstance(g, dict)
        }
        if statuses == {"no_ambiguity"} or statuses <= {"no_ambiguity"}:
            status = "no_ambiguity"
        elif "unique" in statuses:
            status = "unique_applied"
    return {
        "fr16_order_status": status,
        "fr16_issue_codes": codes,
    }
