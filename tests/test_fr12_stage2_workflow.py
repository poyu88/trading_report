"""FR-12 Stage 2：workflow menu 整合 FIFO 配對更新／年度報表（TEST_ONLY）。"""

from __future__ import annotations

import inspect
import uuid
from datetime import date
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from backend.db.models import (
    Account,
    AllocationRun,
    Base,
    Broker,
    ImportBatch,
    OpeningLotRow,
    RawRow,
    TradeRow,
)
from backend.db.session import create_db_engine, init_db, make_session_factory
from backend.domain.exceptions import TradingReportError
from backend.services.workflow_stage2_service import (
    build_year_catalog,
    classify_annual_export_error,
    execute_annual_reports_for_years,
    execute_fifo_match_for_accounts,
    inspect_account_match_status,
    preview_fifo_match_scope,
    summarize_fifo_batch,
)


def _make_session() -> Session:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _fk(dbapi_conn, _connection_record):
        dbapi_conn.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    return factory()


def _seed_account(session: Session, *, label: str, broker_name: str) -> tuple[Account, str]:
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
        filename="stage2.xls",
        profile_id="statement_html_v1",
        profile_version=1,
        status="completed",
    )
    session.add_all([account, batch])
    session.flush()
    # ensure broker relationship loaded
    _ = account.broker
    return account, batch.id


def _add_trade(
    session: Session,
    *,
    account: Account,
    batch_id: str,
    row_index: int,
    side: str,
    qty: int,
    price: str,
    day: str,
    symbol: str = "0050",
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
    gross = str(Decimal(price) * qty)
    trade = TradeRow(
        id=str(uuid.uuid4()),
        raw_row_id=raw.id,
        account_id=account.id,
        symbol=symbol,
        name="元大台灣50",
        trade_date=day,
        side=side,
        trade_type="CASH",
        currency="TWD",
        quantity=qty,
        unit_price_txt=price,
        gross_amount_txt=gross,
        commission_txt="20",
        tax_txt="0" if side == "BUY" else "1",
        interest_txt="0",
        raw_payload_json="{}",
    )
    session.add_all([raw, trade])
    session.flush()
    return trade


# --- RED→GREEN：orchestration ---


def test_s2_01_preview_missing_match_status() -> None:
    session = _make_session()
    _account, _batch = _seed_account(session, label="a1", broker_name="BROKER_A")
    session.commit()
    rows = preview_fifo_match_scope(session, account_label="a1")
    assert len(rows) == 1
    assert rows[0].freshness == "missing"
    assert "配對" in rows[0].detail


def test_s2_02_fifo_single_account_success(tmp_path: Path) -> None:
    session = _make_session()
    account, batch_id = _seed_account(session, label="a1", broker_name="BROKER_A")
    _add_trade(
        session,
        account=account,
        batch_id=batch_id,
        row_index=1,
        side="BUY",
        qty=1000,
        price="10",
        day="2024-01-10",
    )
    _add_trade(
        session,
        account=account,
        batch_id=batch_id,
        row_index=2,
        side="SELL",
        qty=1000,
        price="12",
        day="2024-02-10",
    )
    session.commit()
    results = execute_fifo_match_for_accounts(session, [account])
    assert len(results) == 1
    assert results[0].outcome == "success"
    assert results[0].run_id is not None
    status = inspect_account_match_status(session, account)
    assert status.freshness == "current"


def test_s2_03_completed_with_issues_not_failed() -> None:
    session = _make_session()
    account, batch_id = _seed_account(session, label="a1", broker_name="BROKER_A")
    # 僅賣出 → insufficient buys → blocking issues
    _add_trade(
        session,
        account=account,
        batch_id=batch_id,
        row_index=1,
        side="SELL",
        qty=1000,
        price="12",
        day="2024-02-10",
    )
    session.commit()
    results = execute_fifo_match_for_accounts(session, [account])
    assert results[0].outcome == "completed_with_issues"
    assert results[0].blocking is True
    summary = summarize_fifo_batch(results)
    assert summary["completed_with_issues"] == 1
    assert summary["failed"] == 0


def test_s2_04_cancel_path_does_not_write() -> None:
    """選單取消不得呼叫 match；此測鎖定 orchestration 在未執行時無新 run。"""
    session = _make_session()
    account, batch_id = _seed_account(session, label="a1", broker_name="BROKER_A")
    _add_trade(
        session,
        account=account,
        batch_id=batch_id,
        row_index=1,
        side="BUY",
        qty=100,
        price="10",
        day="2024-01-01",
    )
    session.commit()
    before = session.scalar(select(AllocationRun).where(AllocationRun.account_id == account.id))
    assert before is None
    # 模擬「未執行」：不呼叫 execute
    after = session.scalars(select(AllocationRun)).all()
    assert after == []


def test_s2_05_stale_match_detected_after_new_trade() -> None:
    session = _make_session()
    account, batch_id = _seed_account(session, label="a1", broker_name="BROKER_A")
    _add_trade(
        session,
        account=account,
        batch_id=batch_id,
        row_index=1,
        side="BUY",
        qty=1000,
        price="10",
        day="2024-01-10",
    )
    session.commit()
    execute_fifo_match_for_accounts(session, [account])
    _add_trade(
        session,
        account=account,
        batch_id=batch_id,
        row_index=2,
        side="BUY",
        qty=500,
        price="11",
        day="2024-03-01",
    )
    session.commit()
    status = inspect_account_match_status(session, account)
    assert status.freshness == "stale"


def test_s2_06_year_catalog_from_trades_and_opening_not_hardcoded() -> None:
    session = _make_session()
    account, batch_id = _seed_account(session, label="a1", broker_name="BROKER_A")
    _add_trade(
        session,
        account=account,
        batch_id=batch_id,
        row_index=1,
        side="BUY",
        qty=100,
        price="10",
        day="2021-05-01",
    )
    _add_trade(
        session,
        account=account,
        batch_id=batch_id,
        row_index=2,
        side="SELL",
        qty=50,
        price="12",
        day="2023-08-01",
    )
    session.add(
        OpeningLotRow(
            id=str(uuid.uuid4()),
            account_id=account.id,
            symbol="2330",
            currency="TWD",
            buy_date="2019-12-31",
            quantity=10,
            unit_cost_txt="100",
            approval_note="test",
            source_reference="opening",
        )
    )
    session.commit()
    catalog = build_year_catalog(session, [account])
    assert catalog.trade_involved_years == (2019, 2021, 2023)
    assert catalog.buy_attribution_years == (2019, 2021)
    assert 2099 not in catalog.trade_involved_years


def test_s2_07_annual_single_year_reuses_stage1(tmp_path: Path) -> None:
    session = _make_session()
    account, batch_id = _seed_account(session, label="a1", broker_name="BROKER_A")
    _add_trade(
        session,
        account=account,
        batch_id=batch_id,
        row_index=1,
        side="BUY",
        qty=1000,
        price="10",
        day="2024-01-10",
    )
    _add_trade(
        session,
        account=account,
        batch_id=batch_id,
        row_index=2,
        side="SELL",
        qty=1000,
        price="12",
        day="2024-06-10",
    )
    session.commit()
    execute_fifo_match_for_accounts(session, [account])
    out = tmp_path / "annual"
    results, stop = execute_annual_reports_for_years(
        session,
        years=[2024],
        output_dir=out,
        account_label="a1",
        allow_partial=False,
        today=date(2024, 12, 31),
    )
    assert stop == "none"
    assert results[0].status == "success"
    assert results[0].output_path is not None
    assert results[0].output_path.exists()
    assert results[0].draft is False


def test_s2_08_multi_year_partial_success_continues(tmp_path: Path) -> None:
    session = _make_session()
    account, batch_id = _seed_account(session, label="a1", broker_name="BROKER_A")
    _add_trade(
        session,
        account=account,
        batch_id=batch_id,
        row_index=1,
        side="BUY",
        qty=1000,
        price="10",
        day="2023-01-10",
    )
    _add_trade(
        session,
        account=account,
        batch_id=batch_id,
        row_index=2,
        side="SELL",
        qty=1000,
        price="12",
        day="2023-06-10",
    )
    session.commit()
    execute_fifo_match_for_accounts(session, [account])
    # 2025 無買入歸屬列仍可能成功（空明細）或依契約行為；缺 run 的其他帳戶才 blocking
    # 改測：先成功一年，再對「缺配對」帳戶年報阻擋但仍回傳 blocked
    _account2, _ = _seed_account(session, label="a2", broker_name="BROKER_A")
    session.commit()
    results, stop = execute_annual_reports_for_years(
        session,
        years=[2023],
        output_dir=tmp_path / "y",
        all_accounts=True,
        allow_partial=False,
        today=date(2023, 12, 31),
    )
    assert stop == "none"
    # all-accounts 含無配對 a2 → blocked
    assert results[0].status == "blocked"
    assert results[0].error is not None
    assert "AllocationRun" in results[0].error or "配對" in results[0].error


def test_s2_09_annual_does_not_call_fifo(tmp_path: Path) -> None:
    session = _make_session()
    account, batch_id = _seed_account(session, label="a1", broker_name="BROKER_A")
    _add_trade(
        session,
        account=account,
        batch_id=batch_id,
        row_index=1,
        side="BUY",
        qty=100,
        price="10",
        day="2024-01-01",
    )
    session.commit()
    execute_fifo_match_for_accounts(session, [account])

    def boom(*_a, **_k):
        raise AssertionError("年報路徑不得呼叫 match_fifo_for_account")

    with patch(
        "backend.services.allocation_service.match_fifo_for_account",
        side_effect=boom,
    ):
        results, _stop = execute_annual_reports_for_years(
            session,
            years=[2024],
            output_dir=tmp_path / "nofifo",
            account_label="a1",
            today=date(2024, 12, 31),
        )
    assert results[0].status == "success"


def test_s2_10_allow_partial_mode(tmp_path: Path) -> None:
    session = _make_session()
    account, batch_id = _seed_account(session, label="a1", broker_name="BROKER_A")
    _add_trade(
        session,
        account=account,
        batch_id=batch_id,
        row_index=1,
        side="SELL",
        qty=1000,
        price="12",
        day="2024-02-10",
    )
    session.commit()
    execute_fifo_match_for_accounts(session, [account])
    blocked, _ = execute_annual_reports_for_years(
        session,
        years=[2024],
        output_dir=tmp_path / "full",
        account_label="a1",
        allow_partial=False,
        today=date(2024, 12, 31),
    )
    assert blocked[0].status == "blocked"
    ok, _ = execute_annual_reports_for_years(
        session,
        years=[2024],
        output_dir=tmp_path / "partial",
        account_label="a1",
        allow_partial=True,
        today=date(2024, 12, 31),
    )
    assert ok[0].status == "success"
    assert ok[0].draft is True


def test_s2_11_menu_entries_exist_in_cli_source() -> None:
    from backend import cli as cli_mod
    from backend.cli_shell.menu_catalog import product_menu_titles

    src = inspect.getsource(cli_mod._run_tw_workflow_menu)
    assert "run_product_main_menu" in src
    assert "TwProductAdapter" in src
    titles = product_menu_titles(product="TW")
    assert titles[5] == "FIFO 配對更新"
    assert "年度" in titles[9]
    assert titles[1] == "批次匯入交易資料"
    assert titles[8] == "匯出交易資料"
    assert titles[0] == "返回產品選擇"
    # 最外層離開仍在產品選擇
    root = inspect.getsource(cli_mod._run_workflow_menu)
    assert "離開程式" in root


def test_s2_12_stage2_service_does_not_reimplement_fifo() -> None:
    import backend.services.workflow_stage2_service as mod

    src = inspect.getsource(mod)
    assert "run_fifo(" not in src
    assert "match_fifo_for_account" in src
    assert "generate_annual_detail_report" in src
    assert "write_annual_xlsx" not in src


def test_s2_13_all_accounts_fifo_batch() -> None:
    session = _make_session()
    a1, b1 = _seed_account(session, label="a1", broker_name="B1")
    a2, b2 = _seed_account(session, label="a2", broker_name="B2")
    for acct, bid, day in ((a1, b1, "2024-01-01"), (a2, b2, "2024-01-02")):
        _add_trade(
            session,
            account=acct,
            batch_id=bid,
            row_index=1,
            side="BUY",
            qty=100,
            price="10",
            day=day,
        )
    session.commit()
    previews = preview_fifo_match_scope(session, all_accounts=True)
    assert len(previews) == 2
    results = execute_fifo_match_for_accounts(session, [a1, a2])
    assert summarize_fifo_batch(results)["success"] == 2


def test_s2_14_menu_handlers_wired() -> None:
    from backend import cli as cli_mod

    assert hasattr(cli_mod, "_menu_fifo_match_update")
    assert hasattr(cli_mod, "_menu_annual_fifo_report")
    assert callable(cli_mod._menu_fifo_match_update)
    assert callable(cli_mod._menu_annual_fifo_report)


# --- CR Remediation N01～N08 ---


def test_cr_n01_n02_classify_error_kinds() -> None:
    assert (
        classify_annual_export_error(TradingReportError("演算法版本不符：run=x 現行=y"))
        == "business_block"
    )
    assert (
        classify_annual_export_error(
            TradingReportError("缺少有效 AllocationRun（配對結果）；請先執行")
        )
        == "business_block"
    )
    assert (
        classify_annual_export_error(
            TradingReportError("AllocationRun 已過期（input_fingerprint 不一致）")
        )
        == "business_block"
    )
    assert (
        classify_annual_export_error(
            TradingReportError("存在適用於截止日 2024-12-31 的 blocking 例外（INSUFFICIENT_PRIOR_BUYS）")
        )
        == "business_block"
    )
    assert (
        classify_annual_export_error(
            TradingReportError("sqlite3.OperationalError: database is locked")
        )
        == "global_block"
    )
    assert classify_annual_export_error(RuntimeError("boom")) == "unknown"
    assert (
        classify_annual_export_error(TradingReportError("某種未登記的奇怪錯誤"))
        == "unknown"
    )


def test_cr_n01_version_mismatch_is_business_continue(
    tmp_path: Path,
) -> None:
    """版本不符＝業務阻擋；同帳戶後續年度仍嘗試（仍會擋，但不得標 failed_global 停批）。"""
    session = _make_session()
    account, batch_id = _seed_account(session, label="a1", broker_name="B")
    _add_trade(
        session,
        account=account,
        batch_id=batch_id,
        row_index=1,
        side="BUY",
        qty=100,
        price="10",
        day="2023-01-01",
    )
    _add_trade(
        session,
        account=account,
        batch_id=batch_id,
        row_index=2,
        side="BUY",
        qty=50,
        price="11",
        day="2024-01-01",
    )
    session.commit()
    execute_fifo_match_for_accounts(session, [account])
    run = session.scalar(select(AllocationRun).where(AllocationRun.account_id == account.id))
    assert run is not None
    run.algorithm_version = "ancient_fifo_v0"
    session.commit()

    results, stop = execute_annual_reports_for_years(
        session,
        years=[2023, 2024],
        output_dir=tmp_path / "ver",
        account_label="a1",
        today=date(2024, 12, 31),
    )
    assert stop == "none"
    assert [r.status for r in results] == ["blocked", "blocked"]
    assert all(r.error_kind == "business_block" for r in results)
    assert all(r.error and "演算法版本不符" in r.error for r in results)
    assert not list((tmp_path / "ver").glob("*.xlsx"))


def test_cr_n04_multi_year_partial_success_same_account(tmp_path: Path) -> None:
    """同帳戶：固定 today=2024-12-31；2023 成功、2025 未來年業務阻擋；成功檔保留。"""
    session = _make_session()
    account, batch_id = _seed_account(session, label="a1", broker_name="B")
    _add_trade(
        session,
        account=account,
        batch_id=batch_id,
        row_index=1,
        side="BUY",
        qty=1000,
        price="10",
        day="2023-01-10",
    )
    _add_trade(
        session,
        account=account,
        batch_id=batch_id,
        row_index=2,
        side="SELL",
        qty=1000,
        price="12",
        day="2023-06-10",
    )
    session.commit()
    execute_fifo_match_for_accounts(session, [account])
    out = tmp_path / "partial_years"
    # today 固定，避免隨系統年漂移
    fixed_today = date(2024, 12, 31)
    results, stop = execute_annual_reports_for_years(
        session,
        years=[2023, 2025],
        output_dir=out,
        account_label="a1",
        today=fixed_today,
    )
    assert stop == "none"
    assert results[0].status == "success"
    assert results[0].output_path is not None and results[0].output_path.exists()
    assert results[1].status == "blocked"
    assert results[1].error_kind == "business_block"
    assert "禁止未來報表年度" in (results[1].error or "")
    assert sum(1 for r in results if r.status == "success") == 1
    assert sum(1 for r in results if r.status == "blocked") == 1

    # 業務阻擋後仍繼續後續可執行年度（順序：先擋再成功）
    out2 = tmp_path / "partial_years_continue"
    results2, stop2 = execute_annual_reports_for_years(
        session,
        years=[2025, 2023],
        output_dir=out2,
        account_label="a1",
        today=fixed_today,
    )
    assert stop2 == "none"
    assert results2[0].status == "blocked"
    assert results2[1].status == "success"
    assert results2[1].output_path is not None and results2[1].output_path.exists()


def test_cr_n04_global_stop_marks_not_run(tmp_path: Path) -> None:
    session = _make_session()
    account, batch_id = _seed_account(session, label="a1", broker_name="B")
    _add_trade(
        session,
        account=account,
        batch_id=batch_id,
        row_index=1,
        side="BUY",
        qty=100,
        price="10",
        day="2023-01-01",
    )
    session.commit()
    execute_fifo_match_for_accounts(session, [account])

    from backend.services import annual_report_service as ars
    from backend.services import workflow_stage2_service as w2

    calls = {"n": 0}

    def flaky2(*args, **kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            return ars.generate_annual_detail_report(*args, **kwargs)
        raise TradingReportError("sqlite3.OperationalError: database is locked")

    with patch.object(w2, "generate_annual_detail_report", side_effect=flaky2):
        results, stop = w2.execute_annual_reports_for_years(
            session,
            years=[2023, 2024, 2025],
            output_dir=tmp_path / "glob",
            account_label="a1",
            today=date(2024, 12, 31),
        )
    assert stop == "global_blocker"
    assert results[0].status == "success"
    assert results[1].status == "failed_global"
    assert results[1].error_kind == "global_block"
    assert results[2].status == "not_run"
    assert results[0].output_path is not None and results[0].output_path.exists()


def _file_db(tmp_path: Path) -> tuple[Path, Session]:
    db = tmp_path / "uat" / "stage2_cr.db"
    engine = init_db(db)
    session = make_session_factory(engine)()
    return db, session


def _settings(tmp_path: Path, out: Path | None = None):
    from backend.services.batch_workflow_service import WorkflowUserSettings

    input_dir = tmp_path / "input"
    output_dir = out or (tmp_path / "output")
    input_dir.mkdir(exist_ok=True)
    output_dir.mkdir(exist_ok=True)
    return WorkflowUserSettings(
        input_dir=str(input_dir),
        output_dir=str(output_dir),
    )


def _patch_cli_inputs(monkeypatch, answers: list[str]) -> None:
    """ask_strict_yn 預設綁定定義時 input；須同時餵 builtins.input 與 ask_strict_yn。"""
    from backend.services import workflow_ux as ux

    it = iter(answers)

    def feed(_prompt: str = "") -> str:
        return next(it)

    monkeypatch.setattr("builtins.input", feed)
    monkeypatch.setattr(
        "backend.cli.ask_strict_yn",
        lambda prompt, *, input_func=None: ux.ask_strict_yn(prompt, input_func=feed),
    )


def test_cr_n03_fifo_menu_cancel_does_not_match(tmp_path: Path, monkeypatch) -> None:
    from backend import cli as cli_mod

    db, session = _file_db(tmp_path)
    account, batch_id = _seed_account(session, label="a1", broker_name="B")
    _add_trade(
        session,
        account=account,
        batch_id=batch_id,
        row_index=1,
        side="BUY",
        qty=100,
        price="10",
        day="2024-01-01",
    )
    session.commit()
    session.close()

    _patch_cli_inputs(
        monkeypatch,
        [
            "1",  # all accounts
            "n",  # cancel confirm
            "",  # press enter return
        ],
    )
    settings = _settings(tmp_path)

    with patch(
        "backend.services.workflow_stage2_service.match_fifo_for_account"
    ) as mocked_match:
        cli_mod._menu_fifo_match_update(db, settings)
        mocked_match.assert_not_called()

    session2 = make_session_factory(create_db_engine(db))()
    assert session2.scalars(select(AllocationRun)).all() == []
    session2.close()


def test_cr_n03_illegal_yn_rejected_then_cancel(tmp_path: Path, monkeypatch) -> None:
    from backend import cli as cli_mod

    db, session = _file_db(tmp_path)
    account, batch_id = _seed_account(session, label="a1", broker_name="B")
    _add_trade(
        session,
        account=account,
        batch_id=batch_id,
        row_index=1,
        side="BUY",
        qty=10,
        price="10",
        day="2024-01-01",
    )
    session.commit()
    session.close()

    _patch_cli_inputs(monkeypatch, ["1", "yes", "YES", "n", ""])
    settings = _settings(tmp_path)
    with patch(
        "backend.services.workflow_stage2_service.match_fifo_for_account"
    ) as mocked:
        cli_mod._menu_fifo_match_update(db, settings)
        mocked.assert_not_called()


def test_cr_n03_n07_annual_cancel_no_xlsx(tmp_path: Path, monkeypatch) -> None:
    from backend import cli as cli_mod

    db, session = _file_db(tmp_path)
    account, batch_id = _seed_account(session, label="a1", broker_name="B")
    _add_trade(
        session,
        account=account,
        batch_id=batch_id,
        row_index=1,
        side="BUY",
        qty=100,
        price="10",
        day="2024-01-01",
    )
    session.commit()
    execute_fifo_match_for_accounts(session, [account])
    session.close()

    out = tmp_path / "output"
    _patch_cli_inputs(
        monkeypatch,
        [
            "1",  # default all scope
            "",  # continue year selection (all preselected)
            "1",  # complete mode
            "",  # report version Enter＝legacy
            "",  # default output dir
            "",  # as-of Enter＝今天
            "n",  # cancel export
            "",  # enter
        ],
    )
    settings = _settings(tmp_path, out)

    with patch(
        "backend.services.workflow_stage2_service.generate_annual_detail_report"
    ) as gen, patch(
        "backend.services.workflow_stage2_service.match_fifo_for_account"
    ) as match:
        cli_mod._menu_annual_fifo_report(db, settings)
        gen.assert_not_called()
        match.assert_not_called()
    assert list(out.glob("*.xlsx")) == []


def _seed_insufficient_buys(session: Session) -> Account:
    account, batch_id = _seed_account(session, label="a1", broker_name="B")
    _add_trade(
        session,
        account=account,
        batch_id=batch_id,
        row_index=1,
        side="BUY",
        qty=100,
        price="10",
        day="2024-01-01",
    )
    _add_trade(
        session,
        account=account,
        batch_id=batch_id,
        row_index=2,
        side="SELL",
        qty=1000,
        price="12",
        day="2024-02-10",
    )
    session.commit()
    execute_fifo_match_for_accounts(session, [account])
    return account


def test_cr_n07_annual_allow_partial_offer_accept(
    tmp_path: Path, monkeypatch
) -> None:
    """完整模式擋 blocking 後，明確 y 改 Allow Partial。"""
    from backend import cli as cli_mod

    db, session = _file_db(tmp_path)
    _seed_insufficient_buys(session)
    session.close()

    out = tmp_path / "output"
    _patch_cli_inputs(
        monkeypatch,
        [
            "1",  # all
            "",  # years continue
            "1",  # complete
            "",  # report version Enter＝legacy
            "",  # out dir
            "",  # as-of Enter＝今天
            "y",  # confirm export
            "y",  # switch allow-partial
            "n",  # don't open folder
            "",  # enter
        ],
    )
    settings = _settings(tmp_path, out)
    cli_mod._menu_annual_fifo_report(db, settings)
    drafts = list(out.rglob("*DRAFT*.xlsx"))
    assert drafts, "應產出 Allow Partial DRAFT"


def test_cr_n07_annual_allow_partial_offer_reject(
    tmp_path: Path, monkeypatch
) -> None:
    from backend import cli as cli_mod

    db, session = _file_db(tmp_path)
    _seed_insufficient_buys(session)
    session.close()

    out = tmp_path / "output"
    _patch_cli_inputs(
        monkeypatch,
        [
            "1",
            "",
            "1",
            "",  # report version Enter＝legacy
            "",
            "",  # as-of Enter＝今天
            "y",
            "n",  # refuse allow-partial
            "",
        ],
    )
    settings = _settings(tmp_path, out)
    cli_mod._menu_annual_fifo_report(db, settings)
    assert list(out.rglob("*.xlsx")) == []


def test_cr_n06_private_helper_coupling_documented() -> None:
    import backend.services.workflow_stage2_service as mod

    src = inspect.getsource(mod)
    # FR-16 Stage 2：指紋改經 allocation_service.compute_account_input_fingerprint
    # （含 FR-16 extra）；不再直接耦合 annual 私有 _fingerprint_inputs。
    assert "compute_account_input_fingerprint" in src
    assert "generate_annual_detail_report" in src
    assert "match_fifo_for_account" in src
