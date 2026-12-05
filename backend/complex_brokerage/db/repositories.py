"""複委託帳戶／批次查詢（同構台股 uuid5 規則，落在產品 DB）。"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.complex_brokerage.db.models import CbAccount, CbBroker, CbImportBatch


def get_or_create_broker(session: Session, broker_id: str, name: str) -> CbBroker:
    existing = session.get(CbBroker, broker_id)
    if existing:
        return existing
    broker = CbBroker(id=broker_id, name=name)
    session.add(broker)
    session.flush()
    return broker


def get_or_create_account(
    session: Session,
    account_id: str,
    broker_id: str,
    account_label: str,
) -> CbAccount:
    existing = session.get(CbAccount, account_id)
    if existing:
        return existing
    account = CbAccount(id=account_id, broker_id=broker_id, account_label=account_label)
    session.add(account)
    session.flush()
    return account


def find_batch_by_hash(
    session: Session,
    account_id: str,
    file_sha256: str,
    profile_id: str,
    profile_version: int,
) -> CbImportBatch | None:
    stmt = select(CbImportBatch).where(
        CbImportBatch.account_id == account_id,
        CbImportBatch.file_sha256 == file_sha256,
        CbImportBatch.profile_id == profile_id,
        CbImportBatch.profile_version == profile_version,
    )
    return session.scalars(stmt).first()
