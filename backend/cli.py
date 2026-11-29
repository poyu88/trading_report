"""本機 CLI：db / import / match / report / audit。"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from alembic.config import Config
from sqlalchemy.orm import Session

from alembic import command
from backend.config import DEFAULT_OUTPUT_DIR, PROJECT_ROOT, resolve_db_path
from backend.db.repositories import find_account_by_label
from backend.db.session import create_db_engine, init_db, integrity_check, make_session_factory
from backend.domain.exceptions import BlockingExceptionError, TradingReportError
from backend.services.allocation_service import match_fifo_for_account
from backend.services.backup_service import backup_database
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

    p_audit = sub.add_parser("audit", help="稽核摘要", parents=[db_parent])
    p_audit.add_argument("--account", required=True)

    exp = sub.add_parser("export", help="匯出標準交易／空白模板", parents=[db_parent])
    exp_sub = exp.add_subparsers(dest="export_command", required=True)
    p_trades = exp_sub.add_parser("trades", help="匯出標準化交易 CSV", parents=[db_parent])
    p_trades.add_argument("--output", required=True, help="輸出 CSV 路徑")
    p_trades.add_argument("--broker", default=None, help="過濾券商名稱")
    p_trades.add_argument("--account", default=None, help="過濾帳戶標籤")
    p_trades.add_argument("--symbol", default=None, help="過濾股票代號")
    p_trades.add_argument("--trade-type", default=None, dest="trade_type", help="CASH／DAY_TRADE")
    p_trades.add_argument("--date-from", default=None, dest="date_from", help="起日 YYYY-MM-DD")
    p_trades.add_argument("--date-to", default=None, dest="date_to", help="迄日 YYYY-MM-DD")
    p_tmpl = exp_sub.add_parser("template", help="匯出空白標準交易模板 CSV")
    p_tmpl.add_argument("--output", required=True, help="輸出 CSV 路徑")

    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI 進入點：db／import／match／report／audit。

    Args:
        argv: 參數清單；``None`` 時使用 ``sys.argv``。

    Returns:
        Process exit code（0 成功；業務錯誤 1；用法錯誤 2）。
    """
    parser = _build_parser()
    args = parser.parse_args(argv)
    db_path = resolve_db_path(args.db)

    try:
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
        parser.error(f"未知命令：{args.command}")
        return 2
    except TradingReportError as exc:
        print(f"錯誤：{exc}", file=sys.stderr)
        return 1
    except Exception as exc:  # noqa: BLE001
        print(f"未預期錯誤：{exc}", file=sys.stderr)
        return 1


def _session(db_path: Path) -> Session:
    engine = create_db_engine(db_path)
    return make_session_factory(engine)()


def _cmd_db(args: argparse.Namespace, db_path: Path) -> int:
    if args.db_command == "init":
        db_path.parent.mkdir(parents=True, exist_ok=True)
        # 以 Alembic migration 建表（測試可用 backend.db.session.init_db）
        os.environ["TRADING_DB_PATH"] = str(db_path.resolve())
        cfg = Config(str(PROJECT_ROOT / "alembic.ini"))
        cfg.set_main_option("sqlalchemy.url", f"sqlite:///{db_path.resolve().as_posix()}")
        command.upgrade(cfg, "head")
        engine = create_db_engine(db_path)
        check = integrity_check(engine)
        print(f"資料庫已初始化：{db_path}")
        print(f"integrity_check={check}")
        return 0
    if args.db_command == "backup":
        out = Path(args.output_dir) if args.output_dir else None
        dest = backup_database(db_path, out)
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
            f"trade_type={type_counts}"
        )
        return 0
    if args.import_command == "apply":
        path = Path(args.file)
        # 確保 DB 存在
        if not db_path.exists():
            init_db(db_path)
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
    session = _session(db_path)
    try:
        account_id = _resolve_account_id(session, args.account)
        run, result = match_fifo_for_account(session, account_id)
        session.commit()
        print(
            json.dumps(
                {
                    "run_id": run.id,
                    "status": run.status,
                    "allocations": len(result.allocations),
                    "issues": len(result.issues),
                    "blocking": result.blocking,
                    "unsold_lots": len(result.unsold),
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


def _cmd_report(args: argparse.Namespace, db_path: Path) -> int:
    if args.report_command != "detail":
        return 2
    session = _session(db_path)
    try:
        account_id = _resolve_account_id(session, args.account)
        xlsx, audit, exc = generate_detail_report(
            session,
            account_id,
            Path(args.output_dir),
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


def _cmd_export(args: argparse.Namespace, db_path: Path) -> int:
    if args.export_command == "template":
        dest = export_standard_trade_template_csv(Path(args.output))
        print(f"空白標準模板：{dest}")
        print(f"profile：{STANDARD_TRADE_PROFILE_ID}")
        print(
            "填寫說明：row_action 填 ADD 表示新增；既有匯出列為 REFERENCE（不會入帳）。"
            "日期 YYYY-MM-DD；side=BUY|SELL；trade_type=CASH|DAY_TRADE；"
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


if __name__ == "__main__":
    raise SystemExit(main())
