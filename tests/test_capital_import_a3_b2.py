"""群益 statement_html_v1：A3 財務暴露＋B2 單列來源追溯（合成測資；TDD）。

RED 目標（業務行為尚未滿足時應失敗）：
1. Preview 暴露 profile_version、finance_totals、trade_type（含計數）。
2. 未支援買賣別不得靜默入帳為 CASH；總合列排除可追溯。
3. Apply 後可查 batch／row_index／raw_json／profile／parse_status／trades 連結。
"""

from __future__ import annotations

import json
from decimal import Decimal
from html import escape
from pathlib import Path

from sqlalchemy import select

from backend.db.models import RawRow, TradeRow
from backend.services import import_service
from backend.services.import_service import apply_import, preview_import

HEADERS = [
    "商品",
    "成交日",
    "買賣別",
    "幣別",
    "成交價",
    "成交股數",
    "成交金額",
    "手續費",
    "交易稅",
    "淨收付",
    "融資金額/擔保價款",
    "自備款/保證金",
    "利息",
    "融券手續費",
    "標借費",
    "證所稅",
    "健保費",
    "下單來源別",
]


def _td(text: str) -> str:
    return f"<td>{escape(text)}</td>"


def _write_capital_html(
    path: Path,
    rows: list[list[str]],
    *,
    with_summary: bool = True,
) -> Path:
    chunks = ["<html><meta charset='UTF-8'><body><table border='2px'>"]
    chunks.append("<tr>" + "".join(_td(h) for h in HEADERS) + "</tr>")
    for values in rows:
        padded = list(values) + [""] * (len(HEADERS) - len(values))
        chunks.append("<tr>" + "".join(_td(v) for v in padded[: len(HEADERS)]) + "</tr>")
    if with_summary:
        chunks.append(
            "<tr>"
            + _td("總合(臺幣)")
            + "".join(_td("") for _ in range(len(HEADERS) - 1))
            + "</tr>"
        )
        chunks.append(
            "<tr>"
            + _td("總合(人民幣)")
            + "".join(_td("") for _ in range(len(HEADERS) - 1))
            + "</tr>"
        )
    chunks.append("</table></body></html>")
    path.write_text("".join(chunks), encoding="utf-8")
    return path


def _ok_buy_row() -> list[str]:
    # 單價 10 × 100 = 1000；手續費 5；稅 0；淨收付 -1005
    return [
        "0050 合成乙",
        "2026/01/05",
        "現股買進",
        "臺幣",
        "10",
        "100",
        "1000",
        "5",
        "0",
        "-1005",
        "0",
        "0",
        "0",
        "0",
        "0",
        "0",
        "0",
        "TDD",
    ]


def _ok_sell_row() -> list[str]:
    # 單價 12 × 40 = 480；手續費 3；稅 1；淨收付 476
    return [
        "0050 合成乙",
        "2026/01/06",
        "現股賣出",
        "臺幣",
        "12",
        "40",
        "480",
        "3",
        "1",
        "476",
        "0",
        "0",
        "0",
        "0",
        "0",
        "0",
        "0",
        "TDD",
    ]


def test_preview_exposes_finance_totals_profile_version_and_trade_type(
    tmp_path: Path,
) -> None:
    path = _write_capital_html(
        tmp_path / "capital_preview.xls",
        [_ok_buy_row(), _ok_sell_row()],
    )
    preview = preview_import(path, "statement_html_v1")

    assert preview.profile_id == "statement_html_v1"
    assert preview.profile_version == 1
    assert preview.trade_count == 2
    assert preview.buy_count == 1
    assert preview.sell_count == 1
    assert preview.excluded_count == 2
    assert preview.error_count == 0
    assert preview.trade_type_counts == {"CASH": 2}

    totals = preview.finance_totals
    assert totals is not None
    assert totals["quantity"] == 140
    assert Decimal(str(totals["gross_amount"])) == Decimal(1480)
    assert Decimal(str(totals["commission"])) == Decimal(8)
    assert Decimal(str(totals["tax"])) == Decimal(1)
    assert Decimal(str(totals["net_settlement"])) == Decimal(-529)

    ok_rows = [r for r in preview.rows if r.status == "ok"]
    assert len(ok_rows) == 2
    assert {r.trade_type for r in ok_rows} == {"CASH"}
    assert all(r.row_index > 0 for r in ok_rows)

    excluded = [r for r in preview.rows if r.status == "excluded"]
    assert len(excluded) == 2
    assert all(r.message and "總合(" in r.message for r in excluded)


def test_unsupported_side_is_error_not_silent_cash_trade(
    tmp_path: Path, db_session
) -> None:
    unsupported = [
        "2330 合成丙",
        "2026/01/07",
        "融資買進",  # statement_html_v1 未映射 → 不得入帳為 CASH
        "臺幣",
        "100",
        "10",
        "1000",
        "5",
        "0",
        "-1005",
        "0",
        "0",
        "0",
        "0",
        "0",
        "0",
        "0",
        "TDD",
    ]
    path = _write_capital_html(
        tmp_path / "capital_unsupported.xls",
        [_ok_buy_row(), unsupported],
    )
    preview = preview_import(path, "statement_html_v1")
    assert preview.trade_count == 1
    assert preview.error_count == 1
    assert preview.buy_count == 1
    err = next(r for r in preview.rows if r.status == "error")
    assert err.message is not None
    assert "未支援" in err.message or "UNSUPPORTED" in err.message

    result = apply_import(db_session, path, "群益", "a3-b2-demo", "statement_html_v1")
    db_session.commit()
    assert result.trade_count == 1
    assert result.error_count == 1
    assert result.excluded_count == 2

    trades = list(db_session.scalars(select(TradeRow)).all())
    assert len(trades) == 1
    assert trades[0].trade_type == "CASH"
    assert trades[0].side == "BUY"

    raw_errors = list(
        db_session.scalars(select(RawRow).where(RawRow.parse_status == "error")).all()
    )
    assert len(raw_errors) == 1
    assert raw_errors[0].error_code == "UNSUPPORTED_TRADE_TYPE"
    # 錯誤列不得變成 trades
    assert raw_errors[0].trade is None or raw_errors[0].id not in {
        t.raw_row_id for t in trades
    }


def test_apply_row_provenance_is_queryable(tmp_path: Path, db_session) -> None:
    path = _write_capital_html(
        tmp_path / "capital_trace.xls",
        [_ok_buy_row(), _ok_sell_row()],
    )
    result = apply_import(db_session, path, "群益", "a3-b2-trace", "statement_html_v1")
    db_session.commit()
    assert result.already_imported is False
    assert result.trade_count == 2

    list_row_provenance = getattr(import_service, "list_row_provenance", None)
    assert callable(list_row_provenance), "缺少 list_row_provenance（B2 單列追溯查詢）"
    rows = list_row_provenance(db_session, result.batch_id)
    assert len(rows) == 4  # 2 ok + 2 excluded

    by_status: dict[str, list] = {}
    for row in rows:
        by_status.setdefault(row["parse_status"], []).append(row)
        assert row["batch_id"] == result.batch_id
        assert row["filename"] == "capital_trace.xls"
        assert len(row["file_sha256"]) == 64
        assert row["profile_id"] == "statement_html_v1"
        assert row["profile_version"] == 1
        assert isinstance(row["row_index"], int)
        assert row["raw_json"]
        raw_obj = json.loads(row["raw_json"])
        assert isinstance(raw_obj, dict)
        assert "商品" in raw_obj

    assert len(by_status["ok"]) == 2
    assert len(by_status["excluded"]) == 2
    for ok in by_status["ok"]:
        assert ok["trade_id"] is not None
        assert ok["symbol"] == "0050"
        assert ok["side"] in ("BUY", "SELL")
        assert ok["trade_type"] == "CASH"
        assert ok["error_code"] is None
        assert ok["status_reason"] is None
    for excluded in by_status["excluded"]:
        assert excluded["trade_id"] is None
        assert excluded["error_code"] == "EXCLUDED"
        assert excluded["status_reason"]
        assert "總合(" in excluded["status_reason"] or "排除" in excluded["status_reason"]

    # 冪等：同檔再 apply 不新增
    again = apply_import(db_session, path, "群益", "a3-b2-trace", "statement_html_v1")
    db_session.commit()
    assert again.already_imported is True
    assert again.trade_count == 2
    assert scalar_trade_count(db_session) == 2


def scalar_trade_count(session) -> int:
    return len(list(session.scalars(select(TradeRow)).all()))
