"""匯入預覽與入庫。"""

from __future__ import annotations

import hashlib
import json
import shutil
import uuid
from dataclasses import asdict, dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.config import resolve_source_archive_dir
from backend.db.models import ImportBatch, RawRow, TradeRow
from backend.db.repositories import find_batch_by_hash, get_or_create_account, get_or_create_broker
from backend.domain.exceptions import FileFormatError
from backend.domain.models import decimal_to_txt
from backend.ingest.csv_parser import parse_csv
from backend.ingest.detector import FileKind, detect_file
from backend.ingest.esun_xlsx_parser import parse_esun_xlsx
from backend.ingest.excel_parser import parse_excel
from backend.ingest.html_parser import ParsedTable, parse_html_table
from backend.ingest.mapping import MappingProfile, load_profile, map_row
from backend.ingest.normalizer import NormalizedCandidate, normalize_mapped_row
from backend.ingest.validator import validate_gross_consistency
from backend.services.standard_trade_csv import STANDARD_TRADE_PROFILE_ID


@dataclass
class PreviewRow:
    row_index: int
    status: str
    symbol: str | None = None
    side: str | None = None
    quantity: int | None = None
    message: str | None = None
    trade_type: str | None = None


@dataclass
class ImportPreview:
    file_path: str
    file_kind: str
    file_sha256: str
    profile_id: str
    profile_version: int
    total_rows: int
    trade_count: int
    buy_count: int
    sell_count: int
    excluded_count: int
    error_count: int
    rows: list[PreviewRow]
    finance_totals: dict[str, Any] | None = None
    trade_type_counts: dict[str, int] | None = None
    source_reconciliation: dict[str, Any] | None = None
    reference_count: int = 0


@dataclass
class ImportResult:
    batch_id: str
    already_imported: bool
    trade_count: int
    excluded_count: int
    error_count: int
    message: str
    # 參考列筆數（parse_status=reference）；excluded_count 既有口徑仍可含 REFERENCE
    reference_count: int = 0


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _parse_with_profile(path: Path, profile: MappingProfile) -> tuple[ParsedTable, str]:
    detected = detect_file(path)
    if profile.source_format == "esun_xlsx":
        if detected.kind not in (FileKind.OLE_XLS, FileKind.XLSX):
            raise FileFormatError(
                f"esun_xlsx profile 需要真 Excel，實際為：{detected.kind.value}"
            )
        table = parse_esun_xlsx(path, profile)
        return table, detected.kind.value
    if detected.kind == FileKind.HTML_TABLE:
        table = parse_html_table(path, profile, encoding=detected.encoding or "utf-8")
    elif detected.kind == FileKind.CSV:
        table = parse_csv(path, profile, encoding=detected.encoding or "utf-8-sig")
    elif detected.kind in (FileKind.OLE_XLS, FileKind.XLSX):
        table = parse_excel(path, profile)
    else:
        raise FileFormatError(f"不支援的格式：{detected.kind}")
    return table, detected.kind.value


def _process_rows(
    table: ParsedTable,
    profile: MappingProfile,
) -> list[tuple[int, dict[str, str], NormalizedCandidate]]:
    results: list[tuple[int, dict[str, str], NormalizedCandidate]] = []
    for row_index, values in table.rows:
        original = {
            table.headers[i]: values[i] for i in range(len(table.headers))
        }
        mapped = map_row(table.headers, values, profile)
        candidate = normalize_mapped_row(mapped, profile, original)
        if not candidate.excluded and not candidate.error_code:
            mismatch = validate_gross_consistency(candidate, profile)
            if mismatch:
                candidate.error_code = mismatch
                candidate.error_message = (
                    f"成交金額與單價×股數差異過大："
                    f"{candidate.gross_amount} vs {candidate.unit_price * candidate.quantity}"
                )
        results.append((row_index, original, candidate))
    return results


def summarize_ok_finance(
    processed: list[tuple[int, dict[str, str], NormalizedCandidate]],
) -> dict[str, Any]:
    """彙總成功交易列之股數／成交金額／費用／淨收付（供 Preview／驗收）。"""
    quantity = 0
    gross = Decimal(0)
    commission = Decimal(0)
    tax = Decimal(0)
    interest = Decimal(0)
    net = Decimal(0)
    net_seen = False
    for _row_index, _original, cand in processed:
        if cand.excluded or cand.error_code or cand.is_reference:
            continue
        quantity += cand.quantity
        gross += cand.gross_amount
        commission += cand.commission
        tax += cand.tax
        interest += cand.interest
        if cand.net_settlement is not None:
            net += cand.net_settlement
            net_seen = True
    return {
        "quantity": quantity,
        "gross_amount": str(gross),
        "commission": str(commission),
        "tax": str(tax),
        "interest": str(interest),
        "net_settlement": str(net) if net_seen else None,
    }


def count_trade_types(
    processed: list[tuple[int, dict[str, str], NormalizedCandidate]],
) -> dict[str, int]:
    """統計成功交易列的 trade_type 筆數。"""
    counts: dict[str, int] = {}
    for _row_index, _original, cand in processed:
        if cand.excluded or cand.error_code or cand.is_reference:
            continue
        counts[cand.trade_type] = counts.get(cand.trade_type, 0) + 1
    return counts


def _status_reason_from_raw(
    parse_status: str,
    error_code: str | None,
    raw_json: str,
) -> str | None:
    """由既有 raw_json／error_code 組出可讀原因（不改 raw_json／不升 profile）。"""
    if parse_status == "ok":
        return None
    first_cell = ""
    try:
        obj = json.loads(raw_json)
        if isinstance(obj, dict) and obj:
            first_cell = str(next(iter(obj.values())))
    except (json.JSONDecodeError, TypeError, StopIteration):
        first_cell = ""
    if parse_status == "excluded":
        if first_cell:
            return f"排除列：{first_cell}"
        return error_code or "EXCLUDED"
    if parse_status == "error":
        if error_code and first_cell:
            return f"{error_code}：{first_cell}"
        return error_code
    return error_code


def preview_import(path: Path, profile_id: str) -> ImportPreview:
    """預覽匯入：解析並標準化，**不**寫入資料庫。

    Args:
        path: 對帳單檔案路徑。
        profile_id: mapping profile 識別（如 ``statement_html_v1``）。

    Returns:
        ``ImportPreview``（筆數統計、列狀態、檔案 SHA-256、財務合計）。
    """
    from backend.config import guard_operational_path
    from backend.services.batch_workflow_service import production_cli_mode

    path = guard_operational_path(
        Path(path), production=production_cli_mode(), label="匯入來源檔"
    )
    profile = load_profile(profile_id)
    file_hash = sha256_file(path)
    table, kind = _parse_with_profile(path, profile)
    processed = _process_rows(table, profile)

    preview_rows: list[PreviewRow] = []
    buy = sell = excluded = errors = trades = references = 0
    for row_index, _original, cand in processed:
        if cand.is_reference:
            references += 1
            preview_rows.append(
                PreviewRow(
                    row_index,
                    "reference",
                    symbol=cand.symbol or None,
                    side=cand.side or None,
                    message=cand.exclude_reason,
                )
            )
        elif cand.excluded:
            excluded += 1
            preview_rows.append(
                PreviewRow(row_index, "excluded", message=cand.exclude_reason)
            )
        elif cand.error_code:
            errors += 1
            preview_rows.append(
                PreviewRow(
                    row_index,
                    "error",
                    symbol=cand.symbol or None,
                    message=cand.error_message or cand.error_code,
                )
            )
        else:
            trades += 1
            if cand.side == "BUY":
                buy += 1
            else:
                sell += 1
            preview_rows.append(
                PreviewRow(
                    row_index,
                    "ok",
                    symbol=cand.symbol,
                    side=cand.side,
                    quantity=cand.quantity,
                    trade_type=cand.trade_type,
                )
            )

    return ImportPreview(
        file_path=str(path),
        file_kind=kind,
        file_sha256=file_hash,
        profile_id=profile.profile_id,
        profile_version=profile.version,
        total_rows=len(processed),
        trade_count=trades,
        buy_count=buy,
        sell_count=sell,
        excluded_count=excluded,
        error_count=errors,
        rows=preview_rows,
        finance_totals=summarize_ok_finance(processed),
        trade_type_counts=count_trade_types(processed),
        source_reconciliation=table.source_reconciliation,
        reference_count=references,
    )


def _archive_source(path: Path, file_hash: str) -> Path:
    archive_dir = resolve_source_archive_dir()
    archive_dir.mkdir(parents=True, exist_ok=True)
    dest = archive_dir / f"{file_hash}{path.suffix.lower()}"
    if not dest.exists():
        shutil.copy2(path, dest)
    return dest


def apply_import(
    session: Session,
    path: Path,
    broker_name: str,
    account_label: str,
    profile_id: str,
) -> ImportResult:
    """正式匯入：入庫交易列並歸檔來源檔（同雜湊批次可冪等）。

    拒絕複委託產品 Profile 寫入台股 DB（內容／產品隔離）。

    Args:
        session: SQLAlchemy Session（呼叫端負責 commit）。
        path: 對帳單檔案路徑。
        broker_name: 券商顯示名稱。
        account_label: 帳戶標籤（非 DB 主鍵）。
        profile_id: mapping profile 識別。

    Returns:
        ``ImportResult``（含 batch／trade_count；重複檔不重複入交易）。
    """
    from backend.config import guard_operational_path
    from backend.services.batch_workflow_service import (
        assert_tw_import_profile_allowed,
        production_cli_mode,
    )

    path = guard_operational_path(
        Path(path), production=production_cli_mode(), label="匯入來源檔"
    )
    assert_tw_import_profile_allowed(profile_id)
    profile = load_profile(profile_id)
    file_hash = sha256_file(path)
    table, _kind = _parse_with_profile(path, profile)

    broker_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"broker:{broker_name}"))
    account_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"account:{broker_name}:{account_label}"))
    broker = get_or_create_broker(session, broker_id, broker_name)
    account = get_or_create_account(session, account_id, broker.id, account_label)

    existing = find_batch_by_hash(
        session, account.id, file_hash, profile.profile_id, profile.version
    )
    if existing:
        trade_count = session.scalar(
            select(func.count())
            .select_from(TradeRow)
            .join(RawRow, TradeRow.raw_row_id == RawRow.id)
            .where(RawRow.batch_id == existing.id)
        ) or 0
        return ImportResult(
            batch_id=existing.id,
            already_imported=True,
            trade_count=trade_count,
            excluded_count=0,
            error_count=0,
            message="同帳戶同檔已匯入，未新增交易",
        )

    processed = _process_rows(table, profile)
    archive_path = _archive_source(path, file_hash)
    batch_id = str(uuid.uuid4())
    batch = ImportBatch(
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

    trade_count = excluded_count = error_count = reference_count = 0
    for row_index, original, cand in processed:
        raw_json = json.dumps(original, ensure_ascii=False)
        raw_id = str(uuid.uuid4())
        if cand.is_reference:
            status = "reference"
            error_code = "REFERENCE"
            excluded_count += 1
            reference_count += 1
        elif cand.excluded:
            status = "excluded"
            error_code = "EXCLUDED"
            excluded_count += 1
        elif cand.error_code:
            status = "error"
            error_code = cand.error_code
            error_count += 1
        else:
            if profile.profile_id == STANDARD_TRADE_PROFILE_ID:
                row_broker = str(original.get("broker", "")).strip()
                row_account = str(original.get("account", "")).strip()
                if row_broker and row_broker != broker_name:
                    status = "error"
                    error_code = "BROKER_MISMATCH"
                    error_count += 1
                elif row_account and row_account != account_label:
                    status = "error"
                    error_code = "ACCOUNT_MISMATCH"
                    error_count += 1
                else:
                    status = "ok"
                    error_code = None
                    trade_count += 1
            else:
                status = "ok"
                error_code = None
                trade_count += 1

        raw = RawRow(
            id=raw_id,
            batch_id=batch_id,
            sheet_name=table.sheet_name,
            row_index=row_index,
            raw_json=raw_json,
            row_sha256=sha256_text(raw_json),
            parse_status=status,
            error_code=error_code,
        )
        session.add(raw)

        if status == "ok":
            trade = TradeRow(
                id=str(uuid.uuid4()),
                raw_row_id=raw_id,
                account_id=account.id,
                symbol=cand.symbol,
                name=cand.name,
                trade_date=cand.trade_date.isoformat(),
                trade_time=cand.trade_time,
                trade_sequence=None,
                side=cand.side,
                trade_type=cand.trade_type,
                currency=cand.currency,
                quantity=cand.quantity,
                unit_price_txt=decimal_to_txt(cand.unit_price),
                gross_amount_txt=decimal_to_txt(cand.gross_amount),
                commission_txt=decimal_to_txt(cand.commission),
                tax_txt=decimal_to_txt(cand.tax),
                interest_txt=decimal_to_txt(cand.interest),
                net_settlement_txt=(
                    decimal_to_txt(cand.net_settlement) if cand.net_settlement is not None else None
                ),
                external_trade_id=cand.external_trade_id,
                raw_payload_json=raw_json,
            )
            session.add(trade)

    session.flush()
    return ImportResult(
        batch_id=batch_id,
        already_imported=False,
        trade_count=trade_count,
        excluded_count=excluded_count,
        error_count=error_count,
        message=f"匯入完成：交易 {trade_count}、排除 {excluded_count}、錯誤 {error_count}",
        reference_count=reference_count,
    )


def _multi_row_provenance_from_raw(raw_json: str) -> dict[str, Any]:
    """自 raw_json 抽出玉山多列追溯欄（缺則為 None；不改 raw／不升 profile）。"""
    date_source_row: int | None = None
    symbol_source_row: int | None = None
    symbol_raw: str | None = None
    try:
        obj = json.loads(raw_json)
    except (json.JSONDecodeError, TypeError):
        return {
            "date_source_row": None,
            "symbol_source_row": None,
            "symbol_raw": None,
        }
    if isinstance(obj, dict):
        date_cell = obj.get("_src_date_row")
        symbol_row_cell = obj.get("_src_symbol_row")
        symbol_raw_cell = obj.get("_src_symbol_raw")
        if date_cell not in (None, ""):
            try:
                date_source_row = int(str(date_cell))
            except ValueError:
                date_source_row = None
        if symbol_row_cell not in (None, ""):
            try:
                symbol_source_row = int(str(symbol_row_cell))
            except ValueError:
                symbol_source_row = None
        if symbol_raw_cell not in (None, ""):
            symbol_raw = str(symbol_raw_cell)
    return {
        "date_source_row": date_source_row,
        "symbol_source_row": symbol_source_row,
        "symbol_raw": symbol_raw,
    }


def list_row_provenance(session: Session, batch_id: str) -> list[dict[str, Any]]:
    """查詢單一匯入批次的單列來源追溯（B2 最小可用；無 Migration）。

    每列含：filename／file_sha256／batch_id／profile_id／profile_version／
    row_index／raw_json／parse_status／error_code／status_reason／
    以及對應 trade（若有）。玉山多列時另含 date_source_row／
    symbol_source_row／symbol_raw（來自 raw_json 既有鍵）。
    """
    batch = session.get(ImportBatch, batch_id)
    if batch is None:
        return []

    stmt = (
        select(RawRow, TradeRow)
        .outerjoin(TradeRow, TradeRow.raw_row_id == RawRow.id)
        .where(RawRow.batch_id == batch_id)
        .order_by(RawRow.row_index)
    )
    out: list[dict[str, Any]] = []
    for raw, trade in session.execute(stmt).all():
        multi = _multi_row_provenance_from_raw(raw.raw_json)
        out.append(
            {
                "batch_id": batch.id,
                "filename": batch.filename,
                "file_sha256": batch.file_sha256,
                "profile_id": batch.profile_id,
                "profile_version": batch.profile_version,
                "row_index": raw.row_index,
                "sheet_name": raw.sheet_name,
                "raw_row_id": raw.id,
                "raw_json": raw.raw_json,
                "row_sha256": raw.row_sha256,
                "parse_status": raw.parse_status,
                "error_code": raw.error_code,
                "status_reason": _status_reason_from_raw(
                    raw.parse_status, raw.error_code, raw.raw_json
                ),
                "date_source_row": multi["date_source_row"],
                "symbol_source_row": multi["symbol_source_row"],
                "symbol_raw": multi["symbol_raw"],
                "trade_id": trade.id if trade is not None else None,
                "symbol": trade.symbol if trade is not None else None,
                "side": trade.side if trade is not None else None,
                "trade_type": trade.trade_type if trade is not None else None,
            }
        )
    return out


def preview_to_dict(preview: ImportPreview) -> dict[str, Any]:
    return {
        **{k: v for k, v in asdict(preview).items() if k != "rows"},
        "rows": [asdict(r) for r in preview.rows[:50]],
        "rows_truncated": len(preview.rows) > 50,
    }
