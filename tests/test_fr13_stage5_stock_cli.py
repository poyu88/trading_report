"""FR-13 Stage 5：個股 CLI／選單契約測（SH-38～45）。

SOURCE: SYNTHETIC_CONTRACT — 僅 disposable／tmp DB；非正式 DB。
"""

from __future__ import annotations

import hashlib
import inspect
import uuid
from decimal import Decimal
from pathlib import Path

import pytest
from openpyxl import load_workbook
from sqlalchemy import func, select

from backend.db.models import (
    Account,
    AllocationRun,
    Broker,
    FifoAllocation,
    ImportBatch,
    OpeningLotRow,
    RawRow,
    ReconciliationIssueRow,
    ReportRun,
    StockMaster,
    TradeRow,
)
from backend.db.session import init_db, make_session_factory
from backend.domain.exceptions import TradingReportError
from backend.services.allocation_service import match_fifo_for_account


def _seed_account(session, *, label: str, broker_name: str) -> tuple[Account, str]:
    broker = session.scalar(select(Broker).where(Broker.name == broker_name))
    if broker is None:
        broker = Broker(id=str(uuid.uuid4()), name=broker_name)
        session.add(broker)
        session.flush()
    account = Account(id=str(uuid.uuid4()), broker_id=broker.id, account_label=label)
    batch = ImportBatch(
        id=str(uuid.uuid4()),
        account_id=account.id,
        file_sha256=uuid.uuid4().hex + uuid.uuid4().hex[:32],
        filename="fr13_s5.xls",
        profile_id="statement_html_v1",
        profile_version=1,
        status="completed",
    )
    session.add_all([account, batch])
    session.flush()
    return account, batch.id


def _add_trade(
    session,
    *,
    account: Account,
    batch_id: str,
    row_index: int,
    side: str,
    qty: int,
    price: str,
    day: str,
    symbol: str = "2330",
    commission: str = "20",
    tax: str = "0",
    currency: str = "TWD",
    name: str = "台積電",
) -> TradeRow:
    raw = RawRow(
        id=str(uuid.uuid4()),
        batch_id=batch_id,
        sheet_name="",
        row_index=row_index,
        raw_json="{}",
        row_sha256=uuid.uuid4().hex + uuid.uuid4().hex[:32],
        parse_status="ok",
    )
    trade = TradeRow(
        id=str(uuid.uuid4()),
        raw_row_id=raw.id,
        account_id=account.id,
        symbol=symbol,
        name=name,
        trade_date=day,
        side=side,
        trade_type="CASH",
        currency=currency,
        quantity=qty,
        unit_price_txt=price,
        gross_amount_txt=str(Decimal(price) * qty),
        commission_txt=commission,
        tax_txt=tax if side == "SELL" else "0",
        interest_txt="0",
        raw_payload_json="{}",
    )
    session.add_all([raw, trade])
    session.flush()
    return trade


def _counts(session) -> dict[str, int]:
    return {
        "trades": session.scalar(select(func.count()).select_from(TradeRow)) or 0,
        "runs": session.scalar(select(func.count()).select_from(AllocationRun)) or 0,
        "allocs": session.scalar(select(func.count()).select_from(FifoAllocation)) or 0,
        "issues": session.scalar(select(func.count()).select_from(ReconciliationIssueRow)) or 0,
        "lots": session.scalar(select(func.count()).select_from(OpeningLotRow)) or 0,
        "reports": session.scalar(select(func.count()).select_from(ReportRun)) or 0,
        "masters": session.scalar(select(func.count()).select_from(StockMaster)) or 0,
    }


def _content_digest(session) -> str:
    parts = [
        repr(
            session.execute(
                select(
                    TradeRow.id,
                    TradeRow.symbol,
                    TradeRow.quantity,
                    TradeRow.unit_price_txt,
                ).order_by(TradeRow.id)
            ).all()
        ),
        repr(
            session.execute(
                select(
                    AllocationRun.id,
                    AllocationRun.input_fingerprint,
                    AllocationRun.status,
                ).order_by(AllocationRun.id)
            ).all()
        ),
        repr(
            session.execute(
                select(
                    FifoAllocation.id,
                    FifoAllocation.allocated_quantity,
                ).order_by(FifoAllocation.id)
            ).all()
        ),
    ]
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()


def _prepare_db(tmp_path: Path) -> Path:
    db_path = tmp_path / "uat" / "fr13_stage5.db"
    db_path.parent.mkdir(parents=True)
    engine = init_db(db_path)
    Session = make_session_factory(engine)
    session = Session()
    try:
        account, batch_id = _seed_account(session, label="S5A", broker_name="券商甲")
        _add_trade(
            session,
            account=account,
            batch_id=batch_id,
            row_index=1,
            side="BUY",
            qty=1000,
            price="100",
            day="2023-06-01",
            commission="20",
            symbol="2330",
            name="台積電",
        )
        _add_trade(
            session,
            account=account,
            batch_id=batch_id,
            row_index=2,
            side="SELL",
            qty=400,
            price="120",
            day="2023-12-15",
            commission="18",
            tax="36",
            symbol="2330",
            name="台積電",
        )
        _add_trade(
            session,
            account=account,
            batch_id=batch_id,
            row_index=3,
            side="BUY",
            qty=100,
            price="10",
            day="2024-01-01",
            commission="5",
            symbol="0050",
            name="元大台灣50",
        )
        # 同名不同代號 → 名稱歧義
        _add_trade(
            session,
            account=account,
            batch_id=batch_id,
            row_index=4,
            side="BUY",
            qty=50,
            price="20",
            day="2024-02-01",
            commission="3",
            symbol="1101",
            name="測試同名股",
        )
        _add_trade(
            session,
            account=account,
            batch_id=batch_id,
            row_index=5,
            side="BUY",
            qty=60,
            price="21",
            day="2024-02-02",
            commission="3",
            symbol="1102",
            name="測試同名股",
        )
        session.add(StockMaster(stock_id="2330", stock_name="台積電", industry=None))
        session.commit()
        match_fifo_for_account(session, account.id)
        session.commit()
    finally:
        session.close()
    return db_path


def test_stage5_cli_service_module_importable_for_red_baseline() -> None:
    """收集期應能找到 Stage 5 CLI 編排模組（RED：缺模組則失敗）。"""
    import backend.services.stock_report_cli_service as mod

    assert hasattr(mod, "resolve_stock_cli_symbols")
    assert hasattr(mod, "validate_stock_cli_selection_flags")


def test_sh38_cli_symbol_single_and_multi_leading_zero(tmp_path: Path) -> None:
    """SH-38：report stock --symbol 單／多股；0050 前導零保留。"""
    from backend.cli import main

    db_path = _prepare_db(tmp_path)
    out = tmp_path / "out_symbols"
    code = main(
        [
            "--db",
            str(db_path),
            "report",
            "stock",
            "--symbol",
            "0050",
            "--symbol",
            "2330",
            "--as-of",
            "2024-12-31",
            "--output-dir",
            str(out),
        ]
    )
    assert code == 0
    files = sorted(out.glob("*.xlsx"))
    assert len(files) == 2
    names = " ".join(p.name for p in files)
    assert "0050" in names
    assert "2330" in names
    # 代號欄文字保留前導零
    wb = load_workbook(next(p for p in files if "0050" in p.name))
    sheet = wb["原始交易"] if "原始交易" in wb.sheetnames else wb[wb.sheetnames[0]]
    # 至少某格含 0050 文字
    found = False
    for row in sheet.iter_rows(min_row=1, max_row=min(sheet.max_row or 1, 30), max_col=5):
        for cell in row:
            if cell.value == "0050" or (
                isinstance(cell.value, str) and cell.value.startswith("0050")
            ):
                found = True
                break
        if found:
            break
    assert found


def test_sh39_cli_name_unique_ambiguous_empty(tmp_path: Path, capsys) -> None:
    """SH-39：--name 唯一命中／歧義拒絕／無命中錯誤。"""
    from backend.cli import main

    db_path = _prepare_db(tmp_path)
    out_ok = tmp_path / "out_name_ok"
    code_ok = main(
        [
            "--db",
            str(db_path),
            "report",
            "stock",
            "--name",
            "台積",
            "--as-of",
            "2024-12-31",
            "--output-dir",
            str(out_ok),
        ]
    )
    assert code_ok == 0
    assert list(out_ok.glob("*.xlsx"))

    out_amb = tmp_path / "out_name_amb"
    code_amb = main(
        [
            "--db",
            str(db_path),
            "report",
            "stock",
            "--name",
            "測試同名股",
            "--output-dir",
            str(out_amb),
        ]
    )
    assert code_amb != 0
    err_amb = capsys.readouterr().err
    assert "1101" in err_amb and "1102" in err_amb
    assert not list(out_amb.glob("*.xlsx"))

    out_empty = tmp_path / "out_name_empty"
    code_empty = main(
        [
            "--db",
            str(db_path),
            "report",
            "stock",
            "--name",
            "查無此股XYZ",
            "--output-dir",
            str(out_empty),
        ]
    )
    assert code_empty != 0
    err_empty = capsys.readouterr().err
    assert "查無" in err_empty or "無命中" in err_empty or "找不到" in err_empty


def test_sh40_cli_all_symbols(tmp_path: Path) -> None:
    """SH-40：--all-symbols 匯出全部有交易代號。"""
    from backend.cli import main

    db_path = _prepare_db(tmp_path)
    out = tmp_path / "out_all"
    code = main(
        [
            "--db",
            str(db_path),
            "report",
            "stock",
            "--all-symbols",
            "--as-of",
            "2024-12-31",
            "--output-dir",
            str(out),
        ]
    )
    assert code == 0
    files = list(out.glob("*.xlsx"))
    assert len(files) >= 4  # 2330／0050／1101／1102


def test_sh41_cli_layout_default_and_merged(tmp_path: Path) -> None:
    """SH-41：預設 per_stock；--layout merged 合併一本。"""
    from backend.cli import main

    db_path = _prepare_db(tmp_path)
    out_default = tmp_path / "out_default"
    code1 = main(
        [
            "--db",
            str(db_path),
            "report",
            "stock",
            "--symbol",
            "2330",
            "--symbol",
            "0050",
            "--as-of",
            "2024-12-31",
            "--output-dir",
            str(out_default),
        ]
    )
    assert code1 == 0
    assert len(list(out_default.glob("*.xlsx"))) == 2

    out_merged = tmp_path / "out_merged"
    code2 = main(
        [
            "--db",
            str(db_path),
            "report",
            "stock",
            "--symbol",
            "2330",
            "--symbol",
            "0050",
            "--layout",
            "merged",
            "--as-of",
            "2024-12-31",
            "--output-dir",
            str(out_merged),
        ]
    )
    assert code2 == 0
    files = list(out_merged.glob("*.xlsx"))
    assert len(files) == 1
    wb = load_workbook(files[0])
    assert "彙總摘要" in wb.sheetnames or any("摘要" in n for n in wb.sheetnames)


def test_sh42_cli_allow_partial_draft(tmp_path: Path) -> None:
    """SH-42：--allow-partial 產 DRAFT；完整模式 blocking 仍擋。"""
    from backend.cli import main

    db_path = tmp_path / "uat" / "fr13_s5_partial.db"
    db_path.parent.mkdir(parents=True)
    engine = init_db(db_path)
    Session = make_session_factory(engine)
    session = Session()
    try:
        account, batch_id = _seed_account(session, label="S5P", broker_name="券商乙")
        # 無買進的賣出 → INSUFFICIENT_PRIOR_BUYS blocking
        _add_trade(
            session,
            account=account,
            batch_id=batch_id,
            row_index=1,
            side="SELL",
            qty=100,
            price="50",
            day="2024-03-01",
            tax="5",
            symbol="2303",
            name="聯電",
        )
        session.commit()
        match_fifo_for_account(session, account.id)
        session.commit()
    finally:
        session.close()

    out_full = tmp_path / "out_full_block"
    code_full = main(
        [
            "--db",
            str(db_path),
            "report",
            "stock",
            "--symbol",
            "2303",
            "--as-of",
            "2024-12-31",
            "--output-dir",
            str(out_full),
        ]
    )
    assert code_full != 0
    assert not list(out_full.glob("*.xlsx"))

    out_partial = tmp_path / "out_partial"
    code_partial = main(
        [
            "--db",
            str(db_path),
            "report",
            "stock",
            "--symbol",
            "2303",
            "--allow-partial",
            "--as-of",
            "2024-12-31",
            "--output-dir",
            str(out_partial),
        ]
    )
    assert code_partial == 0
    files = list(out_partial.glob("*.xlsx"))
    assert files
    assert any("DRAFT" in p.name.upper() for p in files)


def test_sh43_menu_option_10_and_cancel_paths() -> None:
    """SH-43／FR-18：個股報表為共通編號 10；能力與取消路徑仍在。"""
    from backend import cli as cli_mod
    from backend.cli_shell.menu_catalog import product_menu_titles

    src = inspect.getsource(cli_mod._run_tw_workflow_menu)
    assert "run_product_main_menu" in src
    titles = product_menu_titles(product="TW")
    assert titles[10] == "個股全歷史報表"
    assert "年度" in titles[9]
    assert titles[5] == "FIFO 配對更新"
    assert titles[0] == "返回產品選擇"
    root = inspect.getsource(cli_mod._run_workflow_menu)
    assert "離開程式" in root
    menu_fn = getattr(cli_mod, "_menu_stock_history_report", None)
    assert callable(menu_fn)
    menu_src = inspect.getsource(menu_fn)
    assert "返回" in menu_src or "取消" in menu_src
    assert "export_stock_report_xlsx" in menu_src or "stock_report" in menu_src


def test_sh43_menu_cancel_and_invalid_input(tmp_path: Path, monkeypatch, capsys) -> None:
    """SH-43：選單取消／錯誤輸入不匯出。"""
    from backend import cli as cli_mod

    db_path = _prepare_db(tmp_path)
    # 選股方式選 0 → 立即返回
    answers = iter(["0"])
    monkeypatch.setattr("builtins.input", lambda *_a, **_k: next(answers))
    cli_mod._menu_stock_history_report(db_path, type("S", (), {"output_dir": str(tmp_path / "unused")})())
    assert not list((tmp_path / "unused").glob("*.xlsx")) if (tmp_path / "unused").exists() else True

    # 無效選股選項後再 0
    answers2 = iter(["9", "0"])
    monkeypatch.setattr("builtins.input", lambda *_a, **_k: next(answers2))
    cli_mod._menu_stock_history_report(
        db_path, type("S", (), {"output_dir": str(tmp_path / "unused2")})()
    )
    captured = capsys.readouterr().out
    assert "無效" in captured or "請輸入" in captured


def test_sh44_cli_rejects_formal_trading_db_name(tmp_path: Path) -> None:
    """SH-44：正式 trading.db 路徑名稱拒絕。"""
    from backend.cli import main

    bad = tmp_path / "trading.db"
    init_db(bad)
    out = tmp_path / "out_bad"
    code = main(
        [
            "--db",
            str(bad),
            "report",
            "stock",
            "--symbol",
            "2330",
            "--output-dir",
            str(out),
        ]
    )
    assert code == 1


def test_sh45_cli_zero_write_no_fifo_and_existing_cli_intact(tmp_path: Path) -> None:
    """SH-45：CLI 零寫入／不呼叫 FIFO；既有 annual／detail 仍存在。"""
    from backend import cli as cli_mod
    from backend.cli import main
    from backend.db.session import create_db_engine

    db_path = _prepare_db(tmp_path)
    engine = create_db_engine(db_path)
    Session = make_session_factory(engine)
    session = Session()
    try:
        before = _counts(session)
        digest = _content_digest(session)
    finally:
        session.close()

    out = tmp_path / "out_zw"
    code = main(
        [
            "--db",
            str(db_path),
            "report",
            "stock",
            "--symbol",
            "2330",
            "--as-of",
            "2024-12-31",
            "--output-dir",
            str(out),
        ]
    )
    assert code == 0

    session2 = Session()
    try:
        assert _counts(session2) == before
        assert _content_digest(session2) == digest
    finally:
        session2.close()

    # 靜態：CLI stock 路徑不得直接呼叫 FIFO 引擎
    stock_src = inspect.getsource(cli_mod._cmd_report_stock)
    assert "run_fifo(" not in stock_src
    assert "match_fifo_for_account" not in stock_src
    assert "export_stock_report_xlsx" in stock_src

    # 既有 report 子命令仍在；並新增 stock
    parser_src = inspect.getsource(cli_mod._build_parser)
    assert 'add_parser("annual"' in parser_src
    assert 'add_parser("detail"' in parser_src
    assert '"stock"' in parser_src and "個股" in parser_src

    # 選股互斥服務契約
    from backend.services.stock_report_cli_service import validate_stock_cli_selection_flags

    with pytest.raises(TradingReportError):
        validate_stock_cli_selection_flags(symbols=["2330"], name="台積", all_symbols=False)
    with pytest.raises(TradingReportError):
        validate_stock_cli_selection_flags(symbols=None, name=None, all_symbols=False)
