"""FR-15 Stage 1 Final Delta：workflow menu FIFO 須揭露融資排除（合成測資）。"""

from __future__ import annotations

import uuid
from decimal import Decimal
from pathlib import Path

from sqlalchemy import select

from backend.db.models import Account, Broker, ImportBatch, RawRow, TradeRow
from backend.db.session import create_db_engine, init_db, make_session_factory
from backend.services.workflow_stage2_service import (
    execute_fifo_match_for_accounts,
    format_fifo_match_account_line,
    summarize_fifo_batch,
)


def _file_db(tmp_path: Path):
    db = tmp_path / "menu_fifo.db"
    engine = init_db(db)
    return db, make_session_factory(engine)()


def _seed_account(session, *, label: str, broker_name: str) -> tuple[Account, str]:
    broker = Broker(id=str(uuid.uuid4()), name=broker_name)
    account = Account(id=str(uuid.uuid4()), broker_id=broker.id, account_label=label)
    batch = ImportBatch(
        id=str(uuid.uuid4()),
        account_id=account.id,
        file_sha256=uuid.uuid4().hex + uuid.uuid4().hex[:32],
        filename="syn_menu.xls",
        profile_id="standard_trade_csv_v1",
        profile_version=2,
        status="completed",
    )
    session.add_all([broker, account, batch])
    session.flush()
    _ = account.broker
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
    trade_type: str = "CASH",
    symbol: str = "0050",
    interest: str = "0",
    net: str | None = None,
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
        name="合成商品",
        trade_date=day,
        side=side,
        trade_type=trade_type,
        currency="TWD",
        quantity=qty,
        unit_price_txt=price,
        gross_amount_txt=gross,
        commission_txt="20",
        tax_txt="0" if side == "BUY" else "3",
        interest_txt=interest,
        net_settlement_txt=net,
        raw_payload_json="{}",
    )
    session.add_all([raw, trade])
    session.flush()
    return trade


def test_execute_fifo_exposes_margin_excluded_not_as_failure() -> None:
    from sqlalchemy import create_engine, event
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    from backend.db.models import Base

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _fk(dbapi_conn, _connection_record):
        dbapi_conn.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine, autoflush=False, autocommit=False)()

    account, batch_id = _seed_account(session, label="default", broker_name="合成券商")
    _add_trade(
        session,
        account=account,
        batch_id=batch_id,
        row_index=1,
        side="BUY",
        qty=1000,
        price="10",
        day="2024-01-10",
        trade_type="CASH",
        symbol="0050",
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
        trade_type="CASH",
        symbol="0050",
    )
    _add_trade(
        session,
        account=account,
        batch_id=batch_id,
        row_index=3,
        side="BUY",
        qty=1000,
        price="50",
        day="2024-01-15",
        trade_type="DAY_TRADE",
        symbol="2330",
    )
    _add_trade(
        session,
        account=account,
        batch_id=batch_id,
        row_index=4,
        side="SELL",
        qty=1000,
        price="51",
        day="2024-01-15",
        trade_type="DAY_TRADE",
        symbol="2330",
    )
    _add_trade(
        session,
        account=account,
        batch_id=batch_id,
        row_index=5,
        side="BUY",
        qty=1000,
        price="80",
        day="2024-03-01",
        trade_type="MARGIN",
        symbol="2303",
        net="32080",
    )
    _add_trade(
        session,
        account=account,
        batch_id=batch_id,
        row_index=6,
        side="SELL",
        qty=1000,
        price="85",
        day="2024-03-20",
        trade_type="MARGIN",
        symbol="2303",
        interest="15",
        net="34000",
    )
    session.commit()

    results = execute_fifo_match_for_accounts(session, [account])
    assert len(results) == 1
    row = results[0]
    assert row.outcome == "success"
    assert row.blocking is False
    assert row.run_status == "completed_with_warnings"
    assert row.margin_excluded_count == 2
    assert row.issue_count >= 2
    counts = summarize_fifo_batch(results)
    assert counts["success"] == 1
    assert counts["failed"] == 0
    assert counts["completed_with_issues"] == 0

    line = format_fifo_match_account_line(row)
    assert "融資排除=2" in line
    assert "尚未參與 FIFO 配對" in line
    assert "非配對失敗" in line
    assert "結果=success" in line


def test_menu_fifo_prints_margin_exclusion_zh(tmp_path: Path, monkeypatch, capsys) -> None:
    from backend import cli as cli_mod
    from backend.services import workflow_ux as ux
    from backend.services.batch_workflow_service import WorkflowUserSettings

    db, session = _file_db(tmp_path)
    account, batch_id = _seed_account(session, label="default", broker_name="合成券商")
    _add_trade(
        session,
        account=account,
        batch_id=batch_id,
        row_index=1,
        side="BUY",
        qty=500,
        price="20",
        day="2024-01-01",
        trade_type="CASH",
    )
    _add_trade(
        session,
        account=account,
        batch_id=batch_id,
        row_index=2,
        side="BUY",
        qty=500,
        price="30",
        day="2024-01-02",
        trade_type="MARGIN",
        symbol="2881",
        net="12000",
    )
    session.commit()
    session.close()

    answers = iter(["1", "y", ""])  # 全部帳戶／確認／返回

    def feed(_prompt: str = "") -> str:
        return next(answers)

    monkeypatch.setattr("builtins.input", feed)
    monkeypatch.setattr(
        "backend.cli.ask_strict_yn",
        lambda prompt, *, input_func=None: ux.ask_strict_yn(prompt, input_func=feed),
    )
    out_dir = tmp_path / "out"
    out_dir.mkdir(exist_ok=True)
    settings = WorkflowUserSettings(input_dir=str(tmp_path), output_dir=str(out_dir))
    cli_mod._menu_fifo_match_update(db, settings)
    out = capsys.readouterr().out
    assert "融資排除=1" in out
    assert "尚未參與 FIFO 配對" in out
    assert "融資排除合計" in out
    assert "非配對失敗" in out
    assert "結果=success" in out or "成功" in out

    session2 = make_session_factory(create_db_engine(db))()
    assert session2.scalar(select(Account.id)) is not None
    session2.close()
