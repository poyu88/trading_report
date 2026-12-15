"""FR-14 Stage 6：複委託 CLI／選單 orchestration（薄包裝；不重算財務／FIFO）。"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.complex_brokerage import PROFILE_SINOPAC_CB_XLSX_V1
from backend.complex_brokerage.config import assert_cb_isolated_db_path, resolve_cb_db_path
from backend.complex_brokerage.db.models import CbAccount, CbBroker, CbTradeRow
from backend.complex_brokerage.db.session import (
    create_cb_engine,
    init_cb_db,
    make_cb_session_factory,
)
from backend.complex_brokerage.finance.projection import (
    CbFinanceProjection,
    project_cb_finance_for_account,
)
from backend.complex_brokerage.services.import_service import (
    CbImportPreview,
    CbImportResult,
    apply_cb_import,
    preview_cb_import,
)
from backend.complex_brokerage.services.match_service import match_cb_fifo_for_account
from backend.complex_brokerage.services.report_export_service import (
    export_cb_annual_xlsx,
    export_cb_stock_xlsx,
)
from backend.domain.exceptions import TradingReportError


@dataclass(frozen=True)
class CbAccountRef:
    """複委託帳戶顯示列。"""

    account_id: str
    broker_name: str
    account_label: str


def cb_account_id_for(broker_name: str, account_label: str) -> str:
    """與 ``apply_cb_import`` 相同的穩定帳戶 UUID。"""
    return str(
        uuid.uuid5(uuid.NAMESPACE_URL, f"cb-account:{broker_name}:{account_label}")
    )


def resolve_cb_cli_db_path(cli_path: str | None = None) -> Path:
    """解析並強制隔離複委託 DB 路徑。正式模式僅允許正式複委託庫。"""
    from backend.complex_brokerage.config import resolve_cb_production_db_path
    from backend.services.batch_workflow_service import production_cli_mode

    if production_cli_mode():
        return assert_cb_isolated_db_path(resolve_cb_production_db_path(cli_path))
    return assert_cb_isolated_db_path(resolve_cb_db_path(cli_path))


def open_cb_session_factory(db_path: Path):
    """開啟已隔離之複委託 Session factory（假設 schema 已存在）。"""
    engine = create_cb_engine(assert_cb_isolated_db_path(db_path))
    return make_cb_session_factory(engine)


def ensure_cb_db_initialized(db_path: Path) -> Path:
    """於隔離路徑初始化／升級複委託 schema。"""
    resolved = assert_cb_isolated_db_path(db_path)
    init_cb_db(resolved, use_alembic=True)
    return resolved


def list_cb_brokers_and_accounts(session: Session) -> list[CbAccountRef]:
    """列出複委託券商／帳戶（供選單與 CLI 解析）。"""
    rows = session.execute(
        select(CbAccount, CbBroker)
        .join(CbBroker, CbAccount.broker_id == CbBroker.id)
        .order_by(CbBroker.name, CbAccount.account_label)
    ).all()
    return [
        CbAccountRef(
            account_id=acct.id,
            broker_name=broker.name,
            account_label=acct.account_label,
        )
        for acct, broker in rows
    ]


def resolve_cb_account_ref(
    session: Session,
    *,
    broker_name: str | None = None,
    account_label: str | None = None,
    account_id: str | None = None,
) -> CbAccountRef:
    """依帳戶 id 或券商＋標籤解析帳戶；錯誤時拋 ``TradingReportError``。"""
    if account_id:
        acct = session.get(CbAccount, account_id)
        if acct is None:
            raise TradingReportError(f"找不到複委託帳戶 id：{account_id}")
        broker = session.get(CbBroker, acct.broker_id)
        if broker is None:
            raise TradingReportError(f"帳戶缺少券商：{account_id}")
        return CbAccountRef(
            account_id=acct.id,
            broker_name=broker.name,
            account_label=acct.account_label,
        )
    if not broker_name or not account_label:
        raise TradingReportError("複委託帳戶須指定 --broker 與 --account，或 --account-id")
    wanted = cb_account_id_for(broker_name, account_label)
    acct = session.get(CbAccount, wanted)
    if acct is None:
        # 容許已存在但非 uuid5 規則之列（列舉比對）
        for ref in list_cb_brokers_and_accounts(session):
            if ref.broker_name == broker_name and ref.account_label == account_label:
                return ref
        raise TradingReportError(
            f"找不到複委託帳戶：券商={broker_name}／帳戶={account_label}"
        )
    broker = session.get(CbBroker, acct.broker_id)
    return CbAccountRef(
        account_id=acct.id,
        broker_name=broker.name if broker else broker_name,
        account_label=acct.account_label,
    )


def preview_cb_import_cli(
    path: Path,
    *,
    profile_id: str = PROFILE_SINOPAC_CB_XLSX_V1,
) -> CbImportPreview:
    """預覽匯入（零 DB 副作用）。"""
    return preview_cb_import(path, profile_id=profile_id)


def apply_cb_import_cli(
    session: Session,
    path: Path,
    *,
    broker_name: str,
    account_label: str,
    profile_id: str = PROFILE_SINOPAC_CB_XLSX_V1,
) -> CbImportResult:
    """套用匯入（呼叫端 commit）。"""
    return apply_cb_import(
        session,
        path,
        broker_name,
        account_label,
        profile_id=profile_id,
    )


def run_cb_fifo_cli(session: Session, account_id: str):
    """執行複委託 FIFO（重用 Stage 3）。"""
    return match_cb_fifo_for_account(session, account_id)


def project_cb_finance_cli(
    session: Session,
    account_id: str,
    *,
    as_of: date | None = None,
) -> CbFinanceProjection:
    """財務投影（重用 Stage 4；不重算）。"""
    return project_cb_finance_for_account(session, account_id, as_of=as_of)


def format_cb_finance_summary(proj: CbFinanceProjection) -> str:
    """四態與幣別彙總短文（CLI／選單呈現）。"""
    lines = [
        f"overall_verdict={proj.overall_verdict}",
        f"run_id={proj.run_id or '-'} current={proj.run_current}",
    ]
    if proj.notes:
        lines.append("notes: " + "; ".join(proj.notes))
    for ccy in sorted(
        set(proj.realized_pnl_by_currency)
        | set(proj.remaining_cost_by_currency)
        | set(proj.fee_total_by_currency)
    ):
        lines.append(
            f"{ccy}: pnl={proj.realized_pnl_by_currency.get(ccy, 0)} "
            f"remaining={proj.remaining_cost_by_currency.get(ccy, 0)} "
            f"fees={proj.fee_total_by_currency.get(ccy, 0)}"
        )
    return "\n".join(lines)


def export_cb_annual_cli(
    session: Session,
    *,
    account_id: str,
    report_year: int,
    output_dir: Path,
    as_of: date | None = None,
    allow_partial: bool = False,
    report_version: str | None = None,
) -> Path:
    """年度 Excel（重用 Stage 5；閘門不可繞過）。"""
    return export_cb_annual_xlsx(
        session,
        account_id=account_id,
        report_year=report_year,
        output_dir=output_dir,
        as_of=as_of,
        allow_partial=allow_partial,
        report_version=report_version,
    )


def export_cb_stock_cli(
    session: Session,
    *,
    account_id: str,
    output_dir: Path,
    symbols: list[str] | None = None,
    as_of: date | None = None,
    allow_partial: bool = False,
    layout: str = "per_stock",
    report_version: str | None = None,
) -> list[Path]:
    """個股 Excel（重用 Stage 5）。"""
    if layout not in ("per_stock", "merged"):
        raise TradingReportError("layout 僅允許 per_stock 或 merged")
    return export_cb_stock_xlsx(
        session,
        account_id=account_id,
        output_dir=output_dir,
        symbols=symbols,
        as_of=as_of,
        allow_partial=allow_partial,
        layout=layout,  # type: ignore[arg-type]
        report_version=report_version,
    )


def count_cb_trades(session: Session, account_id: str | None = None) -> int:
    """交易筆數（副作用檢查用）。"""
    stmt = select(CbTradeRow)
    if account_id:
        stmt = stmt.where(CbTradeRow.account_id == account_id)
    return len(list(session.scalars(stmt)))
