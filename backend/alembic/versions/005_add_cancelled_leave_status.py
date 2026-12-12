"""Add Cancelled Leave Status

Revision ID: 005
Revises: 004
Create Date: 2026-11-26

"""
from typing import Sequence, Union
from alembic import op
from sqlalchemy import text

revision: str = "005"
down_revision: Union[str, None] = "004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.get_context().autocommit_block():
        op.get_bind().execute(
            text("ALTER TYPE leave_status ADD VALUE IF NOT EXISTS 'cancelled'")
        )


def downgrade() -> None:
    pass
