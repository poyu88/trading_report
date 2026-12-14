"""複委託匯入預覽與入庫（獨立產品 DB）。"""

from __future__ import annotations

import json
import shutil
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.complex_brokerage import PROFILE_SINOPAC_CB_XLSX_V1
from backend.complex_brokerage.config import resolve_cb_source_archive_dir
from backend.complex_brokerage.db.models import CbImportBatch, CbRawRow, CbTradeRow
from backend.complex_brokerage.db.repositories import (
    find_batch_by_hash,
    get_or_create_account,
    get_or_create_broker,
)
from backend.complex_brokerage.db_guard import assert_cb_session_writable
from backend.complex_brokerage.ingest.fees import FEE_KEYS
from backend.complex_brokerage.ingest.normalizer import CbNormalizedCandidate, normalize_cb_row
from backend.domain.exceptions import ProfileError, TradingReportError
from backend.ingest.excel_parser import parse_excel
from backend.ingest.mapping import load_profile, normalize_header
from backend.services.import_service import sha256_file, sha256_text

ALLOWED_CB_IMPORT_PROFILES: frozenset[str] = frozenset({PROFILE_SINOPAC_CB_XLSX_V1})


def assert_cb_import_profile_allowed(profile_id: str) -> None:
    """拒絕非複委託產品 Profile；於任何解析／DB 寫入前呼叫。"""
    if profile_id not in ALLOWED_CB_IMPORT_PROFILES:
        raise TradingReportError(
            f"Profile {profile_id} 非複委託產品契約，與複委託資料庫不相容；"
            "不得寫入複委託 DB。請改用台股交易管理或指定合法複委託 Profile"
        )


@dataclass
class CbPreviewRow:
    row_index: int
    status: str
    symbol: str | None = None
    side: str | None = None
    quantity: int | None = None
    message: str | None = None


@dataclass
class CbImportPreview:
    file_path: str
    file_sha256: str
    profile_id: str
    profile_version: int
    total_rows: int
    trade_count: int
    buy_count: int
    sell_count: int
    excluded_count: int
    error_count: int
    rows: list[CbPreviewRow]


@dataclass
class CbImportResult:
    batch_id: str
    already_imported: bool
    trade_count: int
    excluded_count: int
    error_count: int
    message: str


def _archive_source(path: Path, file_hash: str) -> Path:
    archive_dir = resolve_cb_source_archive_dir()
    archive_dir.mkdir(parents=True, exist_ok=True)
    dest = archive_dir / f"{file_hash}{path.suffix.lower()}"
    if not dest.exists():
        shutil.copy2(path, dest)
    return dest


def _process_cb_rows(path: Path, profile_id: str) -> tuple[Any, list[tuple[int, dict, CbNormalizedCandidate]]]:
    assert_cb_import_profile_allowed(profile_id)
    profile = load_profile(profile_id)
    table = parse_excel(path, profile)
    missing = [h for h in profile.normalized_required if h not in table.headers]
    if missing:
        raise ProfileError(f"來源缺少必要表頭：{missing}")
    processed: list[tuple[int, dict, CbNormalizedCandidate]] = []
    for row_index, values in table.rows:
        original = {
            normalize_header(table.headers[i]): values[i] for i in range(len(table.headers))
        }
        cand = normalize_cb_row(row_index, original, side_map=profile.side_map)
        processed.append((row_index, original, cand))
    return profile, processed


def preview_cb_import(
    path: Path,
    profile_id: str = PROFILE_SINOPAC_CB_XLSX_V1,
) -> CbImportPreview:
    """預覽複委託匯入（不寫 DB）。"""
    from backend.config import guard_operational_path
    from backend.services.batch_workflow_service import production_cli_mode

    path = guard_operational_path(
        Path(path), production=production_cli_mode(), label="複委託匯入來源檔"
    )
    assert_cb_import_profile_allowed(profile_id)
    file_hash = sha256_file(path)
    profile, processed = _process_cb_rows(path, profile_id)
    rows: list[CbPreviewRow] = []
    buy = sell = excluded = errors = trades = 0
    for row_index, _orig, cand in processed:
        if cand.excluded:
            excluded += 1
            rows.append(CbPreviewRow(row_index, "excluded", message=cand.exclude_reason))
        elif cand.error_code:
            errors += 1
            rows.append(
                CbPreviewRow(
                    row_index,
                    "error",
                    symbol=cand.symbol,
                    message=cand.error_message or cand.error_code,
                )
            )
        else:
            trades += 1
            if cand.side == "BUY":
                buy += 1
            else:
                sell += 1
            rows.append(
                CbPreviewRow(
                    row_index,
                    "ok",
                    symbol=cand.symbol,
                    side=cand.side,
                    quantity=cand.quantity,
                )
            )
    return CbImportPreview(
        file_path=str(path),
        file_sha256=file_hash,
        profile_id=profile.profile_id,
        profile_version=profile.version,
        total_rows=len(processed),
        trade_count=trades,
        buy_count=buy,
        sell_count=sell,
        excluded_count=excluded,
        error_count=errors,
        rows=rows,
    )


def apply_cb_import(
    session: Session,
    path: Path,
    broker_name: str,
    account_label: str,
    profile_id: str = PROFILE_SINOPAC_CB_XLSX_V1,
) -> CbImportResult:
    """入庫複委託交易（同雜湊冪等）；呼叫端 commit。"""
    from backend.config import guard_operational_path
    from backend.services.batch_workflow_service import production_cli_mode

    path = guard_operational_path(
        Path(path), production=production_cli_mode(), label="複委託匯入來源檔"
    )
    assert_cb_import_profile_allowed(profile_id)
    assert_cb_session_writable(session)
    file_hash = sha256_file(path)
    profile, processed = _process_cb_rows(path, profile_id)

    broker_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"cb-broker:{broker_name}"))
    account_id = str(
        uuid.uuid5(uuid.NAMESPACE_URL, f"cb-account:{broker_name}:{account_label}")
    )
    get_or_create_broker(session, broker_id, broker_name)
    account = get_or_create_account(session, account_id, broker_id, account_label)

    existing = find_batch_by_hash(
        session, account.id, file_hash, profile.profile_id, profile.version
    )
    if existing:
        trade_count = session.scalar(
            select(func.count())
            .select_from(CbTradeRow)
            .join(CbRawRow, CbTradeRow.raw_row_id == CbRawRow.id)
            .where(CbRawRow.batch_id == existing.id)
        ) or 0
        return CbImportResult(
            batch_id=existing.id,
            already_imported=True,
            trade_count=trade_count,
            excluded_count=0,
            error_count=0,
            message="同帳戶同檔已匯入，未新增交易",
        )

    archive_path = _archive_source(path, file_hash)
    batch_id = str(uuid.uuid4())
    batch = CbImportBatch(
        id=batch_id,
        account_id=account.id,
        file_sha256=file_hash,
        filename=path.name,
        profile_id=profile.profile_id,
        profile_version=profile.version,
        status="completed",
        archive_path=str(archive_path),
    )
    session.add(batch)

    trades = excluded = errors = 0
    for row_index, original, cand in processed:
        raw_id = str(uuid.uuid4())
        raw_json = json.dumps(original, ensure_ascii=False)
        if cand.excluded:
            status = "excluded"
            excluded += 1
            err = "EXCLUDED"
        elif cand.error_code:
            status = "error"
            errors += 1
            err = cand.error_code
        else:
            status = "ok"
            err = None
            trades += 1

        raw = CbRawRow(
            id=raw_id,
            batch_id=batch_id,
            sheet_name="",
            row_index=row_index,
            raw_json=raw_json,
            row_sha256=sha256_text(raw_json),
            parse_status=status,
            error_code=err,
        )
        session.add(raw)

        if status != "ok" or cand.side is None:
            continue

        fee_txt = cand.fee_txt
        trade = CbTradeRow(
            id=str(uuid.uuid4()),
            raw_row_id=raw_id,
            account_id=account.id,
            symbol=cand.symbol or "",
            name=cand.name,
            trade_date=cand.trade_date or "",
            trade_time=None,
            source_order=row_index,
            side=cand.side,
            trade_type="CASH",
            currency=cand.currency or "",
            quantity=cand.quantity,
            unit_price_txt=cand.unit_price_txt,
            gross_amount_txt=cand.gross_amount_txt,
            commission_txt=fee_txt.get("commission", "0"),
            trade_tax_txt=fee_txt.get("trade_tax", "0"),
            stamp_duty_txt=fee_txt.get("stamp_duty", "0"),
            exchange_tax_txt=fee_txt.get("exchange_tax", "0"),
            remittance_fee_txt=fee_txt.get("remittance_fee", "0"),
            management_fee_txt=fee_txt.get("management_fee", "0"),
            service_fee_txt=fee_txt.get("service_fee", "0"),
            transaction_levy_txt=fee_txt.get("transaction_levy", "0"),
            net_settlement_txt=cand.net_settlement_txt,
            settlement_date=cand.settlement_date,
            settlement_method=cand.settlement_method,
            raw_payload_json=raw_json,
        )
        assert all(k in fee_txt for k in FEE_KEYS)
        session.add(trade)

    session.flush()
    return CbImportResult(
        batch_id=batch_id,
        already_imported=False,
        trade_count=trades,
        excluded_count=excluded,
        error_count=errors,
        message="匯入完成",
    )
