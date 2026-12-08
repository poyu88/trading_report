"""allow MARGIN trade_type

Revision ID: d4e5f6a7b8c9
Revises: c3d4e5f6a7b8
Create Date: 2026-12-08 20:00:00.000000

"""

from collections.abc import Sequence

from alembic import op

revision: str = "d4e5f6a7b8c9"
down_revision: str | Sequence[str] | None = "c3d4e5f6a7b8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """擴充 ``trades.trade_type`` CHECK 允許 ``MARGIN``（FR-15 Stage 1）。

    Note:
        僅開發／UAT／Disposable；Formal DB Migration 另授權。
    """
    with op.batch_alter_table("trades") as batch_op:
        batch_op.drop_constraint("ck_trade_type", type_="check")
        batch_op.create_check_constraint(
            "ck_trade_type",
            "trade_type IN ('CASH', 'DAY_TRADE', 'MARGIN')",
        )


def downgrade() -> None:
    with op.batch_alter_table("trades") as batch_op:
        batch_op.drop_constraint("ck_trade_type", type_="check")
        batch_op.create_check_constraint(
            "ck_trade_type",
            "trade_type IN ('CASH', 'DAY_TRADE')",
        )
