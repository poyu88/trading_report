"""FR-13 Stage 2：stock_master Alembic migration（Disposable DB only）。

SOURCE: SYNTHETIC_CONTRACT — 隔離探針 DB；非正式 DB Migration。
Formal DB Migration：NOT AUTHORIZED／NOT RUN。
"""

from __future__ import annotations

from pathlib import Path

from alembic.config import Config
from sqlalchemy import create_engine, text

from alembic import command
from backend.config import PROJECT_ROOT

PREV_REV = "b2c3d4e5f6a7"
HEAD_REV = "c3d4e5f6a7b8"


def _alembic_cfg(db_path: Path) -> Config:
    cfg = Config(str(PROJECT_ROOT / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", f"sqlite:///{db_path.as_posix()}")
    return cfg


def _seed_legacy_trades(engine) -> None:
    """在尚無 stock_master 的 schema 植入最小 trades／FIFO 資料。"""
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO brokers (id, name) VALUES ('br1', 'mig-broker')"))
        conn.execute(
            text(
                "INSERT INTO accounts (id, broker_id, account_label) VALUES ('ac1', 'br1', 'mig')"
            )
        )
        conn.execute(
            text(
                """
                INSERT INTO import_batches (
                    id, account_id, file_sha256, filename, profile_id, profile_version,
                    imported_at_utc, status
                ) VALUES (
                    'bat1', 'ac1', :sha, 'mig.xls', 'statement_html_v1', 1,
                    '2024-01-01T00:00:00+00:00', 'completed'
                )
                """
            ),
            {"sha": "a" * 64},
        )
        conn.execute(
            text(
                """
                INSERT INTO raw_rows (
                    id, batch_id, sheet_name, row_index, raw_json, row_sha256, parse_status
                ) VALUES ('raw1', 'bat1', 'S', 1, '{}', :sha, 'ok')
                """
            ),
            {"sha": "b" * 64},
        )
        conn.execute(
            text(
                """
                INSERT INTO trades (
                    id, raw_row_id, account_id, symbol, name, trade_date, trade_time,
                    trade_sequence, side, trade_type, currency, quantity,
                    unit_price_txt, gross_amount_txt, commission_txt, tax_txt,
                    interest_txt, net_settlement_txt, external_trade_id, raw_payload_json
                ) VALUES (
                    't1', 'raw1', 'ac1', '0050', '元大台灣50', '2024-01-10', NULL, NULL,
                    'BUY', 'CASH', 'TWD', 100,
                    '100', '10000', '20', '0', '0', NULL, NULL, '{}'
                )
                """
            )
        )
        conn.execute(
            text(
                """
                INSERT INTO allocation_runs (
                    id, algorithm_version, input_fingerprint, started_at_utc,
                    finished_at_utc, status, config_json, account_id
                ) VALUES (
                    'run1', 'fifo_v3_two_pass_same_day_reconcile', :fp,
                    '2024-01-11T00:00:00+00:00', '2024-01-11T00:00:01+00:00',
                    'completed', '{}', 'ac1'
                )
                """
            ),
            {"fp": "c" * 64},
        )
        conn.execute(
            text(
                """
                INSERT INTO raw_rows (
                    id, batch_id, sheet_name, row_index, raw_json, row_sha256, parse_status
                ) VALUES ('raw2', 'bat1', 'S', 2, '{}', :sha, 'ok')
                """
            ),
            {"sha": "d" * 64},
        )
        conn.execute(
            text(
                """
                INSERT INTO trades (
                    id, raw_row_id, account_id, symbol, name, trade_date, trade_time,
                    trade_sequence, side, trade_type, currency, quantity,
                    unit_price_txt, gross_amount_txt, commission_txt, tax_txt,
                    interest_txt, net_settlement_txt, external_trade_id, raw_payload_json
                ) VALUES (
                    't2', 'raw2', 'ac1', '0050', '元大台灣50', '2024-01-12', NULL, NULL,
                    'SELL', 'CASH', 'TWD', 100,
                    '110', '11000', '20', '10', '0', NULL, NULL, '{}'
                )
                """
            )
        )
        conn.execute(
            text(
                """
                INSERT INTO fifo_allocations (
                    id, run_id, buy_trade_id, opening_lot_id, sell_trade_id,
                    allocated_quantity, sequence_no, match_type
                ) VALUES (
                    'a1', 'run1', 't1', NULL, 't2', 100, 1, 'STANDARD_FIFO'
                )
                """
            )
        )


def test_stock_master_migration_fresh_and_upgrade_roundtrip(tmp_path: Path) -> None:
    """全新 Disposable upgrade；舊版 upgrade；資料保留；downgrade／re-upgrade。"""
    db_path = tmp_path / "sm_mig.db"
    formal = (PROJECT_ROOT / "data" / "trading.db").resolve()
    assert db_path.resolve() != formal
    assert "trading.db" not in str(db_path)

    cfg = _alembic_cfg(db_path)
    command.upgrade(cfg, PREV_REV)
    engine = create_engine(f"sqlite:///{db_path.as_posix()}")
    with engine.connect() as conn:
        tables = {r[0] for r in conn.execute(text("SELECT name FROM sqlite_master WHERE type='table'"))}
        assert "stock_master" not in tables
        assert "trades" in tables

    _seed_legacy_trades(engine)

    command.upgrade(cfg, HEAD_REV)
    with engine.connect() as conn:
        tables = {r[0] for r in conn.execute(text("SELECT name FROM sqlite_master WHERE type='table'"))}
        assert "stock_master" in tables
        cols = {
            r[1]
            for r in conn.execute(text("PRAGMA table_info(stock_master)"))
        }
        assert cols == {"stock_id", "stock_name", "industry"}
        trade_count = conn.execute(text("SELECT COUNT(*) FROM trades")).scalar_one()
        alloc_count = conn.execute(text("SELECT COUNT(*) FROM fifo_allocations")).scalar_one()
        assert trade_count == 2
        assert alloc_count == 1
        symbol = conn.execute(text("SELECT symbol FROM trades WHERE id='t1'")).scalar_one()
        assert symbol == "0050"
        # 無實體 FK：trades 不引用 stock_master
        fk_sql = conn.execute(text("PRAGMA foreign_key_list(trades)")).fetchall()
        assert all(row[2] != "stock_master" for row in fk_sql)

        conn.execute(
            text(
                "INSERT INTO stock_master (stock_id, stock_name, industry) VALUES ('0050', '元大台灣50', NULL)"
            )
        )
        conn.commit()

    command.downgrade(cfg, PREV_REV)
    with engine.connect() as conn:
        tables = {r[0] for r in conn.execute(text("SELECT name FROM sqlite_master WHERE type='table'"))}
        assert "stock_master" not in tables
        assert conn.execute(text("SELECT COUNT(*) FROM trades")).scalar_one() == 2
        assert conn.execute(text("SELECT COUNT(*) FROM fifo_allocations")).scalar_one() == 1

    command.upgrade(cfg, HEAD_REV)
    with engine.connect() as conn:
        tables = {r[0] for r in conn.execute(text("SELECT name FROM sqlite_master WHERE type='table'"))}
        assert "stock_master" in tables
        # downgrade 會丟主檔列；re-upgrade 僅建空表
        assert conn.execute(text("SELECT COUNT(*) FROM stock_master")).scalar_one() == 0
        assert conn.execute(text("SELECT COUNT(*) FROM trades")).scalar_one() == 2


def test_stock_master_migration_path_isolated_from_formal(tmp_path: Path) -> None:
    """防呆：migration 測資路徑必須落在 tmp，不得等於正式 trading.db。"""
    formal = (PROJECT_ROOT / "data" / "trading.db").resolve()
    db_path = (tmp_path / "sm_mig_iso.db").resolve()
    assert db_path != formal
    assert formal not in db_path.parents
    assert "trading.db" not in str(db_path)
