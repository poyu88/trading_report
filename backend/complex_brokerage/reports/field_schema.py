"""複委託 Excel 明細欄（Stage 4 投影欄位；非台股 A～W 覆寫）。"""

from __future__ import annotations

CB_DETAIL_HEADERS: list[str] = [
    "買入日期",
    "賣出日期",
    "商品代號",
    "商品名稱",
    "幣別",
    "券商",
    "帳戶",
    "買價",
    "買入股數",
    "賣價",
    "賣出股數",
    "買入價金",
    "賣出價金",
    "手續費",
    "交易稅",
    "印花稅",
    "交所稅",
    "匯費",
    "管理費",
    "服務費",
    "交易徵費",
    "成本",
    "收入",
    "損益",
    "列類型",
    "備註",
]

CB_SUMMARY_HEADERS: list[str] = [
    "幣別",
    "已實現損益",
    "剩餘成本",
    "八費合計",
    "已結清股數",
    "未結清股數",
]

# 明確禁止輸出內部尾差欄
assert "rounding_delta" not in CB_DETAIL_HEADERS
assert "rounding_delta" not in CB_SUMMARY_HEADERS
