"""富邦 fubon_csv_v1：A3 Preview／B2 單列追溯（合成 CSV；TEST ONLY）。

真實富邦報表不得入 fixtures／Git。本檔僅驗證欄位映射、名稱(代號)拆解、
副表頭排除與既有 Preview／provenance 重用。
"""

from __future__ import annotations

import csv
import json
from decimal import Decimal
from pathlib import Path

from sqlalchemy import select

from backend.db.models import TradeRow
from backend.ingest.normalizer import split_symbol_and_name
from backend.services import import_service
from backend.services.import_service import apply_import, preview_import

HEADERS = [
    "成交日期",
    "交易類別",
    "股票名稱",
    "成交股數",
    "成交單價",
    "成交價金",
    "手續費",
    "交易稅",
    "自備款",
    "融資金",
    "融券費",
    "標借費",
    "利息",
    "健保費",
    "稅款",
    "淨收付金額",
    "幣別",
]


def _write_fubon_csv(path: Path) -> Path:
    """最小合成富邦 CSV（含副表頭列；明確 TEST ONLY）。"""
    rows = [
        HEADERS,
        ["", "", "", "", "", "", "", "", "擔保品", "保證金", "", "", "", "", "", "", ""],
        [
            "2026/3/5",
            "現股買進",
            "精誠(6214)",
            "1,000",
            "110.5",
            "110,500",
            "157",
            "0",
            "0",
            "0",
            "0",
            "0",
            "0",
            "0",
            "0",
            "-110,657.00",
            "新台幣",
        ],
        [
            "2026/6/1",
            "現股賣出",
            "精誠(6214)",
            "300",
            "143.5",
            "43,050",
            "61",
            "129",
            "0",
            "0",
            "0",
            "0",
            "0",
            "0",
            "0",
            "42,860.00",
            "新台幣",
        ],
        [
            "2026/8/13",
            "現股買進",
            "櫻花(9911)",
            "1,000",
            "82",
            "82,000",
            "116",
            "0",
            "0",
            "0",
            "0",
            "0",
            "0",
            "0",
            "0",
            "-82,116.00",
            "新台幣",
        ],
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerows(rows)
    return path


def test_split_symbol_supports_name_paren_code() -> None:
    symbol, name = split_symbol_and_name("精誠(6214)")
    assert symbol == "6214"
    assert name == "精誠"
    # 群益既有格式不得回歸
    symbol2, name2 = split_symbol_and_name("00685L 群益正2")
    assert symbol2 == "00685L"
    assert name2 == "群益正2"


def test_trade_like_row_missing_date_and_side_is_error_not_excluded(
    tmp_path: Path,
) -> None:
    """有商品／股數等特徵但缺日與類別 → ERROR，不得靜默 excluded。"""
    path = tmp_path / "fubon_missing_keys.csv"
    rows = [
        HEADERS,
        [
            "",
            "",
            "精誠(6214)",
            "1,000",
            "110.5",
            "110,500",
            "157",
            "0",
            "0",
            "0",
            "0",
            "0",
            "0",
            "0",
            "0",
            "-110,657.00",
            "新台幣",
        ],
    ]
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerows(rows)

    preview = preview_import(path, "fubon_csv_v1")
    assert preview.trade_count == 0
    assert preview.excluded_count == 0
    assert preview.error_count == 1
    err = next(r for r in preview.rows if r.status == "error")
    assert err.message is not None


def test_fubon_preview_finance_and_subheader_excluded(tmp_path: Path) -> None:
    path = _write_fubon_csv(tmp_path / "fubon_preview.csv")
    preview = preview_import(path, "fubon_csv_v1")

    assert preview.profile_id == "fubon_csv_v1"
    assert preview.profile_version == 1
    assert preview.file_kind == "csv"
    assert preview.trade_count == 3
    assert preview.buy_count == 2
    assert preview.sell_count == 1
    assert preview.excluded_count == 1
    assert preview.error_count == 0
    assert preview.trade_type_counts == {"CASH": 3}

    totals = preview.finance_totals
    assert totals is not None
    assert totals["quantity"] == 2300
    assert Decimal(str(totals["gross_amount"])) == Decimal(235550)
    assert Decimal(str(totals["commission"])) == Decimal(334)
    assert Decimal(str(totals["tax"])) == Decimal(129)
    assert Decimal(str(totals["net_settlement"])) == Decimal("-149913.00")

    ok = [r for r in preview.rows if r.status == "ok"]
    assert {r.symbol for r in ok} == {"6214", "9911"}
    excluded = [r for r in preview.rows if r.status == "excluded"]
    assert len(excluded) == 1


def test_fubon_apply_provenance_and_dedupe(tmp_path: Path, db_session, monkeypatch) -> None:
    archive = tmp_path / "archive"
    monkeypatch.setenv("TRADING_SOURCE_ARCHIVE_DIR", str(archive))
    path = _write_fubon_csv(tmp_path / "fubon_trace.csv")
    result = apply_import(db_session, path, "富邦", "a3-b2-trace", "fubon_csv_v1")
    db_session.commit()
    assert result.already_imported is False
    assert result.trade_count == 3
    assert result.excluded_count == 1
    assert result.error_count == 0

    rows = import_service.list_row_provenance(db_session, result.batch_id)
    assert len(rows) == 4
    ok = [r for r in rows if r["parse_status"] == "ok"]
    excluded = [r for r in rows if r["parse_status"] == "excluded"]
    assert len(ok) == 3
    assert len(excluded) == 1
    for row in ok:
        assert row["profile_id"] == "fubon_csv_v1"
        assert row["profile_version"] == 1
        assert row["sheet_name"] == "csv"
        assert row["trade_id"] is not None
        assert row["symbol"] in {"6214", "9911"}
        raw = json.loads(row["raw_json"])
        assert "股票名稱" in raw
        assert "(" in raw["股票名稱"] and ")" in raw["股票名稱"]

    trades = list(db_session.scalars(select(TradeRow)).all())
    assert len(trades) == 3
    assert {t.trade_type for t in trades} == {"CASH"}

    again = apply_import(db_session, path, "富邦", "a3-b2-trace", "fubon_csv_v1")
    db_session.commit()
    assert again.already_imported is True
    assert again.trade_count == 3
    assert len(list(archive.glob("*.csv"))) == 1
