"""B1-A 批次掃描／歸檔／Exit Code 契約（合成資料）。"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from backend.domain.exceptions import TradingReportError
from backend.services.batch_workflow_service import (
    MOVE_SKIPPED_BY_SETTING,
    ImportArchiveConfig,
    WorkflowUserSettings,
    assert_account_cli_safe_for_batch,
    classify_archive_bucket,
    ensure_non_conflict_path,
    evaluate_batch_exit_code,
    resolve_account_for_broker,
    resolve_archive_destination,
    scan_input_files,
    suggested_broker_for_profile,
)


def test_scan_input_files_excludes_system_subdirs(tmp_path: Path) -> None:
    root = tmp_path / "input"
    root.mkdir()
    (root / "a.csv").write_text("x,y\n1,2\n", encoding="utf-8")
    (root / "b.xlsx").write_bytes(b"PK\x03\x04dummy")
    for name in ("imported", "review", "failed", "TEST_ONLY"):
        d = root / name
        d.mkdir()
        (d / "hidden.csv").write_text("x\n1\n", encoding="utf-8")

    files = scan_input_files(root)
    assert [p.name for p in files] == ["a.csv", "b.xlsx"]


def test_scan_input_files_non_recursive_by_default(tmp_path: Path) -> None:
    root = tmp_path / "input"
    root.mkdir()
    (root / "root.csv").write_text("h\nv\n", encoding="utf-8")
    nested = root / "nested"
    nested.mkdir()
    (nested / "nested.csv").write_text("h\nv\n", encoding="utf-8")

    files = scan_input_files(root)
    assert [p.name for p in files] == ["root.csv"]


def test_scan_recursive_filters_extensions_and_excluded_dirs(tmp_path: Path) -> None:
    """CR-01：遞迴掃描也必須套用 DEFAULT_SCAN_EXTS，且排除分類／測試目錄。"""
    root = tmp_path / "input"
    root.mkdir()
    (root / "ok.csv").write_text("h\nv\n", encoding="utf-8")
    nested = root / "nested"
    nested.mkdir()
    (nested / "ok2.xls").write_text("<table></table>", encoding="utf-8")
    (nested / "notes.txt").write_text("ignore", encoding="utf-8")
    (nested / "meta.json").write_text("{}", encoding="utf-8")
    (nested / "copy.db").write_bytes(b"SQLite")
    (root / "imported").mkdir()
    (root / "imported" / "done.csv").write_text("h\nv\n", encoding="utf-8")
    (root / "TEST_ONLY").mkdir()
    (root / "TEST_ONLY" / "synth.csv").write_text("h\nv\n", encoding="utf-8")

    files = scan_input_files(root, recursive=True)
    names = sorted(p.name for p in files)
    assert names == ["ok.csv", "ok2.xls"]
    assert "notes.txt" not in names
    assert "meta.json" not in names
    assert "copy.db" not in names
    assert "done.csv" not in names
    assert "synth.csv" not in names


def test_classify_archive_bucket() -> None:
    assert classify_archive_bucket(already_imported=False, trade_count=1, error_count=0) == "imported"
    assert classify_archive_bucket(already_imported=False, trade_count=1, error_count=2) == "review"
    assert classify_archive_bucket(already_imported=False, trade_count=0, error_count=2) == "failed"
    # already_imported 不得單獨宣告完整成功；依實際筆數分類
    assert classify_archive_bucket(already_imported=True, trade_count=1, error_count=0) == "imported"
    assert classify_archive_bucket(already_imported=True, trade_count=1, error_count=1) == "review"
    assert classify_archive_bucket(already_imported=True, trade_count=0, error_count=3) == "failed"


def test_ensure_non_conflict_path_appends_suffix(tmp_path: Path) -> None:
    cfg = ImportArchiveConfig()
    target = tmp_path / "imported" / "fubon" / "statement.csv"
    target.parent.mkdir(parents=True)
    target.write_text("old", encoding="utf-8")

    resolved = ensure_non_conflict_path(target, cfg)
    assert resolved != target
    assert resolved.name.startswith("statement")
    assert resolved.suffix == ".csv"


def test_archive_default_does_not_use_year_month(tmp_path: Path) -> None:
    cfg = ImportArchiveConfig()
    assert cfg.classify_by_year_month is False
    dest = resolve_archive_destination(
        tmp_path / "input",
        tmp_path / "input" / "a.csv",
        "imported",
        broker_name="富邦",
        trade_date="2026-11-29",
        config=cfg,
    )
    assert "2026-11" not in dest.parts
    assert "富邦" in dest.parts


def test_evaluate_batch_exit_code_masks_partial_and_move_failure() -> None:
    """CR-02：歸檔失敗或部分匯入失敗不得 Exit 0。"""
    assert (
        evaluate_batch_exit_code(
            cancelled=False,
            applied=[
                {
                    "trade_count": 1,
                    "error_count": 0,
                    "move_error": None,
                    "already_imported": False,
                }
            ],
            skipped=[],
        )
        == 0
    )
    assert (
        evaluate_batch_exit_code(
            cancelled=False,
            applied=[
                {
                    "trade_count": 1,
                    "error_count": 0,
                    "move_error": "archive_not_verified",
                    "already_imported": False,
                    "batch_id": "b1",
                }
            ],
            skipped=[],
        )
        == 1
    )
    assert (
        evaluate_batch_exit_code(
            cancelled=False,
            applied=[
                {
                    "trade_count": 2,
                    "error_count": 1,
                    "move_error": None,
                    "already_imported": False,
                }
            ],
            skipped=[],
        )
        == 1
    )
    assert (
        evaluate_batch_exit_code(
            cancelled=False,
            applied=[
                {
                    "trade_count": 1,
                    "error_count": 0,
                    "move_error": None,
                    "already_imported": False,
                }
            ],
            skipped=[{"reason": "ambiguous_profile"}],
        )
        == 1
    )
    assert evaluate_batch_exit_code(cancelled=True, applied=[], skipped=[]) == 0
    # CR-04：關閉自動歸檔不是失敗
    assert (
        evaluate_batch_exit_code(
            cancelled=False,
            applied=[
                {
                    "trade_count": 1,
                    "error_count": 0,
                    "move_error": None,
                    "move_status": MOVE_SKIPPED_BY_SETTING,
                }
            ],
            skipped=[],
        )
        == 0
    )


def test_mixed_broker_global_account_rejected() -> None:
    with pytest.raises(TradingReportError, match="混合券商"):
        assert_account_cli_safe_for_batch(
            batch_brokers={"富邦", "玉山"},
            cli_broker=None,
            cli_account="SHARED",
        )


def test_scoped_account_override_does_not_affect_other_brokers() -> None:
    settings = WorkflowUserSettings(
        default_accounts={"富邦": "acct-fubon", "玉山": "acct-esun"}
    )
    assert (
        resolve_account_for_broker(
            "富邦", settings, cli_broker="富邦", cli_account="OVERRIDE"
        )
        == "OVERRIDE"
    )
    assert (
        resolve_account_for_broker(
            "玉山", settings, cli_broker="富邦", cli_account="OVERRIDE"
        )
        == "acct-esun"
    )


def test_mixed_brokers_use_default_accounts_without_cli_account() -> None:
    settings = WorkflowUserSettings(
        default_accounts={"富邦": "acct-fubon", "永豐": "acct-sinopac"}
    )
    assert_account_cli_safe_for_batch(
        batch_brokers={"富邦", "永豐"},
        cli_broker=None,
        cli_account=None,
    )
    assert resolve_account_for_broker("富邦", settings) == "acct-fubon"
    assert resolve_account_for_broker("永豐", settings) == "acct-sinopac"
    assert resolve_account_for_broker("群益", settings) == "default"


def test_single_broker_global_account_allowed() -> None:
    assert_account_cli_safe_for_batch(
        batch_brokers={"富邦"},
        cli_broker=None,
        cli_account="ONLY",
    )
    settings = WorkflowUserSettings(default_accounts={"富邦": "acct-fubon"})
    assert resolve_account_for_broker("富邦", settings, cli_account="ONLY") == "ONLY"


def test_suggested_broker_for_known_profiles() -> None:
    assert suggested_broker_for_profile("fubon_csv_v1") == "富邦"
    assert suggested_broker_for_profile("esun_xlsx_v1") == "玉山"
    assert suggested_broker_for_profile("sinopac_xlsx_v1") == "永豐"
    assert suggested_broker_for_profile("statement_html_v1") == "群益"
    assert suggested_broker_for_profile("capital_csv_v1") == "群益"
    assert suggested_broker_for_profile("standard_trade_csv_v1") == "人工"
    assert suggested_broker_for_profile("unknown_profile") is None


def test_peek_standard_trade_broker_from_content(tmp_path: Path) -> None:
    import csv

    from backend.services.batch_workflow_service import (
        detect_profile_candidates,
        peek_standard_trade_broker_account,
    )
    from backend.services.export_service import STANDARD_TRADE_HEADERS

    path = tmp_path / "std.csv"
    row = {h: "" for h in STANDARD_TRADE_HEADERS}
    row.update(
        {
            "row_action": "ADD",
            "broker": "富邦",
            "account": "TEST_ONLY",
            "trade_date": "2024-01-15",
            "symbol": "0050",
            "side": "BUY",
            "trade_type": "CASH",
            "quantity": "100",
            "unit_price": "10",
            "gross_amount": "1000",
            "commission": "1",
            "tax": "0",
            "interest": "0",
            "currency": "TWD",
        }
    )
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(STANDARD_TRADE_HEADERS))
        w.writeheader()
        w.writerow(row)
    assert peek_standard_trade_broker_account(path) == ("富邦", "TEST_ONLY")
    det = detect_profile_candidates(path)
    assert det.selected_profile == "standard_trade_csv_v1"
    assert det.suggested_broker == "富邦"


def test_settings_roundtrip_private_path(tmp_path: Path, monkeypatch) -> None:
    from backend.services import batch_workflow_service as bws

    settings_path = tmp_path / "user_workflow_settings.json"
    monkeypatch.delenv("TRADING_WORKFLOW_SETTINGS_PATH", raising=False)
    monkeypatch.setattr(bws, "DEFAULT_SETTINGS_PATH", settings_path)
    saved = bws.WorkflowUserSettings(
        input_dir=str(tmp_path / "input"),
        output_dir=str(tmp_path / "output"),
        default_accounts={"富邦": "acct-fubon", "玉山": "acct-esun"},
    )
    bws.save_workflow_settings(saved)
    loaded = bws.load_workflow_settings()
    assert loaded.default_accounts["富邦"] == "acct-fubon"
    assert loaded.default_accounts["玉山"] == "acct-esun"
    assert json.loads(settings_path.read_text(encoding="utf-8"))["default_accounts"]["富邦"] == "acct-fubon"
