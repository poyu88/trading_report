"""複委託 DB 產品識別與寫入前共用閘門（路徑＋schema）。

供 ``upgrade_cb_db``／``create_cb_engine``／``apply_cb_import``／``alembic_cb/env.py``
重用；不另建平行安全架構。
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Literal

from sqlalchemy.engine import Engine
from sqlalchemy.engine.url import make_url
from sqlalchemy.orm import Session

from backend.complex_brokerage.config import assert_cb_isolated_db_path
from backend.domain.exceptions import TradingReportError

CbProductKind = Literal["empty", "cb", "tw", "mixed", "unknown"]

_TW_MARKER_TABLES = frozenset(
    {
        "trades",
        "stock_master",
        "match_runs",
        "allocations",
        "inventory_lots",
        "tax_lots",
    }
)


def identify_sqlite_product(db_path: Path) -> CbProductKind:
    """依既有表識別產品：empty／cb／tw／mixed／unknown。"""
    resolved = db_path.expanduser().resolve()
    if not resolved.exists() or resolved.stat().st_size == 0:
        return "empty"

    try:
        conn = sqlite3.connect(f"file:{resolved.as_posix()}?mode=ro", uri=True)
    except sqlite3.Error:
        return "unknown"

    try:
        tables = {
            str(row[0])
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
    except sqlite3.Error:
        return "unknown"
    finally:
        conn.close()

    tables.discard("sqlite_sequence")
    if not tables:
        return "empty"

    has_cb = "cb_trades" in tables
    has_tw_markers = bool(tables & _TW_MARKER_TABLES)
    # 台股 create_all 亦有 brokers／accounts／import_batches／raw_rows，無 cb_trades
    tw_shared = {"brokers", "accounts", "import_batches", "raw_rows"}
    looks_like_tw_core = bool(tables & tw_shared) and not has_cb

    if has_cb and has_tw_markers:
        return "mixed"
    if has_cb:
        return "cb"
    if has_tw_markers or looks_like_tw_core:
        return "tw"
    if tables == {"alembic_version"}:
        return "unknown"
    return "unknown"


def assert_cb_product_allows_migration(db_path: Path) -> CbProductKind:
    """Migration 前：僅允許空庫或既有複委託 schema。"""
    product = identify_sqlite_product(db_path)
    if product not in ("empty", "cb"):
        raise TradingReportError(
            f"拒絕對非複委託產品 DB 執行 migration／DDL："
            f"product={product} path={db_path.expanduser().resolve()}"
        )
    return product


def assert_cb_product_allows_import(db_path: Path) -> CbProductKind:
    """匯入前：必須已是複委託 schema。"""
    product = identify_sqlite_product(db_path)
    if product != "cb":
        raise TradingReportError(
            f"拒絕對非複委託 Session／DB 執行匯入："
            f"product={product} path={db_path.expanduser().resolve()}"
        )
    return product


def assert_cb_migration_target(db_path: Path) -> Path:
    """路徑隔離＋產品識別（任何 alembic_version／DDL 之前）。"""
    resolved = assert_cb_isolated_db_path(db_path)
    assert_cb_product_allows_migration(resolved)
    return resolved


def resolve_sqlite_path_from_url(url: str) -> Path:
    """自 SQLAlchemy URL 字串解析 sqlite 檔路徑。"""
    parsed = make_url(url)
    backend = parsed.get_backend_name()
    if backend != "sqlite":
        raise TradingReportError(f"複委託僅允許 sqlite bind，收到：{backend}")
    database = parsed.database
    if not database or database == ":memory:":
        raise TradingReportError("複委託拒絕 memory／空 sqlite URL")
    return Path(database).expanduser().resolve()


def resolve_sqlite_path_from_engine(engine: Engine) -> Path:
    return resolve_sqlite_path_from_url(engine.url.render_as_string(hide_password=False))


def assert_cb_session_writable(session: Session) -> Path:
    """apply 前驗證 Session bind 路徑與複委託產品身份。"""
    bind = session.get_bind()
    if bind is None:
        raise TradingReportError("Session 無 bind，拒絕複委託匯入")
    if not isinstance(bind, Engine):
        raise TradingReportError("Session bind 非 Engine，拒絕複委託匯入")
    path = resolve_sqlite_path_from_engine(bind)
    assert_cb_isolated_db_path(path)
    assert_cb_product_allows_import(path)
    return path


def assert_cb_engine_target(db_path: Path) -> Path:
    """create_cb_engine：路徑合法；既有檔僅 empty／cb。"""
    resolved = assert_cb_isolated_db_path(db_path)
    if resolved.exists() and resolved.stat().st_size > 0:
        product = identify_sqlite_product(resolved)
        if product not in ("empty", "cb"):
            raise TradingReportError(
                f"拒絕對非複委託產品 DB 建立 CB engine："
                f"product={product} path={resolved}"
            )
    return resolved


def assert_cb_alembic_url(url: str) -> Path:
    """alembic_cb/env.py 入口：解析 URL 後套用 migration 閘門。"""
    path = resolve_sqlite_path_from_url(url)
    return assert_cb_migration_target(path)
