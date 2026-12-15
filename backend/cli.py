"""本機 CLI：db / import / match / report / audit。"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

from alembic.config import Config
from sqlalchemy import select
from sqlalchemy.orm import Session

from alembic import command
from backend.config import (
    DEFAULT_OUTPUT_DIR,
    PROJECT_ROOT,
    ensure_dev_tw_db,
    ensure_production_tw_db,
    resolve_cli_input_dir,
    resolve_cli_output_dir,
    resolve_db_path,
)
from backend.db.repositories import find_account_by_label
from backend.db.session import create_db_engine, init_db, integrity_check, make_session_factory
from backend.domain.exceptions import BlockingExceptionError, TradingReportError
from backend.services.allocation_service import match_fifo_for_account
from backend.services.backup_service import backup_database
from backend.services.batch_workflow_service import (
    MOVE_SKIPPED_BY_SETTING,
    ImportArchiveConfig,
    assert_account_cli_safe_for_batch,
    assert_cli_db_access,
    assert_isolated_db_path,
    assert_tw_import_profile_allowed,
    classify_existing_batch,
    classify_file_for_cb_import,
    detect_profile_candidates,
    evaluate_batch_exit_code,
    get_batch_archive_path,
    list_import_batch_summaries,
    load_workflow_settings,
    move_source_file_to_bucket,
    production_cli_mode,
    resolve_account_for_broker,
    save_workflow_settings,
    scan_input_files,
    set_production_cli_mode,
    verify_archive_file,
)
from backend.services.export_service import (
    export_standard_trade_template_csv,
    export_standard_trades_csv,
)
from backend.services.import_service import (
    apply_import,
    list_row_provenance,
    preview_import,
    preview_to_dict,
)
from backend.services.reconciliation import build_audit
from backend.services.report_service import generate_detail_report
from backend.services.standard_trade_csv import STANDARD_TRADE_PROFILE_ID
from backend.services.workflow_stage2_service import (
    build_year_catalog,
    execute_annual_reports_for_years,
    execute_fifo_match_for_accounts,
    format_fifo_match_account_line,
    format_fifo_match_fr16_followup_blocks,
    list_brokers_and_accounts,
    preview_fifo_match_scope,
    resolve_stage2_accounts,
    summarize_fifo_batch,
)
from backend.services.workflow_ux import (
    apply_file_selection_command,
    ask_strict_yn,
    clear_terminal_if_tty,
    ensure_unique_export_path,
    estimate_standard_trade_guard_conflicts,
    format_apply_result_block,
    format_display_number,
    format_history_timestamp,
    format_preview_summary_block,
    format_trade_type_counts_line,
    label_detect_reason,
    resolve_export_output_path,
    shorten_display_path,
)


def _tw_wait_return(message: str = "按 Enter 返回主選單…") -> None:
    """台股選單結果停留：成功／失敗／取消／空資料皆須等待確認。"""
    input(message)


def _menu_option_label(num: int, title: str, *, width: int = 2) -> str:
    """主選單選項標籤：編號靠右對齊固定寬度（委派 FR-18 共用呈現）。"""
    from backend.cli_shell.menu_render import menu_option_label

    return menu_option_label(num, title, width=width)


def _format_stock_cli_error(exc: BaseException) -> str:
    """個股報表 CLI 錯誤呈現（簡潔繁中；重用 report_error_presentation）。"""
    from backend.services.report_error_presentation import format_report_user_error

    return format_report_user_error(exc, channel="cli", report_kind="stock")


def _format_stock_menu_error(exc: BaseException) -> str:
    """個股報表選單錯誤呈現（選單操作提示）。"""
    from backend.services.report_error_presentation import format_report_user_error

    return format_report_user_error(exc, channel="menu", report_kind="stock")


def _format_annual_cli_error(exc: BaseException) -> str:
    """年度報表 CLI 錯誤呈現。"""
    from backend.services.report_error_presentation import format_report_user_error

    return format_report_user_error(exc, channel="cli", report_kind="annual")


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="trading-report", description="股票交易報表系統 CLI")
    # subparser 的 --db 必須用 SUPPRESS：若 default=None，會覆蓋 root 已指定的 --db，
    # 導致 ``prog --db PATH <cmd>`` 靜默回退正式 trading.db（隔離事故根因）。
    db_parent = argparse.ArgumentParser(add_help=False)
    db_parent.add_argument(
        "--db",
        default=argparse.SUPPRESS,
        help="SQLite 路徑（或設 TRADING_DB_PATH）",
    )
    parser.add_argument("--db", default=None, help="SQLite 路徑（或設 TRADING_DB_PATH）")
    parser.add_argument(
        "--production",
        action="store_true",
        help=(
            "正式模式：須設定 TRADING_REPORT_PRIVATE_ROOT；"
            "台股／複委託僅允許外部根下 data/trading.db 與 data/complex_brokerage.db"
            "（須置於子命令之前）"
        ),
    )
    sub = parser.add_subparsers(dest="command", required=True)

    db = sub.add_parser("db", help="資料庫操作", parents=[db_parent])
    db_sub = db.add_subparsers(dest="db_command", required=True)
    db_sub.add_parser("init", help="初始化 schema", parents=[db_parent])
    p_backup = db_sub.add_parser("backup", help="備份資料庫", parents=[db_parent])
    p_backup.add_argument("--output-dir", default=None)

    imp = sub.add_parser("import", help="匯入交易", parents=[db_parent])
    imp_sub = imp.add_subparsers(dest="import_command", required=True)
    p_prev = imp_sub.add_parser("preview", help="預覽（不入庫）", parents=[db_parent])
    p_prev.add_argument("--file", required=True)
    p_prev.add_argument("--profile", required=True)
    p_apply = imp_sub.add_parser("apply", help="入庫", parents=[db_parent])
    p_apply.add_argument("--file", required=True)
    p_apply.add_argument("--broker", required=True)
    p_apply.add_argument("--account", required=True)
    p_apply.add_argument("--profile", required=True)
    p_trace = imp_sub.add_parser("trace", help="單列來源追溯（B2）", parents=[db_parent])
    p_trace.add_argument("--batch-id", required=True, help="import_batches.id")
    p_trace.add_argument(
        "--limit",
        type=int,
        default=20,
        help="最多列出幾列（預設 20；0=全部）",
    )

    match = sub.add_parser("match", help="配對", parents=[db_parent])
    match_sub = match.add_subparsers(dest="match_command", required=True)
    p_fifo = match_sub.add_parser("fifo", help="執行 FIFO", parents=[db_parent])
    p_fifo.add_argument("--account", required=True, help="帳戶標籤")

    report = sub.add_parser("report", help="報表", parents=[db_parent])
    report_sub = report.add_subparsers(dest="report_command", required=True)
    p_detail = report_sub.add_parser("detail", help="交易明細", parents=[db_parent])
    p_detail.add_argument("--account", required=True)
    p_detail.add_argument("--output-dir", default=str(DEFAULT_OUTPUT_DIR))
    p_detail.add_argument("--allow-partial", action="store_true")

    p_annual = report_sub.add_parser("annual", help="年度 FIFO 交易明細（FR-12）", parents=[db_parent])
    p_annual.add_argument("--year", type=int, required=True, help="報表歸屬年度（買入年）")
    p_annual.add_argument("--as-of", default=None, dest="as_of", help="截止日 YYYY-MM-DD")
    p_annual.add_argument("--account", default=None, help="單一帳戶標籤")
    p_annual.add_argument("--broker", default=None, help="指定券商名稱下全部帳戶")
    p_annual.add_argument(
        "--all-accounts",
        action="store_true",
        dest="all_accounts",
        help="全部帳戶（各帳戶獨立投影後合併）",
    )
    p_annual.add_argument(
        "--allow-partial",
        action="store_true",
        dest="allow_partial",
        help="有截止日適用 blocking 時產 DRAFT（語意對齊 report detail --allow-partial）",
    )
    p_annual.add_argument("--output-dir", default=str(DEFAULT_OUTPUT_DIR))
    p_annual.add_argument(
        "--report-version",
        default="legacy",
        dest="report_version",
        help="報表版本：legacy（預設 A～W）或 v2（FR-19）",
    )

    p_stock = report_sub.add_parser(
        "stock", help="個股全歷史交易報表（FR-13）", parents=[db_parent]
    )
    p_stock.add_argument(
        "--symbol",
        action="append",
        dest="symbols",
        default=None,
        help="股票代號（可重複指定多股；保留前導零）",
    )
    p_stock.add_argument("--name", default=None, help="依名稱關鍵字選股（唯一命中才匯出）")
    p_stock.add_argument(
        "--all-symbols",
        action="store_true",
        dest="all_symbols",
        help="全部有交易紀錄之股票代號",
    )
    p_stock.add_argument(
        "--layout",
        default="per_stock",
        help="布局：per_stock（預設每股一本）或 merged（合併一本）",
    )
    p_stock.add_argument("--as-of", default=None, dest="as_of", help="截止日 YYYY-MM-DD")
    p_stock.add_argument(
        "--allow-partial",
        action="store_true",
        dest="allow_partial",
        help="有適用 blocking 時產 DRAFT（語意對齊 Stage 3／4）",
    )
    p_stock.add_argument("--output-dir", default=str(DEFAULT_OUTPUT_DIR))
    p_stock.add_argument(
        "--report-version",
        default="legacy",
        dest="report_version",
        help="報表版本：legacy（預設）或 v2（FR-19；merged 輸出 FIFO／原始雙簿）",
    )

    p_audit = sub.add_parser("audit", help="稽核摘要", parents=[db_parent])
    p_audit.add_argument("--account", required=True)

    exp = sub.add_parser("export", help="匯出標準交易／空白模板", parents=[db_parent])
    exp_sub = exp.add_subparsers(dest="export_command", required=True)
    p_trades = exp_sub.add_parser("trades", help="匯出標準化交易 CSV", parents=[db_parent])
    p_trades.add_argument("--output", required=True, help="輸出 CSV 路徑")
    p_trades.add_argument("--broker", default=None, help="過濾券商名稱")
    p_trades.add_argument("--account", default=None, help="過濾帳戶標籤")
    p_trades.add_argument("--symbol", default=None, help="過濾股票代號")
    p_trades.add_argument(
        "--trade-type",
        default=None,
        dest="trade_type",
        help="CASH／DAY_TRADE／MARGIN",
    )
    p_trades.add_argument("--date-from", default=None, dest="date_from", help="起日 YYYY-MM-DD")
    p_trades.add_argument("--date-to", default=None, dest="date_to", help="迄日 YYYY-MM-DD")
    p_tmpl = exp_sub.add_parser("template", help="匯出空白標準交易模板 CSV")
    p_tmpl.add_argument("--output", required=True, help="輸出 CSV 路徑")

    wf = sub.add_parser("workflow", help="B1-A 批次操作選單與掃描", parents=[db_parent])
    wf_sub = wf.add_subparsers(dest="workflow_command", required=True)
    p_scan = wf_sub.add_parser("scan", help="掃描 input 根目錄並自動辨識 profile", parents=[db_parent])
    p_scan.add_argument("--input-dir", default=str(PROJECT_ROOT / "input"))
    p_scan.add_argument("--recursive", action="store_true", help="是否遞迴掃描子目錄（預設否）")
    p_scan.add_argument("--json", action="store_true", dest="json_output", help="輸出 JSON")
    p_apply_batch = wf_sub.add_parser("apply-batch", help="批次預覽後套用匯入與歸檔", parents=[db_parent])
    p_apply_batch.add_argument("--input-dir", default=None, help="預設讀取私人設定或 input/")
    p_apply_batch.add_argument(
        "--broker",
        default=None,
        help="與 --account 併用時，僅覆寫該券商帳戶；不影響其他券商",
    )
    p_apply_batch.add_argument(
        "--account",
        default=None,
        help=(
            "帳戶覆寫：混合券商須搭配 --broker（僅覆寫該券商）；"
            "單一明確券商批次可單獨指定；禁止混合券商無範圍全域 --account"
        ),
    )
    p_apply_batch.add_argument("--yes", action="store_true", help="略過最終 YES 確認（仍會 Preview）")
    p_apply_batch.add_argument("--recursive", action="store_true", help="是否遞迴掃描子目錄（預設否）")
    p_apply_batch.add_argument(
        "--files",
        default=None,
        help="逗號分隔檔名（僅處理掃描結果中這些檔；預設全選可自動辨識者）",
    )
    p_apply_batch.add_argument(
        "--human-summary",
        action="store_true",
        help="互動式中文分塊摘要（不改變 JSON 契約；預設仍輸出 JSON）",
    )
    wf_sub.add_parser("menu", help="互動式主選單（B1-A）", parents=[db_parent])

    cb = sub.add_parser("cb", help="複委託產品線（FR-14；獨立 DB）")
    cb.add_argument(
        "--cb-db",
        default=None,
        help="複委託隔離 SQLite 路徑（或設 COMPLEX_BROKERAGE_DB_PATH）",
    )
    cb_sub = cb.add_subparsers(dest="cb_command", required=True)
    cb_db = cb_sub.add_parser("db", help="複委託資料庫")
    cb_db_sub = cb_db.add_subparsers(dest="cb_db_command", required=True)
    cb_db_sub.add_parser("init", help="初始化／升級隔離複委託 schema")

    cb_imp = cb_sub.add_parser("import", help="複委託匯入")
    cb_imp_sub = cb_imp.add_subparsers(dest="cb_import_command", required=True)
    cb_prev = cb_imp_sub.add_parser("preview", help="預覽（不入庫）")
    cb_prev.add_argument("--file", required=True)
    cb_prev.add_argument("--profile", default=None)
    cb_apply = cb_imp_sub.add_parser("apply", help="確認後入庫")
    cb_apply.add_argument("--file", required=True)
    cb_apply.add_argument("--broker", required=True)
    cb_apply.add_argument("--account", required=True)
    cb_apply.add_argument("--profile", default=None)

    cb_match = cb_sub.add_parser("match", help="複委託配對")
    cb_match_sub = cb_match.add_subparsers(dest="cb_match_command", required=True)
    cb_fifo = cb_match_sub.add_parser("fifo", help="執行 FIFO")
    cb_fifo.add_argument("--broker", default=None)
    cb_fifo.add_argument("--account", default=None)
    cb_fifo.add_argument("--account-id", default=None, dest="account_id")

    cb_rep = cb_sub.add_parser("report", help="複委託報表／財務")
    cb_rep_sub = cb_rep.add_subparsers(dest="cb_report_command", required=True)
    cb_fin = cb_rep_sub.add_parser("finance", help="財務投影與四態（不匯出）")
    cb_fin.add_argument("--broker", default=None)
    cb_fin.add_argument("--account", default=None)
    cb_fin.add_argument("--account-id", default=None, dest="account_id")
    cb_fin.add_argument("--as-of", default=None, dest="as_of")
    cb_ann = cb_rep_sub.add_parser("annual", help="年度 Excel")
    cb_ann.add_argument("--year", type=int, required=True)
    cb_ann.add_argument("--broker", default=None)
    cb_ann.add_argument("--account", default=None)
    cb_ann.add_argument("--account-id", default=None, dest="account_id")
    cb_ann.add_argument("--as-of", default=None, dest="as_of")
    cb_ann.add_argument("--allow-partial", action="store_true", dest="allow_partial")
    cb_ann.add_argument("--output-dir", default=str(DEFAULT_OUTPUT_DIR))
    cb_ann.add_argument(
        "--report-version",
        default="legacy",
        dest="report_version",
        help="報表版本：legacy（預設）或 v2（FR-19）",
    )
    cb_stock = cb_rep_sub.add_parser("stock", help="個股 Excel")
    cb_stock.add_argument("--broker", default=None)
    cb_stock.add_argument("--account", default=None)
    cb_stock.add_argument("--account-id", default=None, dest="account_id")
    cb_stock.add_argument("--symbol", action="append", dest="symbols", default=None)
    cb_stock.add_argument("--layout", default="per_stock")
    cb_stock.add_argument("--as-of", default=None, dest="as_of")
    cb_stock.add_argument("--allow-partial", action="store_true", dest="allow_partial")
    cb_stock.add_argument("--output-dir", default=str(DEFAULT_OUTPUT_DIR))
    cb_stock.add_argument(
        "--report-version",
        default="legacy",
        dest="report_version",
        help="報表版本：legacy（預設）或 v2（FR-19；merged 雙簿）",
    )

    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI 進入點：db／import／match／report／audit／cb。

    Args:
        argv: 參數清單；``None`` 時使用 ``sys.argv``。

    Returns:
        Process exit code（0 成功；業務錯誤 1；用法錯誤 2）。
    """
    parser = _build_parser()
    args = parser.parse_args(argv)

    try:
        production = bool(getattr(args, "production", False))
        if args.command == "cb":
            set_production_cli_mode(production)
            try:
                return _cmd_cb(args)
            finally:
                set_production_cli_mode(False)
        set_production_cli_mode(production)
        try:
            db_path = resolve_db_path(args.db, production=production)
            if _command_needs_db_gate(args):
                assert_cli_db_access(db_path, production=production)
            product_menu = (
                args.command == "workflow"
                and getattr(args, "workflow_command", None) == "menu"
            )
            if (
                production
                and not product_menu
                and not (
                    args.command == "db" and getattr(args, "db_command", None) == "init"
                )
                and not db_path.exists()
            ):
                raise TradingReportError(
                    "正式資料庫不存在，請先執行：uv run python -m backend.cli --production db init"
                )
            if args.command == "db":
                return _cmd_db(args, db_path)
            if args.command == "import":
                return _cmd_import(args, db_path)
            if args.command == "match":
                return _cmd_match(args, db_path)
            if args.command == "report":
                return _cmd_report(args, db_path)
            if args.command == "audit":
                return _cmd_audit(args, db_path)
            if args.command == "export":
                return _cmd_export(args, db_path)
            if args.command == "workflow":
                return _cmd_workflow(args, db_path)
            parser.error(f"未知命令：{args.command}")
            return 2
        finally:
            set_production_cli_mode(False)
    except TradingReportError as exc:
        print(f"錯誤：{exc}", file=sys.stderr)
        return 1
    except Exception as exc:  # noqa: BLE001
        print(f"未預期錯誤：{exc}", file=sys.stderr)
        return 1


def _command_needs_db_gate(args: argparse.Namespace) -> bool:
    """判斷此命令是否會開啟台股資料庫。"""
    if args.command == "import" and getattr(args, "import_command", None) == "preview":
        return False
    if args.command == "export" and getattr(args, "export_command", None) == "template":
        return False
    return not (
        args.command == "workflow" and getattr(args, "workflow_command", None) == "scan"
    )


def _session(db_path: Path) -> Session:
    engine = create_db_engine(db_path)
    return make_session_factory(engine)()


def _init_tw_schema(db_path: Path) -> str:
    """以 Alembic head 初始化台股 schema，回傳 integrity_check 結果。"""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    previous = os.environ.get("TRADING_DB_PATH")
    os.environ["TRADING_DB_PATH"] = str(db_path.resolve())
    try:
        cfg = Config(str(PROJECT_ROOT / "alembic.ini"))
        cfg.set_main_option("sqlalchemy.url", f"sqlite:///{db_path.resolve().as_posix()}")
        command.upgrade(cfg, "head")
        engine = create_db_engine(db_path)
        return integrity_check(engine)
    finally:
        if previous is None:
            os.environ.pop("TRADING_DB_PATH", None)
        else:
            os.environ["TRADING_DB_PATH"] = previous


def _cmd_db(args: argparse.Namespace, db_path: Path) -> int:
    if args.db_command == "init":
        check = _init_tw_schema(db_path)
        print(f"資料庫已初始化：{db_path}")
        print(f"integrity_check={check}")
        return 0
    if args.db_command == "backup":
        out = Path(args.output_dir) if args.output_dir else None
        dest = backup_database(
            db_path, out, production=bool(production_cli_mode())
        )
        print(f"備份完成：{dest}")
        return 0
    return 2


def _cmd_import(args: argparse.Namespace, db_path: Path) -> int:
    if args.import_command == "preview":
        path = Path(args.file)
        preview = preview_import(path, args.profile)
        print(json.dumps(preview_to_dict(preview), ensure_ascii=False, indent=2))
        totals = preview.finance_totals or {}
        type_counts = preview.trade_type_counts or {}
        print(
            f"摘要：交易 {preview.trade_count}（買 {preview.buy_count}／賣 {preview.sell_count}），"
            f"參考 {preview.reference_count}，排除 {preview.excluded_count}，"
            f"錯誤 {preview.error_count}，格式 {preview.file_kind}，"
            f"profile {preview.profile_id}@v{preview.profile_version}"
        )
        print(
            f"財務合計：股數 {totals.get('quantity')}，成交金額 {totals.get('gross_amount')}，"
            f"手續費 {totals.get('commission')}，交易稅 {totals.get('tax')}，"
            f"利息 {totals.get('interest')}，淨收付 {totals.get('net_settlement')}；"
            f"交易分類：{format_trade_type_counts_line(type_counts)}"
        )
        return 0
    if args.import_command == "apply":
        path = Path(args.file)
        # 確保 DB 存在
        if not db_path.exists():
            if production_cli_mode():
                raise TradingReportError(
                    "正式資料庫不存在，請先執行：uv run python -m backend.cli --production db init"
                )
            init_db(db_path)
        else:
            from backend.db.schema_compat import assert_tw_db_schema_compatible

            assert_tw_db_schema_compatible(db_path)
        session = _session(db_path)
        try:
            result = apply_import(session, path, args.broker, args.account, args.profile)
            session.commit()
            print(
                json.dumps(
                    {
                        "batch_id": result.batch_id,
                        "already_imported": result.already_imported,
                        "trade_count": result.trade_count,
                        "excluded_count": result.excluded_count,
                        "error_count": result.error_count,
                        "message": result.message,
                    },
                    ensure_ascii=False,
                    indent=2,
                )
            )
            return 0
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()
    if args.import_command == "trace":
        session = _session(db_path)
        try:
            rows = list_row_provenance(session, args.batch_id)
            limit = args.limit
            shown = rows if limit <= 0 else rows[:limit]
            # 追溯輸出不含完整 raw_json 全量刷屏；附 raw_json_preview
            compact = []
            for row in shown:
                item = {k: v for k, v in row.items() if k != "raw_json"}
                raw = row.get("raw_json") or ""
                item["raw_json_preview"] = raw if len(raw) <= 240 else raw[:240] + "…"
                compact.append(item)
            print(
                json.dumps(
                    {
                        "batch_id": args.batch_id,
                        "total_rows": len(rows),
                        "shown": len(compact),
                        "rows": compact,
                    },
                    ensure_ascii=False,
                    indent=2,
                )
            )
            return 0
        finally:
            session.close()
    return 2


def _resolve_account_id(session: Session, label: str) -> str:
    account = find_account_by_label(session, label)
    if not account:
        raise TradingReportError(f"找不到帳戶標籤：{label}")
    return account.id


def _cmd_match(args: argparse.Namespace, db_path: Path) -> int:
    if args.match_command != "fifo":
        return 2
    from backend.db.schema_compat import assert_tw_db_schema_compatible

    assert_tw_db_schema_compatible(db_path)
    session = _session(db_path)
    try:
        account_id = _resolve_account_id(session, args.account)
        run, result = match_fifo_for_account(session, account_id)
        session.commit()
        from backend.services.fifo_matcher import ISSUE_MARGIN_EXCLUDED_FROM_FIFO
        from backend.services.margin_safety import count_margin_trades
        from backend.services.margin_same_day_order_presentation import (
            format_fr16_stderr_messages,
            parse_fr16_config,
            summarize_fr16_json_fields,
        )

        margin_excluded = sum(
            1 for i in result.issues if i.issue_code == ISSUE_MARGIN_EXCLUDED_FROM_FIFO
        )
        fr16_cfg = parse_fr16_config(run.config_json)
        fr16_json = summarize_fr16_json_fields(
            fr16_config=fr16_cfg, issues=result.issues
        )
        # 非互動契約：stdout 僅完整 JSON（可直接 json.loads）；中文說明僅 stderr。
        print(
            json.dumps(
                {
                    "run_id": run.id,
                    "status": run.status,
                    "allocations": len(result.allocations),
                    "issues": len(result.issues),
                    "blocking": result.blocking,
                    "margin_excluded_count": margin_excluded,
                    "unsold_lots": len(result.unsold),
                    **fr16_json,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        margin_trade_count = count_margin_trades(session, account_id)
        for msg in format_fr16_stderr_messages(
            fr16_config=fr16_cfg,
            issues=result.issues,
            margin_trade_count=margin_trade_count,
            margin_excluded_count=margin_excluded,
        ):
            print(msg, file=sys.stderr)
        return 0
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def _cmd_report(args: argparse.Namespace, db_path: Path) -> int:
    if args.report_command == "annual":
        return _cmd_report_annual(args, db_path)
    if args.report_command == "stock":
        return _cmd_report_stock(args, db_path)
    if args.report_command != "detail":
        return 2
    session = _session(db_path)
    try:
        account_id = _resolve_account_id(session, args.account)
        out_dir = resolve_cli_output_dir(
            getattr(args, "output_dir", None),
            production=production_cli_mode(),
        )
        xlsx, audit, exc = generate_detail_report(
            session,
            account_id,
            out_dir,
            allow_partial=args.allow_partial,
        )
        session.commit()
        print(f"明細報表：{xlsx}")
        print(f"稽核檔：{audit}")
        print(f"例外檔：{exc}")
        return 0
    except BlockingExceptionError as exc:
        session.rollback()
        print(f"錯誤：{exc}", file=sys.stderr)
        return 1
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def _cmd_report_annual(args: argparse.Namespace, db_path: Path) -> int:
    from datetime import date as date_cls

    from backend.services.annual_report_service import (
        generate_annual_detail_report,
        validate_account_scope_flags,
    )
    from backend.services.batch_workflow_service import assert_isolated_db_path

    # 參數互斥盡量在開啟 DB 前完成
    try:
        validate_account_scope_flags(
            account=getattr(args, "account", None),
            broker=getattr(args, "broker", None),
            all_accounts=bool(getattr(args, "all_accounts", False)),
        )
    except TradingReportError as exc:
        print(f"錯誤：{exc}", file=sys.stderr)
        return 2

    as_of = None
    if getattr(args, "as_of", None):
        try:
            as_of = date_cls.fromisoformat(args.as_of)
        except ValueError:
            print(f"錯誤：無效截止日 {args.as_of!r}（需 YYYY-MM-DD）", file=sys.stderr)
            return 2

    try:
        assert_isolated_db_path(db_path)
    except TradingReportError as exc:
        print(f"錯誤：{exc}", file=sys.stderr)
        return 1

    session = _session(db_path)
    try:
        path = generate_annual_detail_report(
            session,
            report_year=int(args.year),
            as_of=as_of,
            output_dir=resolve_cli_output_dir(
                getattr(args, "output_dir", None),
                production=production_cli_mode(),
            ),
            account_labels=[args.account] if args.account else None,
            broker_name=args.broker,
            all_accounts=bool(args.all_accounts),
            allow_partial=bool(getattr(args, "allow_partial", False)),
            report_version=str(getattr(args, "report_version", "legacy")),
        )
        # 契約：零 DB 寫入 — 明確 rollback，避免意外 flush
        session.rollback()
        print(f"年度明細報表：{path.resolve()}")
        return 0
    except TradingReportError as exc:
        session.rollback()
        print(_format_annual_cli_error(exc), file=sys.stderr)
        return 1
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def _cmd_report_stock(args: argparse.Namespace, db_path: Path) -> int:
    """FR-13 Stage 5：個股全歷史報表 CLI（重用 Stage 4 匯出；零寫入）。"""
    from datetime import date as date_cls

    from backend.services.stock_report_cli_service import (
        resolve_stock_cli_symbols,
        validate_stock_cli_layout,
        validate_stock_cli_selection_flags,
    )
    from backend.services.stock_report_export_service import export_stock_report_xlsx

    try:
        validate_stock_cli_selection_flags(
            symbols=getattr(args, "symbols", None),
            name=getattr(args, "name", None),
            all_symbols=bool(getattr(args, "all_symbols", False)),
        )
        layout = validate_stock_cli_layout(str(getattr(args, "layout", "per_stock")))
    except TradingReportError as exc:
        print(f"錯誤：{exc}", file=sys.stderr)
        return 2

    as_of = None
    if getattr(args, "as_of", None):
        try:
            as_of = date_cls.fromisoformat(args.as_of)
        except ValueError:
            print(f"錯誤：無效截止日 {args.as_of!r}（需 YYYY-MM-DD）", file=sys.stderr)
            return 2

    try:
        assert_isolated_db_path(db_path)
    except TradingReportError as exc:
        print(f"錯誤：{exc}", file=sys.stderr)
        return 1

    session = _session(db_path)
    try:
        resolved = resolve_stock_cli_symbols(
            session,
            symbols=getattr(args, "symbols", None),
            name=getattr(args, "name", None),
            all_symbols=bool(getattr(args, "all_symbols", False)),
        )
        paths = export_stock_report_xlsx(
            session,
            output_dir=resolve_cli_output_dir(
                getattr(args, "output_dir", None),
                production=production_cli_mode(),
            ),
            symbols=resolved,
            as_of=as_of,
            allow_partial=bool(getattr(args, "allow_partial", False)),
            layout=layout,
            report_version=str(getattr(args, "report_version", "legacy")),
        )
        session.rollback()
        if not paths:
            print("查無資料：沒有可匯出的個股報表檔案。", file=sys.stderr)
            return 1
        draft_n = sum(1 for p in paths if "DRAFT" in p.name.upper())
        if draft_n:
            print(f"模式：Allow Partial（DRAFT 檔 {draft_n} 個）")
        else:
            print("模式：完整")
        print(f"布局：{layout}")
        print(f"報表版本：{getattr(args, 'report_version', 'legacy')}")
        for path in paths:
            print(f"個股報表：{path.resolve()}")
        return 0
    except TradingReportError as exc:
        session.rollback()
        print(_format_stock_cli_error(exc), file=sys.stderr)
        return 1
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def _cmd_export(args: argparse.Namespace, db_path: Path) -> int:
    if args.export_command == "template":
        dest = export_standard_trade_template_csv(Path(args.output))
        print(f"空白標準模板：{dest}")
        print(f"profile：{STANDARD_TRADE_PROFILE_ID}")
        print(
            "填寫說明：row_action 填 ADD 表示新增；既有匯出列為 REFERENCE（不會入帳）。"
            "日期 YYYY-MM-DD；side=BUY|SELL；trade_type=CASH|DAY_TRADE|MARGIN；"
            "股票代號保持文字（勿讓 Excel 吃掉前導零）；"
            "金額用精確小數、空欄表示無值（勿把缺值一律當 0）。"
            "Excel：資料 → 從文字／CSV 匯入，代號欄設為文字。"
        )
        print(
            "警告：本輪僅檔案層去重；修改後模板含已匯入 ADD 時再次 Apply 可能重複入帳"
            "（VP-TR-009 PENDING）。Apply 前請確認本次 ADD 範圍。"
        )
        return 0
    if args.export_command == "trades":
        if not db_path.exists():
            raise TradingReportError(f"資料庫不存在：{db_path}")
        session = _session(db_path)
        try:
            count = export_standard_trades_csv(
                session,
                Path(args.output),
                broker_name=args.broker,
                account_label=args.account,
                symbol=args.symbol,
                trade_type=args.trade_type,
                date_from=args.date_from,
                date_to=args.date_to,
            )
            print(
                json.dumps(
                    {
                        "output": str(Path(args.output).resolve()),
                        "row_count": count,
                        "profile": STANDARD_TRADE_PROFILE_ID,
                        "db": str(db_path),
                    },
                    ensure_ascii=False,
                    indent=2,
                )
            )
            print(
                "注意：匯出列 row_action=REFERENCE；重新匯入前若要入帳請改為 ADD。"
                "不得將內部 trade id 當作外部主鍵。"
            )
            return 0
        finally:
            session.close()
    return 2


def _cmd_audit(args: argparse.Namespace, db_path: Path) -> int:
    session = _session(db_path)
    try:
        account_id = _resolve_account_id(session, args.account)
        summary = build_audit(session, account_id)
        print(
            json.dumps(
                {
                    "account_id": summary.account_id,
                    "run_id": summary.run_id,
                    "trade_count": summary.trade_count,
                    "buy_count": summary.buy_count,
                    "sell_count": summary.sell_count,
                    "allocation_count": summary.allocation_count,
                    "issue_count": summary.issue_count,
                    "blocking_issue_count": summary.blocking_issue_count,
                    "margin_excluded_count": summary.margin_excluded_count,
                    "conservation_ok": summary.conservation_ok,
                    "commission_total": summary.commission_total,
                    "tax_total": summary.tax_total,
                    "issues": summary.issues,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0
    finally:
        session.close()


def _scan_rows(input_dir: Path, *, recursive: bool) -> list[dict[str, Any]]:
    from backend.services.batch_workflow_service import peek_standard_trade_broker_account

    files = scan_input_files(input_dir, recursive=recursive)
    rows: list[dict[str, Any]] = []
    settings = load_workflow_settings()
    for path in files:
        try:
            detection = detect_profile_candidates(path)
            broker = detection.suggested_broker
            content_account: str | None = None
            if detection.selected_profile == "standard_trade_csv_v1":
                _b, content_account = peek_standard_trade_broker_account(path)
            account = (
                resolve_account_for_broker(
                    broker,
                    settings,
                    profile_id=detection.selected_profile,
                    content_account=content_account,
                )
                if broker
                else None
            )
            rows.append(
                {
                    "file": str(path),
                    "file_name": path.name,
                    "file_kind": detection.file_kind,
                    "profile_candidates": detection.profile_candidates,
                    "selected_profile": detection.selected_profile,
                    "suggested_broker": broker,
                    "resolved_account": account,
                    "needs_manual_confirmation": detection.selected_profile is None
                    or (detection.selected_profile is not None and not account),
                    "reason": detection.reason
                    if detection.selected_profile is None
                    else ("missing_account" if not account else detection.reason),
                }
            )
        except Exception as exc:  # noqa: BLE001
            rows.append(
                {
                    "file": str(path),
                    "file_name": path.name,
                    "file_kind": "unknown",
                    "profile_candidates": [],
                    "selected_profile": None,
                    "suggested_broker": None,
                    "resolved_account": None,
                    "needs_manual_confirmation": True,
                    "reason": f"detect_error:{exc}",
                }
            )
    return rows


def _cmd_workflow(args: argparse.Namespace, db_path: Path) -> int:
    if args.workflow_command == "scan":
        settings = load_workflow_settings()
        raw_in = getattr(args, "input_dir", None) or settings.input_dir
        input_dir = resolve_cli_input_dir(
            str(raw_in) if raw_in else None,
            production=production_cli_mode(),
        )
        rows = _scan_rows(input_dir, recursive=bool(args.recursive))
        out = {"input_dir": str(input_dir), "count": len(rows), "files": rows}
        if args.json_output:
            print(json.dumps(out, ensure_ascii=False, indent=2))
            return 0
        print(f"掃描目錄：{input_dir}")
        for idx, row in enumerate(rows, start=1):
            print(
                f"[{idx}] {row['file_name']} | kind={row['file_kind']} | "
                f"profile={row['selected_profile'] or '-'} | "
                f"broker={row['suggested_broker'] or '-'} | "
                f"account={row['resolved_account'] or '-'} | "
                f"candidates={','.join(row['profile_candidates']) or '-'} | "
                f"reason={row['reason']}"
            )
        return 0
    if args.workflow_command == "menu":
        return _run_workflow_menu(db_path)
    if args.workflow_command == "apply-batch":
        code, _cancelled = _workflow_apply_batch(args, db_path)
        return code
    return 2


def _workflow_apply_batch(args: argparse.Namespace, db_path: Path) -> tuple[int, bool]:
    """回傳 (exit_code, cancelled)。cancelled 供互動選單返回上一層。"""
    assert_isolated_db_path(db_path)
    settings = load_workflow_settings()
    archive_cfg = settings.archive
    raw_in = getattr(args, "input_dir", None) or settings.input_dir
    input_dir = resolve_cli_input_dir(
        str(raw_in) if raw_in else None,
        production=production_cli_mode(),
    )
    scanned = _scan_rows(input_dir, recursive=bool(args.recursive))
    if not scanned:
        print(f"未找到可處理檔案：{input_dir}")
        return 0, False

    selected_names: set[str] | None = None
    if getattr(args, "files", None):
        selected_names = {n.strip() for n in str(args.files).split(",") if n.strip()}

    from backend.services.batch_workflow_service import peek_standard_trade_broker_account

    human = bool(getattr(args, "human_summary", False))
    plans: list[dict[str, str]] = []
    skipped: list[dict[str, str]] = []
    candidate_brokers: set[str] = set()
    selected_count = 0
    for row in scanned:
        if selected_names is not None and row["file_name"] not in selected_names:
            continue
        selected_count += 1
        profile = row.get("selected_profile")
        broker = row.get("suggested_broker")
        reason = str(row.get("reason") or "needs_manual")
        if not profile:
            skipped.append(
                {
                    "file": row["file"],
                    "reason": reason,
                    "reason_zh": label_detect_reason(reason),
                    "candidates": ",".join(row.get("profile_candidates") or []),
                }
            )
            continue
        try:
            assert_tw_import_profile_allowed(str(profile))
        except TradingReportError:
            skipped.append(
                {
                    "file": row["file"],
                    "reason": "incompatible_complex_brokerage",
                    "reason_zh": label_detect_reason("incompatible_complex_brokerage"),
                }
            )
            continue
        if not broker:
            skipped.append(
                {
                    "file": row["file"],
                    "reason": "missing_broker",
                    "reason_zh": label_detect_reason("missing_broker"),
                }
            )
            continue
        candidate_brokers.add(str(broker))
        plans.append(
            {
                "file": row["file"],
                "profile": str(profile),
                "broker": str(broker),
                "account": "",  # 稍後依安全政策填入
            }
        )

    def _print_skip_list(items: list[dict[str, str]]) -> None:
        if not items:
            return
        print("—— 跳過／拒絕檔案 ——")
        for item in items:
            name = Path(item["file"]).name
            zh = item.get("reason_zh") or label_detect_reason(item.get("reason"))
            print(f" · {name}：{zh}")
        print()

    def _print_batch_counts(*, selected: int, importable: int, rejected: int) -> None:
        print(
            "批次統計："
            f"已選 {format_display_number(selected)}｜"
            f"可匯入 {format_display_number(importable)}｜"
            f"拒絕／跳過 {format_display_number(rejected)}"
        )
        print()

    if not plans:
        print("沒有可匯入的檔案（無法辨識、產品不相容或缺少券商）。")
        _print_skip_list(skipped)
        _print_batch_counts(
            selected=selected_count, importable=0, rejected=len(skipped)
        )
        if not human:
            print(json.dumps({"skipped": skipped}, ensure_ascii=False, indent=2))
        return 1, False

    # CR-03：混合券商 + 無範圍全域 --account → 寫入前拒絕
    assert_account_cli_safe_for_batch(
        batch_brokers=candidate_brokers,
        cli_broker=args.broker,
        cli_account=args.account,
    )

    resolved_plans: list[dict[str, str]] = []
    for plan in plans:
        content_account: str | None = None
        if plan["profile"] == "standard_trade_csv_v1":
            _b, content_account = peek_standard_trade_broker_account(Path(plan["file"]))
        account = resolve_account_for_broker(
            plan["broker"],
            settings,
            cli_broker=args.broker,
            cli_account=args.account,
            profile_id=plan["profile"],
            content_account=content_account,
        )
        if not account:
            skipped.append(
                {
                    "file": plan["file"],
                    "reason": "missing_account",
                    "reason_zh": label_detect_reason("missing_account"),
                    "broker": plan["broker"],
                }
            )
            continue
        plan["account"] = str(account)
        resolved_plans.append(plan)
    plans = resolved_plans

    if not plans:
        print("沒有可匯入的檔案（缺少帳戶或其他條件未滿足）。")
        _print_skip_list(skipped)
        _print_batch_counts(
            selected=selected_count, importable=0, rejected=len(skipped)
        )
        if not human:
            print(json.dumps({"skipped": skipped}, ensure_ascii=False, indent=2))
        return 1, False

    preview_rows = []
    for plan in plans:
        p = preview_import(Path(plan["file"]), plan["profile"])
        guard = estimate_standard_trade_guard_conflicts(
            Path(plan["file"]),
            broker=plan["broker"],
            account=plan["account"],
            profile_id=plan["profile"],
        )
        preview_rows.append(
            {
                "file": plan["file"],
                "profile": plan["profile"],
                "broker": plan["broker"],
                "account": plan["account"],
                "trade_count": p.trade_count,
                "buy_count": p.buy_count,
                "sell_count": p.sell_count,
                "reference_count": p.reference_count,
                "excluded_count": p.excluded_count,
                "error_count": p.error_count,
                "finance_totals": p.finance_totals,
                "trade_type_counts": p.trade_type_counts,
                "file_sha256": p.file_sha256,
                "guard_broker_mismatch": int(guard.get("broker_mismatch") or 0),
                "guard_account_mismatch": int(guard.get("account_mismatch") or 0),
            }
        )
    if human:
        print()
        print("—— 預覽摘要 ——")
        print()
        for row in preview_rows:
            print(
                format_preview_summary_block(
                    {**row, "file_name": Path(row["file"]).name}
                )
            )
            print()
        _print_skip_list(skipped)
        _print_batch_counts(
            selected=selected_count,
            importable=len(preview_rows),
            rejected=len(skipped),
        )
        print(
            f"合計：可匯入 {format_display_number(len(preview_rows))} 檔｜"
            f"初步解析交易 {format_display_number(sum(int(r['trade_count']) for r in preview_rows))}｜"
            f"錯誤 {format_display_number(sum(int(r['error_count']) for r in preview_rows))}｜"
            f"拒絕／跳過 {format_display_number(len(skipped))}"
        )
        print("（初步解析 ≠ 保證可入帳；最終以 Apply 實際入帳為準）")
        print()
        print(
            "提醒：不同檔案可能含重疊交易；目前僅檔案層去重"
            "（跨檔去重 VP-TR-009 尚未完成）。部分成功檔請勿整份重匯。"
        )
        print()
    else:
        # JSON 契約：不含顯示專用欄位
        json_rows = [
            {k: v for k, v in row.items() if not str(k).startswith("guard_")}
            for row in preview_rows
        ]
        print(json.dumps({"preview": json_rows, "skipped": skipped}, ensure_ascii=False, indent=2))
        print(
            "提醒：不同檔案／Profile 可能含重疊交易；本輪僅檔案層去重"
            "（VP-TR-009 PENDING）。部分成功檔勿整份重匯。"
        )
    if not args.yes and not ask_strict_yn("是否確認匯入？(y/n)："):
        print("已取消，未寫入資料庫，未移動檔案。")
        return evaluate_batch_exit_code(cancelled=True, applied=[], skipped=[]), True

    # Preview 後再確認路徑／隔離條件
    assert_isolated_db_path(db_path)
    if not db_path.exists():
        if production_cli_mode():
            raise TradingReportError(
                "正式資料庫不存在，請先執行：uv run python -m backend.cli --production db init"
            )
        init_db(db_path)

    applied: list[dict[str, Any]] = []
    session = _session(db_path)
    try:
        for plan in plans:
            source_path = Path(plan["file"])
            # 再次 Preview 核對來源未變
            recheck = preview_import(source_path, plan["profile"])
            prior = next(r for r in preview_rows if r["file"] == plan["file"])
            if recheck.file_sha256 != prior["file_sha256"]:
                applied.append(
                    {
                        "file": str(source_path),
                        "profile": plan["profile"],
                        "broker": plan["broker"],
                        "account": plan["account"],
                        "batch_id": None,
                        "already_imported": False,
                        "trade_count": 0,
                        "excluded_count": 0,
                        "error_count": 1,
                        "bucket": None,
                        "moved_to": None,
                        "move_error": "source_changed_after_preview",
                        "message": "來源檔在 Preview 後變更，已跳過寫入",
                    }
                )
                continue

            assert_tw_import_profile_allowed(plan["profile"])
            result = apply_import(
                session,
                source_path,
                plan["broker"],
                plan["account"],
                plan["profile"],
            )
            session.commit()
            if result.already_imported:
                bucket = classify_existing_batch(session, result.batch_id)
            else:
                bucket = (
                    "imported"
                    if result.trade_count > 0 and result.error_count == 0
                    else "review"
                    if result.trade_count > 0
                    else "failed"
                    if result.error_count > 0
                    else "review"
                )
            archive_path = get_batch_archive_path(session, result.batch_id)
            moved_to = None
            move_error = None
            move_status = None
            if not archive_cfg.auto_move_success:
                # CR-04：使用者刻意關閉自動歸檔 ≠ 失敗
                move_status = MOVE_SKIPPED_BY_SETTING
                move_error = None
            elif archive_path is None or not verify_archive_file(source_path, archive_path):
                move_error = "archive_not_verified"
            else:
                try:
                    moved = move_source_file_to_bucket(
                        input_root=input_dir,
                        source_file=source_path,
                        bucket=bucket,
                        broker_name=plan["broker"],
                        trade_date=datetime.now().date().isoformat(),
                        config=archive_cfg,
                    )
                    moved_to = str(moved)
                    move_status = "moved"
                except Exception as exc:  # noqa: BLE001
                    move_error = f"move_failed:{exc}"
            applied.append(
                {
                    "file": str(source_path),
                    "profile": plan["profile"],
                    "broker": plan["broker"],
                    "account": plan["account"],
                    "batch_id": result.batch_id,
                    "already_imported": result.already_imported,
                    "trade_count": result.trade_count,
                    "excluded_count": result.excluded_count,
                    "reference_count": result.reference_count,
                    "error_count": result.error_count,
                    "bucket": bucket,
                    "moved_to": moved_to,
                    "move_status": move_status,
                    "move_error": move_error,
                    "message": result.message,
                    "trace_hint": (
                        (
                            "uv run python -m backend.cli --production "
                            f"import trace --batch-id {result.batch_id}"
                        )
                        if production_cli_mode()
                        else (
                            f'uv run python -m backend.cli --db "{db_path}" '
                            f"import trace --batch-id {result.batch_id}"
                        )
                    ),
                }
            )
        if human:
            print()
            print("—— 匯入結果 ——")
            print()
            for row in applied:
                print(format_apply_result_block(row))
                print()
            _print_skip_list(skipped)
            ok = sum(1 for r in applied if int(r.get("error_count") or 0) == 0 and not r.get("move_error"))
            bad = len(applied) - ok
            _print_batch_counts(
                selected=selected_count,
                importable=len(applied),
                rejected=len(skipped),
            )
            print(
                "整體摘要："
                f"成功／無錯誤 {format_display_number(ok)} 檔｜"
                f"含錯誤或歸檔異常 {format_display_number(bad)} 檔｜"
                f"實際入帳合計 {format_display_number(sum(int(r.get('trade_count') or 0) for r in applied))} 筆｜"
                f"錯誤合計 {format_display_number(sum(int(r.get('error_count') or 0) for r in applied))} 筆｜"
                f"跳過 {format_display_number(len(skipped))} 檔"
            )
            print()
            print("（進階 JSON 已略；非互動 CLI 仍輸出完整 JSON）")
            print()
        else:
            print(json.dumps({"applied": applied, "skipped": skipped}, ensure_ascii=False, indent=2))
        return (
            evaluate_batch_exit_code(cancelled=False, applied=applied, skipped=skipped),
            False,
        )
    finally:
        session.close()


def _prompt(text: str, default: str = "") -> str:
    suffix = f"［預設 {default}］" if default else ""
    value = input(f"{text}{suffix}：").strip()
    return value or default


def _open_folder(path: Path) -> None:
    folder = path if path.is_dir() else path.parent
    try:
        os.startfile(str(folder))  # type: ignore[attr-defined]
    except OSError as exc:
        print(f"無法開啟資料夾（匯出本身已成功）：{exc}")


def _menu_pick_export_destination(settings, *, default_stem: str) -> Path | None:
    out_dir = Path(settings.output_dir).expanduser().resolve()
    print()
    print(f"輸出資料夾：{shorten_display_path(out_dir, project_root=PROJECT_ROOT)}")
    print("請輸入檔名（直接按 Enter 使用自動檔名）。")
    print("若要指定其他允許位置，請輸入完整路徑。輸入 0 返回上一層。")
    print()
    raw = input("> ").strip()
    if raw == "0":
        return None
    try:
        dest = resolve_export_output_path(
            raw,
            output_dir=out_dir,
            default_stem=default_stem,
            approved_roots=[out_dir, PROJECT_ROOT / "output"],
        )
    except TradingReportError as exc:
        print(f"路徑錯誤：{exc}")
        return None
    if dest.exists():
        if ask_strict_yn(f"檔案已存在：{dest.name}，是否覆寫？(y/n)："):
            return dest
        dest = ensure_unique_export_path(dest)
        print(f"改用不衝突檔名：{dest.name}")
    return dest


def _menu_pick_account_scope(db_path: Path) -> tuple[str | None, str | None, bool] | None:
    """回傳 (account_label, broker_name, all_accounts)；None＝返回。"""
    while True:
        print()
        print("帳戶範圍")
        print()
        print("1. 全部券商及帳戶")
        print("2. 指定券商")
        print("3. 指定帳戶")
        print("0. 返回上一層")
        print()
        c = input("請輸入選項：").strip()
        if c == "0":
            return None
        session = _session(db_path)
        try:
            brokers, accounts = list_brokers_and_accounts(session)
            if c == "1":
                return None, None, True
            if c == "2":
                if not brokers:
                    print("目前沒有可選券商。")
                    continue
                print()
                for i, b in enumerate(brokers, start=1):
                    print(f" [{i}] {b.name}")
                print("0. 返回上一層")
                print()
                p = input("> ").strip()
                if p == "0" or not p.isdigit() or not (1 <= int(p) <= len(brokers)):
                    continue
                return None, brokers[int(p) - 1].name, False
            if c == "3":
                if not accounts:
                    print("目前沒有可選帳戶。")
                    continue
                print()
                for i, a in enumerate(accounts, start=1):
                    print(f" [{i}] {a.broker.name}／{a.account_label}")
                print("0. 返回上一層")
                print()
                p = input("> ").strip()
                if p == "0" or not p.isdigit() or not (1 <= int(p) <= len(accounts)):
                    continue
                acct = accounts[int(p) - 1]
                return acct.account_label, None, False
            print("輸入無效。請輸入 0～3。")
        finally:
            session.close()


def _menu_pick_output_directory(settings) -> Path | None:
    """選年報輸出資料夾（預設 settings.output_dir；防逃逸）。"""
    out_dir = Path(settings.output_dir).expanduser().resolve()
    approved = [out_dir, (PROJECT_ROOT / "output").resolve()]
    print()
    print(f"預設輸出資料夾：{shorten_display_path(out_dir, project_root=PROJECT_ROOT)}")
    print("直接按 Enter 使用預設；可輸入子資料夾名稱或核准範圍內完整路徑。輸入 0 返回。")
    print()
    raw = input("> ").strip().strip('"')
    if raw == "0":
        return None
    from backend.cli_shell.export_paths import ensure_output_dir

    if not raw:
        return ensure_output_dir(out_dir, label="輸出目錄")
    try:
        # 借檔名解析政策：空 stem 以目錄為目標
        probe = resolve_export_output_path(
            raw if raw.lower().endswith((".xlsx", ".csv")) else str(Path(raw) / "_probe.csv"),
            output_dir=out_dir,
            default_stem="annual_probe",
            approved_roots=approved,
        )
        dest = probe.parent if raw.lower().endswith((".xlsx", ".csv")) else (
            probe.parent if probe.name == "_probe.csv" else probe
        )
        # 相對子資料夾：resolve_export 會放到 output 下
        if not raw.lower().endswith((".xlsx", ".csv")) and not (
            len(raw) >= 2 and raw[0].isalpha() and raw[1] == ":"
        ) and not raw.startswith(("/", "\\")):
            dest = (out_dir / raw).resolve()
            if not any(
                dest == root or root in dest.parents for root in approved
            ):
                raise TradingReportError("輸出路徑須位於核准的 output 範圍內")
        return ensure_output_dir(dest, label="輸出目錄")
    except TradingReportError as exc:
        print(f"路徑錯誤：{exc}")
        return None


def _menu_fifo_match_update(db_path: Path, settings) -> None:
    """主選單：FIFO 配對更新（Preview→確認→逐戶 match_fifo_for_account）。"""
    _ = settings
    try:
        assert_isolated_db_path(db_path)
    except TradingReportError as exc:
        print(f"安全閘門：{exc}")
        _tw_wait_return()
        return
    scope = _menu_pick_account_scope(db_path)
    if scope is None:
        return
    account_label, broker_name, all_accounts = scope
    session = _session(db_path)
    try:
        previews = preview_fifo_match_scope(
            session,
            account_label=account_label,
            broker_name=broker_name,
            all_accounts=all_accounts,
        )
        if not previews:
            print("選定範圍內沒有帳戶。")
            _tw_wait_return()
            return
        print()
        print("—— FIFO 配對更新 Preview ——")
        print()
        scope_txt = (
            "全部券商及帳戶"
            if all_accounts
            else (f"券商={broker_name}" if broker_name else f"帳戶={account_label}")
        )
        print(f"選定範圍：{scope_txt}")
        print(f"帳戶數量：{format_display_number(len(previews))}")
        print()
        for row in previews:
            print(
                f" · {row.broker_name}／{row.account_label}｜"
                f"狀態={row.freshness}｜run={row.run_status or '（無）'}｜{row.detail}"
            )
        print()
        print("即將對上列帳戶各自獨立執行 FIFO 配對並歸檔（不跨戶）。")
        print()
        if not ask_strict_yn("是否確認執行配對更新？(y/n)："):
            print("已取消；未寫入任何配對結果。")
            _tw_wait_return()
            return
        accounts = resolve_stage2_accounts(
            session,
            account_label=account_label,
            broker_name=broker_name,
            all_accounts=all_accounts,
        )
        results = execute_fifo_match_for_accounts(session, accounts)
        counts = summarize_fifo_batch(results)
        print()
        print("—— 配對結果 ——")
        print()
        for row in results:
            print(format_fifo_match_account_line(row))
        print()
        for block_line in format_fifo_match_fr16_followup_blocks(results):
            print(block_line)
        margin_total = sum(row.margin_excluded_count for row in results)
        print(
            "摘要："
            f"成功 {format_display_number(counts['success'])}｜"
            f"完成但有 reconciliation issues {format_display_number(counts['completed_with_issues'])}｜"
            f"失敗 {format_display_number(counts['failed'])}｜"
            f"未執行 {format_display_number(counts['skipped'])}"
        )
        print("（completed_with_issues 不等同配對失敗）")
        if margin_total > 0:
            print(
                f"歷史 Stage1 融資排除合計 {format_display_number(margin_total)} 筆："
                "為歷史略過紀錄；現行 MARGIN 應重配後參與 FIFO"
                "（非配對失敗；財務報表重用有效投影）。"
            )
            print("（歷史 Stage1 融資排除 Warning 亦不視為失敗）")
        print()
    finally:
        session.close()
    _tw_wait_return()


def _menu_annual_fifo_report(db_path: Path, settings) -> None:
    """主選單：年度 FIFO 交易報表（重用 Stage 1 generate_annual_detail_report）。"""
    try:
        assert_isolated_db_path(db_path)
    except TradingReportError as exc:
        print(f"安全閘門：{exc}")
        _tw_wait_return()
        return

    # 預設全部帳戶
    account_label: str | None = None
    broker_name: str | None = None
    all_accounts = True
    while True:
        print()
        print("年度報表帳戶範圍（預設：全部券商及帳戶）")
        print()
        print("1. 使用預設（全部）")
        print("2. 變更範圍")
        print("0. 返回上一層")
        print()
        c = input("請輸入選項：").strip()
        if c == "0":
            return
        if c == "1":
            break
        if c == "2":
            scope = _menu_pick_account_scope(db_path)
            if scope is None:
                continue
            account_label, broker_name, all_accounts = scope
            break
        print("輸入無效。請輸入 0～2。")

    session = _session(db_path)
    try:
        accounts = resolve_stage2_accounts(
            session,
            account_label=account_label,
            broker_name=broker_name,
            all_accounts=all_accounts,
        )
        catalog = build_year_catalog(session, accounts)
        years = list(catalog.buy_attribution_years)
        if not years:
            print()
            print("選定範圍內沒有可從 Trade／OpeningLot 推得的買入歸屬年度。")
            print(
                f"（交易涉及年度：{', '.join(str(y) for y in catalog.trade_involved_years) or '無'}）"
            )
            _tw_wait_return()
            return
        print()
        print("—— 年度清單 ——")
        print()
        print(
            "交易涉及年度："
            + (", ".join(str(y) for y in catalog.trade_involved_years) or "無")
        )
        print(
            "買入歸屬年度（報表候選）："
            + (", ".join(str(y) for y in catalog.buy_attribution_years) or "無")
        )
        print()
        print("請選擇要匯出的買入歸屬年度（數字切換、逗號多選、a 全選、n 清空、Enter 繼續、0 返回）：")
        for i, y in enumerate(years, start=1):
            print(f" [{i}] {y}")
        selected: set[int] = set(range(len(years)))
        while True:
            print()
            marks = "、".join(
                str(years[i]) for i in sorted(selected)
            ) or "（尚未選取）"
            print(f"目前選取：{marks}")
            raw = input("> ").strip()
            try:
                selected, action = apply_file_selection_command(
                    raw,
                    selected,
                    total=len(years),
                    auto_indices=set(range(len(years))),
                )
            except ValueError as exc:
                print(str(exc))
                continue
            if action == "back":
                return
            if action == "continue":
                if not selected:
                    print("請至少選取一個年度。")
                    continue
                break

        chosen_years = [years[i] for i in sorted(selected)]

        print()
        print("報表模式")
        print()
        print(
            "1. 完整模式（FIFO 配對資料須有效且無適用阻擋例外；否則拒絕匯出）"
        )
        print(
            "2. Allow Partial（有適用阻擋例外時仍匯出 DRAFT；不虛構成本／損益）"
        )
        print(
            "   ※「完整」指 FIFO 資料有效性／阻擋例外，不是指持股是否已全部結清"
        )
        print("0. 返回上一層")
        print()
        mode_c = input("請輸入選項：").strip()
        if mode_c == "0":
            return
        if mode_c not in {"1", "2"}:
            print("輸入無效，已返回。")
            _tw_wait_return()
            return
        allow_partial = mode_c == "2"

        from backend.reports.report_version import prompt_report_version

        report_ver = prompt_report_version()
        if report_ver is None:
            _tw_wait_return()
            return

        output_dir = _menu_pick_output_directory(settings)
        if output_dir is None:
            return

        from datetime import date as date_cls

        as_of_raw = input("共同截止日 as-of（YYYY-MM-DD；Enter＝今天）：").strip()
        as_of = None
        if as_of_raw:
            try:
                as_of = date_cls.fromisoformat(as_of_raw)
            except ValueError:
                print(f"無效截止日：{as_of_raw}")
                _tw_wait_return()
                return

        scope_txt = (
            "全部券商及帳戶"
            if all_accounts
            else (f"券商={broker_name}" if broker_name else f"帳戶={account_label}")
        )
        print()
        print("—— 年度報表 Preview ——")
        print()
        print(f"年度：{', '.join(str(y) for y in chosen_years)}")
        print(f"帳戶範圍：{scope_txt}")
        print(f"共同截止日：{as_of.isoformat() if as_of else '（今天）'}")
        print(f"報表版本：{report_ver.value}")
        print(f"模式：{'Allow Partial（DRAFT）' if allow_partial else '完整'}")
        print(f"輸出資料夾：{output_dir.resolve()}")
        print("報表不會執行 FIFO；完全零 DB 寫入。")
        print()
        if not ask_strict_yn("是否確認匯出？(y/n)："):
            print("已取消；未寫入報表。")
            _tw_wait_return()
            return

        results, stop = execute_annual_reports_for_years(
            session,
            years=chosen_years,
            output_dir=output_dir,
            account_label=account_label,
            broker_name=broker_name,
            all_accounts=all_accounts,
            allow_partial=allow_partial,
            as_of=as_of,
            report_version=report_ver.value,
        )

        # 完整模式被 blocking 擋住時，可明確改選 Allow Partial（不得靜默切換）
        if not allow_partial:
            retried: list = []
            for row in results:
                if row.status != "blocked" or not row.error:
                    continue
                if (
                    "allow-partial" not in row.error
                    and "Allow Partial" not in row.error
                    and "blocking" not in row.error
                ):
                    continue
                print()
                print(f"年度 {row.report_year} 完整模式被阻擋：{row.error}")
                print("可改以 Allow Partial 產 DRAFT，或略過／取消剩餘。")
                if ask_strict_yn(f"是否對 {row.report_year} 改用 Allow Partial？(y/n)："):
                    one, one_stop = execute_annual_reports_for_years(
                        session,
                        years=[row.report_year],
                        output_dir=output_dir,
                        account_label=account_label,
                        broker_name=broker_name,
                        all_accounts=all_accounts,
                        allow_partial=True,
                        as_of=as_of,
                        report_version=report_ver.value,
                    )
                    retried.extend(one)
                    if one_stop == "global_blocker":
                        stop = one_stop
                        break
                else:
                    retried.append(row)
            # 以重試結果取代同年度 blocked
            if retried:
                by_year = {r.report_year: r for r in results}
                for r in retried:
                    by_year[r.report_year] = r
                results = [by_year[y] for y in chosen_years if y in by_year]

        print()
        print("—— 匯出結果 ——")
        print()
        ok_n = 0
        for row in results:
            if row.status == "success":
                ok_n += 1
                print(
                    f" · {row.report_year}｜截止日={row.as_of}｜"
                    f"{'DRAFT' if row.draft else '完整'}｜成功｜"
                    f"明細={format_display_number(row.detail_rows or 0)}｜"
                    f"例外={format_display_number(row.exception_rows or 0)}｜"
                    f"{row.output_path}"
                )
            else:
                print(
                    f" · {row.report_year}｜{row.status}｜原因={row.error}"
                )
                if row.status == "blocked" and row.error and (
                    "過期" in row.error or "缺少有效 AllocationRun" in row.error
                ):
                    print("   → 請先至主選單「8. FIFO 配對更新」後再匯出。")
        print()
        print(
            f"成功 {format_display_number(ok_n)}／"
            f"合計 {format_display_number(len(results))} 年度"
            + ("｜已因全域問題停止" if stop == "global_blocker" else "")
        )
        if ok_n != len(results):
            print("（部分成功不得冒充全部成功）")
        print()
        if ok_n and ask_strict_yn("是否開啟輸出資料夾？(y/n)："):
            _open_folder(output_dir)
    finally:
        session.close()
    _tw_wait_return()


def _menu_stock_history_report(db_path: Path, settings) -> None:
    """主選單：個股全歷史交易報表（重用 Stage 4 export_stock_report_xlsx）。"""
    from datetime import date as date_cls

    from backend.services.stock_history_query import resolve_symbols_by_name
    from backend.services.stock_report_cli_service import resolve_stock_cli_symbols
    from backend.services.stock_report_export_service import export_stock_report_xlsx

    try:
        assert_isolated_db_path(db_path)
    except TradingReportError as exc:
        print(f"安全閘門：{exc}")
        _tw_wait_return()
        return

    symbols: list[str] | None = None
    name: str | None = None
    all_symbols = False

    while True:
        print()
        print("個股選股方式")
        print()
        print("1. 依股票代號（可逗號多股）")
        print("2. 依股票名稱")
        print("3. 全部有交易紀錄股票")
        print("0. 返回上一層")
        print()
        pick = input("請輸入選項：").strip()
        if pick == "0":
            return
        if pick == "1":
            raw = input("請輸入股票代號（多股以逗號分隔；保留前導零）：").strip()
            if not raw:
                print("未輸入代號。")
                continue
            symbols = [p.strip() for p in raw.split(",") if p.strip()]
            if not symbols:
                print("未提供有效代號。")
                continue
            name = None
            all_symbols = False
            break
        if pick == "2":
            raw_name = input("請輸入股票名稱關鍵字：").strip()
            if not raw_name:
                print("未輸入名稱。")
                continue
            session_probe = _session(db_path)
            try:
                resolved_name = resolve_symbols_by_name(session_probe, raw_name)
            finally:
                session_probe.close()
            if resolved_name.is_empty:
                print(f"查無符合名稱：{raw_name}")
                continue
            if resolved_name.is_ambiguous:
                print()
                print("名稱歧義，請選擇代號（或 0 取消）：")
                for i, hit in enumerate(resolved_name.hits, start=1):
                    names = "／".join(hit.matched_names) if hit.matched_names else ""
                    print(f"  [{i}] {hit.symbol}" + (f"（{names}）" if names else ""))
                choice = input("> ").strip()
                if choice == "0":
                    return
                if not choice.isdigit() or not (
                    1 <= int(choice) <= len(resolved_name.hits)
                ):
                    print("輸入無效。")
                    continue
                symbols = [resolved_name.hits[int(choice) - 1].symbol]
                name = None
                all_symbols = False
                break
            symbols = [resolved_name.hits[0].symbol]
            name = None
            all_symbols = False
            break
        if pick == "3":
            symbols = None
            name = None
            all_symbols = True
            break
        print("輸入無效。請輸入 0～3。")

    print()
    print("報表布局")
    print()
    print("1. per_stock（預設；每股一本）")
    print("2. merged（合併一本）")
    print("0. 返回上一層")
    print()
    layout_c = input("請輸入選項：").strip()
    if layout_c == "0":
        return
    if layout_c == "2":
        layout = "merged"
    elif layout_c in {"", "1"}:
        layout = "per_stock"
    else:
        print("輸入無效，已返回。")
        _tw_wait_return()
        return

    print()
    print("報表模式")
    print()
    print("1. 完整模式（FIFO 配對資料須有效且無適用阻擋例外；否則拒絕匯出）")
    print("2. Allow Partial（有適用阻擋例外時仍匯出 DRAFT；不虛構成本／損益）")
    print("   ※「完整」指 FIFO 資料有效性／阻擋例外，不是指持股是否已全部結清")
    print("0. 返回上一層")
    print()
    mode_c = input("請輸入選項：").strip()
    if mode_c == "0":
        return
    if mode_c not in {"1", "2"}:
        print("輸入無效，已返回。")
        _tw_wait_return()
        return
    allow_partial = mode_c == "2"

    from backend.reports.report_version import prompt_report_version

    report_ver = prompt_report_version()
    if report_ver is None:
        _tw_wait_return()
        return

    as_of_raw = input("截止日 as-of（YYYY-MM-DD；Enter＝今天）：").strip()
    as_of = None
    if as_of_raw:
        try:
            as_of = date_cls.fromisoformat(as_of_raw)
        except ValueError:
            print(f"無效截止日：{as_of_raw}")
            _tw_wait_return()
            return

    output_dir = _menu_pick_output_directory(settings)
    if output_dir is None:
        return

    if all_symbols:
        scope_txt = "全部有交易紀錄股票"
    elif name:
        scope_txt = f"名稱={name}"
    else:
        scope_txt = "代號=" + "、".join(symbols or ())

    print()
    print("—— 匯出確認 ——")
    print(f"範圍：{scope_txt}")
    print(f"布局：{layout}")
    print(f"報表版本：{report_ver.value}")
    print(f"模式：{'Allow Partial（DRAFT）' if allow_partial else '完整'}")
    print(f"截止日：{as_of.isoformat() if as_of else '（今天）'}")
    print(f"輸出：{shorten_display_path(output_dir, project_root=PROJECT_ROOT)}")
    if report_ver.value == "v2" and layout == "merged":
        print("v2 merged 將輸出 FIFO 與原始交易兩本 Excel（同時間戳）。")
    print()
    if not ask_strict_yn("是否確認匯出？(y/n)："):
        print("已取消。")
        _tw_wait_return()
        return

    session = _session(db_path)
    try:
        resolved = resolve_stock_cli_symbols(
            session,
            symbols=symbols,
            name=name,
            all_symbols=all_symbols,
        )
        paths = export_stock_report_xlsx(
            session,
            output_dir=output_dir,
            symbols=resolved,
            as_of=as_of,
            allow_partial=allow_partial,
            layout=layout,  # type: ignore[arg-type]
            report_version=report_ver.value,
        )
        session.rollback()
    except TradingReportError as exc:
        session.rollback()
        print(_format_stock_menu_error(exc))
        _tw_wait_return()
        return
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()

    if not paths:
        print("查無資料：沒有可匯出的個股報表檔案。")
        _tw_wait_return()
        return

    print()
    draft_n = sum(1 for p in paths if "DRAFT" in p.name.upper())
    if draft_n:
        print(f"已匯出（含 DRAFT {draft_n} 檔）：")
    else:
        print("已匯出：")
    for path in paths:
        print(f"  {path.resolve()}")
    if ask_strict_yn("是否開啟輸出資料夾？(y/n)："):
        try:
            os.startfile(str(output_dir))  # type: ignore[attr-defined]
        except OSError as exc:
            print(f"無法開啟資料夾：{exc}")
    _tw_wait_return()


def _run_workflow_menu(db_path: Path) -> int:
    """產品線選擇：台股／複委託。"""
    while True:
        clear_terminal_if_tty()
        print("=== 交易報表 — 產品選擇 ===")
        print()
        print(_menu_option_label(1, "台股交易管理"))
        print(_menu_option_label(2, "複委託交易管理"))
        print(_menu_option_label(0, "離開程式"))
        print()
        choice = input("請輸入選項：").strip()
        if choice == "0":
            print("已離開。")
            return 0
        if choice == "1":
            # D-02：產品主選單 0 僅返回此層；不結束整個程式
            _run_tw_workflow_menu(db_path)
            continue
        if choice == "2":
            _run_cb_workflow_menu()
            continue
        print("輸入無效。請輸入 0～2 的選項編號。")
        _tw_wait_return("按 Enter 繼續…")


def _run_tw_workflow_menu(db_path: Path) -> int:
    """台股共用主選單（FR-18 Shell）。回傳 1＝返回產品選擇。"""
    from backend.cli_shell.adapters.tw_adapter import TwProductAdapter
    from backend.cli_shell.menu_shell import build_tw_header_lines, run_product_main_menu

    try:
        if production_cli_mode():
            db_path = ensure_production_tw_db(db_path)
        else:
            db_path = ensure_dev_tw_db(db_path)
    except TradingReportError as exc:
        print(f"安全閘門：{exc}")
        _tw_wait_return()
        return 1
    adapter = TwProductAdapter(db_path)

    def _headers() -> list[str]:
        return build_tw_header_lines(
            db_path,
            load_workflow_settings(),
            production=production_cli_mode(),
        )

    run_product_main_menu(
        adapter,
        header_lines=_headers,
        wait_return=_tw_wait_return,
    )
    return 1


def _menu_batch_import(db_path: Path, settings) -> None:
    try:
        assert_isolated_db_path(db_path)
    except TradingReportError as exc:
        print(f"安全閘門：{exc}")
        _tw_wait_return()
        return
    default_input = Path(settings.input_dir).expanduser().resolve()
    while True:
        print()
        print("選擇待匯入來源")
        print()
        print("1. 預設待匯入資料夾（排除 TEST_ONLY 子目錄）")
        print(f"   {shorten_display_path(default_input, project_root=PROJECT_ROOT)}")
        test_only = default_input / "TEST_ONLY"
        print("2. 明確選擇 TEST_ONLY 測試資料夾（僅隔離測試）")
        print(f"   {shorten_display_path(test_only, project_root=PROJECT_ROOT)}")
        print("3. 手動輸入其他資料夾路徑")
        print("0. 返回上一層")
        print()
        pick = input("請輸入選項：").strip()
        if pick == "0":
            return
        if pick == "1":
            input_dir = default_input
        elif pick == "2":
            if not test_only.is_dir():
                print("TEST_ONLY 資料夾不存在。")
                continue
            input_dir = test_only.resolve()
        elif pick == "3":
            raw_dir = _prompt("來源資料夾（輸入 0 返回本層）", str(default_input))
            if raw_dir == "0":
                continue
            input_dir = Path(raw_dir).expanduser().resolve()
        else:
            print("輸入無效。請輸入 0～3。")
            continue

        rows = _scan_rows(input_dir, recursive=False)
        if not rows:
            print()
            print("沒有可掃描的待匯入檔案。")
            print()
            continue
        auto = {
            i for i, r in enumerate(rows) if r["selected_profile"] and r["resolved_account"]
        }
        selected = set(auto)
        while True:
            print()
            print(f"待匯入檔案（已選 {len(selected)}／{len(rows)}）")
            print()
            for i, row in enumerate(rows):
                mark = "*" if i in selected else " "
                print(f" {mark} [{i + 1}] {row['file_name']}")
                print(
                    f"      券商／帳戶：{row['suggested_broker'] or '—'}／"
                    f"{row['resolved_account'] or '—'}"
                )
                print(
                    f"      格式：{row['selected_profile'] or '需人工'}｜"
                    f"{label_detect_reason(row['reason'])}"
                )
            print()
            print("操作：數字切換｜1,3,5 多選｜a 全選｜n 全不選｜Enter 預覽｜0 返回上一層")
            print()
            cmd = input("> ")
            try:
                selected, action = apply_file_selection_command(
                    cmd, selected, total=len(rows), auto_indices=auto
                )
            except ValueError as exc:
                print(str(exc))
                continue
            if action == "back":
                break  # 回到「選擇來源」層，保留不跳主選單
            if action != "continue":
                continue
            if not selected:
                print("尚未選擇檔案。")
                continue
            names = [rows[i]["file_name"] for i in sorted(selected)]
            ns = argparse.Namespace(
                workflow_command="apply-batch",
                input_dir=str(input_dir),
                broker=None,
                account=None,
                yes=False,
                recursive=False,
                files=",".join(names),
                human_summary=True,
            )
            code, cancelled = _workflow_apply_batch(ns, db_path)
            if cancelled:
                print()
                print("已返回檔案選取（選取狀態已保留，可修改後重新預覽）。")
                continue
            print()
            print(f"批次結束（exit={code}）")
            print()
            _tw_wait_return()
            return


def _menu_single_preview(settings) -> None:
    input_root = Path(settings.input_dir).expanduser().resolve()
    while True:
        print()
        print("單一檔案預覽（唯讀，不入帳、不移動）")
        print()
        print("1. 從待匯入資料夾選擇")
        print("2. 從已匯入資料夾選擇")
        print("3. 從 review 資料夾選擇")
        print("4. 從 failed 資料夾選擇")
        print("5. 手動指定外部檔案")
        print("0. 返回上一層")
        print()
        sub = input("請輸入選項：").strip()
        if sub == "0":
            return
        folder_map = {
            "1": input_root,
            "2": input_root / "imported",
            "3": input_root / "review",
            "4": input_root / "failed",
        }
        if sub in folder_map:
            folder = folder_map[sub]
            files = scan_input_files(folder, recursive=True) if sub != "1" else scan_input_files(folder)
            if not files:
                print("此資料夾沒有可預覽檔案。")
                continue
            print()
            for i, f in enumerate(files, start=1):
                print(f" [{i}] {f.name}")
            print()
            print("輸入編號預覽；0 返回上一層")
            print()
            pick = input("> ").strip()
            if pick == "0":
                continue
            if not pick.isdigit() or not (1 <= int(pick) <= len(files)):
                print("輸入無效。請輸入清單中的編號，或 0 返回。")
                continue
            file_path = files[int(pick) - 1]
        elif sub == "5":
            raw = input("完整檔案路徑（0 返回上一層）：").strip()
            if raw == "0" or raw == "":
                continue
            file_path = Path(raw).expanduser()
            if not file_path.is_file():
                print("檔案不存在或不可讀，已中止預覽。")
                continue
            file_path = file_path.resolve()
        else:
            print("輸入無效。請輸入 0～5。")
            continue
        try:
            det = detect_profile_candidates(file_path)
        except Exception as exc:  # noqa: BLE001
            print(f"無法辨識檔案：{exc}")
            continue
        profile = det.selected_profile
        if profile is None:
            if not det.profile_candidates:
                print(f"無法辨識報表格式（{det.reason}）。")
                continue
            print()
            print("格式有歧義，請選擇：")
            print()
            for i, pid in enumerate(det.profile_candidates, start=1):
                print(f" [{i}] {pid}")
            print("0. 返回上一層")
            print()
            p = input("> ").strip()
            if p == "0" or not p.isdigit() or not (1 <= int(p) <= len(det.profile_candidates)):
                continue
            profile = det.profile_candidates[int(p) - 1]
        preview = preview_import(file_path, profile)
        print()
        print(
            format_preview_summary_block(
                {
                    "file_name": file_path.name,
                    "broker": det.suggested_broker,
                    "account": "—",
                    "profile": profile,
                    "trade_count": preview.trade_count,
                    "buy_count": preview.buy_count,
                    "sell_count": preview.sell_count,
                    "reference_count": preview.reference_count,
                    "excluded_count": preview.excluded_count,
                    "error_count": preview.error_count,
                    "finance_totals": preview.finance_totals,
                    "trade_type_counts": preview.trade_type_counts,
                }
            )
        )
        print()
        if ask_strict_yn("是否顯示進階 JSON？(y/n)："):
            print(json.dumps(preview_to_dict(preview), ensure_ascii=False, indent=2))
            print()


def _menu_export_trades(db_path: Path, settings) -> None:
    try:
        assert_isolated_db_path(db_path)
    except TradingReportError as exc:
        print(f"安全閘門：{exc}")
        _tw_wait_return()
        return
    broker = None
    account = None
    while True:
        print()
        print("匯出範圍")
        print()
        print("1. 匯出全部交易")
        print("2. 指定券商")
        print("3. 指定帳戶")
        print("0. 返回上一層")
        print()
        c = input("請輸入選項：").strip()
        if c == "0":
            return
        session = _session(db_path)
        try:
            from backend.db.models import Account, Broker

            brokers = list(session.scalars(select(Broker).order_by(Broker.name)).all())
            accounts = list(
                session.scalars(
                    select(Account).join(Broker).order_by(Broker.name, Account.account_label)
                ).all()
            )
            if c == "1":
                broker = None
                account = None
                break
            if c == "2":
                if not brokers:
                    print("目前沒有可選券商。")
                    continue
                print()
                for i, b in enumerate(brokers, start=1):
                    print(f" [{i}] {b.name}")
                print("0. 返回上一層")
                print()
                p = input("> ").strip()
                if p == "0" or not p.isdigit() or not (1 <= int(p) <= len(brokers)):
                    continue
                broker = brokers[int(p) - 1].name
                account = None
                break
            if c == "3":
                if not accounts:
                    print("目前沒有可選帳戶。")
                    continue
                print()
                for i, a in enumerate(accounts, start=1):
                    print(f" [{i}] {a.broker.name}／{a.account_label}")
                print("0. 返回上一層")
                print()
                p = input("> ").strip()
                if p == "0" or not p.isdigit() or not (1 <= int(p) <= len(accounts)):
                    continue
                account = accounts[int(p) - 1].account_label
                broker = accounts[int(p) - 1].broker.name
                break
            print("輸入無效。請輸入 0～3。")
            continue
        finally:
            session.close()

    dest = _menu_pick_export_destination(settings, default_stem="trades_export")
    if dest is None:
        return
    session = _session(db_path)
    try:
        n = export_standard_trades_csv(
            session,
            dest,
            broker_name=broker,
            account_label=account,
        )
        if n == 0:
            print()
            print("目前沒有符合匯出條件的交易資料。")
            print("若需要空白表頭模板，請返回主選單選擇「產生空白標準交易模板」。")
            print()
            if not ask_strict_yn("仍要寫出僅含表頭的 CSV？(y/n)："):
                print("已取消匯出。")
                _tw_wait_return()
                return
            export_standard_trade_template_csv(dest)
            n = 0
        print()
        print("—— 匯出結果 ——")
        print()
        print(f"匯出範圍：券商={broker or '全部'}；帳戶={account or '全部'}")
        print(f"匯出筆數：{format_display_number(n)}")
        print(f"檔名：{dest.name}")
        print(f"完整路徑：{dest.resolve()}")
        print()
        if ask_strict_yn("是否開啟檔案所在資料夾？(y/n)："):
            _open_folder(dest)
    finally:
        session.close()
    _tw_wait_return()


def _menu_export_template(settings) -> None:
    dest = _menu_pick_export_destination(settings, default_stem="standard_template")
    if dest is None:
        return
    export_standard_trade_template_csv(dest)
    print()
    print("—— 匯出結果 ——")
    print()
    print("匯出範圍：空白標準交易模板（僅表頭）")
    print("匯出筆數：0")
    print(f"檔名：{dest.name}")
    print(f"完整路徑：{dest.resolve()}")
    print()
    if ask_strict_yn("是否開啟檔案所在資料夾？(y/n)："):
        _open_folder(dest)
    _tw_wait_return()


def _menu_trace(db_path: Path) -> None:
    try:
        assert_isolated_db_path(db_path)
    except TradingReportError as exc:
        print(f"安全閘門：{exc}")
        _tw_wait_return()
        return
    session = _session(db_path)
    try:
        batches = list_import_batch_summaries(session)
        if not batches:
            print("目前沒有可查詢的匯入紀錄。")
            _tw_wait_return()
            return
        while True:
            print()
            print("歷史匯入紀錄")
            print("（時間已轉本機時區顯示；DB 仍存 UTC）")
            print()
            for i, b in enumerate(batches, start=1):
                print(f" [{i}] {b['filename']}")
                print(f"     時間：{format_history_timestamp(b['imported_at_utc'])}")
                print(
                    f"     券商／帳戶：{b['broker']}／{b['account']}｜"
                    f"入帳 {format_display_number(b['trade_count'])}｜"
                    f"錯誤 {format_display_number(b['error_count'])}｜"
                    f"{b['result']}"
                )
                print()
            print("輸入編號查詢明細；m 手動輸入批次識別碼；0 返回上一層")
            print()
            pick = input("> ").strip()
            if pick == "0":
                return
            if pick.lower() == "m":
                batch_id = input("批次識別碼（0 返回上一層）：").strip()
                if batch_id == "0" or not batch_id:
                    continue
            elif pick.isdigit() and 1 <= int(pick) <= len(batches):
                batch_id = batches[int(pick) - 1]["batch_id"]
            else:
                print("輸入無效。請輸入清單編號、m 或 0。")
                continue
            rows = list_row_provenance(session, batch_id)
            print()
            print(f"來源追溯：共 {format_display_number(len(rows))} 列（顯示前 20）")
            print()
            for row in rows[:20]:
                print(
                    f"  列 {row['row_index']}｜狀態 {row['parse_status']}｜"
                    f"原因 {row.get('status_reason') or row.get('error_code') or '—'}｜"
                    f"代號 {row.get('symbol') or '—'}"
                )
            print()
    finally:
        session.close()


def _menu_pick_tw_single_account(db_path: Path) -> Any | None:
    """選單一台股帳戶；None＝返回。"""
    session = _session(db_path)
    try:
        _, accounts = list_brokers_and_accounts(session)
        if not accounts:
            print("目前沒有可選帳戶。")
            return None
        print()
        print("選擇帳戶：")
        for i, acct in enumerate(accounts, start=1):
            print(f" [{i}] {acct.broker.name}／{acct.account_label}")
        print("0. 返回上一層")
        print()
        while True:
            raw = input("請輸入選項：").strip()
            if raw == "0":
                return None
            if raw.isdigit() and 1 <= int(raw) <= len(accounts):
                return accounts[int(raw) - 1]
            print("輸入無效。請輸入清單編號。")
    finally:
        session.close()


def _format_tw_finance_summary(proj) -> str:
    """台股 MARGIN 財務投影摘要（唯讀；不另建引擎）。"""
    lines = [
        f"valid={proj.valid}",
        f"blocking={proj.blocking}",
        f"fragments={len(proj.fragments)}",
        f"remaining_lots={len(proj.remaining_lots)}",
        f"issues={len(proj.issues)}",
    ]
    blocking = [i for i in proj.issues if i.severity == "blocking"]
    if blocking:
        lines.append("blocking_codes: " + ", ".join(i.issue_code for i in blocking[:12]))
        if len(blocking) > 12:
            lines.append(f"…另有 {len(blocking) - 12} 筆 blocking")
    return "\n".join(lines)


def _menu_tw_finance_preview(db_path: Path, settings) -> None:
    """D-04：台股財務投影與驗證（重用既有投影服務；唯讀）。"""
    from backend.services.margin_finance_service import project_margin_finance_for_account

    _ = settings
    try:
        acct = _menu_pick_tw_single_account(db_path)
        if acct is None:
            _tw_wait_return()
            return
        session = _session(db_path)
        try:
            run, proj = project_margin_finance_for_account(session, acct.id)
        finally:
            session.close()
        print()
        print(f"帳戶：{acct.broker.name}／{acct.account_label}")
        print(f"run_id={run.id if run else '-'}")
        print(_format_tw_finance_summary(proj))
        if proj.blocking:
            print()
            print("存在 blocking 議題；Allow Partial 不可繞過（FR-16）。")
    except TradingReportError as exc:
        print(f"財務投影失敗：{exc}")
    _tw_wait_return()


def _menu_tw_audit_exceptions(db_path: Path, settings) -> None:
    """D-04：對帳異常查詢（重用 build_audit；唯讀）。"""
    _ = settings
    try:
        acct = _menu_pick_tw_single_account(db_path)
        if acct is None:
            _tw_wait_return()
            return
        session = _session(db_path)
        try:
            summary = build_audit(session, acct.id)
        finally:
            session.close()
        print()
        print(f"帳戶：{acct.broker.name}／{acct.account_label}")
        print("—— 對帳／稽核摘要 ——")
        print(
            json.dumps(
                {
                    "account_id": summary.account_id,
                    "run_id": summary.run_id,
                    "trade_count": summary.trade_count,
                    "buy_count": summary.buy_count,
                    "sell_count": summary.sell_count,
                    "allocation_count": summary.allocation_count,
                    "issue_count": summary.issue_count,
                    "blocking_issue_count": summary.blocking_issue_count,
                    "margin_excluded_count": summary.margin_excluded_count,
                    "conservation_ok": summary.conservation_ok,
                    "commission_total": summary.commission_total,
                    "tax_total": summary.tax_total,
                    "issues": summary.issues[:20],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        if summary.issue_count > 20:
            print(f"…另有 {summary.issue_count - 20} 筆議題未列印")
        if summary.blocking_issue_count:
            print()
            print("存在 blocking 對帳異常；報表閘不可繞過。")
        elif summary.issue_count == 0:
            print()
            print("目前無對帳異常列。")
    except TradingReportError as exc:
        print(f"對帳查詢失敗：{exc}")
    _tw_wait_return()


def _print_product_backup_disclaimer() -> None:
    print()
    print("【產品資料庫備份】")
    print("本功能僅備份產品 SQLite（交易資料），寫入核准的 data/backups 範圍。")
    print("這不是 Owner 工程永久封存，也不會寫入私人 Backup Root／BACKUP_INDEX。")
    print()


def _menu_tw_db_backup(db_path: Path, settings) -> None:
    """D-05：台股產品 DB 備份（重用 backup_database；正式閘維持）。"""
    from backend.config import formal_backup_dir

    _ = settings
    _print_product_backup_disclaimer()
    print(f"來源 DB：{db_path.resolve()}")
    dest_dir = formal_backup_dir(production=production_cli_mode())
    print(f"預設目的地：{shorten_display_path(dest_dir, project_root=PROJECT_ROOT)}")
    if not ask_strict_yn("確認執行產品資料庫備份？(y/n)：", input_func=input):
        print("已取消。")
        _tw_wait_return()
        return
    try:
        dest = backup_database(
            db_path,
            dest_dir,
            production=bool(production_cli_mode()),
        )
        print(f"備份完成：{dest}")
    except (TradingReportError, FileNotFoundError, OSError) as exc:
        print(f"備份失敗：{exc}")
    _tw_wait_return()


def _menu_settings(settings) -> None:
    while True:
        print()
        print("預設值設定")
        print()
        print("1. 來源資料夾")
        print("2. 輸出資料夾")
        print("3. 各券商預設帳戶")
        print("4. 自動歸檔設定")
        print("5. 依券商分類")
        print("6. 依年月分類")
        print("7. 查看目前全部設定")
        print("0. 返回上一層")
        print()
        c = input("請輸入選項：").strip()
        if c == "0":
            return
        if c == "1":
            settings.input_dir = _prompt("來源資料夾", settings.input_dir)
        elif c == "2":
            settings.output_dir = _prompt("輸出資料夾", settings.output_dir)
        elif c == "3":
            for broker in ("群益", "玉山", "富邦", "永豐", "人工"):
                current = settings.default_accounts.get(broker, "")
                value = _prompt(f"{broker} 預設帳戶", current)
                if value:
                    settings.default_accounts[broker] = value
        elif c == "4":
            on = ask_strict_yn("成功匯入後自動移動來源檔？(y/n)：")
            settings.archive = ImportArchiveConfig(
                auto_move_success=on,
                classify_by_broker=settings.archive.classify_by_broker,
                classify_by_year_month=settings.archive.classify_by_year_month,
                route_partial_to_review=True,
                route_all_error_to_failed=True,
            )
        elif c == "5":
            on = ask_strict_yn("依券商分類歸檔？(y/n)：")
            settings.archive = ImportArchiveConfig(
                auto_move_success=settings.archive.auto_move_success,
                classify_by_broker=on,
                classify_by_year_month=settings.archive.classify_by_year_month,
                route_partial_to_review=True,
                route_all_error_to_failed=True,
            )
        elif c == "6":
            on = ask_strict_yn("依匯入年月分類歸檔？(y/n)：")
            settings.archive = ImportArchiveConfig(
                auto_move_success=settings.archive.auto_move_success,
                classify_by_broker=settings.archive.classify_by_broker,
                classify_by_year_month=on,
                route_partial_to_review=True,
                route_all_error_to_failed=True,
            )
        elif c == "7":
            view = {
                "input_dir": settings.input_dir,
                "output_dir": settings.output_dir,
                "default_accounts": settings.default_accounts,
                "archive": {
                    "auto_move_success": settings.archive.auto_move_success,
                    "classify_by_broker": settings.archive.classify_by_broker,
                    "classify_by_year_month": settings.archive.classify_by_year_month,
                },
            }
            for key, value in settings.cb_keys.items():
                view[f"cb.{key}"] = value
            print(json.dumps(view, ensure_ascii=False, indent=2))
            continue
        else:
            print("輸入無效。請輸入 0～7。")
            continue
        path = save_workflow_settings(settings)
        print(f"已儲存私人設定：{shorten_display_path(path, project_root=PROJECT_ROOT)}")


def _parse_optional_date(raw: str | None):
    if not raw:
        return None
    from datetime import date

    return date.fromisoformat(raw)


def _cmd_cb(args: argparse.Namespace) -> int:
    """複委託產品 CLI（獨立 ``--cb-db``）。"""
    from backend.complex_brokerage import PROFILE_SINOPAC_CB_XLSX_V1
    from backend.complex_brokerage.services.cli_orchestration import (
        apply_cb_import_cli,
        ensure_cb_db_initialized,
        export_cb_annual_cli,
        export_cb_stock_cli,
        format_cb_finance_summary,
        open_cb_session_factory,
        preview_cb_import_cli,
        project_cb_finance_cli,
        resolve_cb_account_ref,
        resolve_cb_cli_db_path,
        run_cb_fifo_cli,
    )

    cb_db = resolve_cb_cli_db_path(getattr(args, "cb_db", None))
    if (
        production_cli_mode()
        and args.cb_command != "db"
        and not (
            args.cb_command == "import"
            and getattr(args, "cb_import_command", None) == "preview"
        )
        and not cb_db.exists()
    ):
        raise TradingReportError(
            "正式複委託資料庫不存在，請先執行："
            "uv run python -m backend.cli --production cb db init"
        )

    if args.cb_command == "db":
        if args.cb_db_command == "init":
            ensure_cb_db_initialized(cb_db)
            print(f"複委託資料庫已初始化：{cb_db}")
            return 0
        return 2

    if args.cb_command == "import":
        if args.cb_import_command == "preview":
            profile = args.profile or PROFILE_SINOPAC_CB_XLSX_V1
            preview = preview_cb_import_cli(Path(args.file), profile_id=profile)
            print(
                json.dumps(
                    {
                        "file_path": preview.file_path,
                        "file_sha256": preview.file_sha256,
                        "profile_id": preview.profile_id,
                        "trade_count": preview.trade_count,
                        "buy_count": preview.buy_count,
                        "sell_count": preview.sell_count,
                        "excluded_count": preview.excluded_count,
                        "error_count": preview.error_count,
                    },
                    ensure_ascii=False,
                    indent=2,
                )
            )
            print(
                f"摘要：交易 {preview.trade_count}（買 {preview.buy_count}／賣 {preview.sell_count}），"
                f"排除 {preview.excluded_count}，錯誤 {preview.error_count}"
            )
            return 0
        if args.cb_import_command == "apply":
            profile = args.profile or PROFILE_SINOPAC_CB_XLSX_V1
            Session = open_cb_session_factory(cb_db)
            with Session() as session:
                result = apply_cb_import_cli(
                    session,
                    Path(args.file),
                    broker_name=args.broker,
                    account_label=args.account,
                    profile_id=profile,
                )
                session.commit()
            print(
                json.dumps(
                    {
                        "batch_id": result.batch_id,
                        "already_imported": result.already_imported,
                        "trade_count": result.trade_count,
                        "excluded_count": result.excluded_count,
                        "error_count": result.error_count,
                        "message": result.message,
                        "broker": args.broker,
                        "account": args.account,
                    },
                    ensure_ascii=False,
                    indent=2,
                )
            )
            return 0
        return 2

    if args.cb_command == "match":
        if args.cb_match_command == "fifo":
            Session = open_cb_session_factory(cb_db)
            with Session() as session:
                ref = resolve_cb_account_ref(
                    session,
                    broker_name=args.broker,
                    account_label=args.account,
                    account_id=args.account_id,
                )
                run, result = run_cb_fifo_cli(session, ref.account_id)
                run_id = run.id
                run_status = run.status
                matched_n = len(result.allocations)
                issues_n = len(result.issues)
                broker_name = ref.broker_name
                account_label = ref.account_label
                session.commit()
            print(
                f"FIFO 完成：broker={broker_name} account={account_label} "
                f"run={run_id} status={run_status} "
                f"matched={matched_n} issues={issues_n}"
            )
            return 0
        return 2

    if args.cb_command == "report":
        as_of = _parse_optional_date(getattr(args, "as_of", None))
        Session = open_cb_session_factory(cb_db)
        if args.cb_report_command == "finance":
            with Session() as session:
                ref = resolve_cb_account_ref(
                    session,
                    broker_name=args.broker,
                    account_label=args.account,
                    account_id=args.account_id,
                )
                proj = project_cb_finance_cli(session, ref.account_id, as_of=as_of)
            print(f"帳戶：{ref.broker_name}／{ref.account_label}")
            print(format_cb_finance_summary(proj))
            return 0
        if args.cb_report_command == "annual":
            out = resolve_cli_output_dir(
                getattr(args, "output_dir", None),
                production=production_cli_mode(),
            )
            out.mkdir(parents=True, exist_ok=True)
            with Session() as session:
                ref = resolve_cb_account_ref(
                    session,
                    broker_name=args.broker,
                    account_label=args.account,
                    account_id=args.account_id,
                )
                path = export_cb_annual_cli(
                    session,
                    account_id=ref.account_id,
                    report_year=args.year,
                    output_dir=out,
                    as_of=as_of,
                    allow_partial=bool(args.allow_partial),
                    report_version=str(getattr(args, "report_version", "legacy")),
                )
            print(f"已匯出：{path}")
            return 0
        if args.cb_report_command == "stock":
            out = resolve_cli_output_dir(
                getattr(args, "output_dir", None),
                production=production_cli_mode(),
            )
            out.mkdir(parents=True, exist_ok=True)
            with Session() as session:
                ref = resolve_cb_account_ref(
                    session,
                    broker_name=args.broker,
                    account_label=args.account,
                    account_id=args.account_id,
                )
                paths = export_cb_stock_cli(
                    session,
                    account_id=ref.account_id,
                    output_dir=out,
                    symbols=args.symbols,
                    as_of=as_of,
                    allow_partial=bool(args.allow_partial),
                    layout=args.layout,
                    report_version=str(getattr(args, "report_version", "legacy")),
                )
            for p in paths:
                print(f"已匯出：{p}")
            return 0
        return 2
    return 2


def _cb_wait_return(message: str = "按 Enter 返回複委託選單…") -> None:
    """複委託選單結果停留：成功／失敗／取消／空資料皆須等待確認。"""
    input(message)


def _resolve_cb_user_file_path(raw: str) -> Path:
    """解析使用者輸入之路徑（去引號；相對路徑先試 CWD 再試專案根）。"""
    cleaned = raw.strip().strip('"').strip("'")
    path = Path(cleaned).expanduser()
    if path.is_absolute():
        return path.resolve()
    cwd_cand = (Path.cwd() / path).resolve()
    if cwd_cand.is_file():
        return cwd_cand
    root_cand = (PROJECT_ROOT / path).resolve()
    if root_cand.is_file():
        return root_cand
    return cwd_cand


def _cb_default_output_dir(settings) -> Path:
    """預設輸出：settings.output_dir；開發模式若仍為專案根 ``output/`` 且 UAT 目錄存在則改用專屬 UAT。

    正式模式固定使用設定的正式輸出目錄，不自動導向歷史 UAT 目錄。
    """
    configured = Path(settings.output_dir).expanduser().resolve()
    if production_cli_mode():
        return configured
    generic = (PROJECT_ROOT / "output").resolve()
    preferred = (
        PROJECT_ROOT / "output" / "uat_complex_brokerage" / "fr14_s6_owner_uat_20261208"
    ).resolve()
    if configured == generic and preferred.is_dir():
        return preferred
    return configured


def _menu_pick_cb_output_directory(settings) -> Path | None:
    """複委託報表輸出目錄（顯示完整路徑；核准 output／uat_complex_brokerage）。"""
    from backend.cli_shell.export_paths import ensure_output_dir

    default = _cb_default_output_dir(settings)
    approved = [
        default,
        Path(settings.output_dir).expanduser().resolve(),
        (PROJECT_ROOT / "output").resolve(),
        (PROJECT_ROOT / "output" / "uat_complex_brokerage").resolve(),
    ]
    print()
    print(f"預設輸出資料夾：{default}")
    print("直接按 Enter 使用預設；可輸入子資料夾或核准範圍內完整路徑。輸入 0 返回。")
    print()
    raw = input("> ").strip().strip('"').strip("'")
    if raw == "0":
        return None
    if not raw:
        dest = ensure_output_dir(default, label="輸出目錄")
        print(f"將寫入：{dest}")
        return dest
    try:
        cand = Path(raw).expanduser()
        if not cand.is_absolute():
            cand = (default / raw).resolve()
        else:
            cand = cand.resolve()
        if not any(cand == root or root in cand.parents for root in approved):
            # 亦允許位於 output/uat_complex_brokerage 下
            uat = (PROJECT_ROOT / "output" / "uat_complex_brokerage").resolve()
            if not (cand == uat or uat in cand.parents):
                raise TradingReportError(
                    "輸出路徑須位於 output／uat_complex_brokerage 或設定之輸出範圍"
                )
        dest = ensure_output_dir(cand, label="輸出目錄")
        print(f"將寫入：{dest}")
        return dest
    except TradingReportError as exc:
        print(f"路徑錯誤：{exc}")
        return None


def _print_cb_export_paths(paths: list[Path]) -> None:
    """顯示匯出檔數量與完整絕對路徑。"""
    print(f"已匯出 {len(paths)} 個檔案：")
    for p in paths:
        resolved = p.resolve()
        print(f"  {resolved}")
    if paths:
        print(f"完整輸出目錄：{paths[0].resolve().parent}")


def _resolve_cb_db_for_menu() -> Path | None:
    """選單用：正式模式使用正式 CB DB；開發模式維持隔離庫。"""
    from backend.complex_brokerage.config import (
        assert_cb_isolated_db_path,
        ensure_dev_cb_db,
    )
    from backend.complex_brokerage.services.cli_orchestration import resolve_cb_cli_db_path
    from backend.config import formal_cb_db_path

    try:
        if production_cli_mode():
            path = assert_cb_isolated_db_path(formal_cb_db_path(production=True))
            if not path.exists():
                raise TradingReportError(
                    "正式複委託資料庫不存在，請先執行："
                    "uv run python -m backend.cli --production cb db init"
                )
            return path
        env = os.environ.get("COMPLEX_BROKERAGE_DB_PATH")
        if env:
            path = resolve_cb_cli_db_path(env)
            return ensure_dev_cb_db(path)
        return ensure_dev_cb_db()
    except TradingReportError as exc:
        print(f"安全閘門：{exc}")
        _cb_wait_return()
        return None


def _menu_pick_cb_account(session) -> Any | None:
    from backend.complex_brokerage.services.cli_orchestration import list_cb_brokers_and_accounts

    refs = list_cb_brokers_and_accounts(session)
    if not refs:
        print("尚無複委託帳戶，請先匯入。")
        return None
    print()
    print("選擇複委託帳戶：")
    for idx, ref in enumerate(refs, start=1):
        print(f"  {idx}. {ref.broker_name}／{ref.account_label}")
    print("  0. 返回")
    while True:
        raw = input("請輸入選項：").strip()
        if raw == "0":
            return None
        if raw.isdigit() and 1 <= int(raw) <= len(refs):
            return refs[int(raw) - 1]
        print("輸入無效。請輸入清單編號。")


def _run_cb_workflow_menu() -> None:
    """複委託共用主選單（FR-18 Shell）。選 0 返回產品選擇。"""
    from backend.cli_shell.adapters.cb_adapter import CbProductAdapter
    from backend.cli_shell.menu_shell import build_cb_header_lines, run_product_main_menu

    cb_db = _resolve_cb_db_for_menu()
    if cb_db is None:
        return
    adapter = CbProductAdapter(cb_db)

    def _headers() -> list[str]:
        return build_cb_header_lines(
            cb_db,
            load_workflow_settings(),
            production=production_cli_mode(),
        )

    run_product_main_menu(
        adapter,
        header_lines=_headers,
        wait_return=_cb_wait_return,
    )


def _menu_cb_batch_import(cb_db: Path, settings) -> None:
    """FR-18 Stage 2：複委託批次匯入（掃描／多選／Preview／原件移置）。"""
    from backend.complex_brokerage import PROFILE_SINOPAC_CB_XLSX_V1
    from backend.complex_brokerage.services.cb_batch_workflow import (
        apply_cb_batch_with_relocate,
        preview_cb_file,
        scan_cb_candidate_files,
    )
    from backend.complex_brokerage.services.cli_orchestration import open_cb_session_factory

    default_input = Path(settings.input_dir).expanduser().resolve()
    while True:
        print()
        print("=== 複委託批次匯入 ===")
        print(f"Profile：{PROFILE_SINOPAC_CB_XLSX_V1}")
        print("內部 archive（copy）與原件移置（move）分開呈現；移置失敗不回滾已入帳。")
        print()
        print("1. 預設待匯入資料夾（排除 imported／review／failed／TEST_ONLY）")
        print(f"   {shorten_display_path(default_input, project_root=PROJECT_ROOT)}")
        test_only = default_input / "TEST_ONLY"
        allow_test = (not production_cli_mode()) and test_only.is_dir()
        if allow_test:
            print("2. 明確選擇 TEST_ONLY 測試資料夾（僅隔離測試）")
            print(f"   {shorten_display_path(test_only, project_root=PROJECT_ROOT)}")
        print("3. 手動輸入其他資料夾路徑")
        print("4. 單一檔案路徑（相容舊流程）")
        print("0. 返回上一層")
        print()
        pick = input("請輸入選項：").strip()
        if pick == "0":
            return
        files: list[Path] = []
        input_root = default_input
        if pick == "1":
            input_root = default_input
            rows = scan_cb_candidate_files(input_root)
        elif pick == "2" and allow_test:
            input_root = test_only.resolve()
            rows = scan_cb_candidate_files(input_root)
        elif pick == "3":
            raw_dir = _prompt("來源資料夾（輸入 0 返回本層）", str(default_input))
            if raw_dir == "0":
                continue
            input_root = Path(raw_dir).expanduser().resolve()
            rows = scan_cb_candidate_files(input_root)
        elif pick == "4":
            raw = input("完整檔案路徑（0 取消）：").strip()
            if raw == "0" or raw == "":
                continue
            path = _resolve_cb_user_file_path(raw)
            if not path.is_file():
                print(f"找不到檔案或無法讀取：{path}")
                continue
            from backend.complex_brokerage.services.cb_batch_workflow import CbScanRow

            rows = [
                CbScanRow(
                    path=path,
                    file_name=path.name,
                    compatibility=classify_file_for_cb_import(path),
                )
            ]
            input_root = path.parent
        else:
            print("輸入無效。")
            continue

        ok_rows = [r for r in rows if r.compatibility == "ok"]
        skipped = [r for r in rows if r.compatibility != "ok"]
        if skipped:
            print()
            print(f"已略過不相容／無法辨識檔案 {len(skipped)} 個（不會入帳）。")
        if not ok_rows:
            print()
            print("沒有可匯入的複委託 Excel。")
            print()
            continue

        selected = set(range(len(ok_rows)))
        while True:
            print()
            print(f"待匯入檔案（已選 {len(selected)}／{len(ok_rows)}）")
            print()
            for i, row in enumerate(ok_rows):
                mark = "*" if i in selected else " "
                print(f" {mark} [{i + 1}] {row.file_name}")
            print()
            print("操作：數字切換｜1,3 多選｜a 全選｜n 全不選｜Enter 預覽｜0 返回上一層")
            print()
            cmd = input("> ")
            try:
                selected, action = apply_file_selection_command(
                    cmd, selected, total=len(ok_rows), auto_indices=set(range(len(ok_rows)))
                )
            except ValueError as exc:
                print(str(exc))
                continue
            if action == "back":
                break
            if action != "continue":
                continue
            if not selected:
                print("尚未選擇檔案。")
                continue

            files = [ok_rows[i].path for i in sorted(selected)]
            print()
            print("—— Preview ——")
            preview_ok = True
            for path in files:
                try:
                    preview = preview_cb_file(path)
                except Exception as exc:  # noqa: BLE001
                    print(f"預覽失敗：{path.name} — {exc}")
                    preview_ok = False
                    break
                print(
                    f" · {path.name}：交易 {preview.trade_count}"
                    f"（買 {preview.buy_count}／賣 {preview.sell_count}），"
                    f"排除 {preview.excluded_count}，錯誤 {preview.error_count}"
                )
            if not preview_ok:
                continue
            broker = input("券商名稱（Enter＝永豐複委託）：").strip() or "永豐複委託"
            account = input("帳戶標籤（Enter＝default）：").strip() or "default"
            if not ask_strict_yn(
                f"確認匯入已選 {len(files)} 檔至 {broker}／{account}？(y/n)：",
                input_func=input,
            ):
                print("已取消（未寫入資料庫）。")
                continue
            try:
                Session = open_cb_session_factory(cb_db)
                with Session() as session:
                    outcomes = apply_cb_batch_with_relocate(
                        session,
                        files=files,
                        input_root=input_root,
                        broker_name=broker,
                        account_label=account,
                        archive_config=settings.archive,
                        relocate=True,
                    )
                    session.commit()
            except TradingReportError as exc:
                print(f"批次匯入失敗：{exc}")
                _cb_wait_return()
                return

            print()
            print("—— 批次結果 ——")
            print()
            for out in outcomes:
                status = "成功" if out.import_ok else "失敗"
                print(f" · {out.file_name}｜入帳={status}")
                if out.import_ok:
                    print(
                        f"   already={out.already_imported} trades={out.trade_count} "
                        f"errors={out.error_count}｜{out.message}"
                    )
                    if out.internal_archive_path:
                        print(f"   內部 archive：{out.internal_archive_path}")
                    if out.relocate_ok is True:
                        print(f"   原件移置：成功 → {out.relocate_path}")
                    elif out.relocate_ok is False:
                        print(
                            f"   原件移置：失敗（入帳保留）— {out.relocate_error}"
                        )
                    else:
                        print("   原件移置：未執行")
                else:
                    print(f"   原因：{out.message}")
            print()
            print(f"CB DB：{cb_db.resolve()}")
            _cb_wait_return()
            return


def _menu_cb_import(cb_db: Path, settings) -> None:
    """單檔匯入（舊流程保留；選單 #1 改走批次 ``_menu_cb_batch_import``）。"""
    from backend.complex_brokerage import PROFILE_SINOPAC_CB_XLSX_V1
    from backend.complex_brokerage.services.cli_orchestration import (
        apply_cb_import_cli,
        open_cb_session_factory,
        preview_cb_import_cli,
    )

    _ = settings
    sample = PROJECT_ROOT / "data" / "golden" / "private_fixtures" / (
        "sinopac_complex_brokerage_2021_sample.xlsx"
    )
    print()
    print("=== 複委託匯入（預覽後確認）===")
    print("支援格式：永豐複委託 Excel（.xlsx）")
    print(f"Profile：{PROFILE_SINOPAC_CB_XLSX_V1}")
    print("必要：券商名稱、帳戶標籤；預覽不入庫，確認後才寫入隔離 CB DB。")
    print()
    print("1. 手動輸入檔案路徑（建議完整路徑；可用引號）")
    allow_private_sample = (not production_cli_mode()) and sample.is_file()
    if allow_private_sample:
        print("2. 使用私人 Sample 預設路徑（本機 Gate 有檔）")
    print("0. 返回")
    print()
    pick = input("請輸入選項：").strip()
    if pick == "0" or pick == "":
        print("已取消。")
        _cb_wait_return()
        return
    if pick == "2" and allow_private_sample:
        path = sample.resolve()
        print(f"已選私人 Sample：{path}")
    elif pick == "1":
        raw = input("完整檔案路徑（0 取消）：").strip()
        if raw == "0" or raw == "":
            print("已取消。")
            _cb_wait_return()
            return
        path = _resolve_cb_user_file_path(raw)
        if not path.is_file():
            print(f"找不到檔案或無法讀取：{path}")
            print("請確認：副檔名 .xlsx、路徑無誤、工作目錄或改用完整絕對路徑。")
            _cb_wait_return()
            return
        print(f"已解析路徑：{path.resolve()}")
    else:
        print("輸入無效。請輸入清單選項。")
        _cb_wait_return()
        return

    compat = classify_file_for_cb_import(path)
    if compat == "incompatible_taiwan_equity":
        print("此檔案內容為台股格式，與複委託資料庫不相容。")
        print("請改用「台股交易管理」匯入；不會依檔名關鍵字猜測產品。")
        _cb_wait_return()
        return
    if compat == "unrecognized":
        print("無法以複委託 Profile 辨識此檔案內容。")
        print("請確認是否為永豐複委託 Excel（.xlsx）且表頭符合契約；不會猜測券商或產品。")
        _cb_wait_return()
        return

    broker = input("券商名稱（Enter＝永豐複委託）：").strip() or "永豐複委託"
    account = input("帳戶標籤（Enter＝default）：").strip() or "default"
    try:
        preview = preview_cb_import_cli(path, profile_id=PROFILE_SINOPAC_CB_XLSX_V1)
    except Exception as exc:  # noqa: BLE001
        print(f"預覽失敗：{exc}")
        print("未寫入資料庫。")
        _cb_wait_return()
        return
    print(
        f"預覽：交易 {preview.trade_count}（買 {preview.buy_count}／賣 {preview.sell_count}），"
        f"排除 {preview.excluded_count}，錯誤 {preview.error_count}"
    )
    print(f"檔案 SHA-256：{preview.file_sha256}")
    if not ask_strict_yn("確認匯入此檔？(y/n)：", input_func=input):
        print("已取消匯入（未寫入資料庫）。")
        _cb_wait_return()
        return
    try:
        Session = open_cb_session_factory(cb_db)
        with Session() as session:
            result = apply_cb_import_cli(
                session,
                path,
                broker_name=broker,
                account_label=account,
                profile_id=PROFILE_SINOPAC_CB_XLSX_V1,
            )
            session.commit()
        print(
            f"匯入完成：already={result.already_imported} trades={result.trade_count} "
            f"errors={result.error_count}（{result.message}）"
        )
        print(f"券商／帳戶：{broker}／{account}")
        print(f"CB DB：{cb_db.resolve()}")
    except TradingReportError as exc:
        print(f"匯入失敗：{exc}")
    _cb_wait_return()


def _menu_cb_single_preview(settings) -> None:
    """單一檔案預覽（零寫入）。"""
    from backend.complex_brokerage.services.cb_batch_workflow import preview_cb_file

    input_root = Path(settings.input_dir).expanduser().resolve()
    while True:
        print()
        print("複委託單一檔案預覽（唯讀，不入帳、不移動）")
        print()
        print("1. 從待匯入資料夾選擇")
        print("2. 從已匯入資料夾選擇")
        print("3. 手動指定外部檔案")
        print("0. 返回上一層")
        print()
        sub = input("請輸入選項：").strip()
        if sub == "0":
            return
        if sub == "1":
            files = scan_input_files(input_root)
        elif sub == "2":
            files = scan_input_files(input_root / "imported", recursive=True)
        elif sub == "3":
            raw = input("完整檔案路徑（0 返回）：").strip()
            if raw == "0" or raw == "":
                continue
            path = _resolve_cb_user_file_path(raw)
            if not path.is_file():
                print("檔案不存在或不可讀。")
                continue
            files = [path]
        else:
            print("輸入無效。")
            continue
        if sub in {"1", "2"}:
            if not files:
                print("此資料夾沒有可預覽檔案。")
                continue
            print()
            for i, f in enumerate(files, start=1):
                print(f" [{i}] {f.name}")
            print()
            pick = input("輸入編號預覽；0 返回：").strip()
            if pick == "0":
                continue
            if not pick.isdigit() or not (1 <= int(pick) <= len(files)):
                print("輸入無效。")
                continue
            path = files[int(pick) - 1]
        else:
            path = files[0]

        compat = classify_file_for_cb_import(path)
        if compat == "incompatible_taiwan_equity":
            print("此檔案為台股格式，與複委託不相容。")
            continue
        if compat != "ok":
            print("無法以複委託 Profile 辨識此檔案。")
            continue
        try:
            preview = preview_cb_file(path)
        except Exception as exc:  # noqa: BLE001
            print(f"預覽失敗：{exc}")
            continue
        print()
        print(
            f"預覽：交易 {preview.trade_count}（買 {preview.buy_count}／賣 {preview.sell_count}），"
            f"排除 {preview.excluded_count}，錯誤 {preview.error_count}"
        )
        print(f"檔案 SHA-256：{preview.file_sha256}")
        print()
        _cb_wait_return()


def _menu_cb_trace(cb_db: Path) -> None:
    from backend.complex_brokerage.services.cb_batch_workflow import (
        list_cb_import_batch_summaries,
        list_cb_row_provenance,
    )
    from backend.complex_brokerage.services.cli_orchestration import open_cb_session_factory

    try:
        Session = open_cb_session_factory(cb_db)
        with Session() as session:
            batches = list_cb_import_batch_summaries(session)
            if not batches:
                print("目前沒有可查詢的複委託匯入紀錄。")
                _cb_wait_return()
                return
            while True:
                print()
                print("複委託歷史匯入紀錄")
                print()
                for i, b in enumerate(batches, start=1):
                    print(f" [{i}] {b['filename']}")
                    print(f"     時間：{format_history_timestamp(b['imported_at_utc'])}")
                    print(
                        f"     券商／帳戶：{b['broker']}／{b['account']}｜"
                        f"入帳 {format_display_number(b['trade_count'])}｜"
                        f"錯誤 {format_display_number(b['error_count'])}"
                    )
                    if b.get("archive_path"):
                        print(f"     內部 archive：{b['archive_path']}")
                    print()
                print("輸入編號查詢明細；0 返回")
                print()
                pick = input("> ").strip()
                if pick == "0":
                    return
                if not pick.isdigit() or not (1 <= int(pick) <= len(batches)):
                    print("輸入無效。")
                    continue
                batch_id = batches[int(pick) - 1]["batch_id"]
                rows = list_cb_row_provenance(session, batch_id)
                print()
                print(f"來源追溯：共 {format_display_number(len(rows))} 列（顯示前 20）")
                print()
                for row in rows[:20]:
                    print(
                        f"  row={row['row_index']} status={row['parse_status']} "
                        f"symbol={row['symbol'] or '—'} side={row['side'] or '—'}"
                    )
                print()
                _cb_wait_return("按 Enter 返回紀錄清單…")
    except TradingReportError as exc:
        print(f"追溯失敗：{exc}")
        _cb_wait_return()


def _menu_cb_fifo(cb_db: Path, settings) -> None:
    """多帳戶 FIFO Preview（current／stale／missing）後執行。"""
    from backend.complex_brokerage.services.cb_batch_workflow import (
        execute_cb_fifo_for_accounts,
        preview_cb_fifo_freshness,
    )
    from backend.complex_brokerage.services.cli_orchestration import (
        list_cb_brokers_and_accounts,
        open_cb_session_factory,
    )

    _ = settings
    try:
        Session = open_cb_session_factory(cb_db)
        with Session() as session:
            refs = list_cb_brokers_and_accounts(session)
            if not refs:
                print("尚無複委託帳戶，請先匯入。")
                _cb_wait_return()
                return
            print()
            print("FIFO 帳戶範圍：1=全部 2=單一帳戶 0=返回")
            scope = input("請輸入選項：").strip()
            if scope == "0":
                return
            if scope == "2":
                ref = _menu_pick_cb_account(session)
                if ref is None:
                    _cb_wait_return()
                    return
                account_ids = [ref.account_id]
            else:
                account_ids = [r.account_id for r in refs]

            previews = preview_cb_fifo_freshness(session, account_ids=account_ids)
            print()
            print("—— FIFO Preview ——")
            print()
            for row in previews:
                print(
                    f" · {row.broker_name}／{row.account_label}｜"
                    f"狀態={row.freshness}｜run={row.run_id or '（無）'}｜{row.detail}"
                )
            print()
            print("預設僅更新 missing／stale；輸入 f 可強制重配全部選定帳戶。")
            mode = input("Enter＝僅缺／過期｜f＝強制全部｜0＝取消：").strip().lower()
            if mode == "0":
                print("已取消。")
                _cb_wait_return()
                return
            if mode == "f":
                targets = [r.account_id for r in previews]
            else:
                targets = [
                    r.account_id for r in previews if r.freshness in ("missing", "stale")
                ]
            if not targets:
                print("沒有需要更新的帳戶（皆為 current）。")
                _cb_wait_return()
                return
            if not ask_strict_yn(
                f"確認對 {len(targets)} 個帳戶執行 FIFO？（不跨戶）(y/n)：",
                input_func=input,
            ):
                print("已取消。")
                _cb_wait_return()
                return
            results = execute_cb_fifo_for_accounts(session, targets)
            session.commit()
        print()
        print("—— FIFO 結果 ——")
        print()
        for row in results:
            if row["ok"]:
                print(
                    f" · {row['label']}｜run={row['run_id']} status={row['status']} "
                    f"matched={row['matched']} issues={row['issues']}"
                )
            else:
                print(f" · {row['label']}｜失敗：{row['error']}")
    except TradingReportError as exc:
        print(f"FIFO 失敗：{exc}")
    _cb_wait_return()


def _menu_cb_finance_preview(cb_db: Path, settings) -> None:
    from backend.complex_brokerage.services.cli_orchestration import (
        format_cb_finance_summary,
        open_cb_session_factory,
        project_cb_finance_cli,
    )

    _ = settings
    try:
        Session = open_cb_session_factory(cb_db)
        with Session() as session:
            ref = _menu_pick_cb_account(session)
            if ref is None:
                _cb_wait_return()
                return
            proj = project_cb_finance_cli(session, ref.account_id)
        print(f"帳戶：{ref.broker_name}／{ref.account_label}")
        print(format_cb_finance_summary(proj))
    except TradingReportError as exc:
        print(f"財務預覽失敗：{exc}")
    _cb_wait_return()


def _menu_cb_annual_report(cb_db: Path, settings) -> None:
    """多年選取＋共同 as_of；CB Allow Partial 仍不可繞過 Blocking。"""
    from datetime import date as date_cls

    from backend.complex_brokerage.services.cb_batch_workflow import list_cb_buy_years
    from backend.complex_brokerage.services.cli_orchestration import (
        export_cb_annual_cli,
        open_cb_session_factory,
        project_cb_finance_cli,
    )
    from backend.reports.report_version import prompt_report_version

    try:
        Session = open_cb_session_factory(cb_db)
        with Session() as session:
            ref = _menu_pick_cb_account(session)
            if ref is None:
                _cb_wait_return()
                return
            years = list_cb_buy_years(session, ref.account_id)
            if not years:
                print("此帳戶沒有買入交易年度可匯出。")
                _cb_wait_return()
                return
            print()
            print("可選買入年度：")
            for i, y in enumerate(years, start=1):
                print(f" [{i}] {y}")
            print()
            print("輸入編號多選（例 1,3）｜a 全選｜單一西元年｜0 取消")
            raw = input("> ").strip()
            if raw == "0":
                return
            selected_years: list[int] = []
            if raw.lower() == "a":
                selected_years = list(years)
            elif raw.isdigit() and len(raw) == 4:
                y = int(raw)
                if y not in years:
                    print(f"年度 {y} 不在可選清單。")
                    _cb_wait_return()
                    return
                selected_years = [y]
            else:
                parts = [p.strip() for p in raw.split(",") if p.strip()]
                for p in parts:
                    if not p.isdigit() or not (1 <= int(p) <= len(years)):
                        print("輸入無效。")
                        _cb_wait_return()
                        return
                    selected_years.append(years[int(p) - 1])
            if not selected_years:
                print("尚未選擇年度。")
                _cb_wait_return()
                return

            as_of_raw = input("共同截止日 as-of（YYYY-MM-DD；Enter＝今天）：").strip()
            as_of = None
            if as_of_raw:
                try:
                    as_of = date_cls.fromisoformat(as_of_raw)
                except ValueError:
                    print(f"無效截止日：{as_of_raw}")
                    _cb_wait_return()
                    return
            proj = project_cb_finance_cli(session, ref.account_id, as_of=as_of)
            print(f"目前 overall_verdict={proj.overall_verdict}")
            print(f"共同截止日：{as_of.isoformat() if as_of else '（今天）'}")
            if proj.overall_verdict in ("REVIEW_REQUIRED", "BLOCKING"):
                print("REVIEW REQUIRED／BLOCKING 不得匯出（Allow Partial 不可繞過）。")
                _cb_wait_return()
                return
            report_ver = prompt_report_version()
            if report_ver is None:
                _cb_wait_return()
                return
            out = _menu_pick_cb_output_directory(settings)
            if out is None:
                print("已取消輸出目錄選擇。")
                _cb_wait_return()
                return
            print(f"報表版本：{report_ver.value}｜年度：{selected_years}")
            if not ask_strict_yn("確認匯出年度報表？(y/n)：", input_func=input):
                print("已取消。")
                _cb_wait_return()
                return
            paths: list[Path] = []
            for year in selected_years:
                path = export_cb_annual_cli(
                    session,
                    account_id=ref.account_id,
                    report_year=year,
                    output_dir=out,
                    as_of=as_of,
                    report_version=report_ver.value,
                )
                paths.append(path)
        _print_cb_export_paths(paths)
        if paths and ask_strict_yn("是否開啟輸出資料夾？(y/n)：", input_func=input):
            _open_folder(paths[0])
    except TradingReportError as exc:
        print(f"匯出失敗：{exc}")
    _cb_wait_return()


def _menu_cb_stock_report(cb_db: Path, settings) -> None:
    """個股選股 UX＋布局／版本／開資料夾。"""
    from backend.complex_brokerage.services.cb_batch_workflow import list_cb_symbols
    from backend.complex_brokerage.services.cli_orchestration import (
        export_cb_stock_cli,
        open_cb_session_factory,
        project_cb_finance_cli,
    )
    from backend.reports.report_version import prompt_report_version

    try:
        Session = open_cb_session_factory(cb_db)
        with Session() as session:
            ref = _menu_pick_cb_account(session)
            if ref is None:
                _cb_wait_return()
                return
            symbols_avail = list_cb_symbols(session, ref.account_id)
            if not symbols_avail:
                print("此帳戶沒有標的可匯出。")
                _cb_wait_return()
                return
            print()
            print("選股：1=全部 2=依清單多選 3=手動輸入代號 0=取消")
            pick = input("請輸入選項：").strip()
            if pick == "0":
                return
            symbols: list[str] | None
            if pick == "1":
                symbols = None
            elif pick == "2":
                for i, (code, name) in enumerate(symbols_avail, start=1):
                    print(f" [{i}] {code} {name or ''}".rstrip())
                raw = input("輸入編號多選（例 1,3）｜a 全選：").strip()
                if raw.lower() == "a":
                    symbols = [c for c, _ in symbols_avail]
                else:
                    parts = [p.strip() for p in raw.split(",") if p.strip()]
                    symbols = []
                    for p in parts:
                        if not p.isdigit() or not (1 <= int(p) <= len(symbols_avail)):
                            print("輸入無效。")
                            _cb_wait_return()
                            return
                        symbols.append(symbols_avail[int(p) - 1][0])
            elif pick == "3":
                raw = input("代號（逗號分隔）：").strip()
                symbols = [s.strip() for s in raw.split(",") if s.strip()]
                if not symbols:
                    print("未輸入代號。")
                    _cb_wait_return()
                    return
            else:
                print("輸入無效。")
                _cb_wait_return()
                return

            print("布局：1=個股分檔 per_stock（預設） 2=合併 merged 0=取消")
            layout_pick = input("請輸入選項：").strip()
            if layout_pick == "0":
                print("已取消。")
                _cb_wait_return()
                return
            layout = "merged" if layout_pick == "2" else "per_stock"
            proj = project_cb_finance_cli(session, ref.account_id)
            print(f"目前 overall_verdict={proj.overall_verdict}")
            if proj.overall_verdict in ("REVIEW_REQUIRED", "BLOCKING"):
                print("REVIEW REQUIRED／BLOCKING 不得匯出（Allow Partial 不可繞過）。")
                _cb_wait_return()
                return
            report_ver = prompt_report_version()
            if report_ver is None:
                _cb_wait_return()
                return
            out = _menu_pick_cb_output_directory(settings)
            if out is None:
                print("已取消輸出目錄選擇。")
                _cb_wait_return()
                return
            print(f"報表版本：{report_ver.value}｜布局：{layout}")
            if report_ver.value == "v2" and layout == "merged":
                print("v2 merged 將輸出 FIFO 與原始交易兩本 Excel（同時間戳）。")
            if not ask_strict_yn("確認匯出個股報表？(y/n)：", input_func=input):
                print("已取消。")
                _cb_wait_return()
                return
            paths = export_cb_stock_cli(
                session,
                account_id=ref.account_id,
                output_dir=out,
                symbols=symbols,
                layout=layout,
                report_version=report_ver.value,
            )
        _print_cb_export_paths(list(paths))
        if paths and ask_strict_yn("是否開啟輸出資料夾？(y/n)：", input_func=input):
            _open_folder(paths[0])
    except TradingReportError as exc:
        print(f"匯出失敗：{exc}")
    _cb_wait_return()


def _menu_cb_audit_exceptions(cb_db: Path, settings) -> None:
    """對帳／財務異常唯讀（重用投影四態；不重算）。"""
    from backend.complex_brokerage.services.cli_orchestration import (
        format_cb_finance_summary,
        open_cb_session_factory,
        project_cb_finance_cli,
    )

    _ = settings
    try:
        Session = open_cb_session_factory(cb_db)
        with Session() as session:
            ref = _menu_pick_cb_account(session)
            if ref is None:
                _cb_wait_return()
                return
            proj = project_cb_finance_cli(session, ref.account_id)
        print()
        print(f"帳戶：{ref.broker_name}／{ref.account_label}")
        print("—— 對帳／財務狀態 ——")
        print(format_cb_finance_summary(proj))
        if proj.overall_verdict in ("PASS", "PASS_WITH_NOTES"):
            print()
            print("目前無阻擋性對帳異常。")
        else:
            print()
            print("請依 notes／四態處理後再匯出報表；Allow Partial 不可繞過 Blocking。")
    except TradingReportError as exc:
        print(f"對帳查詢失敗：{exc}")
    _cb_wait_return()


def _menu_cb_settings(settings) -> None:
    """D-09：共用設定檔＋ ``cb.`` 前綴專屬鍵；不覆寫 TW 既有鍵語意。"""
    while True:
        print()
        print("複委託設定（共用 user_workflow_settings；CB 專屬鍵使用 cb. 前綴）")
        print()
        print("1. 共用設定（來源／輸出／台股券商預設／歸檔）")
        print("2. 複委託預設券商（cb.default_broker）")
        print("3. 複委託預設帳戶（cb.default_account）")
        print("4. 查看目前全部設定（含 cb.）")
        print("0. 返回上一層")
        print()
        c = input("請輸入選項：").strip()
        if c == "0":
            return
        if c == "1":
            _menu_settings(settings)
            continue
        if c == "2":
            current = str(settings.cb_get("default_broker") or "")
            value = _prompt("複委託預設券商", current)
            if value:
                settings.cb_set("default_broker", value)
            path = save_workflow_settings(settings)
            print(f"已儲存：{shorten_display_path(path, project_root=PROJECT_ROOT)}")
            continue
        if c == "3":
            current = str(settings.cb_get("default_account") or "")
            value = _prompt("複委託預設帳戶", current)
            if value:
                settings.cb_set("default_account", value)
            path = save_workflow_settings(settings)
            print(f"已儲存：{shorten_display_path(path, project_root=PROJECT_ROOT)}")
            continue
        if c == "4":
            view: dict[str, Any] = {
                "input_dir": settings.input_dir,
                "output_dir": settings.output_dir,
                "default_accounts": settings.default_accounts,
                "archive": {
                    "auto_move_success": settings.archive.auto_move_success,
                    "classify_by_broker": settings.archive.classify_by_broker,
                    "classify_by_year_month": settings.archive.classify_by_year_month,
                },
            }
            for key, value in settings.cb_keys.items():
                view[f"cb.{key}"] = value
            for key, value in settings.unknown_keys.items():
                view[key] = value
            print(json.dumps(view, ensure_ascii=False, indent=2))
            continue
        print("輸入無效。請輸入 0～4。")


def _menu_cb_db_backup(cb_db: Path, settings) -> None:
    """D-05：複委託產品 DB 備份（重用 backup_database；正式閘維持）。"""
    from backend.config import formal_backup_dir

    _ = settings
    _print_product_backup_disclaimer()
    print(f"來源 CB DB：{cb_db.resolve()}")
    dest_dir = formal_backup_dir(production=production_cli_mode())
    print(f"預設目的地：{shorten_display_path(dest_dir, project_root=PROJECT_ROOT)}")
    if not ask_strict_yn("確認執行產品資料庫備份？(y/n)：", input_func=input):
        print("已取消。")
        _cb_wait_return()
        return
    try:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        dest = backup_database(
            cb_db,
            dest_dir,
            dest_name=f"complex_brokerage_backup_{stamp}.db",
            production=bool(production_cli_mode()),
        )
        print(f"備份完成：{dest}")
    except (TradingReportError, FileNotFoundError, OSError) as exc:
        print(f"備份失敗：{exc}")
    _cb_wait_return()


def _menu_cb_show_paths(cb_db: Path, settings) -> None:
    from backend.complex_brokerage.config import resolve_cb_source_archive_dir

    print()
    print(f"CB DB：{cb_db.resolve()}")
    print(f"來源 input：{Path(settings.input_dir).expanduser().resolve()}")
    print(f"輸出 output：{Path(settings.output_dir).expanduser().resolve()}")
    print(f"內部 archive：{resolve_cb_source_archive_dir().resolve()}")
    print()
    _cb_wait_return()


if __name__ == "__main__":
    raise SystemExit(main())
