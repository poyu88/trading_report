"""標準交易 CSV 匯出／空白模板／重新匯入（B3；TEST ONLY 合成資料）。

驗證：
- 交換欄位契約與空白模板一致
- UTF-8-SIG／quoting／前導零／Decimal／空值≠零
- REFERENCE 不入 trades；ADD 入庫
- Round-trip 業務欄位一致
- 同檔去重；非法 row_action／缺欄 ERROR
"""

from __future__ import annotations

import csv
import io
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import func, select

from backend.db.models import TradeRow
from backend.db.session import create_db_engine, init_db, make_session_factory
from backend.services.export_service import (
    STANDARD_TRADE_HEADERS,
    export_standard_trade_template_csv,
    export_standard_trades_csv,
)
from backend.services.import_service import apply_import, preview_import


def _session_for(db_path: Path):
    engine = create_db_engine(db_path)
    init_db(db_path)
    return make_session_factory(engine)()


def _write_standard_csv(path: Path, rows: list[dict[str, str]]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(STANDARD_TRADE_HEADERS), extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({h: row.get(h, "") for h in STANDARD_TRADE_HEADERS})
    return path


def _add_row(**kwargs: str) -> dict[str, str]:
    base = {h: "" for h in STANDARD_TRADE_HEADERS}
    base.update(
        {
            "row_action": "ADD",
            "broker": "TEST_BROKER",
            "account": "TEST_ACCT",
            "trade_date": "2024-01-15",
            "symbol": "0050",
            "name": "元大台灣50",
            "side": "BUY",
            "trade_type": "CASH",
            "quantity": "1000",
            "unit_price": "120.5",
            "gross_amount": "120500",
            "commission": "20",
            "tax": "0",
            "interest": "0",
            "net_settlement": "-120520",
            "currency": "TWD",
        }
    )
    base.update(kwargs)
    return base


def test_template_headers_match_export_contract(tmp_path: Path) -> None:
    out = tmp_path / "template.csv"
    export_standard_trade_template_csv(out)
    text = out.read_text(encoding="utf-8-sig")
    assert text.startswith("row_action,") or text.splitlines()[0].startswith("row_action")
    reader = csv.reader(io.StringIO(text))
    headers = next(reader)
    assert headers == list(STANDARD_TRADE_HEADERS)
    assert list(reader) == []  # 無資料列、無私人資料


def test_export_preserves_leading_zero_decimal_and_null_net(tmp_path: Path) -> None:
    db_path = tmp_path / "src.db"
    archive = tmp_path / "archive_src"
    session = _session_for(db_path)
    try:
        src = _write_standard_csv(
            tmp_path / "seed.csv",
            [
                _add_row(
                    symbol="0050",
                    unit_price="10.10",
                    gross_amount="10100",
                    commission="1",
                    tax="",
                    interest="",
                    net_settlement="",  # 空 ≠ 強制填 0 字串進 CSV 匯出語意；入庫後再匯出
                )
            ],
        )
        monkey_env = pytest.MonkeyPatch()
        monkey_env.setenv("TRADING_SOURCE_ARCHIVE_DIR", str(archive))
        try:
            result = apply_import(session, src, "TEST_BROKER", "TEST_ACCT", "standard_trade_csv_v1")
            session.commit()
            assert result.trade_count == 1
            assert result.error_count == 0
        finally:
            monkey_env.undo()

        out = tmp_path / "exported.csv"
        n = export_standard_trades_csv(session, out, account_label="TEST_ACCT")
        assert n == 1
        raw = out.read_bytes()
        assert raw.startswith(b"\xef\xbb\xbf")  # UTF-8-SIG
        rows = list(csv.DictReader(io.StringIO(out.read_text(encoding="utf-8-sig"))))
        assert rows[0]["symbol"] == "0050"
        assert rows[0]["unit_price"] == "10.1" or rows[0]["unit_price"] == "10.10"
        assert Decimal(rows[0]["unit_price"]) == Decimal("10.1")
        assert rows[0]["row_action"] == "REFERENCE"
        # 空淨收付匯出為空字串（與強制 "0" 區分）
        assert rows[0]["net_settlement"] == ""
        assert rows[0]["side"] == "BUY"
        assert rows[0]["trade_type"] == "CASH"
    finally:
        session.close()


def test_preview_reference_not_in_finance_add_counts(tmp_path: Path) -> None:
    path = _write_standard_csv(
        tmp_path / "mix.csv",
        [
            _add_row(row_action="REFERENCE", symbol="2330", quantity="100", unit_price="500", gross_amount="50000"),
            _add_row(row_action="ADD", symbol="0050", quantity="1000", unit_price="10", gross_amount="10000", commission="5", tax="0", net_settlement="-10005"),
        ],
    )
    preview = preview_import(path, "standard_trade_csv_v1")
    assert preview.trade_count == 1
    assert preview.reference_count == 1
    assert preview.error_count == 0
    assert preview.buy_count == 1
    totals = preview.finance_totals
    assert totals is not None
    assert totals["quantity"] == 1000
    assert Decimal(str(totals["gross_amount"])) == Decimal(10000)
    assert Decimal(str(totals["commission"])) == Decimal(5)


def test_apply_reference_does_not_insert_trade(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db_path = tmp_path / "tgt.db"
    monkeypatch.setenv("TRADING_SOURCE_ARCHIVE_DIR", str(tmp_path / "arch"))
    session = _session_for(db_path)
    try:
        path = _write_standard_csv(
            tmp_path / "ref_only.csv",
            [_add_row(row_action="REFERENCE"), _add_row(row_action="ADD", symbol="1101")],
        )
        result = apply_import(session, path, "TEST_BROKER", "TEST_ACCT", "standard_trade_csv_v1")
        session.commit()
        assert result.trade_count == 1
        assert result.error_count == 0
        count = session.scalar(select(func.count()).select_from(TradeRow)) or 0
        assert count == 1
        trade = session.scalars(select(TradeRow)).one()
        assert trade.symbol == "1101"
    finally:
        session.close()


def test_round_trip_business_fields(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    src_db = tmp_path / "source.db"
    tgt_db = tmp_path / "target.db"
    monkeypatch.setenv("TRADING_SOURCE_ARCHIVE_DIR", str(tmp_path / "arch_src"))
    src_session = _session_for(src_db)
    try:
        seed = _write_standard_csv(
            tmp_path / "seed_rt.csv",
            [
                _add_row(
                    symbol="0050",
                    name="元大台灣50",
                    side="SELL",
                    trade_type="CASH",
                    quantity="2000",
                    unit_price="11.25",
                    gross_amount="22500",
                    commission="30",
                    tax="45",
                    interest="0",
                    net_settlement="22425",
                    external_trade_id="EXT-001",
                    trade_time="10:15:00",
                )
            ],
        )
        apply_import(src_session, seed, "TEST_BROKER", "TEST_ACCT", "standard_trade_csv_v1")
        src_session.commit()
        exported = tmp_path / "exported_rt.csv"
        export_standard_trades_csv(src_session, exported, account_label="TEST_ACCT")
    finally:
        src_session.close()

    # 將 REFERENCE 轉成 ADD 以驗證往返（全新 Target）
    rows = list(csv.DictReader(exported.open(encoding="utf-8-sig")))
    assert len(rows) == 1
    rows[0]["row_action"] = "ADD"
    add_path = tmp_path / "rt_add.csv"
    _write_standard_csv(add_path, rows)

    monkeypatch.setenv("TRADING_SOURCE_ARCHIVE_DIR", str(tmp_path / "arch_tgt"))
    tgt_session = _session_for(tgt_db)
    try:
        result = apply_import(tgt_session, add_path, "TEST_BROKER", "TEST_ACCT", "standard_trade_csv_v1")
        tgt_session.commit()
        assert result.already_imported is False
        assert result.trade_count == 1
        t = tgt_session.scalars(select(TradeRow)).one()
        assert t.symbol == "0050"
        assert t.name == "元大台灣50"
        assert t.side == "SELL"
        assert t.trade_type == "CASH"
        assert t.quantity == 2000
        assert Decimal(t.unit_price_txt) == Decimal("11.25")
        assert Decimal(t.gross_amount_txt) == Decimal(22500)
        assert Decimal(t.commission_txt) == Decimal(30)
        assert Decimal(t.tax_txt) == Decimal(45)
        assert t.external_trade_id == "EXT-001"
        assert t.trade_time == "10:15:00"
        assert t.currency == "TWD"
    finally:
        tgt_session.close()


def test_same_file_dedupe(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db_path = tmp_path / "dedupe.db"
    monkeypatch.setenv("TRADING_SOURCE_ARCHIVE_DIR", str(tmp_path / "arch"))
    session = _session_for(db_path)
    try:
        path = _write_standard_csv(tmp_path / "once.csv", [_add_row()])
        r1 = apply_import(session, path, "TEST_BROKER", "TEST_ACCT", "standard_trade_csv_v1")
        session.commit()
        r2 = apply_import(session, path, "TEST_BROKER", "TEST_ACCT", "standard_trade_csv_v1")
        session.commit()
        assert r1.already_imported is False
        assert r1.trade_count == 1
        assert r2.already_imported is True
        assert (session.scalar(select(func.count()).select_from(TradeRow)) or 0) == 1
    finally:
        session.close()


def test_errors_for_missing_and_unsupported_row_action(tmp_path: Path) -> None:
    path = _write_standard_csv(
        tmp_path / "bad.csv",
        [
            _add_row(row_action="", symbol="0050"),  # 有交易特徵但缺 row_action
            _add_row(row_action="UPDATE", symbol="2330"),
            _add_row(row_action="DELETE", symbol="1101"),
            _add_row(row_action="ADD", trade_date="not-a-date"),
            _add_row(row_action="ADD", unit_price="abc", symbol="1216"),
            _add_row(row_action="ADD", side="HOLD", symbol="2303"),
        ],
    )
    preview = preview_import(path, "standard_trade_csv_v1")
    assert preview.trade_count == 0
    assert preview.error_count == 6
    messages = " | ".join(r.message or "" for r in preview.rows if r.status == "error")
    assert "MISSING_ROW_ACTION" in messages or "row_action" in messages.lower() or "缺少" in messages
    assert "UNSUPPORTED_ROW_ACTION" in messages or "UPDATE" in messages
    assert "VALIDATION_ERROR" in messages or "無法解析" in messages or "未支援" in messages


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("trade_type", ""),
        ("trade_type", "   "),
        ("currency", ""),
        ("currency", "   "),
        ("gross_amount", ""),
        ("gross_amount", "   "),
        ("trade_date", ""),
        ("symbol", ""),
        ("side", ""),
        ("quantity", ""),
        ("unit_price", ""),
    ],
)
def test_add_required_fields_must_not_be_bypassed_by_fallbacks(
    tmp_path: Path, field: str, value: str
) -> None:
    path = _write_standard_csv(
        tmp_path / f"required_{field}.csv",
        [_add_row(**{field: value})],
    )
    preview = preview_import(path, "standard_trade_csv_v1")
    assert preview.trade_count == 0
    assert preview.error_count == 1
    assert preview.rows[0].status == "error"


@pytest.mark.parametrize(
    "payload",
    [
        {"trade_type": "CASH"},
        {"currency": "TWD"},
        {"gross_amount": "100"},
        {"symbol": "0050"},
        {"quantity": "0"},
        {"commission": "0"},
        {"tax": "0"},
        {"interest": "0"},
        {"external_trade_id": "X1"},
    ],
)
def test_missing_row_action_with_partial_content_is_error(
    tmp_path: Path, payload: dict[str, str]
) -> None:
    row = _add_row(row_action="")
    row.update(payload)
    path = _write_standard_csv(tmp_path / "missing_action_partial.csv", [row])
    preview = preview_import(path, "standard_trade_csv_v1")
    assert preview.trade_count == 0
    assert preview.error_count == 1
    assert preview.rows[0].status == "error"
    assert "MISSING_ROW_ACTION" in (preview.rows[0].message or "")


def test_unknown_currency_and_trade_type_do_not_fallback(tmp_path: Path) -> None:
    path = _write_standard_csv(
        tmp_path / "unknown_currency_trade_type.csv",
        [
            _add_row(currency="XYZ"),
            _add_row(symbol="2330", trade_type="SWING"),
        ],
    )
    preview = preview_import(path, "standard_trade_csv_v1")
    assert preview.trade_count == 0
    assert preview.error_count == 2


def test_apply_rejects_row_broker_account_mismatch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_path = tmp_path / "mismatch.db"
    monkeypatch.setenv("TRADING_SOURCE_ARCHIVE_DIR", str(tmp_path / "arch"))
    path = _write_standard_csv(
        tmp_path / "mismatch.csv",
        [
            _add_row(broker="OTHER_BROKER"),
            _add_row(symbol="2330", account="OTHER_ACCT"),
        ],
    )
    session = _session_for(db_path)
    try:
        result = apply_import(session, path, "TEST_BROKER", "TEST_ACCT", "standard_trade_csv_v1")
        session.commit()
        assert result.trade_count == 0
        assert result.error_count == 2
        assert (session.scalar(select(func.count()).select_from(TradeRow)) or 0) == 0
    finally:
        session.close()


def test_blank_row_excluded_not_error(tmp_path: Path) -> None:
    """空白列由既有 CSV parser 略過（不進 processed）；不得變成 ERROR。"""
    path = _write_standard_csv(
        tmp_path / "blank.csv",
        [
            {h: "" for h in STANDARD_TRADE_HEADERS},
            _add_row(),
        ],
    )
    preview = preview_import(path, "standard_trade_csv_v1")
    assert preview.trade_count == 1
    assert preview.error_count == 0
    assert preview.total_rows == 1  # 全空白列被 parser 略過


def test_export_filters_by_symbol_and_does_not_mutate_db(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_path = tmp_path / "flt.db"
    monkeypatch.setenv("TRADING_SOURCE_ARCHIVE_DIR", str(tmp_path / "arch"))
    session = _session_for(db_path)
    try:
        path = _write_standard_csv(
            tmp_path / "two.csv",
            [_add_row(symbol="0050"), _add_row(symbol="2330", quantity="100", unit_price="500", gross_amount="50000")],
        )
        apply_import(session, path, "TEST_BROKER", "TEST_ACCT", "standard_trade_csv_v1")
        session.commit()
        before = session.scalar(select(func.count()).select_from(TradeRow))
        out = tmp_path / "only0050.csv"
        n = export_standard_trades_csv(session, out, account_label="TEST_ACCT", symbol="0050")
        assert n == 1
        after = session.scalar(select(func.count()).select_from(TradeRow))
        assert before == after == 2
        rows = list(csv.DictReader(out.open(encoding="utf-8-sig")))
        assert rows[0]["symbol"] == "0050"
    finally:
        session.close()


def test_csv_quoting_preserves_comma_in_name(tmp_path: Path) -> None:
    """名稱含逗號時須正確 quoting，讀回不拆欄。"""
    out = tmp_path / "q.csv"
    # 直接走模板＋手動寫一列再經 export 路徑較重；改測寫入函式語意：
    from backend.services.export_service import write_standard_trade_csv_rows

    write_standard_trade_csv_rows(
        out,
        [
            {
                **{h: "" for h in STANDARD_TRADE_HEADERS},
                "row_action": "REFERENCE",
                "symbol": "0050",
                "name": "測試,含逗號",
                "side": "BUY",
                "trade_type": "CASH",
                "quantity": "1",
                "unit_price": "1",
                "gross_amount": "1",
                "commission": "0",
                "tax": "0",
                "interest": "0",
                "currency": "TWD",
            }
        ],
    )
    rows = list(csv.DictReader(out.open(encoding="utf-8-sig")))
    assert rows[0]["name"] == "測試,含逗號"
    assert rows[0]["symbol"] == "0050"


def test_formula_injection_prefix_does_not_break_negative_net(tmp_path: Path) -> None:
    from backend.services.export_service import sanitize_csv_cell

    assert sanitize_csv_cell("-120520") == "-120520"
    assert sanitize_csv_cell("=1+1").startswith("'")
    assert sanitize_csv_cell("@cmd").startswith("'")
