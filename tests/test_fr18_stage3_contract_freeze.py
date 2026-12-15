"""FR-18 Stage 3：D-04／D-05／D-09 契約落地與選單完整性（合成測資）。"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from backend.cli_shell.adapters.cb_adapter import CbProductAdapter
from backend.cli_shell.adapters.tw_adapter import TwProductAdapter
from backend.cli_shell.menu_catalog import MENU_ITEMS, ItemAvailability, product_menu_titles
from backend.services.backup_service import backup_database
from backend.services.batch_workflow_service import (
    WorkflowUserSettings,
    load_workflow_settings,
    save_workflow_settings,
)


def test_fr18_s3_all_menu_numbers_1_to_13_and_0_defined() -> None:
    titles = product_menu_titles(product="TW")
    for n in list(range(1, 14)) + [0]:
        assert n in titles
    assert len([i for i in MENU_ITEMS if i.number != 0]) == 13


def test_fr18_s3_tw_cb_no_pending_on_authorized_items() -> None:
    tw = TwProductAdapter(Path("data/uat/tw_dev.db"))
    cb = CbProductAdapter(Path("data/uat/complex_brokerage/cb_dev.db"))
    for n in (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 0):
        assert tw.availability(n).status is ItemAvailability.AVAILABLE, n
    for n in (1, 2, 4, 5, 6, 7, 9, 10, 11, 12, 13, 0):
        assert cb.availability(n).status is ItemAvailability.AVAILABLE, n
    assert cb.availability(3).status is ItemAvailability.NOT_APPLICABLE
    assert cb.availability(8).status is ItemAvailability.NOT_APPLICABLE


def test_fr18_s3_settings_preserve_unknown_and_cb_prefix(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "user_workflow_settings.json"
    path.write_text(
        json.dumps(
            {
                "input_dir": str(tmp_path / "in"),
                "output_dir": str(tmp_path / "out"),
                "default_accounts": {"群益": "A1"},
                "archive": {"auto_move_success": True},
                "future_unknown_key": {"keep": True},
                "cb.default_broker": "永豐複委託",
                "cb.default_account": "main",
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("TRADING_WORKFLOW_SETTINGS_PATH", str(path))
    settings = load_workflow_settings()
    assert settings.default_accounts.get("群益") == "A1"
    assert settings.cb_get("default_broker") == "永豐複委託"
    assert settings.cb_get("default_account") == "main"

    settings.cb_set("default_account", "cb_only")
    settings.default_accounts["群益"] = "A1"  # TW 不變語意
    save_workflow_settings(settings)
    raw = json.loads(path.read_text(encoding="utf-8"))
    assert raw["default_accounts"]["群益"] == "A1"
    assert raw["cb.default_account"] == "cb_only"
    assert raw["cb.default_broker"] == "永豐複委託"
    assert raw["future_unknown_key"] == {"keep": True}
    # 不得把 cb. 鍵寫進 default_accounts
    assert "cb.default_broker" not in raw["default_accounts"]


def test_fr18_s3_tw_settings_unchanged_defaults(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "settings.json"
    monkeypatch.setenv("TRADING_WORKFLOW_SETTINGS_PATH", str(path))
    s = WorkflowUserSettings(
        input_dir=str(tmp_path / "in"),
        output_dir=str(tmp_path / "out"),
        default_accounts={"玉山": "x"},
    )
    save_workflow_settings(s)
    loaded = load_workflow_settings()
    assert loaded.default_accounts == {"玉山": "x"}
    assert loaded.cb_get("default_broker") is None


def test_fr18_s3_backup_product_db_not_engineering_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """產品備份寫入核准 output／backup 目錄；非工程 Backup Root。"""
    from backend.db.session import init_db

    src = tmp_path / "uat_tw.db"
    init_db(src)
    dest_dir = tmp_path / "data" / "backups"
    out = backup_database(src, dest_dir, production=False)
    assert out.is_file()
    assert dest_dir in out.parents or out.parent == dest_dir
    # 不得指向私人工程封存根名稱慣例（契約語意檢查）
    assert "_private_backups" not in str(out)


def test_fr18_s3_tw_finance_and_audit_menus_dispatch(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from backend import cli as cli_mod

    called: list[str] = []
    monkeypatch.setattr(
        cli_mod,
        "_menu_tw_finance_preview",
        lambda *_a, **_k: called.append("finance"),
    )
    monkeypatch.setattr(
        cli_mod,
        "_menu_tw_audit_exceptions",
        lambda *_a, **_k: called.append("audit"),
    )
    monkeypatch.setattr(
        cli_mod,
        "_menu_tw_db_backup",
        lambda *_a, **_k: called.append("backup"),
    )
    adapter = TwProductAdapter(tmp_path / "uat.db")
    assert adapter.dispatch(6).value == "handled"
    assert adapter.dispatch(7).value == "handled"
    assert adapter.dispatch(13).value == "handled"
    assert called == ["finance", "audit", "backup"]


def test_fr18_s3_cb_backup_menu_dispatch(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from backend import cli as cli_mod

    called: list[str] = []
    monkeypatch.setattr(
        cli_mod,
        "_menu_cb_db_backup",
        lambda *_a, **_k: called.append("cb_backup"),
    )
    adapter = CbProductAdapter(tmp_path / "cb.db")
    assert adapter.dispatch(13).value == "handled"
    assert called == ["cb_backup"]
