"""FR-14 Stage 4：複委託財務投影（CB-FEE／FRAG／NET 合成）。

SOURCE: SYNTHETIC_CONTRACT
Formal TW／CB DB：NOT TOUCHED
不實作正式 Excel Writer／完整 CLI。
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from backend.complex_brokerage.db.models import CbTradeRow
from backend.complex_brokerage.db.session import (
    create_cb_engine,
    make_cb_session_factory,
    upgrade_cb_db,
)
from backend.complex_brokerage.finance.projection import project_cb_finance_for_account
from backend.complex_brokerage.finance.rounding import (
    WARNING_W,
    allocate_cb_fragment_gross,
    classify_cb_rounding_verdict,
    management_limit_l,
    q2_half_up,
    source_difference_limit_l_s,
    validate_cb_source_gross,
)
from backend.complex_brokerage.services.import_service import apply_cb_import
from backend.complex_brokerage.services.match_service import match_cb_fifo_for_account
from backend.db.session import init_db as init_tw_db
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
    path = (tmp_path / "uat" / "complex_brokerage" / "stage4_fin.db").resolve()
    upgrade_cb_db(path)
    return path


def _seed(session, tmp_path: Path, rows: list, *, account: str = "main"):
    import uuid

    path = write_cb_xlsx(tmp_path / f"s4_{account}_{uuid.uuid4().hex[:8]}.xlsx", rows)
    apply_cb_import(session, path, "永豐複委託", account)
    session.commit()


# --- CB-FRAG／門檻（純函式）---


def test_cb_frag_01_single_fragment_uses_source_gross() -> None:
    r = allocate_cb_fragment_gross(Decimal("10.125"), Decimal("101.25"), [10])
    assert r.final_gross == [Decimal("101.25")]
    assert r.conservation_ok is True
    assert r.verdict.code == "PASS"


def test_cb_frag_02_03_multi_positive_negative_last_absorbs_c() -> None:
    # 選使 HALF_UP 產生非零 e_i 的價格；來源＝整筆 HALF_UP（可解釋）
    price = Decimal("1.005")
    qtys = [1, 1, 1]
    whole = Decimal(sum(qtys)) * price
    source = q2_half_up(whole)
    r = allocate_cb_fragment_gross(price, source, qtys)
    assert r.conservation_ok is True
    assert sum(r.final_gross, Decimal(0)) == source
    assert r.applied_last_fragment_correction is True
    assert r.final_gross[-1] == r.rounded[-1] + r.correction_c
    assert r.correction_c == r.source_diff + r.e_sum
    # 三者為獨立欄位（數值可偶然相等，但必須分開暴露）
    assert hasattr(r, "source_diff") and hasattr(r, "e_sum") and hasattr(r, "correction_c")


def test_cb_frag_04_abs_ei_half_cent_ok() -> None:
    # exact 以 .xx5 產生 |e_i|=0.005
    price = Decimal("0.105")
    # 1 * 0.105 = 0.105 → HALF_UP 0.11；e = -0.005
    whole = Decimal(2) * price
    source = q2_half_up(whole)  # 0.21
    r = allocate_cb_fragment_gross(price, source, [1, 1])
    assert all(abs(e) <= Decimal("0.005") for e in r.e_i)
    assert r.verdict.code in ("PASS", "PASS_WITH_WARNING", "REVIEW_REQUIRED")
    assert r.verdict.code != "BLOCKING"


def test_cb_frag_18b_threshold_classifier_only() -> None:
    v = classify_cb_rounding_verdict(
        n=10,
        e_i=[Decimal("0.005")] * 10,
        e_sum=Decimal("0.05"),
        h1_ok=True,
        h2_ok=True,
        source_anomaly=False,
        negative_final=False,
    )
    assert v.code == "PASS"
    assert management_limit_l(10) == Decimal("0.05")
    assert management_limit_l(11) == Decimal("0.055")
    assert management_limit_l(12) == Decimal("0.055")
    assert management_limit_l(13) == Decimal("0.06")
    assert management_limit_l(14) == Decimal("0.06")
    assert WARNING_W == Decimal("0.05")


def test_cb_frag_08_h1_violation_blocking_no_silent_fix() -> None:
    # 強制：用無法由 HALF_UP 解釋的 rounded 差異——透過超大 C＋破壞 H1
    # 直接測 classifier
    v = classify_cb_rounding_verdict(
        n=2,
        e_i=[Decimal("0.01"), Decimal(0)],
        e_sum=Decimal("0.01"),
        h1_ok=False,
        h2_ok=True,
        source_anomaly=False,
        negative_final=False,
    )
    assert v.code == "BLOCKING"


def test_cr_b01_unexplained_source_gross_blocking_no_silent_c() -> None:
    """CR-B01：已確認精度下，明顯不合理來源差 → BLOCKING，不得靜默補 C。

    Independent CR FAIL＠`692e876`：unit_price=10, qtys=[1,1], source_gross=1000
    """
    r = allocate_cb_fragment_gross(
        Decimal(10),
        Decimal(1000),
        [1, 1],
        unit_price_precision=0,
        unit_price_rounding="nearest",
    )
    assert r.e_sum == Decimal(0)
    assert r.source_diff == Decimal(980)
    assert r.correction_c == r.source_diff + r.e_sum
    assert r.verdict.code == "BLOCKING"
    assert r.applied_last_fragment_correction is False
    assert r.rounding_delta == Decimal(0)
    assert r.final_gross == r.rounded
    assert r.conservation_ok is False


def test_cb_frag_14_s_e_c_identity_and_normal_half_up_source() -> None:
    """整筆 HALF_UP 一致：來源通過；S／E／C 分離且 C＝S＋E。"""
    price = Decimal("1.005")
    qtys = [1, 1, 1]
    whole = Decimal(sum(qtys)) * price
    source = q2_half_up(whole)
    r = allocate_cb_fragment_gross(price, source, qtys)  # 無需 p
    assert r.correction_c == r.source_diff + r.e_sum
    assert r.verdict.code == "PASS"
    assert r.applied_last_fragment_correction is True
    assert sum(r.final_gross, Decimal(0)) == source
    assert r.conservation_ok is True


def test_source_policy_normal_precision_diff_within_l_s() -> None:
    """已確認 nearest＋p：正常來源精度差 |S|≤L_S 不得誤判 BLOCKING。"""
    price = Decimal("10.00")
    qty = 100
    # L_S = 100 * 10^(-2)/2 + 0.005 = 0.505
    l_s = source_difference_limit_l_s(quantity=qty, unit_price_precision=2)
    assert l_s == Decimal("0.505")
    whole = Decimal(qty) * price
    source = whole + Decimal("0.40")  # 非 HALF_UP 一致，但在 L_S 內
    assert source != q2_half_up(whole)
    r = allocate_cb_fragment_gross(
        price,
        source,
        [60, 40],
        unit_price_precision=2,
        unit_price_rounding="nearest",
    )
    assert abs(r.source_diff) <= l_s
    assert r.verdict.code in ("PASS", "PASS_WITH_WARNING")
    assert r.applied_last_fragment_correction is True
    assert sum(r.final_gross, Decimal(0)) == source


def test_source_policy_boundary_and_over_l_s() -> None:
    """正負邊界：|S|＝L_S 通過；超過 → BLOCKING。"""
    price = Decimal(10)
    qty = 2
    l_s = source_difference_limit_l_s(quantity=qty, unit_price_precision=0)
    # L_S = 2*1/2 + 0.005 = 1.005
    assert l_s == Decimal("1.005")
    whole = Decimal(qty) * price
    at = allocate_cb_fragment_gross(
        price,
        whole + l_s,
        [1, 1],
        unit_price_precision=0,
        unit_price_rounding="nearest",
    )
    assert at.verdict.code in ("PASS", "PASS_WITH_WARNING")
    assert at.applied_last_fragment_correction is True
    over = allocate_cb_fragment_gross(
        price,
        whole + l_s + Decimal("0.001"),
        [1, 1],
        unit_price_precision=0,
        unit_price_rounding="nearest",
    )
    assert over.verdict.code == "BLOCKING"
    assert over.applied_last_fragment_correction is False
    neg = allocate_cb_fragment_gross(
        price,
        whole - l_s - Decimal("0.001"),
        [1, 1],
        unit_price_precision=0,
        unit_price_rounding="nearest",
    )
    assert neg.verdict.code == "BLOCKING"


def test_source_policy_unknown_precision_review_no_silent_c() -> None:
    """未確認精度 → REVIEW REQUIRED；不得靜默補 C。"""
    r = allocate_cb_fragment_gross(Decimal(10), Decimal(1000), [1, 1])
    assert r.verdict.code == "REVIEW_REQUIRED"
    assert r.applied_last_fragment_correction is False
    assert r.final_gross == r.rounded
    assert r.conservation_ok is False
    v = validate_cb_source_gross(
        source_gross=Decimal(1000),
        quantity=2,
        unit_price=Decimal(10),
    )
    assert v.status == "REVIEW_REQUIRED"


def test_cr_b01_positive_negative_source_anomaly_and_low_n_large_c() -> None:
    """正／負來源異常（已確認 p）與低 N 大額 C 皆 BLOCKING、不套用 C。"""
    pos = allocate_cb_fragment_gross(
        Decimal(10),
        Decimal(1000),
        [1, 1],
        unit_price_precision=0,
        unit_price_rounding="nearest",
    )
    neg = allocate_cb_fragment_gross(
        Decimal(10),
        Decimal(1),
        [1, 1],
        unit_price_precision=0,
        unit_price_rounding="nearest",
    )
    for r in (pos, neg):
        assert r.correction_c == r.source_diff + r.e_sum
        assert r.verdict.code == "BLOCKING"
        assert r.applied_last_fragment_correction is False
        assert r.final_gross == r.rounded


def test_cb_frag_01_single_fragment_source_anomaly_still_blocks() -> None:
    """單片段仍採來源價金；已確認 p 且超 L_S → BLOCKING。"""
    r = allocate_cb_fragment_gross(
        Decimal(10),
        Decimal(1000),
        [1],
        unit_price_precision=0,
        unit_price_rounding="nearest",
    )
    assert r.final_gross == [Decimal(1000)]
    assert r.verdict.code == "BLOCKING"
    assert r.source_diff == Decimal(990)
    assert r.conservation_ok is False


def test_cb_frag_01_single_fragment_unknown_precision_review() -> None:
    """單片段仍採來源價金；精度未確認 → REVIEW，不覆寫價金。"""
    r = allocate_cb_fragment_gross(Decimal(10), Decimal(1000), [1])
    assert r.final_gross == [Decimal(1000)]
    assert r.verdict.code == "REVIEW_REQUIRED"


def test_cb_frag_17_last_fragment_local_pnl_rate_not_auto_block() -> None:
    """合理 C 承接後局部損益率差異不因相對％升級為 REVIEW／BLOCKING。"""
    price = Decimal(100)
    qtys = [1, 1]
    whole = Decimal(sum(qtys)) * price
    source = q2_half_up(whole)
    r = allocate_cb_fragment_gross(price, source, qtys)
    assert r.verdict.code in ("PASS", "PASS_WITH_WARNING", "REVIEW_REQUIRED")
    assert r.verdict.code != "BLOCKING"


def test_cb_frag_09_13_warning_and_review_bands() -> None:
    # WARNING: W < |E| ≤ L(N)
    v_w = classify_cb_rounding_verdict(
        n=12,
        e_i=[],
        e_sum=Decimal("0.052"),
        h1_ok=True,
        h2_ok=True,
        source_anomaly=False,
        negative_final=False,
    )
    assert v_w.code == "PASS_WITH_WARNING"
    # REVIEW: L(N) < |E| ≤ N*0.005
    v_r = classify_cb_rounding_verdict(
        n=12,
        e_i=[],
        e_sum=Decimal("0.058"),
        h1_ok=True,
        h2_ok=True,
        source_anomaly=False,
        negative_final=False,
    )
    assert v_r.code == "REVIEW_REQUIRED"
    # 理論上限突破
    v_b = classify_cb_rounding_verdict(
        n=12,
        e_i=[],
        e_sum=Decimal("0.07"),
        h1_ok=True,
        h2_ok=True,
        source_anomaly=False,
        negative_final=False,
    )
    assert v_b.code == "BLOCKING"


# --- 整合：費用／配對投影 ---


def test_cb_fee_01_08_first_fragment_fees_and_formulas(cb_db: Path, tmp_path: Path) -> None:
    engine = create_cb_engine(cb_db)
    Session = make_cb_session_factory(engine)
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
            ],
        )
        acct = session.scalars(select(CbTradeRow)).first().account_id
        match_cb_fifo_for_account(session, acct)
        session.commit()
        proj = project_cb_finance_for_account(session, acct)
        matched_sells = [f for f in proj.fragments if f.kind == "MATCHED" and f.side == "SELL"]
        matched_buys = [f for f in proj.fragments if f.kind == "MATCHED" and f.side == "BUY"]
        unsold = [f for f in proj.fragments if f.kind == "UNSOLD_BUY"]
        assert matched_sells and matched_buys and unsold
        # 賣出第一片段承擔賣出八費
        assert matched_sells[0].fees.fee_total == Decimal(3)
        assert matched_sells[0].sell_income == matched_sells[0].gross - Decimal(3)
        # 買進：第一片段（matched）承擔買進費用
        first_buy = next(f for f in matched_buys if f.is_first_fee_fragment)
        assert first_buy.fees.fee_total == Decimal(6)
        assert first_buy.buy_cost == first_buy.gross + Decimal(6)
        # 未結清不再重複費用
        assert all(u.fees.fee_total == 0 for u in unsold)
        assert unsold[0].buy_cost == unsold[0].gross
        assert proj.overall_verdict in ("PASS", "PASS_WITH_WARNING", "REVIEW_REQUIRED", "BLOCKING")


def test_fee_only_change_updates_finance_without_new_fifo_run(
    cb_db: Path, tmp_path: Path
) -> None:
    engine = create_cb_engine(cb_db)
    Session = make_cb_session_factory(engine)
    with Session() as session:
        _seed(
            session,
            tmp_path,
            [
                make_row(
                    trade_date="20210301",
                    market="B.US",
                    side="B",
                    qty="10",
                    avg="2",
                    currency="USD",
                    fees={"手續費": "1"},
                ),
            ],
        )
        trade = session.scalars(select(CbTradeRow)).one()
        acct = trade.account_id
        run, _ = match_cb_fifo_for_account(session, acct)
        session.commit()
        before = project_cb_finance_for_account(session, acct)
        cost_before = before.remaining_cost_by_currency["USD"]
        trade.commission_txt = "9"
        session.commit()
        after = project_cb_finance_for_account(session, acct)
        assert after.run_id == run.id
        assert after.run_current is True
        assert after.remaining_cost_by_currency["USD"] == cost_before + Decimal(8)


def test_as_of_and_repeat_projection_stable(cb_db: Path, tmp_path: Path) -> None:
    engine = create_cb_engine(cb_db)
    Session = make_cb_session_factory(engine)
    with Session() as session:
        _seed(
            session,
            tmp_path,
            [
                make_row(trade_date="20200101", market="C.US", side="B", qty="50", avg="1", currency="USD"),
                make_row(trade_date="20210101", market="C.US", side="S", qty="20", avg="2", currency="USD"),
                make_row(trade_date="20220101", market="C.US", side="S", qty="10", avg="3", currency="USD"),
            ],
        )
        acct = session.scalars(select(CbTradeRow)).first().account_id
        match_cb_fifo_for_account(session, acct)
        session.commit()
        p1 = project_cb_finance_for_account(session, acct, as_of=date(2021, 6, 1))
        p2 = project_cb_finance_for_account(session, acct, as_of=date(2021, 6, 1))
        assert [(f.trade_id, f.quantity, f.gross) for f in p1.fragments] == [
            (f.trade_id, f.quantity, f.gross) for f in p2.fragments
        ]
        # as-of 不含 2022 賣出
        assert all(f.trade_date <= date(2021, 6, 1) for f in p1.fragments if f.kind == "MATCHED" and f.side == "SELL")


def test_multi_currency_isolation_finance(cb_db: Path, tmp_path: Path) -> None:
    engine = create_cb_engine(cb_db)
    Session = make_cb_session_factory(engine)
    with Session() as session:
        _seed(
            session,
            tmp_path,
            [
                make_row(trade_date="20210301", market="D.US", side="B", qty="10", avg="1", currency="USD"),
                make_row(trade_date="20210302", market="D.US", side="S", qty="10", avg="2", currency="USD"),
            ],
            account="usd",
        )
        _seed(
            session,
            tmp_path,
            [
                make_row(trade_date="20210301", market="D.US", side="B", qty="10", avg="1", currency="HKD"),
            ],
            account="hkd",
        )
        accts = {
            t.currency: t.account_id for t in session.scalars(select(CbTradeRow))
        }
        match_cb_fifo_for_account(session, accts["USD"])
        match_cb_fifo_for_account(session, accts["HKD"])
        session.commit()
        usd = project_cb_finance_for_account(session, accts["USD"])
        hkd = project_cb_finance_for_account(session, accts["HKD"])
        assert "USD" in usd.realized_pnl_by_currency
        assert "HKD" not in usd.realized_pnl_by_currency
        assert hkd.remaining_cost_by_currency.get("HKD", 0) > 0


def test_projection_review_or_blocking_not_silently_cleared(
    cb_db: Path, tmp_path: Path
) -> None:
    """精度未登錄於 Profile 時，異常來源 → REVIEW；禁止 Allow Partial 靜默放行。"""
    engine = create_cb_engine(cb_db)
    Session = make_cb_session_factory(engine)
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
        # 人為破壞來源價金；Profile 無已確認 p → REVIEW（非猜測 BLOCKING）
        trade.gross_amount_txt = "1000"
        session.commit()
        proj = project_cb_finance_for_account(session, acct)
        assert proj.overall_verdict == "REVIEW_REQUIRED"
        assert any(a.verdict.code == "REVIEW_REQUIRED" for a in proj.trade_audits)
        assert any("Allow Partial" in n for n in proj.notes)
        assert any(not a.conservation_ok for a in proj.trade_audits)


def test_projection_rejects_tw_session(tmp_path: Path) -> None:
    tw = (tmp_path / "uat" / "tw_fin" / "schema.db").resolve()
    eng = init_tw_db(tw)
    Tw = sessionmaker(bind=eng, autoflush=False, autocommit=False, future=True)
    with Tw() as session, pytest.raises(TradingReportError):
        project_cb_finance_for_account(session, "x")


def test_private_sample_finance_gate(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from tests.private_fixtures import (
        PRIVATE_FIXTURES_DIR,
        private_fixture_unavailable_reason,
    )

    sample = PRIVATE_FIXTURES_DIR / "sinopac_complex_brokerage_2021_sample.xlsx"
    if not sample.is_file():
        pytest.skip(private_fixture_unavailable_reason(sample))

    monkeypatch.setenv(
        "COMPLEX_BROKERAGE_SOURCE_ARCHIVE_DIR", str(tmp_path / "arch")
    )
    db = (tmp_path / "uat" / "complex_brokerage" / "s4_private_fin.db").resolve()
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
        assert proj.fragments
        # 八費／價金守恆：各 trade audit conservation（非 BLOCKING 時）
        for a in proj.trade_audits:
            if a.verdict.code != "BLOCKING":
                assert a.conservation_ok is True
        # 幣別彙總存在
        assert proj.remaining_cost_by_currency or proj.realized_pnl_by_currency
