"""pytest fixtures。"""

from __future__ import annotations

from pathlib import Path

import pytest

from backend.db.session import init_db, make_session_factory


@pytest.fixture(autouse=True)
def _isolate_repo_side_effect_paths(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """F-06：避免測試寫入固定 Repository 路徑（archive／settings）。

    需驗證專案預設路徑的測試請自行 ``monkeypatch.delenv`` 相關變數。
    不刪除既有不明來源檔案；僅導向本次 ``tmp_path``。
    """
    tw_arch = tmp_path / "_pytest_tw_source_archive"
    tw_arch.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("TRADING_SOURCE_ARCHIVE_DIR", str(tw_arch))
    cb_arch = tmp_path / "_pytest_cb_source_archive"
    cb_arch.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("COMPLEX_BROKERAGE_SOURCE_ARCHIVE_DIR", str(cb_arch))
    settings = tmp_path / "_pytest_user_workflow_settings.json"
    monkeypatch.setenv("TRADING_WORKFLOW_SETTINGS_PATH", str(settings))


@pytest.fixture()
def db_session(tmp_path: Path):
    db_path = tmp_path / "test.db"
    engine = init_db(db_path)
    Session = make_session_factory(engine)
    session = Session()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


@pytest.fixture()
def fixtures_dir() -> Path:
    return Path(__file__).parent / "fixtures"
