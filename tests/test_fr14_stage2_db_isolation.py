"""FR-14 Stage 2 Remediation：DB 隔離閘（CR-B01／B02／N01／N02）。

SOURCE: SYNTHETIC_CONTRACT（disposable tmp_path only）
Formal TW／CB DB：NOT TOUCHED／NOT HASHED／NOT MIGRATED
Independent CR FAIL evidence（Candidate 403f787）retained；本檔為 remediation RED／GREEN。
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from alembic.config import Config
from sqlalchemy import inspect, text
from sqlalchemy.orm import sessionmaker

from alembic import command
from backend.complex_brokerage.config import assert_cb_isolated_db_path
from backend.complex_brokerage.db.session import (
    create_cb_engine,
    make_cb_session_factory,
    upgrade_cb_db,
)
from backend.complex_brokerage.services.import_service import apply_cb_import
from backend.config import PROJECT_ROOT
from backend.db.session import init_db as init_tw_db
from backend.domain.exceptions import TradingReportError
from tests.fr14_cb_fixtures import make_row, write_cb_xlsx

pytestmark = pytest.mark.usefixtures("cb_archive_tmp")


@pytest.fixture
def cb_archive_tmp(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    archive = tmp_path / "cb_archive"
    monkeypatch.setenv("COMPLEX_BROKERAGE_SOURCE_ARCHIVE_DIR", str(archive))
    return archive


def _sqlite_fingerprint(path: Path) -> dict[str, object]:
    """結構＋列數指紋；用於拒絕後零寫入斷言。"""
    if not path.exists():
        return {"exists": False}
    conn = sqlite3.connect(str(path))
    try:
        tables = [
            r[0]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
            )
        ]
        counts: dict[str, int] = {}
        for name in tables:
            counts[name] = int(conn.execute(f'SELECT count(*) FROM "{name}"').fetchone()[0])
        return {"exists": True, "size": path.stat().st_size, "tables": tables, "counts": counts}
    finally:
        conn.close()


def test_cr_b01_reject_uat_substring_false_positives(tmp_path: Path) -> None:
    """CR-B01：non_uat／evaluation／graduate／actuator 不得因裸子字串通過。"""
    for dirname in ("non_uat", "evaluation", "graduate", "actuator"):
        bad = (tmp_path / dirname / "trading.db").resolve()
        bad.parent.mkdir(parents=True, exist_ok=True)
        bad.touch()
        with pytest.raises(TradingReportError):
            assert_cb_isolated_db_path(bad)
        with pytest.raises(TradingReportError):
            upgrade_cb_db(bad)
        assert _sqlite_fingerprint(bad) == {
            "exists": True,
            "size": 0,
            "tables": [],
            "counts": {},
        }


def test_cr_b01_reject_trading_db_filename_under_uat_segment(tmp_path: Path) -> None:
    """CR-B01：即使路徑含合法 uat 分段，檔名 trading.db 仍拒為 CB 目標。"""
    bad = (tmp_path / "uat" / "complex_brokerage" / "trading.db").resolve()
    bad.parent.mkdir(parents=True, exist_ok=True)
    bad.touch()
    with pytest.raises(TradingReportError):
        assert_cb_isolated_db_path(bad)
    with pytest.raises(TradingReportError):
        upgrade_cb_db(bad)
    assert _sqlite_fingerprint(bad)["tables"] == []


def test_legal_isolation_paths_accepted(tmp_path: Path) -> None:
    """合法：路徑分段 uat／檔名 uat_*.db。"""
    seg = tmp_path / "uat" / "complex_brokerage" / "ok.db"
    seg.parent.mkdir(parents=True)
    seg.touch()
    assert assert_cb_isolated_db_path(seg) == seg.resolve()

    prefixed = tmp_path / "uat_complex_brokerage.db"
    prefixed.touch()
    assert assert_cb_isolated_db_path(prefixed) == prefixed.resolve()


def test_cr_b02_reject_tw_schema_zero_alembic_pollution(tmp_path: Path) -> None:
    """CR-B02：合法隔離路徑下的台股 schema → 拒 migration；不得新增 alembic_version。"""
    tw_path = (tmp_path / "uat" / "tw_probe" / "schema.db").resolve()
    init_tw_db(tw_path)
    before = _sqlite_fingerprint(tw_path)
    assert "trades" in before["tables"]
    assert "alembic_version" not in before["tables"]

    with pytest.raises(TradingReportError, match="複委託|產品|schema|台股"):
        upgrade_cb_db(tw_path)

    after = _sqlite_fingerprint(tw_path)
    assert after == before
    assert "alembic_version" not in after["tables"]
    assert "cb_trades" not in after["tables"]


def test_reject_unknown_schema_on_legal_path(tmp_path: Path) -> None:
    """合法路徑但未知 schema → 拒絕；零 DDL。"""
    path = (tmp_path / "uat" / "complex_brokerage" / "unknown.db").resolve()
    path.parent.mkdir(parents=True)
    conn = sqlite3.connect(str(path))
    conn.execute("CREATE TABLE mystery (id INTEGER PRIMARY KEY)")
    conn.execute("INSERT INTO mystery (id) VALUES (1)")
    conn.commit()
    conn.close()
    before = _sqlite_fingerprint(path)

    with pytest.raises(TradingReportError):
        upgrade_cb_db(path)

    assert _sqlite_fingerprint(path) == before


def test_reject_empty_alembic_only_polluted_db(tmp_path: Path) -> None:
    """僅有空 alembic_version 的污染檔 → 視為未知，拒絕再 migrate。"""
    path = (tmp_path / "uat" / "complex_brokerage" / "polluted.db").resolve()
    path.parent.mkdir(parents=True)
    conn = sqlite3.connect(str(path))
    conn.execute("CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL)")
    conn.commit()
    conn.close()
    before = _sqlite_fingerprint(path)

    with pytest.raises(TradingReportError):
        upgrade_cb_db(path)

    assert _sqlite_fingerprint(path) == before


def test_cr_n01_apply_rejects_wrong_session_bind(
    tmp_path: Path, cb_archive_tmp: Path
) -> None:
    """CR-N01：錯誤 TW Session／bind → 拒絕；無列寫入、無歸檔。"""
    tw_path = (tmp_path / "uat" / "tw_wrong_bind" / "schema.db").resolve()
    tw_engine = init_tw_db(tw_path)
    TwSession = sessionmaker(bind=tw_engine, autoflush=False, autocommit=False, future=True)
    xlsx = write_cb_xlsx(tmp_path / "one.xlsx", [make_row()])
    before = _sqlite_fingerprint(tw_path)

    with TwSession() as session:
        with pytest.raises(TradingReportError):
            apply_cb_import(session, xlsx, "永豐複委託", "main")
        session.rollback()

    assert _sqlite_fingerprint(tw_path) == before
    assert not cb_archive_tmp.exists() or list(cb_archive_tmp.iterdir()) == []


def test_cr_n02_bare_alembic_entry_rejects_bad_target(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """CR-N02：直接 Alembic 入口＋非法 env 目標仍須拒絕。"""
    bad = (tmp_path / "non_uat" / "trading.db").resolve()
    bad.parent.mkdir(parents=True)
    monkeypatch.setenv("COMPLEX_BROKERAGE_DB_PATH", str(bad))
    cfg = Config(str(PROJECT_ROOT / "alembic_cb.ini"))
    cfg.set_main_option("script_location", str(PROJECT_ROOT / "alembic_cb"))
    with pytest.raises(TradingReportError):
        command.upgrade(cfg, "head")
    if bad.exists():
        fp = _sqlite_fingerprint(bad)
        assert fp.get("tables") == []
    else:
        assert not bad.exists()


def test_cr_b03_upgrade_not_hijacked_when_env_differs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """CR-B03：upgrade_cb_db(明確目標) 不得被不同 COMPLEX_BROKERAGE_DB_PATH 劫持。"""
    explicit = (tmp_path / "uat" / "complex_brokerage" / "explicit.db").resolve()
    env_target = (tmp_path / "uat" / "complex_brokerage" / "env_other.db").resolve()
    monkeypatch.setenv("COMPLEX_BROKERAGE_DB_PATH", str(env_target))

    with pytest.raises(TradingReportError, match="衝突|不一致|環境"):
        upgrade_cb_db(explicit)

    assert not explicit.exists()
    assert not env_target.exists()
    # 衝突時不得預建非預期檔／schema
    assert _sqlite_fingerprint(explicit) == {"exists": False}
    assert _sqlite_fingerprint(env_target) == {"exists": False}


def test_cr_b03_upgrade_ok_when_env_matches_or_absent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """無 env、或 env 與明確目標相同 → Migration 寫入明確目標。"""
    monkeypatch.delenv("COMPLEX_BROKERAGE_DB_PATH", raising=False)
    no_env = (tmp_path / "uat" / "complex_brokerage" / "no_env.db").resolve()
    upgrade_cb_db(no_env)
    assert "cb_trades" in _sqlite_fingerprint(no_env)["tables"]

    same = (tmp_path / "uat" / "complex_brokerage" / "same_env.db").resolve()
    monkeypatch.setenv("COMPLEX_BROKERAGE_DB_PATH", str(same))
    upgrade_cb_db(same)
    assert "cb_trades" in _sqlite_fingerprint(same)["tables"]


def test_cr_b03_bare_alembic_env_legal_target(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """直接 Alembic 入口：僅 env 指定合法目標時可 migrate（仍走安全閘）。"""
    target = (tmp_path / "uat" / "complex_brokerage" / "bare_env.db").resolve()
    monkeypatch.setenv("COMPLEX_BROKERAGE_DB_PATH", str(target))
    cfg = Config(str(PROJECT_ROOT / "alembic_cb.ini"))
    cfg.set_main_option("script_location", str(PROJECT_ROOT / "alembic_cb"))
    command.upgrade(cfg, "head")
    assert "cb_trades" in _sqlite_fingerprint(target)["tables"]


def test_legal_cb_init_migrate_preview_apply_idempotent(
    tmp_path: Path, cb_archive_tmp: Path
) -> None:
    """合法複委託路徑：init／migration／preview／apply／冪等仍正常。"""
    from backend.complex_brokerage.services.import_service import preview_cb_import

    db_path = (tmp_path / "uat" / "complex_brokerage" / "stage2_remediation.db").resolve()
    upgrade_cb_db(db_path)
    engine = create_cb_engine(db_path)
    names = set(inspect(engine).get_table_names())
    assert "cb_trades" in names
    assert "trades" not in names

    path = write_cb_xlsx(tmp_path / "syn.xlsx", [make_row()])
    preview = preview_cb_import(path)
    assert preview.trade_count == 1
    assert preview.error_count == 0

    Session = make_cb_session_factory(engine)
    with Session() as session:
        r1 = apply_cb_import(session, path, "永豐複委託", "main")
        session.commit()
        assert r1.already_imported is False
        assert r1.trade_count == 1
        r2 = apply_cb_import(session, path, "永豐複委託", "main")
        assert r2.already_imported is True
        n = session.execute(text("SELECT count(*) FROM cb_trades")).scalar_one()
        assert int(n) == 1


def test_create_cb_engine_rejects_tw_on_legal_path(tmp_path: Path) -> None:
    """create_cb_engine 不得綁定既有台股 schema。"""
    tw_path = (tmp_path / "uat" / "tw_engine" / "schema.db").resolve()
    init_tw_db(tw_path)
    with pytest.raises(TradingReportError):
        create_cb_engine(tw_path)
