"""B1-A 互動選單 UX 輔助（確認指令／選檔／路徑／顯示排版）。"""

from __future__ import annotations

import csv
from collections.abc import Iterable
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from backend.domain.exceptions import TradingReportError
from backend.services.standard_trade_csv import (
    ROW_ACTION_ADD,
    STANDARD_TRADE_PROFILE_ID,
)

SEPARATOR = "─" * 40


def is_strict_yn(text: str) -> bool:
    return text in {"y", "Y", "n", "N"}


def parse_strict_yn(text: str) -> bool:
    """僅接受 y/Y/n/N；其他一律 ValueError。"""
    if text not in {"y", "Y", "n", "N"}:
        raise ValueError("輸入無效，請輸入 y（確認）或 n（取消）。")
    return text in {"y", "Y"}


def ask_strict_yn(prompt: str, *, input_func=input) -> bool:
    """反覆詢問直到取得合法 y/Y/n/N。"""
    while True:
        raw = input_func(prompt)
        if is_strict_yn(raw):
            return parse_strict_yn(raw)
        print("輸入無效，請輸入 y（確認）或 n（取消）。")


def apply_file_selection_command(
    raw: str,
    selected: set[int],
    *,
    total: int,
    auto_indices: set[int] | None = None,
) -> tuple[set[int], str]:
    """解析檔案選擇指令。

    回傳 (新 selected, action)；action ∈ toggle|select_all|clear|continue|back。

    ``a``＝選取清單內 **全部** ``0..total-1``（不靜默排除；``auto_indices`` 僅供相容保留，不再限制全選範圍）。
    編號為 1-based；內部索引 0-based。非法多選不得部分變更。
    """
    _ = auto_indices
    text = raw.strip()
    if text == "0":
        return selected, "back"
    if text == "":
        return selected, "continue"
    lower = text.lower()
    if lower == "a":
        return set(range(total)), "select_all"
    if lower == "n":
        return set(), "clear"
    if "," in text or text.isdigit():
        parts = [p.strip() for p in text.split(",") if p.strip()]
        if not parts:
            raise ValueError("請輸入檔案編號，例如 1 或 1,3,5")
        indices: list[int] = []
        for part in parts:
            if not part.isdigit():
                raise ValueError(
                    f"無效輸入 {text!r}。可用：數字／1,3,5／a／n／Enter 繼續／0 返回"
                )
            one_based = int(part)
            if one_based < 1 or one_based > total:
                raise ValueError(
                    f"編號 {one_based} 超出範圍（1～{total}）。"
                    "可用：數字／1,3,5／a／n／Enter 繼續／0 返回"
                )
            indices.append(one_based - 1)
        new_selected = set(selected)
        for idx in indices:
            if idx in new_selected:
                new_selected.remove(idx)
            else:
                new_selected.add(idx)
        return new_selected, "toggle"
    raise ValueError(
        f"無效輸入 {text!r}。可用：數字切換選取、1,3,5 多選、a 全選、n 全不選、"
        "Enter 繼續預覽、0 返回上一層"
    )


def _user_path_is_absolute_form(text: str) -> bool:
    """依使用者輸入字面判斷絕對／根相對／UNC／磁碟機路徑（跨平台一致）。"""
    if text.startswith(("/", "\\")):
        return True
    # C:\...、C:/...、C:foo（磁碟機相對）
    return bool(len(text) >= 2 and text[0].isalpha() and text[1] == ":")


def _normalize_relative_separators(text: str) -> str:
    """相對路徑統一為 /，使 ..\\ 在 POSIX 亦視為父目錄元件。"""
    return text.replace("\\", "/")


def resolve_export_output_path(
    user_input: str,
    *,
    output_dir: Path,
    default_stem: str,
    approved_roots: Iterable[Path] | None = None,
) -> Path:
    """互動匯出路徑政策：檔名→output；相對→相對 output；絕對須在核准範圍。"""
    from pathlib import PurePosixPath

    output_dir = output_dir.expanduser().resolve()
    text = user_input.strip().strip('"')
    if not text:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return (output_dir / f"{default_stem}_{stamp}.csv").resolve()

    if text.startswith("~"):
        text = str(Path(text).expanduser())

    roots = [Path(r).expanduser().resolve() for r in (approved_roots or [output_dir])]

    if _user_path_is_absolute_form(text):
        candidate = Path(text)
        # 其他 OS 的絕對字面（如 Linux 上的 C:\...）不得當成相對檔名
        if not candidate.is_absolute():
            raise TradingReportError(
                "絕對路徑不在核准輸出／隔離範圍內，已拒絕。"
            )
        dest = candidate.resolve()
        if not any(_is_under(dest, root) for root in roots):
            raise TradingReportError(
                "絕對路徑不在核准輸出／隔離範圍內，已拒絕。"
            )
    else:
        normalized = _normalize_relative_separators(text)
        pure = PurePosixPath(normalized)
        if pure.is_absolute():
            raise TradingReportError(
                "絕對路徑不在核准輸出／隔離範圍內，已拒絕。"
            )
        dest = (output_dir.joinpath(*pure.parts)).resolve()
        try:
            dest.relative_to(output_dir)
        except ValueError as exc:
            raise TradingReportError(
                f"相對路徑不得離開輸出資料夾：{output_dir}"
            ) from exc

    if dest.suffix.lower() != ".csv":
        dest = dest.with_suffix(dest.suffix + ".csv") if dest.suffix else dest.with_suffix(".csv")
    return dest


def ensure_unique_export_path(path: Path) -> Path:
    """同名不覆寫：自動加時間戳。"""
    if not path.exists():
        return path
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return path.with_name(f"{path.stem}_{stamp}{path.suffix}")


def _is_under(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


def shorten_display_path(path: Path, *, project_root: Path | None = None) -> str:
    resolved = path.expanduser().resolve()
    if project_root is not None:
        try:
            return str(resolved.relative_to(project_root.expanduser().resolve()))
        except ValueError:
            pass
    return str(resolved)


def format_display_value(value: object) -> str:
    """空值顯示：None／空字串 → —。"""
    if value is None:
        return "—"
    text = str(value).strip()
    if text == "" or text.lower() == "none":
        return "—"
    return text


def format_display_number(value: object) -> str:
    """互動顯示用千分位；保留正負號與既有小數位，不四捨五入。"""
    if value is None:
        return "—"
    text = str(value).strip()
    if text == "" or text.lower() == "none":
        return "—"
    try:
        number = Decimal(text)
    except (InvalidOperation, ValueError):
        return text
    sign = "-" if number < 0 else ""
    number = abs(number)
    raw = format(number, "f")
    if "." in raw:
        whole, frac = raw.split(".", 1)
        return f"{sign}{int(whole):,}.{frac}"
    return f"{sign}{int(raw):,}"


def label_trade_type(code: object) -> str:
    mapping = {
        "CASH": "現股",
        "DAY_TRADE": "現沖",
        "MARGIN": "融資",
        "REFERENCE": "參考資料",
    }
    key = str(code or "").strip().upper()
    return mapping.get(key, format_display_value(code))


def format_trade_type_counts_line(type_counts: object) -> str:
    """Preview／摘要用：完整顯示現股／現沖／融資筆數（缺省視為 0）。"""
    types = type_counts if isinstance(type_counts, dict) else {}
    return (
        f"{label_trade_type('CASH')} {format_display_number(types.get('CASH', 0))}／"
        f"{label_trade_type('DAY_TRADE')} {format_display_number(types.get('DAY_TRADE', 0))}／"
        f"{label_trade_type('MARGIN')} {format_display_number(types.get('MARGIN', 0))}"
    )


def label_detect_reason(reason: object) -> str:
    mapping = {
        "single_match": "已辨識",
        "REFERENCE": "參考資料",
        "missing_account": "缺少帳戶",
        "needs_manual": "需人工確認",
        "no_profile_match": "無法辨識格式",
        "ambiguous_profile": "格式歧義，需人工確認",
        "incompatible_complex_brokerage": "複委託內容，與台股資料庫不相容",
        "incompatible_taiwan_equity": "台股內容，與複委託資料庫不相容",
        "missing_broker": "無法判定券商",
    }
    key = str(reason or "").strip()
    return mapping.get(key, format_display_value(reason))


def format_history_timestamp(value: object) -> str:
    """將 UTC 匯入時間轉本機時區顯示；無法解析則原樣加上（UTC）標示。"""
    if value is None:
        return "—"
    dt: datetime | None = None
    if isinstance(value, datetime):
        dt = value
    else:
        text = str(value).strip()
        if not text:
            return "—"
        try:
            if text.endswith("Z"):
                text = text[:-1] + "+00:00"
            dt = datetime.fromisoformat(text)
        except ValueError:
            return f"{text}（UTC）"
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    else:
        dt = dt.astimezone(UTC)
    local_tz = datetime.now().astimezone().tzinfo
    if local_tz is None:
        try:
            local_tz = ZoneInfo("Asia/Taipei")
        except ZoneInfoNotFoundError:
            return dt.strftime("%Y-%m-%d %H:%M:%S") + " UTC"
    local = dt.astimezone(local_tz)
    offset = local.strftime("%z")
    if offset and len(offset) >= 5:
        zone = f"UTC{offset[:3]}:{offset[3:]}"
    else:
        zone = str(local_tz)
    return f"{local.strftime('%Y-%m-%d %H:%M:%S')}（{zone}）"


def estimate_standard_trade_guard_conflicts(
    path: Path,
    *,
    broker: str,
    account: str,
    profile_id: str,
) -> dict[str, int | bool]:
    """顯示用：重用與 Apply 相同的券商／帳戶字串比對（不改驗證契約／不寫入）。"""
    if profile_id != STANDARD_TRADE_PROFILE_ID:
        return {
            "checked": False,
            "add_rows": 0,
            "broker_mismatch": 0,
            "account_mismatch": 0,
        }
    add_rows = broker_mismatch = account_mismatch = 0
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as fh:
            reader = csv.DictReader(fh)
            for row in reader:
                action = str(row.get("row_action", "")).strip().upper()
                if action != ROW_ACTION_ADD:
                    continue
                add_rows += 1
                row_broker = str(row.get("broker", "")).strip()
                row_account = str(row.get("account", "")).strip()
                if row_broker and row_broker != broker:
                    broker_mismatch += 1
                elif row_account and row_account != account:
                    account_mismatch += 1
    except OSError:
        return {
            "checked": False,
            "add_rows": 0,
            "broker_mismatch": 0,
            "account_mismatch": 0,
        }
    return {
        "checked": True,
        "add_rows": add_rows,
        "broker_mismatch": broker_mismatch,
        "account_mismatch": account_mismatch,
    }


def format_preview_summary_block(item: dict) -> str:
    """單檔 Preview 多行區塊（互動顯示）。"""
    totals = item.get("finance_totals") or {}
    types = item.get("trade_type_counts") or {}
    name = item.get("file_name") or Path(str(item.get("file", ""))).name
    broker_mm = int(item.get("guard_broker_mismatch") or 0)
    account_mm = int(item.get("guard_account_mismatch") or 0)
    pending_guard = broker_mm + account_mm
    lines = [
        SEPARATOR,
        f"檔案：{name}",
        f"  券商：{format_display_value(item.get('broker'))}",
        f"  帳戶：{format_display_value(item.get('account'))}",
        f"  報表格式：{format_display_value(item.get('profile'))}",
        (
            "  初步解析交易："
            f"{format_display_number(item.get('trade_count', 0))} 筆"
            f"（買 {format_display_number(item.get('buy_count', 0))}／"
            f"賣 {format_display_number(item.get('sell_count', 0))}）"
            "｜非保證可入帳"
        ),
        f"  交易分類：{format_trade_type_counts_line(types)}",
        (
            "  參考資料："
            f"{format_display_number(item.get('reference_count', 0))}｜"
            f"排除 {format_display_number(item.get('excluded_count', 0))}｜"
            f"錯誤 {format_display_number(item.get('error_count', 0))}"
        ),
        (
            "  財務："
            f"股數 {format_display_number(totals.get('quantity'))}｜"
            f"成交金額 {format_display_number(totals.get('gross_amount'))}"
        ),
        (
            "        "
            f"手續費 {format_display_number(totals.get('commission'))}｜"
            f"交易稅 {format_display_number(totals.get('tax'))}｜"
            f"利息 {format_display_number(totals.get('interest'))}｜"
            f"淨收付 {format_display_number(totals.get('net_settlement'))}"
        ),
    ]
    if pending_guard > 0:
        lines.append(
            "  ⚠ 券商／帳戶驗證警示（與 Apply 相同比對規則，尚未寫入）："
        )
        lines.append(
            f"     預估 BROKER_MISMATCH {format_display_number(broker_mm)}｜"
            f"ACCOUNT_MISMATCH {format_display_number(account_mm)}"
        )
        lines.append(
            f"     尚待帳戶及券商驗證：{format_display_number(pending_guard)} 筆"
            "（最終實際入帳以 Apply 為準）"
        )
    else:
        lines.append(
            "  券商／帳戶列檢核：未發現內容與目標帳戶衝突"
            "（最終實際入帳仍以 Apply 為準）"
        )
    return "\n".join(lines)


def format_preview_summary_row(item: dict) -> str:
    """相容入口：改為多行區塊。"""
    return format_preview_summary_block(item)


def format_apply_result_block(item: dict) -> str:
    """單檔 Apply 結果多行區塊。"""
    name = Path(str(item.get("file", ""))).name
    errors = int(item.get("error_count") or 0)
    trades = int(item.get("trade_count") or 0)
    if item.get("already_imported"):
        status = "已匯入（重複檔案）"
    elif errors > 0 and trades > 0:
        status = "部分成功"
    elif errors > 0:
        status = "失敗"
    else:
        status = "成功"

    if item.get("move_status") == "SKIPPED_BY_SETTING":
        archive = "依設定未移動"
        location = "—"
    elif item.get("move_error"):
        archive = f"歸檔失敗：{item.get('move_error')}"
        location = "—"
    elif item.get("moved_to"):
        archive = f"已歸檔（{format_display_value(item.get('bucket'))}）"
        location = str(item.get("moved_to"))
    else:
        archive = "未移動"
        location = "—"

    # reference_count：僅在 payload 明確提供時顯示；缺鍵不得假裝為 0
    has_ref = "reference_count" in item and item.get("reference_count") is not None
    excluded_raw = item.get("excluded_count")
    lines = [
        SEPARATOR,
        f"檔案：{name}",
        (
            f"  券商／帳戶：{format_display_value(item.get('broker'))}／"
            f"{format_display_value(item.get('account'))}"
        ),
        f"  匯入結果：{status}",
        f"  實際入帳：{format_display_number(trades)} 筆",
    ]
    if has_ref:
        ref_n = int(item.get("reference_count") or 0)
        excluded_n = int(excluded_raw or 0)
        # excluded_count 既有口徑可含 REFERENCE；其他排除 = 總排除 − 參考
        other_excluded = max(excluded_n - ref_n, 0)
        lines.append(f"  參考資料：{format_display_number(ref_n)}")
        lines.append(f"  其他排除：{format_display_number(other_excluded)}")
    elif excluded_raw is None:
        lines.append("  排除／參考：未提供")
    else:
        lines.append(
            f"  排除資料（含參考資料）：{format_display_number(excluded_raw)}"
        )
    lines.append(f"  錯誤：{format_display_number(errors)}")
    lines.append(f"  歸檔結果：{archive}")
    lines.append(f"  位置：{location}")
    return "\n".join(lines)


def clear_terminal_if_tty() -> None:
    """僅互動終端清屏；不影響非互動／導向檔案的 Evidence。"""
    import os
    import sys

    if not sys.stdout.isatty():
        return
    # Windows / POSIX
    os.system("cls" if os.name == "nt" else "clear")
