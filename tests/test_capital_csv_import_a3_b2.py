"""群益 capital_csv_v1：A3 Preview／B2 單列追溯（合成 CSV；TEST ONLY）。

真實群益 CSV 不得入 fixtures／Git。本檔驗證獨立 CSV Profile、截斷表頭映射、
副表頭排除、與既有 statement_html_v1 並存，以及同檔去重（非跨格式交易去重）。
"""

from __future__ import annotations

import csv
import json
from decimal import Decimal
from pathlib import Path

from sqlalchemy import select

from backend.db.models import TradeRow
from backend.services import import_service
from backend.services.import_service import apply_import, preview_import

# 實際群益 CSV 匯出常見雙列標題：第一列表頭截斷，第二列補「擔保價款」等。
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
    "融資金額/",
    "自備款/",
    "利息",
    "融券",
    "標借費",
    "證所稅",
    "健保費",
    "下單來源別",
]


def _write_capital_csv(path: Path) -> Path:
    """最小合成群益 CSV（含副表頭與總合列；明確 TEST ONLY）。"""
    rows = [
        HEADERS,
        ["", "", "", "", "", "", "", "", "", "", "擔保價款", "保證金", "", "手續費", "", "", "", ""],
        [
            "1589 永冠-KY",
            "2023/2/3",
            "現股買進",
            "臺幣",
            "68.1",
            "1,000",
            "68,100",
            "63",
            "0",
            "-68,163",
            "0",
            "0",
            "0",
            "0",
            "0",
            "0",
            "0",
            "",
        ],
        [
            "8038 長園科",
            "2023/3/16",
            "現股賣出",
            "臺幣",
            "40",
            "1,000",
            "40,000",
            "37",
            "120",
            "39,843",
            "0",
            "0",
            "0",
            "0",
            "0",
            "0",
            "0",
            "",
        ],
        [
            "總合(臺幣)",
            "",
            "",
            "",
            "",
            "2,000",
            "108,100",
            "100",
            "120",
            "-28,320",
            "0",
            "0",
            "0",
            "0",
            "0",
            "0",
            "0",
            "",
        ],
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerows(rows)
    return path


def test_capital_csv_preview_finance_and_subheader_excluded(tmp_path: Path) -> None:
    path = _write_capital_csv(tmp_path / "capital_preview.csv")
    preview = preview_import(path, "capital_csv_v1")

    assert preview.profile_id == "capital_csv_v1"
    assert preview.profile_version == 2
    assert preview.file_kind == "csv"
    assert preview.trade_count == 2
    assert preview.buy_count == 1
    assert preview.sell_count == 1
    assert preview.excluded_count == 2  # 副表頭 + 總合
    assert preview.error_count == 0
    assert preview.trade_type_counts == {"CASH": 2}

    totals = preview.finance_totals
    assert totals is not None
    assert totals["quantity"] == 2000
    assert Decimal(str(totals["gross_amount"])) == Decimal(108100)
    assert Decimal(str(totals["commission"])) == Decimal(100)
    assert Decimal(str(totals["tax"])) == Decimal(120)
    assert Decimal(str(totals["net_settlement"])) == Decimal(-28320)

    ok = [r for r in preview.rows if r.status == "ok"]
    assert {r.symbol for r in ok} == {"1589", "8038"}


def test_capital_csv_trade_like_missing_keys_is_error_not_excluded(
    tmp_path: Path,
) -> None:
    """有商品／股數等特徵但缺日與類別 → ERROR，不得靜默 excluded。"""
    path = tmp_path / "capital_missing_keys.csv"
    rows = [
        HEADERS,
        [
            "1589 永冠-KY",
            "",
            "",
            "臺幣",
            "68.1",
            "1,000",
            "68,100",
            "63",
            "0",
            "-68,163",
            "0",
            "0",
            "0",
            "0",
            "0",
            "0",
            "0",
            "",
        ],
    ]
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerows(rows)

    preview = preview_import(path, "capital_csv_v1")
    assert preview.trade_count == 0
    assert preview.excluded_count == 0
    assert preview.error_count == 1


def test_capital_csv_apply_provenance_and_same_file_dedupe(
    tmp_path: Path, db_session, monkeypatch
) -> None:
    archive = tmp_path / "archive"
    monkeypatch.setenv("TRADING_SOURCE_ARCHIVE_DIR", str(archive))
    path = _write_capital_csv(tmp_path / "capital_trace.csv")
    result = apply_import(db_session, path, "群益", "csv-a3-b2", "capital_csv_v1")
    db_session.commit()
    assert result.already_imported is False
    assert result.trade_count == 2
    assert result.excluded_count == 2
    assert result.error_count == 0

    rows = import_service.list_row_provenance(db_session, result.batch_id)
    assert len(rows) == 4
    ok = [r for r in rows if r["parse_status"] == "ok"]
    excluded = [r for r in rows if r["parse_status"] == "excluded"]
    assert len(ok) == 2
    assert len(excluded) == 2
    for row in ok:
        assert row["profile_id"] == "capital_csv_v1"
        assert row["profile_version"] == 2
        assert row["sheet_name"] == "csv"
        assert row["trade_id"] is not None
        assert row["symbol"] in {"1589", "8038"}
        raw = json.loads(row["raw_json"])
        assert "商品" in raw
        assert "融資金額/" in raw

    trades = list(db_session.scalars(select(TradeRow)).all())
    assert len(trades) == 2
    assert {t.trade_type for t in trades} == {"CASH"}

    again = apply_import(db_session, path, "群益", "csv-a3-b2", "capital_csv_v1")
    db_session.commit()
    assert again.already_imported is True
    assert again.trade_count == 2
    assert len(list(archive.glob("*.csv"))) == 1


def test_html_and_csv_profiles_coexist_without_overwriting_html(
    tmp_path: Path,
) -> None:
    """新 CSV Profile 不得破壞既有 statement_html_v1 路徑。"""
    from tests.test_capital_import_a3_b2 import _ok_buy_row, _write_capital_html

    html_path = _write_capital_html(tmp_path / "legacy.html", [_ok_buy_row()])
    html_preview = preview_import(html_path, "statement_html_v1")
    assert html_preview.profile_id == "statement_html_v1"
    assert html_preview.trade_count == 1
    assert html_preview.error_count == 0

    csv_path = _write_capital_csv(tmp_path / "new.csv")
    csv_preview = preview_import(csv_path, "capital_csv_v1")
    assert csv_preview.profile_id == "capital_csv_v1"
    assert csv_preview.trade_count == 2
