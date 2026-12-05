"""報表 CLI／選單錯誤訊息呈現（僅易讀性；不改業務契約）。

重用 ``annual_report_service`` 的 issue 代碼與 Allow Partial 允許集合。
"""

from __future__ import annotations

import re
from typing import Literal

from backend.services.annual_report_service import (
    _ISSUE_MESSAGE_ZH,
    _PARTIAL_ALLOWED_ISSUE_CODES,
)

Channel = Literal["menu", "cli"]
ReportKind = Literal["stock", "annual"]

# 選單／CLI 使用者向簡潔原因（Excel 明細用 _ISSUE_MESSAGE_ZH 較長說明）
_ISSUE_USER_REASON_ZH: dict[str, str] = {
    "INSUFFICIENT_PRIOR_BUYS": "買入紀錄不足，無法完整計算損益",
}

_RE_BLOCKING = re.compile(
    r"存在適用於截止日\s*(?P<as_of>\d{4}-\d{2}-\d{2})\s*的\s*blocking\s*例外"
    r"（(?P<code>[A-Z0-9_]+)）"
)
_RE_UNDECIDED = re.compile(
    r"無法判定\s*blocking\s*例外（(?P<code>[A-Z0-9_]+)）是否適用於截止日"
    r"\s*(?P<as_of>\d{4}-\d{2}-\d{2})"
)
_RE_STALE = re.compile(r"AllocationRun 已過期|input_fingerprint")
_RE_MISSING_RUN = re.compile(r"缺少有效 AllocationRun")
_RE_VERSION = re.compile(r"演算法版本不符")
_RE_CONSERVATION = re.compile(r"數量守恆|完整性檢查失敗")


def _user_reason_zh(code: str) -> str:
    if code in _ISSUE_USER_REASON_ZH:
        return _ISSUE_USER_REASON_ZH[code]
    detail = _ISSUE_MESSAGE_ZH.get(code)
    if detail:
        # 取第一分句作簡潔原因
        return detail.split("；", 1)[0].rstrip("。") + "。"
    return f"發生配對例外（{code}）。"


def _fifo_rematch_with_check(channel: Channel) -> str:
    if channel == "menu":
        return "請檢查交易紀錄後執行「8. FIFO 配對更新」"
    return "請檢查交易紀錄後執行 match fifo"


def _fifo_rematch_only(channel: Channel) -> str:
    if channel == "menu":
        return "請執行「8. FIFO 配對更新」後再匯出。"
    return "請執行 match fifo 後再匯出。"


def _allow_partial_hint(channel: Channel, report_kind: ReportKind) -> str:
    if channel == "menu":
        return "或選擇「允許部分匯出」產生 DRAFT 報表"
    cmd = "report stock" if report_kind == "stock" else "report annual"
    return f"或使用 {cmd} --allow-partial 產生 DRAFT 報表"


def _lines(line1: str, line2: str, code: str | None = None) -> str:
    parts = [line1.rstrip(), line2.rstrip()]
    if code:
        parts.append(f"錯誤代碼：{code}")
    return "\n".join(parts)


def format_report_user_error(
    exc: BaseException,
    *,
    channel: Channel,
    report_kind: ReportKind = "stock",
) -> str:
    """將 ``TradingReportError`` 等改寫為簡潔繁中（原則三行）。

    Args:
        exc: 原始例外。
        channel: ``menu`` 用選單操作提示；``cli`` 用指令提示。
        report_kind: 個股或年度（影響 Allow Partial 指令名稱）。

    Returns:
        多行字串；已含「錯誤：」前綴；無多餘空行。
    """
    raw = str(exc).strip()

    m = _RE_BLOCKING.search(raw)
    if m:
        as_of = m.group("as_of")
        code = m.group("code")
        reason = _user_reason_zh(code).rstrip("。")
        line1 = f"錯誤：截至 {as_of}，{reason}。"
        if code in _PARTIAL_ALLOWED_ISSUE_CODES:
            line2 = (
                f"{_fifo_rematch_with_check(channel)}，"
                f"{_allow_partial_hint(channel, report_kind)}。"
            )
        else:
            line2 = _fifo_rematch_only(channel)
        return _lines(line1, line2, code)

    m = _RE_UNDECIDED.search(raw)
    if m:
        as_of = m.group("as_of")
        code = m.group("code")
        line1 = f"錯誤：截至 {as_of}，無法判定例外是否適用，已阻擋匯出。"
        line2 = _fifo_rematch_only(channel)
        return _lines(line1, line2, code)

    if _RE_MISSING_RUN.search(raw):
        line1 = "錯誤：缺少有效 FIFO 配對結果，無法匯出報表。"
        line2 = _fifo_rematch_only(channel)
        return _lines(line1, line2)

    if _RE_STALE.search(raw):
        line1 = "錯誤：FIFO 配對結果已過期（與目前交易資料不一致）。"
        line2 = _fifo_rematch_only(channel)
        return _lines(line1, line2)

    if _RE_VERSION.search(raw):
        line1 = "錯誤：FIFO 配對演算法版本不符。"
        line2 = _fifo_rematch_only(channel)
        return _lines(line1, line2)

    if _RE_CONSERVATION.search(raw):
        line1 = "錯誤：FIFO 配對數量守恆／完整性檢查失敗。"
        line2 = _fifo_rematch_only(channel)
        return _lines(line1, line2)

    # 其他：保留原文主旨，去掉 annual／stock 指令冗詞與多餘空白
    cleaned = re.sub(
        r"；?\s*或使用 report (?:annual|stock) --allow-partial 產生 DRAFT",
        "",
        raw,
    )
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if not cleaned.startswith("錯誤"):
        cleaned = f"錯誤：{cleaned}"
    return cleaned
