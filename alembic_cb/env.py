"""Alembic 環境：複委託 CbBase metadata（與台股 Base 分離）。"""

from __future__ import annotations

from logging.config import fileConfig
from pathlib import Path

from sqlalchemy import engine_from_config, pool

from alembic import context
from backend.complex_brokerage.db.models import CbBase
from backend.complex_brokerage.db_guard import (
    CB_ALEMBIC_EXPLICIT_TARGET_ATTR,
    resolve_cb_alembic_migration_target,
    resolve_sqlite_path_from_url,
    sqlite_url_for_path,
)

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = CbBase.metadata


def _finalize_migration_url() -> str:
    """明確目標優先；與 env 衝突則拒絕；最終 URL 必須等於已驗證目標。"""
    explicit = config.attributes.get(CB_ALEMBIC_EXPLICIT_TARGET_ATTR)
    configured = config.get_main_option("sqlalchemy.url")
    target = resolve_cb_alembic_migration_target(
        configured_url=configured,
        explicit_path=Path(explicit) if explicit else None,
    )
    url = sqlite_url_for_path(target)
    config.set_main_option("sqlalchemy.url", url)
    return url


def run_migrations_offline() -> None:
    url = _finalize_migration_url()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        render_as_batch=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    url = _finalize_migration_url()
    # 僅在目標已通過安全閘後建立父目錄（衝突時不會執行到此）
    resolve_sqlite_path_from_url(url).parent.mkdir(parents=True, exist_ok=True)
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            render_as_batch=True,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
