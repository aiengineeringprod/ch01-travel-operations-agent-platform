"""Sandbox ledger: refund key and reference (FEATURE_REFUND_EXECUTION).

Revision ID: c5f0a2b3d4e7
Revises: b3e9f1a2c4d6
Create Date: 2026-12-25
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "c5f0a2b3d4e7"
down_revision: Union[str, None] = "b3e9f1a2c4d6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("sandbox_bookings", sa.Column("refund_key", sa.String(length=120), nullable=True))
    op.add_column("sandbox_bookings", sa.Column("refund_reference", sa.String(length=64), nullable=True))


def downgrade() -> None:
    op.drop_column("sandbox_bookings", "refund_reference")
    op.drop_column("sandbox_bookings", "refund_key")
