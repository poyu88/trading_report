"""FR-14 Stage 6 Owner UAT Blocking Fix：選單停留／匯入提示／路徑錯誤。

SOURCE: SYNTHETIC_CONTRACT（＋可選私人 Sample 互動 E2E）
Formal TW／CB DB：NOT TOUCHED
"""

from __future__ import annotations

import inspect
from pathlib import Path

import pytest
from sqlalchemy import func, select

from backend.complex_brokerage.db.models import (
    CbAllocationRun,
    CbFifoAllocation,
    CbTradeRow,
)
from backend.complex_brokerage.db.session import (
    create_cb_engine,
    make_cb_session_factory,
    upgrade_cb_db,
)
from tests.fr14_cb_fixtures import make_row, write_cb_xlsx
from tests.private_fixtures import (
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
    path = (tmp_path / "uat" / "complex_brokerage" / "s6_ux.db").resolve()
    upgrade_cb_db(path)
    return path


def _answers(monkeypatch, seq: list[str]) -> None:
    it = iter(seq)

    def _inp(*_a, **_k):
        try:
            return next(it)
        except StopIteration as exc:
            raise AssertionError("input exhausted — missing pause Enter?") from exc

    monkeypatch.setattr("builtins.input", _inp)


def test_ux_01_missing_file_pauses_with_reason(cb_db: Path, tmp_path: Path, monkeypatch, capsys) -> None:
    from backend import cli as cli_mod

    settings = type("S", (), {"output_dir": str(tmp_path / "out"), "input_dir": str(tmp_path)})()
    # 1=手動路徑 → 不存在檔 → 須 pause Enter
    _answers(monkeypatch, ["1", str(tmp_path / "no_such.xlsx"), ""])
    cli_mod._menu_cb_import(cb_db, settings)
    out = capsys.readouterr().out
    assert "找不到" in out or "不存在" in out or "無法讀取" in out
    assert "xlsx" in out.lower() or "永豐" in out or "格式" in out


def test_ux_02_empty_db_fifo_pauses(cb_db: Path, tmp_path: Path, monkeypatch, capsys) -> None:
    from backend import cli as cli_mod

    settings = type("S", (), {"output_dir": str(tmp_path / "out")})()
    calls: list[str] = []

    def _inp(prompt: str = "", *_a, **_k):
        calls.append(str(prompt))
        return ""

    monkeypatch.setattr("builtins.input", _inp)
    cli_mod._menu_cb_fifo(cb_db, settings)
    out = capsys.readouterr().out
    assert "尚無" in out or "請先匯入" in out
    assert any("Enter" in c or "返回" in c for c in calls), calls


def test_ux_03_cancel_import_pauses_no_write(cb_db: Path, tmp_path: Path, monkeypatch) -> None:
    from backend import cli as cli_mod

    path = write_cb_xlsx(tmp_path / "c.xlsx", [make_row()])
    settings = type("S", (), {"output_dir": str(tmp_path / "out"), "input_dir": str(tmp_path)})()
    _answers(
        monkeypatch,
        [
            "1",  # manual path
            str(path),
            "永豐複委託",
            "main",
            "n",  # cancel apply
            "",  # pause
        ],
    )
    cli_mod._menu_cb_import(cb_db, settings)
    Session = make_cb_session_factory(create_cb_engine(cb_db))
    with Session() as session:
        assert (session.scalar(select(func.count()).select_from(CbTradeRow)) or 0) == 0


def test_ux_04_import_prompts_document_format() -> None:
    from backend import cli as cli_mod

    src = inspect.getsource(cli_mod._menu_cb_import)
    assert "xlsx" in src.lower() or "XLSX" in src
    assert "sinopac" in src.lower() or "永豐" in src
    assert "_cb_wait_return" in src or "按 Enter" in src


def test_ux_05_export_prints_full_path_and_count(
    cb_db: Path, tmp_path: Path, monkeypatch, capsys
) -> None:
    from backend import cli as cli_mod
    from backend.complex_brokerage.services.import_service import apply_cb_import
    from backend.complex_brokerage.services.match_service import match_cb_fifo_for_account

    path = write_cb_xlsx(
        tmp_path / "e.xlsx",
        [
            make_row(trade_date="20210301", market="NVDA.US", side="B", qty="10", avg="100", currency="USD"),
            make_row(trade_date="20210315", market="NVDA.US", side="S", qty="10", avg="110", currency="USD"),
        ],
    )
    engine = create_cb_engine(cb_db)
    Session = make_cb_session_factory(engine)
    with Session() as session:
        apply_cb_import(session, path, "永豐複委託", "main")
        acct = session.scalars(select(CbTradeRow)).first().account_id
        match_cb_fifo_for_account(session, acct)
        session.commit()

    out_dir = tmp_path / "uat_out"
    out_dir.mkdir()
    settings = type("S", (), {"output_dir": str(out_dir)})()
    # account 1, year 2021, as-of Enter, report-version Enter＝legacy,
    # Enter default out, y 確認, n 不開資料夾, pause
    _answers(monkeypatch, ["1", "2021", "", "", "", "y", "n", ""])
    cli_mod._menu_cb_annual_report(cb_db, settings)
    text = capsys.readouterr().out
    assert "1" in text and ("檔" in text or "匯出" in text)
    assert str(out_dir.resolve()) in text or any(
        p.resolve().as_posix() in text.replace("\\", "/")
        for p in out_dir.glob("*.xlsx")
    )
    assert list(out_dir.glob("*.xlsx"))


def test_ux_06_interactive_menu_e2e_private_sample(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    """單一互動選單 session：匯入→FIFO→財務→年報／分檔／合併（私人 Sample）。"""
    sample = PRIVATE_FIXTURES_DIR / "sinopac_complex_brokerage_2021_sample.xlsx"
    if not sample.is_file():
        pytest.skip(private_fixture_unavailable_reason(sample))

    from backend import cli as cli_mod

    cb_db = (tmp_path / "uat" / "complex_brokerage" / "owner_e2e.db").resolve()
    upgrade_cb_db(cb_db)
    out_root = tmp_path / "output" / "uat_complex_brokerage" / "owner_e2e"
    annual = out_root / "annual"
    per = out_root / "stock_per"
    merged = out_root / "stock_merged"
    for d in (annual, per, merged):
        d.mkdir(parents=True)

    monkeypatch.setenv("COMPLEX_BROKERAGE_DB_PATH", str(cb_db))
    monkeypatch.setattr(
        cli_mod,
        "load_workflow_settings",
        lambda: type(
            "S",
            (),
            {"output_dir": str(out_root), "input_dir": str(tmp_path / "input")},
        )(),
    )
    monkeypatch.setattr(cli_mod, "clear_terminal_if_tty", lambda: None)
    monkeypatch.setattr(
        "backend.cli_shell.menu_shell.clear_terminal_if_tty", lambda: None
    )

    # FR-18 共通編號：1 匯入／5 FIFO／6 財務／9 年報／10 個股／0 返回
    seq = [
        "1",  # import
        "2",  # private sample
        "永豐複委託",
        "owner_uat",
        "y",
        "",
        "5",  # fifo
        "1",
        "y",
        "",
        "6",  # finance
        "1",
        "",
        "9",  # annual
        "1",
        "2021",
        "",  # as-of Enter＝今天
        "",  # report version Enter＝legacy
        str(annual),
        "y",
        "",
        "10",  # stock per
        "1",
        "1",
        "",  # report version Enter＝legacy
        str(per),
        "y",
        "",
        "10",  # stock merged
        "1",
        "2",
        "",  # report version Enter＝legacy
        str(merged),
        "y",
        "",
        "0",  # leave CB menu
    ]
    _answers(monkeypatch, seq)
    cli_mod._run_cb_workflow_menu()

    Session = make_cb_session_factory(create_cb_engine(cb_db))
    with Session() as session:
        n_trades = session.scalar(select(func.count()).select_from(CbTradeRow)) or 0
        n_runs = session.scalar(select(func.count()).select_from(CbAllocationRun)) or 0
        n_alloc = session.scalar(select(func.count()).select_from(CbFifoAllocation)) or 0
    assert n_trades == 36
    assert n_runs >= 1
    assert n_alloc == 19
    assert list(annual.glob("*.xlsx"))
    assert list(per.glob("*.xlsx"))
    assert len(list(merged.glob("*.xlsx"))) == 1
    text = capsys.readouterr().out
    assert "PASS" in text
    assert "36" in text or "交易 36" in text or "trades=36" in text
    assert "matched=19" in text or "19" in text
