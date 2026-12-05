"""add stock_master table

Revision ID: c3d4e5f6a7b8
Revises: b2c3d4e5f6a7
Create Date: 2026-12-03 15:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "c3d4e5f6a7b8"
down_revision: str | Sequence[str] | None = "b2c3d4e5f6a7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """建立 ``stock_master``（自然主鍵 ``stock_id``；無實體 FK）。

    Side Effects:
        僅新增空表；不改 trades／FIFO／既有資料。

    Note:
        Formal DB Migration 須另授權；本 revision 僅供 Disposable 驗證與版本庫登錄。
    """
    op.create_table(
        "stock_master",
        sa.Column("stock_id", sa.Text(), nullable=False),
        sa.Column("stock_name", sa.Text(), nullable=True),
        sa.Column("industry", sa.Text(), nullable=True),
        sa.CheckConstraint("stock_id <> ''", name="ck_stock_master_id_nonempty"),
        sa.PrimaryKeyConstraint("stock_id"),
    )


def downgrade() -> None:
    """移除 ``stock_master`` 表（主檔列會遺失；trades／FIFO 不受影響）。"""
    op.drop_table("stock_master")
