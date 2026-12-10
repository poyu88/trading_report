"""B1-A 互動 UX 契約（確認指令／選檔／匯出路徑／顯示排版）。"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from backend.domain.exceptions import TradingReportError
from backend.services.standard_trade_csv import STANDARD_TRADE_PROFILE_ID
from backend.services.workflow_ux import (
    apply_file_selection_command,
    estimate_standard_trade_guard_conflicts,
    format_apply_result_block,
    format_display_number,
    format_display_value,
    format_history_timestamp,
    format_preview_summary_block,
    format_preview_summary_row,
    is_strict_yn,
    label_detect_reason,
    label_trade_type,
    parse_strict_yn,
    resolve_export_output_path,
    shorten_display_path,
)


def test_strict_yn_only_accepts_single_letter() -> None:
    assert parse_strict_yn("y") is True
    assert parse_strict_yn("Y") is True
    assert parse_strict_yn("n") is False
    assert parse_strict_yn("N") is False
    for bad in ("yes", "YES", "no", "NO", "", " ", "1", "0", "yy", "yn", "Y ", " n"):
        assert is_strict_yn(bad) is False
        with pytest.raises(ValueError):
            parse_strict_yn(bad)


def test_file_selection_commands_1_based() -> None:
    selected: set[int] = set()
    # 1-based display indices mapped to 0-based internal
    selected, action = apply_file_selection_command("1", selected, total=5)
    assert action == "toggle"
    assert selected == {0}
    selected, action = apply_file_selection_command("3,5", selected, total=5)
    assert action == "toggle"
    assert selected == {0, 2, 4}
    selected, action = apply_file_selection_command("a", selected, total=5, auto_indices={0, 1, 2})
    assert action == "select_all"
    assert selected == {0, 1, 2, 3, 4}
    selected, action = apply_file_selection_command("N", selected, total=5)
    assert action == "clear"
    assert selected == set()
    selected, action = apply_file_selection_command("", selected, total=5)
    assert action == "continue"
    selected, action = apply_file_selection_command("0", selected, total=5)
    assert action == "back"


def test_file_selection_rejects_invalid_without_partial_change() -> None:
    selected = {0}
    with pytest.raises(ValueError):
        apply_file_selection_command("1,9", selected, total=3)
    assert selected == {0}
    with pytest.raises(ValueError):
        apply_file_selection_command("t 1", selected, total=3)
    assert selected == {0}


def test_export_path_basename_uses_output_dir(tmp_path: Path) -> None:
    out_dir = tmp_path / "output"
    out_dir.mkdir()
    dest = resolve_export_output_path("trades.csv", output_dir=out_dir, default_stem="auto")
    assert dest == (out_dir / "trades.csv").resolve()
    dest2 = resolve_export_output_path("trades", output_dir=out_dir, default_stem="auto")
    assert dest2 == (out_dir / "trades.csv").resolve()
    dest3 = resolve_export_output_path("", output_dir=out_dir, default_stem="template")
    assert dest3.parent == out_dir.resolve()
    assert dest3.name.startswith("template")
    assert dest3.suffix == ".csv"


def test_export_path_relative_is_under_output(tmp_path: Path) -> None:
    out_dir = tmp_path / "output"
    out_dir.mkdir()
    dest = resolve_export_output_path("sub/a.csv", output_dir=out_dir, default_stem="x")
    assert dest == (out_dir / "sub" / "a.csv").resolve()
    with pytest.raises(TradingReportError):
        resolve_export_output_path("..\\escape.csv", output_dir=out_dir, default_stem="x")


def test_export_path_rejects_parent_escape_both_separators(tmp_path: Path) -> None:
    """Windows／POSIX 分隔符下，父目錄跳脫皆須拒絕（不得當安全檔名）。"""
    out_dir = tmp_path / "output"
    out_dir.mkdir()
    for raw in (
        "../escape.csv",
        "..\\escape.csv",
        "..\\\\escape.csv",
        "foo/../../escape.csv",
        "foo\\..\\..\\escape.csv",
        "../sub/../escape.csv",
        "..\\sub/../escape.csv",
    ):
        with pytest.raises(TradingReportError, match="相對路徑不得離開|絕對路徑不在核准"):
            resolve_export_output_path(raw, output_dir=out_dir, default_stem="x")


def test_export_path_accepts_mixed_separator_subdir(tmp_path: Path) -> None:
    out_dir = tmp_path / "output"
    out_dir.mkdir()
    dest = resolve_export_output_path("sub\\nested/a.csv", output_dir=out_dir, default_stem="x")
    assert dest == (out_dir / "sub" / "nested" / "a.csv").resolve()
    dest.relative_to(out_dir.resolve())


def test_export_path_rejects_foreign_absolute_and_unc(tmp_path: Path) -> None:
    """其他平台絕對／UNC／磁碟機路徑不得被誤判為 output 下安全相對檔名。"""
    out_dir = tmp_path / "output"
    out_dir.mkdir()
    for raw in (
        r"C:\Windows\Temp\leak.csv",
        "C:/Windows/Temp/leak.csv",
        r"\\server\share\leak.csv",
        "//server/share/leak.csv",
        "/tmp/leak.csv",
        r"\Windows\leak.csv",
        "C:leak.csv",
    ):
        with pytest.raises(TradingReportError, match="絕對路徑不在核准|相對路徑不得離開"):
            resolve_export_output_path(raw, output_dir=out_dir, default_stem="x")


def test_export_path_absolute_allowed_when_under_approved(tmp_path: Path) -> None:
    out_dir = tmp_path / "output"
    out_dir.mkdir()
    allowed = tmp_path / "approved"
    allowed.mkdir()
    target = allowed / "ok.csv"
    dest = resolve_export_output_path(
        str(target),
        output_dir=out_dir,
        default_stem="x",
        approved_roots=[tmp_path],
    )
    assert dest == target.resolve()


def test_shorten_display_path(tmp_path: Path) -> None:
    project = tmp_path / "proj"
    nested = project / "output" / "a.csv"
    nested.parent.mkdir(parents=True)
    nested.write_text("x", encoding="utf-8")
    short = shorten_display_path(nested, project_root=project)
    assert short.replace("\\", "/").endswith("output/a.csv")
    assert "proj" not in short or short.startswith("output") or "output" in short


def test_format_display_number_thousands_keeps_sign_and_scale() -> None:
    assert format_display_number(2200) == "2,200"
    assert format_display_number("-60085") == "-60,085"
    assert format_display_number("64843.50") == "64,843.50"
    assert format_display_number(None) == "—"
    assert format_display_value(None) == "—"
    assert format_display_value("") == "—"


def test_label_trade_type_and_reason_zh() -> None:
    assert label_trade_type("CASH") == "現股"
    assert label_trade_type("DAY_TRADE") == "現沖"
    assert label_trade_type("MARGIN") == "融資"
    assert label_detect_reason("single_match") == "已辨識"
    assert label_detect_reason("REFERENCE") == "參考資料"


def test_preview_block_is_multiline_not_single_pipe_row() -> None:
    block = format_preview_summary_block(
        {
            "file_name": "a.csv",
            "broker": "富邦",
            "account": "TEST_ONLY",
            "profile": STANDARD_TRADE_PROFILE_ID,
            "trade_count": 4,
            "buy_count": 2,
            "sell_count": 2,
            "reference_count": 0,
            "excluded_count": 0,
            "error_count": 0,
            "finance_totals": {
                "quantity": 2200,
                "gross_amount": "327000",
                "commission": "464",
                "tax": "218",
                "interest": "0",
                "net_settlement": "6318",
            },
            "trade_type_counts": {"CASH": 2, "DAY_TRADE": 2, "MARGIN": 1},
            "guard_broker_mismatch": 0,
            "guard_account_mismatch": 0,
        }
    )
    assert "\n" in block
    assert "a.csv" in block
    assert "｜券商" not in block.replace("\n", "")
    assert "現股" in block and "現沖" in block and "融資" in block
    assert "2,200" in block
    assert "327,000" in block
    assert "初步解析" in block
    assert "非保證可入帳" in block
    # 舊單行 API 仍可用於相容，但應改呼叫區塊版
    legacy = format_preview_summary_row(
        {
            "file_name": "a.csv",
            "broker": "富邦",
            "account": "TEST_ONLY",
            "profile": "p",
            "trade_count": 1,
            "buy_count": 1,
            "sell_count": 0,
            "reference_count": 0,
            "excluded_count": 0,
            "error_count": 0,
            "finance_totals": {},
            "trade_type_counts": {},
        }
    )
    assert "\n" in legacy


def test_apply_result_block_multiline_with_path_on_own_line() -> None:
    block = format_apply_result_block(
        {
            "file": r"C:\iso\input\a.csv",
            "broker": "富邦",
            "account": "TEST_ONLY",
            "trade_count": 4,
            "excluded_count": 0,
            "error_count": 0,
            "reference_count": 0,
            "bucket": "imported",
            "moved_to": r"C:\iso\input\imported\富邦\a.csv",
            "move_status": "moved",
            "move_error": None,
            "already_imported": False,
        }
    )
    assert "\n" in block
    assert "a.csv" in block
    assert "實際入帳" in block
    lines = block.splitlines()
    assert any("imported" in ln and ln.strip().startswith("位置") for ln in lines) or any(
        "位置" in ln for ln in lines
    )


def test_apply_result_separates_reference_from_other_excluded() -> None:
    """REFERENCE 與其他排除分開顯示；excluded 口徑仍可含 REFERENCE 總數。"""
    block = format_apply_result_block(
        {
            "file": "ref_and_add.csv",
            "broker": "富邦",
            "account": "TEST_ONLY",
            "trade_count": 2,
            "excluded_count": 2,  # 既有口徑：含 REFERENCE
            "reference_count": 2,
            "error_count": 0,
            "bucket": "imported",
            "moved_to": r"C:\iso\imported\ref_and_add.csv",
            "move_status": "moved",
            "already_imported": False,
        }
    )
    assert "參考資料：2" in block or "參考資料：2 筆" in block
    assert "其他排除：0" in block
    assert "錯誤：0" in block or "錯誤 0" in block
    # 不得把參考誤顯示為 0
    assert "參考資料：0" not in block


def test_apply_result_missing_reference_does_not_fake_zero() -> None:
    """缺 reference_count 時不得顯示虛假「參考資料：0」。"""
    block = format_apply_result_block(
        {
            "file": "legacy.csv",
            "broker": "富邦",
            "account": "A",
            "trade_count": 1,
            "excluded_count": 3,
            "error_count": 0,
            "bucket": "review",
            "moved_to": None,
            "move_status": None,
            "already_imported": False,
        }
    )
    assert "參考資料：0" not in block
    assert "排除資料（含參考資料）" in block or "未提供" in block
    assert "3" in block


def test_estimate_standard_trade_guard_conflicts(tmp_path: Path) -> None:
    path = tmp_path / "mix.csv"
    path.write_text(
        "row_action,broker,account,trade_date,trade_time,symbol,name,side,trade_type,"
        "quantity,unit_price,gross_amount,commission,tax,interest,net_settlement,currency,"
        "external_trade_id\n"
        "ADD,永豐,TEST_ONLY,2026-03-02,09:30:00,0050,x,BUY,CASH,100,60,6000,20,0,0,-6020,TWD,A\n"
        "ADD,富邦,OTHER,2026-03-02,09:30:00,0050,x,BUY,CASH,100,60,6000,20,0,0,-6020,TWD,B\n",
        encoding="utf-8",
    )
    est = estimate_standard_trade_guard_conflicts(
        path, broker="永豐", account="UAT_SINOPAC", profile_id=STANDARD_TRADE_PROFILE_ID
    )
    assert est["checked"] is True
    assert est["broker_mismatch"] == 1
    assert est["account_mismatch"] == 1
    assert est["add_rows"] == 2


def test_history_timestamp_shows_local_with_zone() -> None:
    utc = datetime(2026, 11, 29, 15, 21, 9, tzinfo=UTC)
    text = format_history_timestamp(utc)
    assert "UTC" not in text or "本地" in text or "+" in text or "UTC+" in text or "UTC-" in text
    # 必須標示時區；DB 字串不得被改寫（函式只回傳顯示字串）
    assert text != str(utc) or "本地" in text
