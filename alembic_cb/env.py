"""Alembic 環境：複委託 CbBase metadata（與台股 Base 分離）。"""

from __future__ import annotations

import os
from logging.config import fileConfig
from pathlib import Path

from sqlalchemy import engine_from_config, pool

from alembic import context
from backend.complex_brokerage.db.models import CbBase
from backend.complex_brokerage.db_guard import assert_cb_alembic_url

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = CbBase.metadata

env_db = os.environ.get("COMPLEX_BROKERAGE_DB_PATH")
if env_db:
    config.set_main_option("sqlalchemy.url", f"sqlite:///{Path(env_db).as_posix()}")


def run_migrations_offline() -> None:
    url = config.get_main_option("sqlalchemy.url")
    assert url is not None
    assert_cb_alembic_url(url)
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
    url = config.get_main_option("sqlalchemy.url")
    assert url is not None
    assert_cb_alembic_url(url)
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
