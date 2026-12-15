"""FR-13 Stage 6：報表錯誤訊息易讀性（呈現層；非正式 DB）。"""

from __future__ import annotations

import uuid
from decimal import Decimal
from pathlib import Path

from backend.db.models import Account, Broker, ImportBatch, RawRow, TradeRow
from backend.db.session import init_db, make_session_factory
from backend.domain.exceptions import TradingReportError
from backend.services.allocation_service import match_fifo_for_account
from backend.services.report_error_presentation import format_report_user_error


def test_s6_error_insufficient_prior_buys_menu_three_lines() -> None:
    """INSUFFICIENT_PRIOR_BUYS：選單三行；含實際日期／代碼；允許部分匯出提示。"""
    raw = TradingReportError(
        "存在適用於截止日 2024-12-31 的 blocking 例外（INSUFFICIENT_PRIOR_BUYS）；"
        "請處理後重新 match fifo，或使用 report annual --allow-partial 產生 DRAFT"
    )
    msg = format_report_user_error(raw, channel="menu", report_kind="stock")
    lines = msg.splitlines()
    assert len(lines) == 3
    assert lines[0] == "錯誤：截至 2024-12-31，買入紀錄不足，無法完整計算損益。"
    assert "8. FIFO 配對更新" in lines[1]
    assert "允許部分匯出" in lines[1]
    assert "report annual" not in msg
    assert "report stock" not in msg
    assert lines[2] == "錯誤代碼：INSUFFICIENT_PRIOR_BUYS"
    assert msg.count("\n\n") == 0


def test_s6_error_insufficient_prior_buys_cli_uses_command() -> None:
    """CLI 提示用 report stock --allow-partial，不用選單編號。"""
    raw = TradingReportError(
        "存在適用於截止日 2026-12-04 的 blocking 例外（INSUFFICIENT_PRIOR_BUYS）；"
        "請處理後重新 match fifo，或使用 report annual --allow-partial 產生 DRAFT"
    )
    msg = format_report_user_error(raw, channel="cli", report_kind="stock")
    lines = msg.splitlines()
    assert lines[0].startswith("錯誤：截至 2026-12-04，")
    assert "match fifo" in lines[1]
    assert "report stock --allow-partial" in lines[1]
    assert "8. FIFO" not in msg
    assert "允許部分匯出" not in msg
    assert lines[2] == "錯誤代碼：INSUFFICIENT_PRIOR_BUYS"


def test_s6_error_stale_run_no_allow_partial_hint() -> None:
    """過期 run：不得建議 Allow Partial。"""
    raw = TradingReportError(
        "AllocationRun 已過期（input_fingerprint 與目前 trades／opening lots 不一致）；"
        "請重新執行 match fifo（報表不會自動配對或回退舊 run）"
    )
    msg = format_report_user_error(raw, channel="menu", report_kind="stock")
    assert "允許部分匯出" not in msg
    assert "allow-partial" not in msg.lower()
    assert "8. FIFO 配對更新" in msg
    assert "後再匯出" in msg
    assert msg.startswith("錯誤：")
    assert len(msg.splitlines()) == 2


def test_s6_error_missing_run_no_allow_partial_hint() -> None:
    raw = TradingReportError(
        "缺少有效 AllocationRun（配對結果）；請先執行：uv run python -m backend.cli match fifo --account <帳戶>"
    )
    msg = format_report_user_error(raw, channel="cli", report_kind="stock")
    assert "allow-partial" not in msg.lower()
    assert "請執行 match fifo 後再匯出" in msg
    assert "缺少有效 FIFO 配對結果" in msg


def test_s6_menu_blocking_output_uses_readable_format(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    """選單實際 blocking 輸出為三行易讀格式。"""
    from backend import cli as cli_mod

    db_path = tmp_path / "uat" / "s6_err.db"
    db_path.parent.mkdir(parents=True)
    engine = init_db(db_path)
    Session = make_session_factory(engine)
    session = Session()
    try:
        broker = Broker(id=str(uuid.uuid4()), name="券商甲")
        session.add(broker)
        session.flush()
        account = Account(id=str(uuid.uuid4()), broker_id=broker.id, account_label="E")
        batch = ImportBatch(
            id=str(uuid.uuid4()),
            account_id=account.id,
            file_sha256=uuid.uuid4().hex + uuid.uuid4().hex[:32],
            filename="e.xls",
            profile_id="statement_html_v1",
            profile_version=1,
            status="completed",
        )
        session.add_all([account, batch])
        session.flush()
        raw = RawRow(
            id=str(uuid.uuid4()),
            batch_id=batch.id,
            sheet_name="",
            row_index=1,
            raw_json="{}",
            row_sha256=uuid.uuid4().hex + uuid.uuid4().hex[:32],
            parse_status="ok",
        )
        trade = TradeRow(
            id=str(uuid.uuid4()),
            raw_row_id=raw.id,
            account_id=account.id,
            symbol="2303",
            name="聯電",
            trade_date="2024-03-01",
            side="SELL",
            trade_type="CASH",
            currency="TWD",
            quantity=10,
            unit_price_txt="30",
            gross_amount_txt=str(Decimal(300)),
            commission_txt="2",
            tax_txt="1",
            interest_txt="0",
            raw_payload_json="{}",
        )
        session.add_all([raw, trade])
        session.commit()
        match_fifo_for_account(session, account.id)
        session.commit()
    finally:
        session.close()

    out = tmp_path / "out"
    answers = iter(
        ["1", "2303", "1", "1", "", "2024-12-31", "", "y", ""]
    )

    def _ask(prompt: str, *, input_func=None) -> bool:
        raw_ans = next(answers)
        return str(raw_ans).strip().lower() in {"y"}

    monkeypatch.setattr("builtins.input", lambda *_a, **_k: next(answers))
    monkeypatch.setattr(cli_mod, "ask_strict_yn", _ask)
    cli_mod._menu_stock_history_report(db_path, type("S", (), {"output_dir": str(out)})())
    captured = capsys.readouterr().out
    assert "錯誤：截至 2024-12-31，買入紀錄不足，無法完整計算損益。" in captured
    assert "8. FIFO 配對更新" in captured
    assert "允許部分匯出" in captured
    assert "錯誤代碼：INSUFFICIENT_PRIOR_BUYS" in captured
    assert "report annual" not in captured
    assert "存在適用於截止日" not in captured
