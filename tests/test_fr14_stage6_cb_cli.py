"""FR-14 Stage 6：複委託 CLI／選單產品整合。

SOURCE: SYNTHETIC_CONTRACT — disposable／tmp UAT DB；非正式 TW／CB DB。
"""

from __future__ import annotations

import inspect
from pathlib import Path

import pytest
from sqlalchemy import func, select

from backend.complex_brokerage.config import DEFAULT_CB_DB_PATH, assert_cb_isolated_db_path
from backend.complex_brokerage.db.models import CbAllocationRun, CbTradeRow
from backend.complex_brokerage.db.session import (
    create_cb_engine,
    make_cb_session_factory,
    upgrade_cb_db,
)
from backend.complex_brokerage.services.match_service import match_cb_fifo_for_account
from backend.config import DEFAULT_DB_PATH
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
    path = (tmp_path / "uat" / "complex_brokerage" / "stage6_cli.db").resolve()
    upgrade_cb_db(path)
    return path


def _buy_sell_rows() -> list:
    return [
        make_row(
            trade_date="20210301",
            market="NVDA.US",
            name="NVIDIA",
            side="B",
            qty="10",
            avg="100",
            currency="USD",
            fees={"手續費": "1"},
        ),
        make_row(
            trade_date="20210315",
            market="NVDA.US",
            name="NVIDIA",
            side="S",
            qty="10",
            avg="110",
            currency="USD",
            fees={"手續費": "1"},
        ),
    ]


def test_s6_01_product_selection_and_cb_menu_exist() -> None:
    """產品選擇與 FR-18 共用 Shell；CB／TW 既有處理函式仍可呼叫。"""
    from backend import cli as cli_mod
    from backend.cli_shell.menu_catalog import product_menu_titles

    root = inspect.getsource(cli_mod._run_workflow_menu)
    assert "台股" in root
    assert "複委託" in root
    assert "離開程式" in root
    tw = inspect.getsource(cli_mod._run_tw_workflow_menu)
    assert "run_product_main_menu" in tw
    assert "TwProductAdapter" in tw
    cb = inspect.getsource(cli_mod._run_cb_workflow_menu)
    assert "run_product_main_menu" in cb
    assert "CbProductAdapter" in cb
    titles = product_menu_titles(product="CB")
    assert titles[5] == "FIFO 配對更新"
    assert titles[6] == "財務投影與驗證"
    assert titles[9] == "年度交易報表"
    assert titles[10] == "個股全歷史報表"
    assert titles[0] == "返回產品選擇"
    assert callable(cli_mod._menu_cb_import)
    assert callable(cli_mod._menu_cb_fifo)
    assert callable(cli_mod._menu_cb_finance_preview)
    assert callable(cli_mod._menu_cb_annual_report)
    assert callable(cli_mod._menu_cb_stock_report)


def test_s6_02_orchestration_does_not_reimplement_fifo_or_finance() -> None:
    import backend.complex_brokerage.services.cli_orchestration as mod

    src = inspect.getsource(mod)
    assert "run_fifo(" not in src
    assert "ROUND_HALF_UP" not in src
    assert "match_cb_fifo_for_account" in src
    assert "project_cb_finance_for_account" in src
    assert "export_cb_annual_xlsx" in src
    assert "export_cb_stock_xlsx" in src


def test_s6_03_preview_cli_has_no_db_side_effect(cb_db: Path, tmp_path: Path) -> None:
    from backend.cli import main

    path = write_cb_xlsx(tmp_path / "prev.xlsx", _buy_sell_rows())
    before = create_cb_engine(cb_db)
    Session = make_cb_session_factory(before)
    with Session() as session:
        n0 = session.scalar(select(func.count()).select_from(CbTradeRow)) or 0
    code = main(
        [
            "cb",
            "--cb-db",
            str(cb_db),
            "import",
            "preview",
            "--file",
            str(path),
        ]
    )
    assert code == 0
    with Session() as session:
        n1 = session.scalar(select(func.count()).select_from(CbTradeRow)) or 0
    assert n1 == n0 == 0


def test_s6_04_apply_cancel_no_import(cb_db: Path, tmp_path: Path, monkeypatch) -> None:
    from backend import cli as cli_mod

    path = write_cb_xlsx(tmp_path / "cancel.xlsx", _buy_sell_rows())
    answers = iter(
        [
            "1",  # 手動路徑
            str(path),
            "永豐複委託",
            "main",
            "n",  # cancel confirm
            "",  # Enter 返回
        ]
    )
    monkeypatch.setattr("builtins.input", lambda *_a, **_k: next(answers))
    cli_mod._menu_cb_import(
        cb_db, type("S", (), {"output_dir": str(tmp_path), "input_dir": str(tmp_path)})()
    )
    engine = create_cb_engine(cb_db)
    Session = make_cb_session_factory(engine)
    with Session() as session:
        assert (session.scalar(select(func.count()).select_from(CbTradeRow)) or 0) == 0


def test_s6_05_e2e_import_fifo_finance_excel(cb_db: Path, tmp_path: Path) -> None:
    from backend.cli import main

    path = write_cb_xlsx(tmp_path / "e2e.xlsx", _buy_sell_rows())
    out = tmp_path / "out"
    assert (
        main(
            [
                "cb",
                "--cb-db",
                str(cb_db),
                "import",
                "apply",
                "--file",
                str(path),
                "--broker",
                "永豐複委託",
                "--account",
                "main",
            ]
        )
        == 0
    )
    assert (
        main(
            [
                "cb",
                "--cb-db",
                str(cb_db),
                "match",
                "fifo",
                "--broker",
                "永豐複委託",
                "--account",
                "main",
            ]
        )
        == 0
    )
    code_fin = main(
        [
            "cb",
            "--cb-db",
            str(cb_db),
            "report",
            "finance",
            "--broker",
            "永豐複委託",
            "--account",
            "main",
        ]
    )
    assert code_fin == 0
    assert (
        main(
            [
                "cb",
                "--cb-db",
                str(cb_db),
                "report",
                "annual",
                "--year",
                "2021",
                "--broker",
                "永豐複委託",
                "--account",
                "main",
                "--output-dir",
                str(out),
            ]
        )
        == 0
    )
    annual = list(out.glob("*.xlsx"))
    assert annual
    assert all("DRAFT" not in p.name for p in annual)
    stock_out = tmp_path / "stock_out"
    assert (
        main(
            [
                "cb",
                "--cb-db",
                str(cb_db),
                "report",
                "stock",
                "--broker",
                "永豐複委託",
                "--account",
                "main",
                "--layout",
                "per_stock",
                "--output-dir",
                str(stock_out),
            ]
        )
        == 0
    )
    assert list(stock_out.glob("*.xlsx"))
    merged_out = tmp_path / "merged_out"
    assert (
        main(
            [
                "cb",
                "--cb-db",
                str(cb_db),
                "report",
                "stock",
                "--broker",
                "永豐複委託",
                "--account",
                "main",
                "--layout",
                "merged",
                "--output-dir",
                str(merged_out),
            ]
        )
        == 0
    )
    assert len(list(merged_out.glob("*.xlsx"))) == 1
    engine = create_cb_engine(cb_db)
    Session = make_cb_session_factory(engine)
    with Session() as session:
        assert (session.scalar(select(func.count()).select_from(CbTradeRow)) or 0) == 2
        assert (session.scalar(select(func.count()).select_from(CbAllocationRun)) or 0) >= 1


def test_s6_06_export_gate_rejects_review_even_with_allow_partial(
    cb_db: Path, tmp_path: Path
) -> None:
    from backend.cli import main
    from backend.complex_brokerage.services.import_service import apply_cb_import

    path = write_cb_xlsx(
        tmp_path / "rev.xlsx",
        [
            make_row(
                trade_date="20210301",
                market="Z.US",
                side="B",
                qty="2",
                avg="10",
                currency="USD",
            )
        ],
    )
    engine = create_cb_engine(cb_db)
    Session = make_cb_session_factory(engine)
    with Session() as session:
        apply_cb_import(session, path, "永豐複委託", "gate")
        trade = session.scalars(select(CbTradeRow)).one()
        acct = trade.account_id
        match_cb_fifo_for_account(session, acct)
        trade.gross_amount_txt = "1000"
        session.commit()
    out = tmp_path / "gate_out"
    code = main(
        [
            "cb",
            "--cb-db",
            str(cb_db),
            "report",
            "annual",
            "--year",
            "2021",
            "--broker",
            "永豐複委託",
            "--account",
            "gate",
            "--allow-partial",
            "--output-dir",
            str(out),
        ]
    )
    assert code != 0
    assert not list(out.glob("*.xlsx")) if out.exists() else True


def test_s6_07_reject_formal_db_paths(tmp_path: Path) -> None:
    from backend.cli import main

    with pytest.raises(TradingReportError):
        assert_cb_isolated_db_path(DEFAULT_CB_DB_PATH)
    with pytest.raises(TradingReportError):
        assert_cb_isolated_db_path(DEFAULT_DB_PATH)
    code = main(
        [
            "cb",
            "--cb-db",
            str(DEFAULT_CB_DB_PATH),
            "import",
            "preview",
            "--file",
            str(tmp_path / "x.xlsx"),
        ]
    )
    assert code != 0


def test_s6_08_broker_account_passed_to_services(
    cb_db: Path, tmp_path: Path, monkeypatch
) -> None:
    """券商／帳戶正確傳入 apply（不以錯誤帳戶入庫）。"""
    import backend.complex_brokerage.services.cli_orchestration as orch
    from backend.cli import main

    path = write_cb_xlsx(tmp_path / "acct.xlsx", _buy_sell_rows())
    seen: dict[str, str] = {}

    real_apply = orch.apply_cb_import_cli

    def _wrap(session, file_path, *, broker_name, account_label, profile_id=None):
        seen["broker"] = broker_name
        seen["account"] = account_label
        return real_apply(
            session,
            file_path,
            broker_name=broker_name,
            account_label=account_label,
            profile_id=profile_id or "sinopac_complex_brokerage_xlsx_v1",
        )

    monkeypatch.setattr(orch, "apply_cb_import_cli", _wrap)
    # CLI 應走 orchestration；若直接呼叫 import_service 亦須帶正確參數——改 monkeypatch cli 路徑
    import backend.cli as cli_mod

    monkeypatch.setattr(cli_mod, "apply_cb_import_cli", _wrap, raising=False)
    code = main(
        [
            "cb",
            "--cb-db",
            str(cb_db),
            "import",
            "apply",
            "--file",
            str(path),
            "--broker",
            "測試券商",
            "--account",
            "acc-A",
        ]
    )
    # 若 CLI 尚未配線，code!=0 且 seen 空 → RED
    assert code == 0
    assert seen.get("broker") == "測試券商"
    assert seen.get("account") == "acc-A"


def test_s6_09_menu_invalid_input_and_finance_preview(
    cb_db: Path, tmp_path: Path, monkeypatch, capsys
) -> None:
    from backend import cli as cli_mod
    from backend.complex_brokerage.services.import_service import apply_cb_import

    path = write_cb_xlsx(tmp_path / "fin.xlsx", _buy_sell_rows())
    engine = create_cb_engine(cb_db)
    Session = make_cb_session_factory(engine)
    with Session() as session:
        apply_cb_import(session, path, "永豐複委託", "main")
        acct = session.scalars(select(CbTradeRow)).first().account_id
        match_cb_fifo_for_account(session, acct)
        session.commit()

    # finance menu: invalid → pick account 1 → Enter 返回
    answers = iter(["x", "1", ""])
    monkeypatch.setattr("builtins.input", lambda *_a, **_k: next(answers))
    cli_mod._menu_cb_finance_preview(
        cb_db, type("S", (), {"output_dir": str(tmp_path)})()
    )
    out = capsys.readouterr().out
    assert "無效" in out or "輸入" in out
    assert "overall_verdict" in out or "PASS" in out


def test_s6_10_tw_menu_still_wired() -> None:
    """台股既有選單 handler 仍存在（無回歸）。"""
    from backend import cli as cli_mod

    assert callable(cli_mod._menu_fifo_match_update)
    assert callable(cli_mod._menu_annual_fifo_report)
    assert callable(cli_mod._menu_stock_history_report)
    assert callable(cli_mod._menu_batch_import)


def test_s6_11_cb_db_init_isolated(tmp_path: Path) -> None:
    from backend.cli import main

    db = tmp_path / "uat" / "complex_brokerage" / "init_only.db"
    code = main(["cb", "--cb-db", str(db), "db", "init"])
    assert code == 0
    assert db.is_file()
