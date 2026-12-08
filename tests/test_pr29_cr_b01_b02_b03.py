"""PR #29 ChatGPT CR Remediation：B01／B02／B03。

SOURCE: SYNTHETIC_CONTRACT — tmp／合成；非正式 DB。
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from sqlalchemy import func, select

from backend.complex_brokerage import PROFILE_SINOPAC_CB_XLSX_V1
from backend.complex_brokerage.db.models import CbTradeRow
from backend.complex_brokerage.db.session import (
    create_cb_engine,
    make_cb_session_factory,
    upgrade_cb_db,
)
from backend.db.models import TradeRow
from backend.db.session import create_db_engine, init_db, make_session_factory
from backend.domain.exceptions import TradingReportError
from backend.services.batch_workflow_service import (
    WorkflowUserSettings,
    resolve_account_for_broker,
)
from backend.services.export_service import STANDARD_TRADE_HEADERS
from backend.services.standard_trade_csv import STANDARD_TRADE_PROFILE_ID
from tests.fr14_cb_fixtures import make_row, write_cb_xlsx


def _write_fubon(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "成交日期,交易類別,股票名稱,成交股數,成交單價,成交價金,手續費,交易稅,利息,淨收付金額,幣別\n"
        "2024/01/15,現股買進,測試(0050),1000,10,10000,1,0,0,-10001.00,TWD\n",
        encoding="utf-8-sig",
    )
    return path


def _write_std_csv(path: Path, *, broker: str = "富邦", account: str = "CONTENT_ACCT") -> Path:
    import csv

    path.parent.mkdir(parents=True, exist_ok=True)
    row = {h: "" for h in STANDARD_TRADE_HEADERS}
    row.update(
        {
            "row_action": "ADD",
            "broker": broker,
            "account": account,
            "trade_date": "2024-01-15",
            "symbol": "0050",
            "name": "元大台灣50",
            "side": "BUY",
            "trade_type": "CASH",
            "quantity": "1000",
            "unit_price": "10",
            "gross_amount": "10000",
            "commission": "1",
            "tax": "0",
            "interest": "0",
            "net_settlement": "-10001",
            "currency": "TWD",
        }
    )
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(STANDARD_TRADE_HEADERS))
        w.writeheader()
        w.writerow(row)
    return path


# --- CR-B01 ---


def test_b01_cb_apply_rejects_tw_profile_before_write(tmp_path: Path) -> None:
    from backend.complex_brokerage.services.import_service import apply_cb_import

    cb_db = tmp_path / "uat" / "complex_brokerage" / "cb.db"
    upgrade_cb_db(cb_db)
    tw = _write_fubon(tmp_path / "tw.csv")
    Session = make_cb_session_factory(create_cb_engine(cb_db))
    with Session() as session:
        with pytest.raises(TradingReportError, match="台股|不相容|Profile|複委託"):
            apply_cb_import(
                session,
                tw,
                "永豐複委託",
                "default",
                profile_id="fubon_csv_v1",
            )
        session.rollback()
        assert (session.scalar(select(func.count()).select_from(CbTradeRow)) or 0) == 0


def test_b01_cb_preview_rejects_non_cb_profile(tmp_path: Path) -> None:
    from backend.complex_brokerage.services.import_service import preview_cb_import

    tw = _write_fubon(tmp_path / "tw.csv")
    with pytest.raises(TradingReportError, match="台股|不相容|Profile|複委託"):
        preview_cb_import(tw, profile_id="fubon_csv_v1")


def test_b01_tw_apply_rejects_cb_profile_service(tmp_path: Path) -> None:
    from backend.services.import_service import apply_import

    db = tmp_path / "uat" / "tw.db"
    init_db(db)
    cb = write_cb_xlsx(tmp_path / "cb.xlsx", [make_row()])
    Session = make_session_factory(create_db_engine(db))
    with Session() as session:
        with pytest.raises(TradingReportError, match="複委託|不相容|台股"):
            apply_import(
                session,
                cb,
                "永豐",
                "default",
                PROFILE_SINOPAC_CB_XLSX_V1,
            )
        session.rollback()
        assert (session.scalar(select(func.count()).select_from(TradeRow)) or 0) == 0


def test_b01_cli_cb_apply_rejects_tw_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from backend.cli import main

    cb_db = tmp_path / "uat" / "complex_brokerage" / "cb.db"
    upgrade_cb_db(cb_db)
    tw = _write_fubon(tmp_path / "tw.csv")
    monkeypatch.setenv("COMPLEX_BROKERAGE_SOURCE_ARCHIVE_DIR", str(tmp_path / "cb_arch"))
    code = main(
        [
            "cb",
            "--cb-db",
            str(cb_db),
            "import",
            "apply",
            "--file",
            str(tw),
            "--broker",
            "永豐複委託",
            "--account",
            "default",
            "--profile",
            "fubon_csv_v1",
        ]
    )
    assert code != 0
    Session = make_cb_session_factory(create_cb_engine(cb_db))
    with Session() as session:
        assert (session.scalar(select(func.count()).select_from(CbTradeRow)) or 0) == 0


def test_b01_cli_tw_apply_rejects_cb_profile(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from backend.cli import main

    db = tmp_path / "uat" / "tw.db"
    init_db(db)
    cb = write_cb_xlsx(tmp_path / "cb.xlsx", [make_row()])
    monkeypatch.setenv("TRADING_SOURCE_ARCHIVE_DIR", str(tmp_path / "arch"))
    code = main(
        [
            "--db",
            str(db),
            "import",
            "apply",
            "--file",
            str(cb),
            "--broker",
            "永豐",
            "--account",
            "default",
            "--profile",
            PROFILE_SINOPAC_CB_XLSX_V1,
        ]
    )
    assert code != 0
    Session = make_session_factory(create_db_engine(db))
    with Session() as session:
        assert (session.scalar(select(func.count()).select_from(TradeRow)) or 0) == 0


# --- CR-B02 ---


def test_b02_standard_csv_content_account_before_fallback_default() -> None:
    settings = WorkflowUserSettings(default_accounts={})
    assert (
        resolve_account_for_broker(
            "富邦",
            settings,
            profile_id=STANDARD_TRADE_PROFILE_ID,
            content_account="CONTENT_ACCT",
        )
        == "CONTENT_ACCT"
    )


def test_b02_explicit_settings_override_content_account() -> None:
    settings = WorkflowUserSettings(default_accounts={"富邦": "SETTINGS_ACCT"})
    assert (
        resolve_account_for_broker(
            "富邦",
            settings,
            profile_id=STANDARD_TRADE_PROFILE_ID,
            content_account="CONTENT_ACCT",
        )
        == "SETTINGS_ACCT"
    )


def test_b02_scan_and_apply_use_content_account(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from backend.cli import _scan_rows, main

    input_dir = tmp_path / "input"
    _write_std_csv(input_dir / "std.csv", account="FROM_CONTENT")
    monkeypatch.setenv("TRADING_WORKFLOW_SETTINGS_PATH", str(tmp_path / "settings.json"))
    monkeypatch.setenv("TRADING_SOURCE_ARCHIVE_DIR", str(tmp_path / "arch"))
    rows = _scan_rows(input_dir, recursive=False)
    assert len(rows) == 1
    assert rows[0]["resolved_account"] == "FROM_CONTENT"

    db = tmp_path / "uat" / "tw.db"
    init_db(db)
    code = main(
        [
            "--db",
            str(db),
            "workflow",
            "apply-batch",
            "--input-dir",
            str(input_dir),
            "--yes",
        ]
    )
    assert code == 0
    Session = make_session_factory(create_db_engine(db))
    with Session() as session:
        from backend.db.models import Account

        labels = {a.account_label for a in session.scalars(select(Account)).all()}
        assert "FROM_CONTENT" in labels
        assert "default" not in labels or labels == {"FROM_CONTENT"}


# --- CR-B03 ---


def test_b03_human_preview_lists_skips_no_raw_json_full_reject(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    from backend.cli import main

    input_dir = tmp_path / "input"
    write_cb_xlsx(input_dir / "cb_only.xlsx", [make_row()])
    db = tmp_path / "uat" / "tw.db"
    init_db(db)
    monkeypatch.setenv("TRADING_SOURCE_ARCHIVE_DIR", str(tmp_path / "arch"))
    monkeypatch.setenv("TRADING_WORKFLOW_SETTINGS_PATH", str(tmp_path / "s.json"))
    code = main(
        [
            "--db",
            str(db),
            "workflow",
            "apply-batch",
            "--input-dir",
            str(input_dir),
            "--yes",
            "--human-summary",
        ]
    )
    assert code != 0
    out = capsys.readouterr().out
    assert "複委託" in out or "不相容" in out or "跳過" in out or "拒絕" in out
    assert "已選" in out or "可匯入" in out
    # 人機模式不得 dump skipped JSON 物件
    assert '"skipped"' not in out


def test_b03_human_partial_reject_lists_each_skip(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    from backend.cli import main

    input_dir = tmp_path / "input"
    _write_fubon(input_dir / "ok_fubon.csv")
    write_cb_xlsx(input_dir / "bad_cb.xlsx", [make_row()])
    db = tmp_path / "uat" / "tw.db"
    init_db(db)
    monkeypatch.setenv("TRADING_SOURCE_ARCHIVE_DIR", str(tmp_path / "arch"))
    monkeypatch.setenv("TRADING_WORKFLOW_SETTINGS_PATH", str(tmp_path / "s.json"))
    # confirm y via --yes
    code = main(
        [
            "--db",
            str(db),
            "workflow",
            "apply-batch",
            "--input-dir",
            str(input_dir),
            "--yes",
            "--human-summary",
        ]
    )
    out = capsys.readouterr().out
    assert "bad_cb" in out or "不相容" in out or "複委託" in out
    assert "可匯入" in out or "跳過" in out or "拒絕" in out
    assert '"skipped"' not in out
    Session = make_session_factory(create_db_engine(db))
    with Session() as session:
        n = session.scalar(select(func.count()).select_from(TradeRow)) or 0
        assert n >= 1  # fubon imported
    # CB file not moved
    assert (input_dir / "bad_cb.xlsx").exists()
    assert code != 0  # skipped present → exit 1


def test_b03_noninteractive_still_emits_json(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    from backend.cli import main

    input_dir = tmp_path / "input"
    write_cb_xlsx(input_dir / "cb.xlsx", [make_row()])
    db = tmp_path / "uat" / "tw.db"
    init_db(db)
    monkeypatch.setenv("TRADING_SOURCE_ARCHIVE_DIR", str(tmp_path / "arch"))
    code = main(
        [
            "--db",
            str(db),
            "workflow",
            "apply-batch",
            "--input-dir",
            str(input_dir),
            "--yes",
        ]
    )
    assert code != 0
    out = capsys.readouterr().out
    assert '"skipped"' in out
    json.loads(out[out.index("{") : out.rindex("}") + 1])


# --- E2E mixed ---


def test_e2e_mixed_select_preview_confirm_rename_no_cross_write(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    from backend.cli import main
    from backend.services.workflow_ux import apply_file_selection_command

    input_dir = tmp_path / "input"
    _write_fubon(input_dir / "tw_ok.csv")
    cb_path = write_cb_xlsx(input_dir / "cb_plain.xlsx", [make_row()])
    renamed = input_dir / "看起來像台股.xlsx"
    shutil.copy2(cb_path, renamed)
    _write_std_csv(input_dir / "std.csv", account="EXPLICIT_STD")

    # a selects all listed
    selected, _ = apply_file_selection_command("a", set(), total=4, auto_indices={0})
    assert selected == {0, 1, 2, 3}

    db = tmp_path / "uat" / "tw.db"
    init_db(db)
    monkeypatch.setenv("TRADING_SOURCE_ARCHIVE_DIR", str(tmp_path / "arch"))
    monkeypatch.setenv("TRADING_WORKFLOW_SETTINGS_PATH", str(tmp_path / "s.json"))
    code = main(
        [
            "--db",
            str(db),
            "workflow",
            "apply-batch",
            "--input-dir",
            str(input_dir),
            "--yes",
            "--human-summary",
        ]
    )
    out = capsys.readouterr().out
    assert "不相容" in out or "複委託" in out or "跳過" in out
    assert '"skipped"' not in out
    Session = make_session_factory(create_db_engine(db))
    with Session() as session:
        from backend.db.models import Account

        n = session.scalar(select(func.count()).select_from(TradeRow)) or 0
        assert n >= 1
        labels = {a.account_label for a in session.scalars(select(Account)).all()}
        assert "EXPLICIT_STD" in labels
    assert (input_dir / "cb_plain.xlsx").exists()
    assert renamed.exists()
    assert code != 0
