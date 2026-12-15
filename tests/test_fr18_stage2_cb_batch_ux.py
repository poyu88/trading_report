"""FR-18 Stage 2：CB 批次匯入／追溯／FIFO freshness／選單可用性（合成測資）。"""

from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy.orm import sessionmaker

from backend.cli_shell.adapters.cb_adapter import CbProductAdapter
from backend.cli_shell.adapters.tw_adapter import TwProductAdapter
from backend.cli_shell.menu_catalog import ItemAvailability
from backend.complex_brokerage.db.session import init_cb_db, make_cb_session_factory
from backend.complex_brokerage.services.cb_batch_workflow import (
    apply_cb_batch_with_relocate,
    list_cb_buy_years,
    list_cb_import_batch_summaries,
    list_cb_symbols,
    preview_cb_fifo_freshness,
    scan_cb_candidate_files,
)
from backend.complex_brokerage.services.match_service import match_cb_fifo_for_account
from backend.services.batch_workflow_service import move_source_file_to_bucket
from tests.fr14_cb_fixtures import make_row, write_cb_xlsx


@pytest.fixture()
def cb_session_factory(tmp_path: Path) -> sessionmaker:
    path = tmp_path / "uat_cb_fr18_s2.db"
    engine = init_cb_db(path, use_alembic=True)
    return make_cb_session_factory(engine)


def _write_ok_xlsx(path: Path, *, symbol: str = "AAPL.US", year: str = "2021") -> Path:
    return write_cb_xlsx(
        path,
        [
            make_row(
                trade_date=f"{year}0305",
                market=symbol,
                name="Apple",
                side="B",
                qty="10",
                avg="100",
                currency="USD",
                settle_date=f"{year}0308",
            ),
            make_row(
                trade_date=f"{year}0601",
                market=symbol,
                name="Apple",
                side="S",
                qty="10",
                avg="120",
                currency="USD",
                settle_date=f"{year}0603",
            ),
        ],
    )


def test_fr18_s2_scan_marks_cb_ok_and_skips_buckets(tmp_path: Path) -> None:
    root = tmp_path / "input"
    root.mkdir()
    ok = _write_ok_xlsx(root / "cb_ok.xlsx")
    (root / "imported").mkdir()
    _write_ok_xlsx(root / "imported" / "already.xlsx")
    twish = root / "notes.txt"
    twish.write_text("not excel", encoding="utf-8")

    rows = scan_cb_candidate_files(root)
    names = {r.file_name for r in rows}
    assert ok.name in names
    assert "already.xlsx" not in names
    assert all(r.compatibility == "ok" for r in rows if r.file_name == ok.name)


def test_fr18_s2_batch_import_relocates_original_separate_from_archive(
    cb_session_factory: sessionmaker, tmp_path: Path
) -> None:
    root = tmp_path / "input"
    root.mkdir()
    src = _write_ok_xlsx(root / "batch1.xlsx")
    with cb_session_factory() as session:
        outcomes = apply_cb_batch_with_relocate(
            session,
            files=[src],
            input_root=root,
            broker_name="永豐複委託",
            account_label="default",
            relocate=True,
        )
        session.commit()

    assert len(outcomes) == 1
    out = outcomes[0]
    assert out.import_ok is True
    assert out.trade_count == 2
    assert out.internal_archive_path is not None
    assert Path(out.internal_archive_path).is_file()
    assert out.relocate_ok is True
    assert out.relocate_path is not None
    relocated = Path(out.relocate_path)
    assert relocated.is_file()
    assert "imported" in relocated.parts
    assert "永豐複委託" in relocated.parts
    assert not src.exists()


def test_fr18_s2_relocate_failure_does_not_rollback_import(
    cb_session_factory: sessionmaker, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "input"
    root.mkdir()
    src = _write_ok_xlsx(root / "batch2.xlsx")

    def _boom(**kwargs):
        raise OSError("simulated relocate deny")

    monkeypatch.setattr(
        "backend.complex_brokerage.services.cb_batch_workflow.move_source_file_to_bucket",
        _boom,
    )
    with cb_session_factory() as session:
        outcomes = apply_cb_batch_with_relocate(
            session,
            files=[src],
            input_root=root,
            broker_name="永豐複委託",
            account_label="default",
            relocate=True,
        )
        session.commit()
        batches = list_cb_import_batch_summaries(session)

    assert outcomes[0].import_ok is True
    assert outcomes[0].relocate_ok is False
    assert "simulated" in (outcomes[0].relocate_error or "")
    assert src.exists()  # 移置失敗，原件仍在
    assert len(batches) == 1
    assert batches[0]["trade_count"] == 2


def test_fr18_s2_trace_lists_batches_and_provenance(
    cb_session_factory: sessionmaker, tmp_path: Path
) -> None:
    from backend.complex_brokerage.services.cb_batch_workflow import list_cb_row_provenance

    root = tmp_path / "input"
    root.mkdir()
    src = _write_ok_xlsx(root / "trace.xlsx")
    with cb_session_factory() as session:
        outcomes = apply_cb_batch_with_relocate(
            session,
            files=[src],
            input_root=root,
            broker_name="永豐複委託",
            account_label="main",
            relocate=False,
        )
        session.commit()
        batches = list_cb_import_batch_summaries(session)
        assert len(batches) == 1
        rows = list_cb_row_provenance(session, outcomes[0].batch_id or "")
        assert len(rows) >= 2


def test_fr18_s2_fifo_freshness_current_stale_missing(
    cb_session_factory: sessionmaker, tmp_path: Path
) -> None:
    root = tmp_path / "input"
    root.mkdir()
    src = _write_ok_xlsx(root / "fifo.xlsx")
    with cb_session_factory() as session:
        apply_cb_batch_with_relocate(
            session,
            files=[src],
            input_root=root,
            broker_name="永豐複委託",
            account_label="default",
            relocate=False,
        )
        session.commit()
        rows = preview_cb_fifo_freshness(session)
        assert len(rows) == 1
        assert rows[0].freshness == "missing"

        match_cb_fifo_for_account(session, rows[0].account_id)
        session.commit()
        rows2 = preview_cb_fifo_freshness(session)
        assert rows2[0].freshness == "current"

        # 再匯入另一檔使 fingerprint stale
        src2 = _write_ok_xlsx(root / "fifo2.xlsx", symbol="MSFT.US")
        apply_cb_batch_with_relocate(
            session,
            files=[src2],
            input_root=root,
            broker_name="永豐複委託",
            account_label="default",
            relocate=False,
        )
        session.commit()
        rows3 = preview_cb_fifo_freshness(session)
        assert rows3[0].freshness == "stale"


def test_fr18_s2_list_buy_years_and_symbols(
    cb_session_factory: sessionmaker, tmp_path: Path
) -> None:
    root = tmp_path / "input"
    root.mkdir()
    src = _write_ok_xlsx(root / "years.xlsx", year="2021")
    src2 = _write_ok_xlsx(root / "years2.xlsx", symbol="TSLA.US", year="2022")
    with cb_session_factory() as session:
        apply_cb_batch_with_relocate(
            session,
            files=[src, src2],
            input_root=root,
            broker_name="永豐複委託",
            account_label="default",
            relocate=False,
        )
        session.commit()
        rows = preview_cb_fifo_freshness(session)
        aid = rows[0].account_id
        years = list_cb_buy_years(session, aid)
        assert 2021 in years and 2022 in years
        symbols = list_cb_symbols(session, aid)
        codes = {s for s, _ in symbols}
        assert "AAPL.US" in codes and "TSLA.US" in codes


def test_fr18_s2_adapter_availability_stage2_wired() -> None:
    cb = CbProductAdapter(Path("data/uat/complex_brokerage/cb_dev.db"))
    tw = TwProductAdapter(Path("data/uat/tw_dev.db"))
    # Stage 2 已接線項
    for n in (1, 2, 4, 5, 6, 7, 9, 10, 11, 12):
        assert cb.availability(n).status is ItemAvailability.AVAILABLE, n
    # D-03 N/A
    assert cb.availability(3).status is ItemAvailability.NOT_APPLICABLE
    assert cb.availability(8).status is ItemAvailability.NOT_APPLICABLE
    # Stage 3：D-04／D-05 已接入（不得誤標 N/A）
    assert cb.availability(13).status is ItemAvailability.AVAILABLE
    assert tw.availability(6).status is ItemAvailability.AVAILABLE
    assert tw.availability(7).status is ItemAvailability.AVAILABLE
    assert tw.availability(13).status is ItemAvailability.AVAILABLE


def test_fr18_s2_move_helper_imported_broker_bucket(tmp_path: Path) -> None:
    root = tmp_path / "input"
    root.mkdir()
    src = root / "x.xlsx"
    src.write_bytes(b"abc")
    dest = move_source_file_to_bucket(
        input_root=root,
        source_file=src,
        bucket="imported",
        broker_name="永豐複委託",
        trade_date=None,
    )
    assert dest.is_file()
    assert dest.parent.name == "永豐複委託"
    assert not src.exists()
