"""複委託 SQLite engine／Alembic init（僅 disposable／UAT）。"""

from __future__ import annotations

import sqlite3
from pathlib import Path

from alembic.config import Config
from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from alembic import command
from backend.complex_brokerage.db.models import CbBase
from backend.complex_brokerage.db_guard import (
    CB_ALEMBIC_EXPLICIT_TARGET_ATTR,
    assert_cb_engine_target,
    assert_cb_migration_target,
    assert_explicit_migration_target_matches_env,
    sqlite_url_for_path,
)
from backend.config import PROJECT_ROOT


def _sqlite_url(db_path: Path) -> str:
    return sqlite_url_for_path(db_path)


def create_cb_engine(db_path: Path) -> Engine:
    resolved = assert_cb_engine_target(db_path)
    resolved.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(
        _sqlite_url(resolved),
        connect_args={"check_same_thread": False},
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, _connection_record) -> None:  # type: ignore[no-untyped-def]
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA busy_timeout=5000")
        try:
            cursor.execute("PRAGMA journal_mode=WAL")
        except sqlite3.Error:
            pass
        cursor.close()

    return engine


def make_cb_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)


def alembic_cb_config(db_path: Path) -> Config:
    resolved = db_path.expanduser().resolve()
    cfg = Config(str(PROJECT_ROOT / "alembic_cb.ini"))
    cfg.set_main_option("script_location", str(PROJECT_ROOT / "alembic_cb"))
    cfg.set_main_option("sqlalchemy.url", _sqlite_url(resolved))
    cfg.attributes[CB_ALEMBIC_EXPLICIT_TARGET_ATTR] = str(resolved)
    return cfg


def upgrade_cb_db(db_path: Path) -> None:
    """對隔離 DB 執行複委託 Alembic upgrade head。"""
    resolved = assert_cb_migration_target(db_path)
    # env 衝突須在 mkdir／連線／DDL 之前拒絕（雙邊零寫入）
    assert_explicit_migration_target_matches_env(resolved)
    resolved.parent.mkdir(parents=True, exist_ok=True)
    command.upgrade(alembic_cb_config(resolved), "head")


def init_cb_db(db_path: Path, *, use_alembic: bool = True) -> Engine:
    """初始化複委託 schema（預設 Alembic；測試可 create_all）。"""
    if use_alembic:
        upgrade_cb_db(db_path)
        return create_cb_engine(db_path)
    engine = create_cb_engine(db_path)
    CbBase.metadata.create_all(engine)
    return engine


def integrity_check(engine: Engine) -> str:
    with engine.connect() as conn:
        return str(conn.execute(text("PRAGMA integrity_check")).scalar_one())
