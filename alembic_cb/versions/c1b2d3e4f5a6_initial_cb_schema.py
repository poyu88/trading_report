"""initial complex brokerage schema

Revision ID: c1b2d3e4f5a6
Revises:
Create Date: 2026-12-05

SOURCE: FR-14 Stage 2 — disposable／UAT only；Formal CB／TW DB Migration NOT AUTHORIZED.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "c1b2d3e4f5a6"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "brokers",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )
    op.create_table(
        "accounts",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("broker_id", sa.String(length=36), nullable=False),
        sa.Column("account_label", sa.String(length=128), nullable=False),
        sa.ForeignKeyConstraint(["broker_id"], ["brokers.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("broker_id", "account_label", name="uq_cb_broker_account"),
    )
    op.create_table(
        "import_batches",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("account_id", sa.String(length=36), nullable=False),
        sa.Column("file_sha256", sa.String(length=64), nullable=False),
        sa.Column("filename", sa.String(length=512), nullable=False),
        sa.Column("profile_id", sa.String(length=64), nullable=False),
        sa.Column("profile_version", sa.Integer(), nullable=False),
        sa.Column("imported_at_utc", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("archive_path", sa.String(length=1024), nullable=True),
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "account_id",
            "file_sha256",
            "profile_id",
            "profile_version",
            name="uq_cb_batch_file",
        ),
    )
    op.create_table(
        "raw_rows",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("batch_id", sa.String(length=36), nullable=False),
        sa.Column("sheet_name", sa.String(length=128), nullable=False),
        sa.Column("row_index", sa.Integer(), nullable=False),
        sa.Column("raw_json", sa.Text(), nullable=False),
        sa.Column("row_sha256", sa.String(length=64), nullable=False),
        sa.Column("parse_status", sa.String(length=32), nullable=False),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.ForeignKeyConstraint(["batch_id"], ["import_batches.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("batch_id", "sheet_name", "row_index", name="uq_cb_raw_coord"),
    )
    op.create_table(
        "cb_trades",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("raw_row_id", sa.String(length=36), nullable=False),
        sa.Column("account_id", sa.String(length=36), nullable=False),
        sa.Column("symbol", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=128), nullable=True),
        sa.Column("trade_date", sa.String(length=10), nullable=False),
        sa.Column("trade_time", sa.String(length=16), nullable=True),
        sa.Column("source_order", sa.Integer(), nullable=False),
        sa.Column("side", sa.String(length=8), nullable=False),
        sa.Column("trade_type", sa.String(length=16), nullable=False),
        sa.Column("currency", sa.String(length=8), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("unit_price_txt", sa.Text(), nullable=False),
        sa.Column("gross_amount_txt", sa.Text(), nullable=False),
        sa.Column("commission_txt", sa.Text(), nullable=False),
        sa.Column("trade_tax_txt", sa.Text(), nullable=False),
        sa.Column("stamp_duty_txt", sa.Text(), nullable=False),
        sa.Column("exchange_tax_txt", sa.Text(), nullable=False),
        sa.Column("remittance_fee_txt", sa.Text(), nullable=False),
        sa.Column("management_fee_txt", sa.Text(), nullable=False),
        sa.Column("service_fee_txt", sa.Text(), nullable=False),
        sa.Column("transaction_levy_txt", sa.Text(), nullable=False),
        sa.Column("net_settlement_txt", sa.Text(), nullable=False),
        sa.Column("settlement_date", sa.String(length=10), nullable=True),
        sa.Column("settlement_method", sa.String(length=64), nullable=True),
        sa.Column("raw_payload_json", sa.Text(), nullable=False),
        sa.CheckConstraint("side IN ('BUY','SELL')", name="ck_cb_trade_side"),
        sa.CheckConstraint("trade_type = 'CASH'", name="ck_cb_trade_type"),
        sa.CheckConstraint("quantity > 0", name="ck_cb_trade_qty"),
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"]),
        sa.ForeignKeyConstraint(["raw_row_id"], ["raw_rows.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("raw_row_id"),
    )


def downgrade() -> None:
    op.drop_table("cb_trades")
    op.drop_table("raw_rows")
    op.drop_table("import_batches")
    op.drop_table("accounts")
    op.drop_table("brokers")
