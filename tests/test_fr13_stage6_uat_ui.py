"""FR-13 Stage 6：Owner UAT CLI 呈現修正（選單對齊／模式提示／CR-N01）。

SOURCE: SYNTHETIC_CONTRACT — 僅 disposable／tmp；非正式 DB。
不變更完整／Allow Partial 業務契約，僅驗收呈現文案。
"""

from __future__ import annotations

import inspect
import uuid
from decimal import Decimal
from pathlib import Path

from backend.db.models import Account, Broker, ImportBatch, RawRow, TradeRow
from backend.db.session import init_db, make_session_factory
from backend.domain.exceptions import TradingReportError
from backend.services.allocation_service import match_fifo_for_account


def _seed_unmatched_sell(tmp_path: Path) -> Path:
    db_path = tmp_path / "uat" / "s6_ui.db"
    db_path.parent.mkdir(parents=True)
    engine = init_db(db_path)
    Session = make_session_factory(engine)
    session = Session()
    try:
        broker = Broker(id=str(uuid.uuid4()), name="券商甲")
        session.add(broker)
        session.flush()
        account = Account(id=str(uuid.uuid4()), broker_id=broker.id, account_label="S6")
        batch = ImportBatch(
            id=str(uuid.uuid4()),
            account_id=account.id,
            file_sha256=uuid.uuid4().hex + uuid.uuid4().hex[:32],
            filename="s6.xls",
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
    return db_path


def test_s6_main_menu_option_numbers_right_aligned_width_2() -> None:
    """FR-18：共用編號靠右對齊；單層選單定義於 catalog（能力不弱化）。"""
    from backend import cli as cli_mod
    from backend.cli import _menu_option_label
    from backend.cli_shell.menu_catalog import product_menu_titles
    from backend.cli_shell.menu_render import render_unified_main_menu_lines

    assert _menu_option_label(1, "批次匯入交易資料") == " 1. 批次匯入交易資料"
    assert _menu_option_label(9, "年度交易報表") == " 9. 年度交易報表"
    assert _menu_option_label(10, "個股全歷史報表") == "10. 個股全歷史報表"
    assert _menu_option_label(0, "返回產品選擇") == " 0. 返回產品選擇"

    titles = product_menu_titles(product="TW")
    assert titles[1] == "批次匯入交易資料"
    assert titles[5] == "FIFO 配對更新"
    assert titles[9] == "年度交易報表"
    assert titles[10] == "個股全歷史報表"
    assert titles[0] == "返回產品選擇"
    text = "\n".join(render_unified_main_menu_lines())
    assert " 1. 批次匯入交易資料" in text
    assert "10. 個股全歷史報表" in text
    tw = inspect.getsource(cli_mod._run_tw_workflow_menu)
    assert "run_product_main_menu" in tw
    # FR-14：產品選擇層仍存在；最外層 0＝離開
    root = inspect.getsource(cli_mod._run_workflow_menu)
    assert "台股" in root and "複委託" in root
    assert "離開程式" in root


def test_s6_stock_mode_prompts_clarify_fifo_not_settlement() -> None:
    """完整／Allow Partial 提示須說明 FIFO 有效性／阻擋例外，而非持股結清。"""
    from backend import cli as cli_mod

    src = inspect.getsource(cli_mod._menu_stock_history_report)
    assert "完整模式" in src
    assert "Allow Partial" in src
    assert "FIFO" in src
    assert "阻擋" in src or "blocking" in src.lower()
    # 明確排除「結清＝完整」誤解
    assert "結清" in src
    assert "不是" in src or "非指" in src or "≠" in src or "並非" in src


def test_s6_cr_n01_menu_error_rewrites_annual_hint(tmp_path: Path, monkeypatch, capsys) -> None:
    """CR-N01：個股選單 blocking 錯誤不得提示 report annual。"""
    from backend import cli as cli_mod

    db_path = _seed_unmatched_sell(tmp_path)
    out = tmp_path / "out"
    # 選股 2303 → per_stock → 完整模式 → as-of → 輸出 Enter → 確認 y → 應擋並印錯誤
    answers = iter(
        [
            "1",
            "2303",
            "1",
            "1",
            "",  # report version Enter＝legacy
            "2024-12-31",
            "",
            "y",
            "",  # Enter 返回
        ]
    )
    monkeypatch.setattr("builtins.input", lambda *_a, **_k: next(answers))

    def _ask(prompt: str, *, input_func=None) -> bool:
        raw = next(answers)
        return str(raw).strip().lower() in {"y"}

    monkeypatch.setattr(cli_mod, "ask_strict_yn", _ask)
    cli_mod._menu_stock_history_report(db_path, type("S", (), {"output_dir": str(out)})())
    captured = capsys.readouterr().out
    assert "錯誤：" in captured
    assert "report annual" not in captured
    assert "允許部分匯出" in captured or "report stock --allow-partial" in captured
    assert "錯誤代碼：INSUFFICIENT_PRIOR_BUYS" in captured
    assert not list(out.glob("*.xlsx"))


def test_s6_format_stock_cli_error_helper() -> None:
    """共用錯誤改寫：選單／CLI 皆不殘留 annual 指令。"""
    from backend.cli import _format_stock_cli_error

    raw = TradingReportError(
        "存在適用於截止日 2024-12-31 的 blocking 例外（INSUFFICIENT_PRIOR_BUYS）；"
        "請處理後重新 match fifo，或使用 report annual --allow-partial 產生 DRAFT"
    )
    msg = _format_stock_cli_error(raw)
    assert "report annual" not in msg
    assert "report stock --allow-partial" in msg
    assert "錯誤代碼：INSUFFICIENT_PRIOR_BUYS" in msg
