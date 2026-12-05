"""複委託獨立 ORM（CbBase；不與台股 Base.metadata 混用）。"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow() -> datetime:
    return datetime.now(UTC)


class CbBase(DeclarativeBase):
    """複委託 metadata 根。"""


class CbBroker(CbBase):
    __tablename__ = "brokers"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    name: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)

    accounts: Mapped[list[CbAccount]] = relationship(back_populates="broker")


class CbAccount(CbBase):
    __tablename__ = "accounts"
    __table_args__ = (UniqueConstraint("broker_id", "account_label", name="uq_cb_broker_account"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    broker_id: Mapped[str] = mapped_column(ForeignKey("brokers.id"), nullable=False)
    account_label: Mapped[str] = mapped_column(String(128), nullable=False)

    broker: Mapped[CbBroker] = relationship(back_populates="accounts")
    batches: Mapped[list[CbImportBatch]] = relationship(back_populates="account")
    trades: Mapped[list[CbTradeRow]] = relationship(back_populates="account")


class CbImportBatch(CbBase):
    __tablename__ = "import_batches"
    __table_args__ = (
        UniqueConstraint(
            "account_id",
            "file_sha256",
            "profile_id",
            "profile_version",
            name="uq_cb_batch_file",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    account_id: Mapped[str] = mapped_column(ForeignKey("accounts.id"), nullable=False)
    file_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    filename: Mapped[str] = mapped_column(String(512), nullable=False)
    profile_id: Mapped[str] = mapped_column(String(64), nullable=False)
    profile_version: Mapped[int] = mapped_column(Integer, nullable=False)
    imported_at_utc: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="completed")
    archive_path: Mapped[str | None] = mapped_column(String(1024))

    account: Mapped[CbAccount] = relationship(back_populates="batches")
    raw_rows: Mapped[list[CbRawRow]] = relationship(back_populates="batch")


class CbRawRow(CbBase):
    __tablename__ = "raw_rows"
    __table_args__ = (
        UniqueConstraint("batch_id", "sheet_name", "row_index", name="uq_cb_raw_coord"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    batch_id: Mapped[str] = mapped_column(ForeignKey("import_batches.id"), nullable=False)
    sheet_name: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    row_index: Mapped[int] = mapped_column(Integer, nullable=False)
    raw_json: Mapped[str] = mapped_column(Text, nullable=False)
    row_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    parse_status: Mapped[str] = mapped_column(String(32), nullable=False)
    error_code: Mapped[str | None] = mapped_column(String(64))

    batch: Mapped[CbImportBatch] = relationship(back_populates="raw_rows")
    trade: Mapped[CbTradeRow | None] = relationship(back_populates="raw_row", uselist=False)


class CbTradeRow(CbBase):
    """複委託成交列：八費獨立＋交割欄；trade_type 固定 CASH。"""

    __tablename__ = "cb_trades"
    __table_args__ = (
        CheckConstraint("side IN ('BUY','SELL')", name="ck_cb_trade_side"),
        CheckConstraint("trade_type = 'CASH'", name="ck_cb_trade_type"),
        CheckConstraint("quantity > 0", name="ck_cb_trade_qty"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    raw_row_id: Mapped[str] = mapped_column(ForeignKey("raw_rows.id"), unique=True, nullable=False)
    account_id: Mapped[str] = mapped_column(ForeignKey("accounts.id"), nullable=False)
    symbol: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str | None] = mapped_column(String(128))
    trade_date: Mapped[str] = mapped_column(String(10), nullable=False)
    trade_time: Mapped[str | None] = mapped_column(String(16))
    source_order: Mapped[int] = mapped_column(Integer, nullable=False)
    side: Mapped[str] = mapped_column(String(8), nullable=False)
    trade_type: Mapped[str] = mapped_column(String(16), nullable=False, default="CASH")
    currency: Mapped[str] = mapped_column(String(8), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_price_txt: Mapped[str] = mapped_column(Text, nullable=False)
    gross_amount_txt: Mapped[str] = mapped_column(Text, nullable=False)
    commission_txt: Mapped[str] = mapped_column(Text, nullable=False)
    trade_tax_txt: Mapped[str] = mapped_column(Text, nullable=False, default="0")
    stamp_duty_txt: Mapped[str] = mapped_column(Text, nullable=False, default="0")
    exchange_tax_txt: Mapped[str] = mapped_column(Text, nullable=False, default="0")
    remittance_fee_txt: Mapped[str] = mapped_column(Text, nullable=False, default="0")
    management_fee_txt: Mapped[str] = mapped_column(Text, nullable=False, default="0")
    service_fee_txt: Mapped[str] = mapped_column(Text, nullable=False, default="0")
    transaction_levy_txt: Mapped[str] = mapped_column(Text, nullable=False, default="0")
    net_settlement_txt: Mapped[str] = mapped_column(Text, nullable=False)
    settlement_date: Mapped[str | None] = mapped_column(String(10))
    settlement_method: Mapped[str | None] = mapped_column(String(64))
    raw_payload_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")

    raw_row: Mapped[CbRawRow] = relationship(back_populates="trade")
    account: Mapped[CbAccount] = relationship(back_populates="trades")
