"""永豐 sinopac_xlsx_v1：A3 Preview／B2 單列追溯（合成 XLSX；TEST ONLY）。

真實永豐報表不得入 fixtures／Git。本檔驗證獨立 Profile、現買／現賣、
應付／應收推導淨收付、合計列排除，以及同檔去重。
"""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

from openpyxl import Workbook
from sqlalchemy import select

from backend.db.models import TradeRow
from backend.services import import_service
from backend.services.import_service import apply_import, preview_import

HEADERS = [
    "成交日",
    "商品",
    "買賣",
    "數量",
    "成交價",
    "價金",
    "手續費",
    "交易稅",
    "應付金額",
    "應收金額",
    "融資金額",
    "保證金",
    "利息",
    "融券手續費",
    "委託單號",
    "幣別",
]


def _write_sinopac_xlsx(path: Path) -> Path:
    """最小合成永豐對帳單（含合計列；明確 TEST ONLY）。"""
    wb = Workbook()
    ws = wb.active
    ws.title = "對帳單"
    ws.append(HEADERS)
    ws.append(
        ["合計", "", "", 10000, "", 131300, 186, 175, 73003, 58142, "", "", "", "", "", ""]
    )
    ws.append(
        [
            "2021/05/03",
            "2349 錸德",
            "現買",
            6000,
            12.15,
            72900,
            103,
            0,
            73003,
            0,
            0,
            0,
            0,
            0,
            "XE294",
            "TWD",
        ]
    )
    ws.append(
        [
            "2021/05/04",
            "2444 兆勁",
            "現賣",
            4000,
            14.6,
            58400,
            83,
            175,
            0,
            58142,
            0,
            0,
            0,
            0,
            "XC129",
            "TWD",
        ]
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return path


def test_sinopac_preview_finance_and_total_excluded(tmp_path: Path) -> None:
    path = _write_sinopac_xlsx(tmp_path / "sinopac_preview.xlsx")
    preview = preview_import(path, "sinopac_xlsx_v1")

    assert preview.profile_id == "sinopac_xlsx_v1"
    assert preview.profile_version == 2
    assert preview.file_kind == "xlsx"
    assert preview.trade_count == 2
    assert preview.buy_count == 1
    assert preview.sell_count == 1
    assert preview.excluded_count == 1
    assert preview.error_count == 0
    assert preview.trade_type_counts == {"CASH": 2}

    totals = preview.finance_totals
    assert totals is not None
    assert totals["quantity"] == 10000
    assert Decimal(str(totals["gross_amount"])) == Decimal(131300)
    assert Decimal(str(totals["commission"])) == Decimal(186)
    assert Decimal(str(totals["tax"])) == Decimal(175)
    # 淨收付 = 應收 − 應付 = 58142 − 73003
    assert Decimal(str(totals["net_settlement"])) == Decimal(-14861)

    ok = [r for r in preview.rows if r.status == "ok"]
    assert {r.symbol for r in ok} == {"2349", "2444"}


def test_sinopac_trade_like_missing_keys_is_error_not_excluded(tmp_path: Path) -> None:
    """有商品／股數等特徵但缺日與買賣 → ERROR，不得靜默 excluded。"""
    path = tmp_path / "sinopac_missing.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.title = "對帳單"
    ws.append(HEADERS)
    ws.append(
        [
            "",
            "2349 錸德",
            "",
            6000,
            12.15,
            72900,
            103,
            0,
            73003,
            0,
            0,
            0,
            0,
            0,
            "XE294",
            "TWD",
        ]
    )
    wb.save(path)

    preview = preview_import(path, "sinopac_xlsx_v1")
    assert preview.trade_count == 0
    assert preview.excluded_count == 0
    assert preview.error_count == 1


def test_sinopac_margin_side_imports_as_margin(tmp_path: Path) -> None:
    path = tmp_path / "sinopac_margin.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.title = "對帳單"
    ws.append(HEADERS)
    ws.append(
        [
            "2021/05/03",
            "2349 錸德",
            "融資買進",
            1000,
            10,
            10000,
            20,
            0,
            4010,
            0,
            0,
            0,
            0,
            0,
            "XX001",
            "TWD",
        ]
    )
    wb.save(path)

    preview = preview_import(path, "sinopac_xlsx_v1")
    assert preview.trade_count == 1
    assert preview.error_count == 0
    assert preview.trade_type_counts.get("MARGIN") == 1


def test_sinopac_unsupported_side_not_silent_cash(tmp_path: Path) -> None:
    path = tmp_path / "sinopac_unsupported.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.title = "對帳單"
    ws.append(HEADERS)
    ws.append(
        [
            "2021/05/03",
            "2349 錸德",
            "融券賣出",
            1000,
            10,
            10000,
            20,
            0,
            0,
            9980,
            0,
            0,
            0,
            0,
            "XX001",
            "TWD",
        ]
    )
    wb.save(path)

    preview = preview_import(path, "sinopac_xlsx_v1")
    assert preview.trade_count == 0
    assert preview.error_count == 1
    err = next(r for r in preview.rows if r.status == "error")
    assert err.message is not None
    assert "未支援" in err.message or "UNSUPPORTED" in (err.message or "")


def test_sinopac_apply_provenance_and_same_file_dedupe(
    tmp_path: Path, db_session, monkeypatch
) -> None:
    archive = tmp_path / "archive"
    monkeypatch.setenv("TRADING_SOURCE_ARCHIVE_DIR", str(archive))
    path = _write_sinopac_xlsx(tmp_path / "sinopac_trace.xlsx")
    result = apply_import(db_session, path, "永豐", "xlsx-a3-b2", "sinopac_xlsx_v1")
    db_session.commit()
    assert result.already_imported is False
    assert result.trade_count == 2
    assert result.excluded_count == 1
    assert result.error_count == 0

    rows = import_service.list_row_provenance(db_session, result.batch_id)
    assert len(rows) == 3
    ok = [r for r in rows if r["parse_status"] == "ok"]
    excluded = [r for r in rows if r["parse_status"] == "excluded"]
    assert len(ok) == 2
    assert len(excluded) == 1
    for row in ok:
        assert row["profile_id"] == "sinopac_xlsx_v1"
        assert row["profile_version"] == 2
        assert row["sheet_name"] == "對帳單"
        assert row["trade_id"] is not None
        assert row["symbol"] in {"2349", "2444"}
        raw = json.loads(row["raw_json"])
        assert "商品" in raw
        assert "應付金額" in raw
        assert "應收金額" in raw

    trades = list(db_session.scalars(select(TradeRow)).all())
    assert len(trades) == 2
    assert {t.trade_type for t in trades} == {"CASH"}
    nets = {Decimal(t.net_settlement_txt) for t in trades if t.net_settlement_txt}
    assert Decimal(-73003) in nets
    assert Decimal(58142) in nets

    again = apply_import(db_session, path, "永豐", "xlsx-a3-b2", "sinopac_xlsx_v1")
    db_session.commit()
    assert again.already_imported is True
    assert again.trade_count == 2
    assert len(list(archive.glob("*.xlsx"))) == 1
