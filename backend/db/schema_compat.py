"""台股 DB schema 相容性檢查（FR-15 Stage 4）。

既有開發／隔離 DB 若尚未支援 ``MARGIN``，須明確提示；
**禁止**在此自動 Migration、刪除或重建資料庫。
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

from backend.domain.exceptions import TradingReportError

TW_SCHEMA_INCOMPATIBLE = "TW_SCHEMA_INCOMPATIBLE"


def _trades_sql(db_path: Path) -> str | None:
    con = sqlite3.connect(f"file:{db_path.resolve().as_posix()}?mode=ro", uri=True)
    try:
        row = con.execute(
            "select sql from sqlite_master where type='table' and name='trades'"
        ).fetchone()
        return row[0] if row else None
    finally:
        con.close()


def assert_tw_db_schema_compatible(db_path: Path) -> None:
    """確認既有台股 DB 可承載 FR-15 ``MARGIN``（含 CHECK）。

    Args:
        db_path: 既有 SQLite 路徑。

    Raises:
        TradingReportError: schema 不相容時；訊息含 ``TW_SCHEMA_INCOMPATIBLE``。
            不修改、不 Migration、不刪除目標檔。
    """
    path = db_path.expanduser().resolve()
    if not path.exists():
        return
    sql = _trades_sql(path)
    if sql is None:
        raise TradingReportError(
            f"{TW_SCHEMA_INCOMPATIBLE}：資料庫缺少 trades 表（{path}）。"
            "請改用已初始化之隔離 UAT／開發 DB，或於空路徑執行 db init；"
            "不得對正式庫擅自 Migration／刪除／重建。"
        )
    if "MARGIN" not in sql:
        raise TradingReportError(
            f"{TW_SCHEMA_INCOMPATIBLE}：現有資料庫 schema 尚未支援融資（MARGIN）"
            f"（{path}）。請改用已升級至含 MARGIN 的隔離 DB，或於**空路徑**執行"
            " db init 建立新庫後再匯入；本程式不會自動 Migration、刪除或重建既有庫。"
            "正式 DB Migration 須另獲 Owner 授權。"
        )
