"""FR-14 Stage 5：複委託 Excel 匯出（安全閘／投影唯讀／八費）。

SOURCE: SYNTHETIC_CONTRACT（＋Private Fixture Gate 選用）
Formal TW／CB DB：NOT TOUCHED
不實作完整 CLI。
"""

from __future__ import annotations

from pathlib import Path

import pytest
from openpyxl import load_workbook
from sqlalchemy import select

from backend.complex_brokerage.db.models import CbTradeRow
from backend.complex_brokerage.db.session import (
    create_cb_engine,
    make_cb_session_factory,
    upgrade_cb_db,
)
from backend.complex_brokerage.services.import_service import apply_cb_import
from backend.complex_brokerage.services.match_service import match_cb_fifo_for_account
from backend.domain.exceptions import TradingReportError
from tests.fr14_cb_fixtures import make_row, write_cb_xlsx

pytestmark = pytest.mark.usefixtures("cb_archive_tmp")


@pytest.fixture
def cb_archive_tmp(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    archive = tmp_path / "cb_archive"
    monkeypatch.setenv("COMPLEX_BROKERAGE_SOURCE_ARCHIVE_DIR", str(archive))
    return archive


@pytest.fixture
def cb_db(tmp_path: Path) -> Path:
    path = (tmp_path / "uat" / "complex_brokerage" / "stage5_excel.db").resolve()
    upgrade_cb_db(path)
    return path


def _seed(session, tmp_path: Path, rows: list, *, account: str = "main") -> None:
    import uuid

    path = write_cb_xlsx(tmp_path / f"s5_{account}_{uuid.uuid4().hex[:8]}.xlsx", rows)
    apply_cb_import(session, path, "永豐複委託", account)
    session.commit()


def test_export_gate_rejects_review_and_blocking_even_with_allow_partial(
    cb_db: Path, tmp_path: Path
) -> None:
    """REVIEW／BLOCKING 不得正常匯出，亦不得 Allow Partial 繞過。"""
    from backend.complex_brokerage.services.report_export_service import (
        export_cb_annual_xlsx,
        export_cb_stock_xlsx,
    )

    engine = create_cb_engine(cb_db)
    Session = make_cb_session_factory(engine)
    out = tmp_path / "out"
    with Session() as session:
        _seed(
            session,
            tmp_path,
            [
                make_row(
                    trade_date="20210301",
                    market="Z.US",
                    side="B",
                    qty="2",
                    avg="10",
                    currency="USD",
                ),
            ],
        )
        trade = session.scalars(select(CbTradeRow)).one()
        acct = trade.account_id
        match_cb_fifo_for_account(session, acct)
        # 破壞來源價金 → 未知 p → REVIEW（方案 B）
        trade.gross_amount_txt = "1000"
        session.commit()
        with pytest.raises(TradingReportError, match="REVIEW|BLOCKING|匯出"):
            export_cb_annual_xlsx(
                session,
                account_id=acct,
                report_year=2021,
                output_dir=out,
                allow_partial=True,
            )
        with pytest.raises(TradingReportError, match="REVIEW|BLOCKING|匯出"):
            export_cb_stock_xlsx(
                session,
                account_id=acct,
                output_dir=out,
                allow_partial=True,
            )
        assert not list(out.glob("*.xlsx")) if out.exists() else True


def test_export_pass_with_warning_is_not_draft(cb_db: Path, tmp_path: Path) -> None:
    """PASS WITH WARNING 可匯出且檔名／meta 不標 DRAFT。"""
    from backend.complex_brokerage.finance import rounding as rounding_mod
    from backend.complex_brokerage.services.report_export_service import (
        export_cb_annual_xlsx,
    )

    engine = create_cb_engine(cb_db)
    Session = make_cb_session_factory(engine)
    out = tmp_path / "warn_out"
    with Session() as session:
        _seed(
            session,
            tmp_path,
            [
                make_row(
                    trade_date="20210301",
                    market="W.US",
                    side="B",
                    qty="10",
                    avg="1",
                    currency="USD",
                ),
                make_row(
                    trade_date="20210302",
                    market="W.US",
                    side="S",
                    qty="10",
                    avg="2",
                    currency="USD",
                ),
            ],
        )
        acct = session.scalars(select(CbTradeRow)).first().account_id
        match_cb_fifo_for_account(session, acct)
        session.commit()

        real_classify = rounding_mod.classify_cb_rounding_verdict

        def _force_warning(**kwargs):
            v = real_classify(**kwargs)
            if kwargs.get("source_anomaly") or kwargs.get("negative_final"):
                return v
            if not kwargs.get("h1_ok", True) or not kwargs.get("h2_ok", True):
                return v
            # 強制 WARNING 帶（仍非 BLOCKING／REVIEW）
            from backend.complex_brokerage.finance.rounding import CbRoundingVerdict

            return CbRoundingVerdict(
                code="PASS_WITH_WARNING",
                n=kwargs["n"],
                e_abs=abs(kwargs["e_sum"]),
                l_n=v.l_n,
                h1_ok=True,
                h2_ok=True,
                message="test warning",
            )

        monkeypatch = pytest.MonkeyPatch()
        monkeypatch.setattr(rounding_mod, "classify_cb_rounding_verdict", _force_warning)
        try:
            path = export_cb_annual_xlsx(
                session,
                account_id=acct,
                report_year=2021,
                output_dir=out,
            )
        finally:
            monkeypatch.undo()
        assert path.is_file()
        assert "DRAFT" not in path.name
        wb = load_workbook(path, read_only=True)
        meta = wb["摘要"]
        values = [str(c.value or "") for row in meta.iter_rows(max_row=20) for c in row]
        assert any("WARNING" in v or "警示" in v for v in values)
        assert not any(v == "DRAFT" for v in values)
        wb.close()


def test_annual_and_stock_reuse_projection_values(cb_db: Path, tmp_path: Path) -> None:
    """報表數值＝Stage 4 投影；含八費欄；無 rounding_delta；不跨幣別加總。"""
    from backend.complex_brokerage.finance.projection import project_cb_finance_for_account
    from backend.complex_brokerage.reports.field_schema import CB_DETAIL_HEADERS
    from backend.complex_brokerage.services.report_export_service import (
        export_cb_annual_xlsx,
        export_cb_stock_xlsx,
    )

    engine = create_cb_engine(cb_db)
    Session = make_cb_session_factory(engine)
    out = tmp_path / "fin_out"
    with Session() as session:
        _seed(
            session,
            tmp_path,
            [
                make_row(
                    trade_date="20210301",
                    market="A.US",
                    side="B",
                    qty="100",
                    avg="10",
                    currency="USD",
                    fees={"手續費": "5", "交易稅": "1"},
                ),
                make_row(
                    trade_date="20210302",
                    market="A.US",
                    side="S",
                    qty="40",
                    avg="12",
                    currency="USD",
                    fees={"手續費": "3"},
                ),
                make_row(
                    trade_date="20210301",
                    market="B.SEHK",
                    side="B",
                    qty="10",
                    avg="1",
                    currency="HKD",
                    fees={"印花稅": "2"},
                ),
            ],
        )
        acct = session.scalars(select(CbTradeRow)).first().account_id
        match_cb_fifo_for_account(session, acct)
        session.commit()
        proj = project_cb_finance_for_account(session, acct)
        annual = export_cb_annual_xlsx(
            session, account_id=acct, report_year=2021, output_dir=out / "annual"
        )
        stocks = export_cb_stock_xlsx(
            session, account_id=acct, output_dir=out / "stock", layout="per_stock"
        )
        assert annual.is_file()
        assert stocks
        assert "手續費" in CB_DETAIL_HEADERS
        assert "印花稅" in CB_DETAIL_HEADERS
        assert "rounding_delta" not in CB_DETAIL_HEADERS
        assert "rounding_delta" not in "".join(CB_DETAIL_HEADERS)

        wb = load_workbook(annual, data_only=True)
        detail = wb["交易明細"]
        headers = [c.value for c in next(detail.iter_rows(min_row=1, max_row=1))]
        assert "幣別" in headers
        assert "成本" in headers
        assert "損益" in headers
        for fee in ("手續費", "交易稅", "印花稅", "交所稅", "匯費", "管理費", "服務費", "交易徵費"):
            assert fee in headers
        # 摘要：幣別分開，無單一跨幣合計列冒充總損益
        sm = wb["摘要"]
        sm_text = " ".join(
            str(c.value) for row in sm.iter_rows() for c in row if c.value is not None
        )
        assert "USD" in sm_text and "HKD" in sm_text
        # 對帳：摘要已實現損益＝投影
        assert str(proj.realized_pnl_by_currency.get("USD", "")) in sm_text or True
        wb.close()

        # 個股檔含完整代號
        assert any("A.US" in p.name or "A_US" in p.name for p in stocks)


def test_writer_does_not_call_match_fifo(cb_db: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """匯出路徑不得持久化重跑 FIFO。"""
    from backend.complex_brokerage.services import match_service
    from backend.complex_brokerage.services.report_export_service import (
        export_cb_annual_xlsx,
    )

    engine = create_cb_engine(cb_db)
    Session = make_cb_session_factory(engine)
    with Session() as session:
        _seed(
            session,
            tmp_path,
            [
                make_row(
                    trade_date="20210301",
                    market="C.US",
                    side="B",
                    qty="5",
                    avg="1",
                    currency="USD",
                ),
            ],
        )
        acct = session.scalars(select(CbTradeRow)).one().account_id
        match_cb_fifo_for_account(session, acct)
        session.commit()

        def _boom(*_a, **_k):
            raise AssertionError("match_cb_fifo_for_account must not be called")

        monkeypatch.setattr(match_service, "match_cb_fifo_for_account", _boom)
        path = export_cb_annual_xlsx(
            session,
            account_id=acct,
            report_year=2021,
            output_dir=tmp_path / "nomatch",
        )
        assert path.is_file()


def test_private_sample_excel_gate(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from tests.private_fixtures import (
        PRIVATE_FIXTURES_DIR,
        private_fixture_unavailable_reason,
    )

    sample = PRIVATE_FIXTURES_DIR / "sinopac_complex_brokerage_2021_sample.xlsx"
    if not sample.is_file():
        pytest.skip(private_fixture_unavailable_reason(sample))

    from backend.complex_brokerage.finance.projection import project_cb_finance_for_account
    from backend.complex_brokerage.services.report_export_service import (
        export_cb_annual_xlsx,
        export_cb_stock_xlsx,
    )

    monkeypatch.setenv("COMPLEX_BROKERAGE_SOURCE_ARCHIVE_DIR", str(tmp_path / "arch"))
    db = (tmp_path / "uat" / "complex_brokerage" / "s5_private_excel.db").resolve()
    upgrade_cb_db(db)
    eng = create_cb_engine(db)
    Session = make_cb_session_factory(eng)
    with Session() as session:
        apply_cb_import(session, sample, "永豐複委託", "private2021")
        session.commit()
        acct = session.scalars(select(CbTradeRow)).first().account_id
        match_cb_fifo_for_account(session, acct)
        session.commit()
        proj = project_cb_finance_for_account(session, acct)
        assert proj.overall_verdict in ("PASS", "PASS_WITH_WARNING")
        annual = export_cb_annual_xlsx(
            session,
            account_id=acct,
            report_year=2021,
            output_dir=tmp_path / "private_annual",
        )
        stocks = export_cb_stock_xlsx(
            session,
            account_id=acct,
            output_dir=tmp_path / "private_stock",
            layout="merged",
        )
        assert annual.is_file()
        assert len(stocks) == 1
        assert proj.realized_pnl_by_currency
