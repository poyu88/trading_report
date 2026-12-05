"""complex brokerage allocation tables

Revision ID: d2e3f4a5b6c7
Revises: c1b2d3e4f5a6
Create Date: 2026-12-05

SOURCE: FR-14 Stage 3 — disposable／UAT only；Formal CB／TW DB Migration NOT AUTHORIZED.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "d2e3f4a5b6c7"
down_revision: str | Sequence[str] | None = "c1b2d3e4f5a6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "allocation_runs",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("algorithm_version", sa.String(length=64), nullable=False),
        sa.Column("input_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("started_at_utc", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at_utc", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("config_json", sa.Text(), nullable=False),
        sa.Column("account_id", sa.String(length=36), nullable=True),
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "fifo_allocations",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("run_id", sa.String(length=36), nullable=False),
        sa.Column("buy_trade_id", sa.String(length=36), nullable=True),
        sa.Column("opening_lot_id", sa.String(length=36), nullable=True),
        sa.Column("sell_trade_id", sa.String(length=36), nullable=False),
        sa.Column("allocated_quantity", sa.Integer(), nullable=False),
        sa.Column("sequence_no", sa.Integer(), nullable=False),
        sa.Column("match_type", sa.String(length=32), nullable=False),
        sa.CheckConstraint("allocated_quantity > 0", name="ck_cb_alloc_qty"),
        sa.CheckConstraint(
            "match_type IN ('STANDARD_FIFO', 'SAME_DAY_RECONCILED', 'DAY_TRADE_FIFO')",
            name="ck_cb_alloc_match_type",
        ),
        sa.ForeignKeyConstraint(["buy_trade_id"], ["cb_trades.id"]),
        sa.ForeignKeyConstraint(["run_id"], ["allocation_runs.id"]),
        sa.ForeignKeyConstraint(["sell_trade_id"], ["cb_trades.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "reconciliation_issues",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("run_id", sa.String(length=36), nullable=True),
        sa.Column("batch_id", sa.String(length=36), nullable=True),
        sa.Column("trade_id", sa.String(length=36), nullable=True),
        sa.Column("issue_code", sa.String(length=64), nullable=False),
        sa.Column("severity", sa.String(length=16), nullable=False),
        sa.Column("detail_json", sa.Text(), nullable=False),
        sa.Column("resolved_at_utc", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["batch_id"], ["import_batches.id"]),
        sa.ForeignKeyConstraint(["run_id"], ["allocation_runs.id"]),
        sa.ForeignKeyConstraint(["trade_id"], ["cb_trades.id"]),
        sa.PrimaryKeyConstraint("id"),
    )


def downgrade() -> None:
    op.drop_table("reconciliation_issues")
    op.drop_table("fifo_allocations")
    op.drop_table("allocation_runs")
