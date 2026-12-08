"""開發預設測試 DB 政策：一般 CLI 不指向正式 reserved 路徑。

SOURCE: SYNTHETIC_CONTRACT — 不開正式／歷史私人 DB。
"""

from __future__ import annotations

from pathlib import Path

import pytest

from backend.complex_brokerage.config import (
    DEFAULT_CB_DB_PATH,
    DEFAULT_DEV_CB_DB_PATH,
    assert_cb_isolated_db_path,
    resolve_cb_db_path,
)
from backend.config import (
    DEFAULT_DB_PATH,
    DEFAULT_DEV_TW_DB_PATH,
    resolve_db_path,
)
from backend.domain.exceptions import TradingReportError
from backend.services.batch_workflow_service import assert_isolated_db_path


def test_resolve_db_path_defaults_to_dev_tw_not_formal(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("TRADING_DB_PATH", raising=False)
    resolved = resolve_db_path(None)
    assert resolved == DEFAULT_DEV_TW_DB_PATH.resolve()
    assert resolved != DEFAULT_DB_PATH.resolve()
    assert_isolated_db_path(resolved)


def test_formal_tw_path_still_rejected() -> None:
    with pytest.raises(TradingReportError, match="正式|拒絕"):
        assert_isolated_db_path(DEFAULT_DB_PATH)


def test_resolve_cb_db_path_defaults_to_dev_cb_not_formal(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("COMPLEX_BROKERAGE_DB_PATH", raising=False)
    resolved = resolve_cb_db_path(None)
    assert resolved == DEFAULT_DEV_CB_DB_PATH.resolve()
    assert resolved != DEFAULT_CB_DB_PATH.resolve()
    assert_cb_isolated_db_path(resolved)


def test_formal_cb_path_still_rejected() -> None:
    with pytest.raises(TradingReportError, match="正式|拒絕"):
        assert_cb_isolated_db_path(DEFAULT_CB_DB_PATH)


def test_ensure_tw_dev_db_creates_missing_without_touching_siblings(
    tmp_path: Path,
) -> None:
    from backend.config import ensure_dev_tw_db

    sibling = tmp_path / "uat" / "existing_other.db"
    sibling.parent.mkdir(parents=True, exist_ok=True)
    sibling.write_bytes(b"DO-NOT-TOUCH")
    target = tmp_path / "uat" / "tw_dev.db"
    assert not target.exists()
    out = ensure_dev_tw_db(target)
    assert out == target.resolve()
    assert target.exists()
    assert sibling.read_bytes() == b"DO-NOT-TOUCH"
    # 既有檔不再覆寫／刪除
    out2 = ensure_dev_tw_db(target)
    assert out2 == target.resolve()
    assert target.stat().st_size > 0


def test_ensure_cb_dev_db_creates_missing_without_touching_siblings(
    tmp_path: Path,
) -> None:
    from backend.complex_brokerage.config import ensure_dev_cb_db

    sibling = tmp_path / "uat" / "complex_brokerage" / "fr14_keep.db"
    sibling.parent.mkdir(parents=True, exist_ok=True)
    sibling.write_bytes(b"CB-DO-NOT-TOUCH")
    target = tmp_path / "uat" / "complex_brokerage" / "cb_dev.db"
    assert not target.exists()
    out = ensure_dev_cb_db(target)
    assert out == target.resolve()
    assert target.exists()
    assert sibling.read_bytes() == b"CB-DO-NOT-TOUCH"

