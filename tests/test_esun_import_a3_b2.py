"""玉山 esun_xlsx_v1：A3 重用群益 Preview＋B2 多列來源追溯（合成測資；TDD）。

RED 目標（業務行為尚未滿足時應失敗）：
1. Apply 後可追溯：交易明細列、日期來源列、股票代號補充列、原始代號。
2. 沿用 list_row_provenance／profile／parse_status／trades 連結。
3. 歸檔目錄可經環境變數隔離（不得靜默寫入正式 source_archive）。
"""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

from sqlalchemy import select

from backend.db.models import TradeRow
from backend.services import import_service
from backend.services.import_service import apply_import, preview_import
from tests.esun_xlsx_fixtures import write_synthetic_esun_xlsx


def test_preview_reuses_capital_finance_and_trade_type_helpers(tmp_path: Path) -> None:
    """A3：群益已完成之 Preview 財務合計／trade_type 對玉山應直接可用。"""
    path = write_synthetic_esun_xlsx(tmp_path / "esun_a3_preview.xlsx")
    preview = preview_import(path, "esun_xlsx_v1")

    assert preview.profile_id == "esun_xlsx_v1"
    assert preview.profile_version == 2
    assert preview.trade_count == 5
    assert preview.buy_count == 3
    assert preview.sell_count == 2
    assert preview.error_count == 0
    assert preview.trade_type_counts == {"CASH": 3, "DAY_TRADE": 2}

    totals = preview.finance_totals
    assert totals is not None
    assert totals["quantity"] == 4300
    assert Decimal(str(totals["gross_amount"])) == Decimal(266900)
    assert Decimal(str(totals["commission"])) == Decimal(377)
    assert Decimal(str(totals["tax"])) == Decimal(180)

    day_trades = [r for r in preview.rows if r.status == "ok" and r.trade_type == "DAY_TRADE"]
    assert len(day_trades) == 2
    assert {r.side for r in day_trades} == {"BUY", "SELL"}
    assert all(r.symbol == "3162" for r in day_trades)


def test_esun_multi_row_provenance_is_queryable(tmp_path: Path, db_session) -> None:
    """B2：玉山交易須可追溯日期來源列、代號補充列與原始代號。"""
    path = write_synthetic_esun_xlsx(tmp_path / "esun_b2_trace.xlsx")
    result = apply_import(db_session, path, "玉山", "a3-b2-trace", "esun_xlsx_v1")
    db_session.commit()
    assert result.already_imported is False
    assert result.trade_count == 5

    list_row_provenance = getattr(import_service, "list_row_provenance", None)
    assert callable(list_row_provenance)
    rows = list_row_provenance(db_session, result.batch_id)
    assert len(rows) == 5

    ok_rows = [r for r in rows if r["parse_status"] == "ok"]
    assert len(ok_rows) == 5

    for row in ok_rows:
        assert row["batch_id"] == result.batch_id
        assert row["filename"] == "esun_b2_trace.xlsx"
        assert len(row["file_sha256"]) == 64
        assert row["profile_id"] == "esun_xlsx_v1"
        assert row["profile_version"] == 2
        assert row["sheet_name"]
        assert isinstance(row["row_index"], int)
        assert row["trade_id"] is not None
        assert row["error_code"] is None
        assert row["status_reason"] is None

        # 多列追溯：交易明細列 ≠ 日期來源列 ≠ 代號補充列
        assert row["date_source_row"] is not None
        assert row["symbol_source_row"] is not None
        assert isinstance(row["date_source_row"], int)
        assert isinstance(row["symbol_source_row"], int)
        assert row["row_index"] != row["date_source_row"]
        assert row["row_index"] != row["symbol_source_row"]
        assert row["symbol_source_row"] == row["row_index"] + 1

        # 原始代號保留負號／未正規化痕跡；標準化 symbol 為正整數字串
        assert row["symbol_raw"]
        assert row["symbol"] in {"4971", "3162"}
        assert row["symbol"] in str(row["symbol_raw"]).lstrip("-")

        raw_obj = json.loads(row["raw_json"])
        assert isinstance(raw_obj, dict)
        assert raw_obj.get("股票代號") == row["symbol"]
        assert "交易類別" in raw_obj

    day_trade = [
        r
        for r in ok_rows
        if r["trade_type"] == "DAY_TRADE" and r["side"] == "SELL"
    ]
    assert len(day_trade) == 1
    assert day_trade[0]["symbol"] == "3162"

    trades = list(db_session.scalars(select(TradeRow)).all())
    assert len(trades) == 5
    nets = [
        Decimal(t.net_settlement_txt)
        for t in trades
        if t.trade_type == "DAY_TRADE" and t.net_settlement_txt is not None
    ]
    assert sum(nets) == Decimal(1677)

    again = apply_import(db_session, path, "玉山", "a3-b2-trace", "esun_xlsx_v1")
    db_session.commit()
    assert again.already_imported is True
    assert again.trade_count == 5


def test_source_archive_respects_env_isolation(
    tmp_path: Path, db_session, monkeypatch
) -> None:
    """UAT 隔離：歸檔應寫入 TRADING_SOURCE_ARCHIVE_DIR，非產品 data/source_archive。"""
    archive_dir = tmp_path / "uat_archive"
    monkeypatch.setenv("TRADING_SOURCE_ARCHIVE_DIR", str(archive_dir))

    path = write_synthetic_esun_xlsx(tmp_path / "esun_archive.xlsx")
    result = apply_import(db_session, path, "玉山", "archive-iso", "esun_xlsx_v1")
    db_session.commit()
    assert result.already_imported is False

    archived = list(archive_dir.glob("*"))
    assert len(archived) == 1
    assert archived[0].suffix.lower() == ".xlsx"
    assert archived[0].stat().st_size > 0

    product_hit = Path("data/source_archive") / archived[0].name
    # 本測不得依賴／污染產品歸檔；若同名已存在亦不得由本測新增
    assert not product_hit.exists() or product_hit.resolve() != archived[0].resolve()
