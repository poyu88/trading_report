"""FR-14 Stage 2：複委託 schema／migration／永豐匯入（合成；隔離 DB）。

SOURCE: SYNTHETIC_CONTRACT
Formal TW／CB DB：NOT TOUCHED／NOT MIGRATED
"""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import inspect, select, text

from backend.complex_brokerage import PROFILE_SINOPAC_CB_XLSX_V1
from backend.complex_brokerage.config import (
    DEFAULT_CB_DB_PATH,
    assert_cb_isolated_db_path,
)
from backend.complex_brokerage.db.models import CbRawRow, CbTradeRow
from backend.complex_brokerage.db.session import init_cb_db, make_cb_session_factory, upgrade_cb_db
from backend.complex_brokerage.ingest.fees import compute_fee_total
from backend.complex_brokerage.ingest.normalizer import normalize_cb_row
from backend.complex_brokerage.services.import_service import apply_cb_import, preview_cb_import
from backend.config import DEFAULT_DB_PATH
from backend.db.models import Base as TwBase
from backend.db.session import init_db as init_tw_db
from backend.domain.exceptions import TradingReportError
from tests.fr14_cb_fixtures import make_row, write_cb_xlsx
from tests.private_fixtures import (
    PRIVATE_FIXTURE_UNAVAILABLE,
    PRIVATE_FIXTURES_DIR,
    private_fixture_unavailable_reason,
)

pytestmark = pytest.mark.usefixtures("cb_archive_tmp")


@pytest.fixture
def cb_archive_tmp(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    archive = tmp_path / "cb_archive"
    monkeypatch.setenv("COMPLEX_BROKERAGE_SOURCE_ARCHIVE_DIR", str(archive))
    return archive


@pytest.fixture
def cb_db(tmp_path: Path) -> Path:
    db_path = (tmp_path / "uat" / "complex_brokerage" / "stage2.db").resolve()
    upgrade_cb_db(db_path)
    return db_path


def test_cb_alembic_creates_expected_tables(cb_db: Path) -> None:
    engine = init_cb_db(cb_db, use_alembic=True)
    names = set(inspect(engine).get_table_names())
    assert {
        "brokers",
        "accounts",
        "import_batches",
        "raw_rows",
        "cb_trades",
        "alembic_version",
    } <= names
    cols = {c["name"] for c in inspect(engine).get_columns("cb_trades")}
    for fee_col in (
        "commission_txt",
        "trade_tax_txt",
        "stamp_duty_txt",
        "exchange_tax_txt",
        "remittance_fee_txt",
        "management_fee_txt",
        "service_fee_txt",
        "transaction_levy_txt",
    ):
        assert fee_col in cols
    assert "settlement_date" in cols
    assert "settlement_method" in cols
    assert "source_order" in cols


def test_reject_tw_and_formal_cb_db_paths(tmp_path: Path) -> None:
    with pytest.raises(TradingReportError):
        assert_cb_isolated_db_path(DEFAULT_DB_PATH)
    with pytest.raises(TradingReportError):
        assert_cb_isolated_db_path(DEFAULT_CB_DB_PATH)
    fake_tw = tmp_path / "trading.db"
    fake_tw.touch()
    with pytest.raises(TradingReportError):
        assert_cb_isolated_db_path(fake_tw)
    ok = tmp_path / "uat" / "complex_brokerage" / "ok.db"
    ok.parent.mkdir(parents=True)
    ok.touch()
    assert assert_cb_isolated_db_path(ok) == ok.resolve()


def test_cb_metadata_not_mixed_with_tw() -> None:
    assert "cb_trades" not in TwBase.metadata.tables
    from backend.complex_brokerage.db.models import CbBase

    assert "trades" not in CbBase.metadata.tables
    assert "cb_trades" in CbBase.metadata.tables


def test_preview_and_apply_preserves_fields(cb_db: Path, tmp_path: Path) -> None:
    path = write_cb_xlsx(
        tmp_path / "syn.xlsx",
        [
            make_row(
                market="00981.SEHK",
                name="中芯國際",
                fees={"手續費": "32.5", "交易稅": "1", "印花稅": "13", "交所稅": "2"},
            ),
            make_row(
                trade_date="20210421",
                market="06819.SEHK",
                name=None,
                side="B",
                qty="2000",
                avg="6.75",
                fees={"手續費": "33.75", "交易稅": "1.04", "印花稅": "14", "交所稅": "2"},
                settle_date="20210422",
            ),
            make_row(
                trade_date="20210218",
                market="MSTR.US",
                name="Strategy",
                side="B",
                qty="1",
                avg="906.5",
                fees={"手續費": "15"},
                settle_date="20210219",
                currency="USD",
            ),
            # 空白列應被 parser 跳過
            [None] * 19,
        ],
    )
    preview = preview_cb_import(path)
    assert preview.trade_count == 3
    assert preview.error_count == 0
    assert preview.profile_id == PROFILE_SINOPAC_CB_XLSX_V1

    engine = init_cb_db(cb_db)
    Session = make_cb_session_factory(engine)
    with Session() as session:
        result = apply_cb_import(session, path, "永豐複委託", "main")
        session.commit()
        assert result.already_imported is False
        assert result.trade_count == 3
        trades = list(session.scalars(select(CbTradeRow).order_by(CbTradeRow.source_order)))
        assert len(trades) == 3
        t0 = trades[0]
        assert t0.symbol == "00981.SEHK"
        assert t0.name == "中芯國際"
        assert t0.side == "BUY"
        assert t0.trade_type == "CASH"
        assert t0.currency == "HKD"
        assert t0.stamp_duty_txt == "13"
        assert t0.commission_txt == "32.5"
        assert t0.settlement_method is None
        assert t0.source_order == 2  # header row 1; first data excel row 2
        t1 = next(t for t in trades if t.symbol == "06819.SEHK")
        assert t1.name is None
        assert t1.symbol.startswith("0")
        # 冪等
        result2 = apply_cb_import(session, path, "永豐複委託", "main")
        assert result2.already_imported is True
        assert result2.trade_count == 3
        n = len(list(session.scalars(select(CbTradeRow))))
        assert n == 3
        raws = list(session.scalars(select(CbRawRow)))
        assert any(r.parse_status == "ok" for r in raws)
        payload = json.loads(t0.raw_payload_json)
        assert "印花稅" in payload


def test_net_settlement_mismatch_is_error(cb_db: Path, tmp_path: Path) -> None:
    path = write_cb_xlsx(
        tmp_path / "bad_net.xlsx",
        [make_row(net="-1")],  # wrong
    )
    preview = preview_cb_import(path)
    assert preview.error_count == 1
    assert preview.trade_count == 0
    engine = init_cb_db(cb_db)
    Session = make_cb_session_factory(engine)
    with Session() as session:
        result = apply_cb_import(session, path, "永豐複委託", "main")
        session.commit()
        assert result.trade_count == 0
        assert result.error_count == 1
        raw = session.scalars(select(CbRawRow)).first()
        assert raw is not None
        assert raw.parse_status == "error"
        assert raw.error_code == "NET_SETTLEMENT_MISMATCH"


def test_invalid_side_and_missing_currency(tmp_path: Path) -> None:
    bad_side = make_row(side="X")
    path = write_cb_xlsx(tmp_path / "bad_side.xlsx", [bad_side])
    preview = preview_cb_import(path)
    assert preview.error_count == 1
    assert preview.rows[0].status == "error"
    assert "買賣別" in (preview.rows[0].message or "")

    row = make_row()
    row[17] = ""  # 計價幣別
    path2 = write_cb_xlsx(tmp_path / "bad_ccy.xlsx", [row])
    preview2 = preview_cb_import(path2)
    assert preview2.error_count == 1


def test_fee_total_all_eight_nonzero() -> None:
    fees = {
        "commission": Decimal(1),
        "trade_tax": Decimal(2),
        "stamp_duty": Decimal(3),
        "exchange_tax": Decimal(4),
        "remittance_fee": Decimal(5),
        "management_fee": Decimal(6),
        "service_fee": Decimal(7),
        "transaction_levy": Decimal(8),
    }
    assert compute_fee_total(fees) == Decimal(36)
    original = {
        "成交日": "20210305",
        "市場": "TEST.US",
        "商品": "T",
        "買賣": "B",
        "成交量": "10",
        "成交均價": "1",
        "成交價金": "10",
        "手續費": "1",
        "交易稅": "2",
        "印花稅": "3",
        "交所稅": "4",
        "匯費": "5",
        "管理費": "6",
        "服務費": "7",
        "交易徵費": "8",
        "淨收付": str(-(Decimal(10) + Decimal(36))),
        "交割日": "20210308",
        "計價幣別": "USD",
        "交割方式": None,
    }
    cand = normalize_cb_row(2, original, side_map={"B": "BUY", "S": "SELL"})
    assert cand.error_code is None
    assert cand.fee_total == Decimal(36)
    assert cand.settlement_method is None


def test_tw_db_unaffected_by_cb_import(cb_db: Path, tmp_path: Path) -> None:
    tw_path = tmp_path / "uat" / "tw_probe.db"
    tw_engine = init_tw_db(tw_path)
    before = set(inspect(tw_engine).get_table_names())
    assert "cb_trades" not in before

    path = write_cb_xlsx(tmp_path / "one.xlsx", [make_row()])
    engine = init_cb_db(cb_db)
    Session = make_cb_session_factory(engine)
    with Session() as session:
        apply_cb_import(session, path, "永豐複委託", "main")
        session.commit()

    after = set(inspect(tw_engine).get_table_names())
    assert after == before
    with tw_engine.connect() as conn:
        # TW trades empty
        if "trades" in after:
            n = conn.execute(text("SELECT count(*) FROM trades")).scalar_one()
            assert n == 0


def test_private_sinopac_sample_gate() -> None:
    """私人永豐樣本：缺授權／缺檔 → skip PENDING；不得視為 PASS。"""
    sample = PRIVATE_FIXTURES_DIR / "sinopac_complex_brokerage_2021_sample.xlsx"
    if not sample.is_file():
        reason = private_fixture_unavailable_reason(sample)
        assert PRIVATE_FIXTURE_UNAVAILABLE in reason
        pytest.skip(reason)
    # 若 Owner 已放入私人路徑，僅驗證可 preview（不寫正式庫）
    preview = preview_cb_import(sample)
    assert preview.trade_count >= 1
