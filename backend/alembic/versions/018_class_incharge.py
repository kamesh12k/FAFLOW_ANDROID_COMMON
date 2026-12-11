"""Add optional incharge_teacher_id to classes.

Revision ID: 018
Revises: 017
Create Date: 2026-12-08

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


revision: str = "018"
down_revision: Union[str, None] = "017"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "classes",
        sa.Column("incharge_teacher_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
    )
    op.create_index("ix_classes_incharge_teacher_id", "classes", ["incharge_teacher_id"])


def downgrade() -> None:
    op.drop_index("ix_classes_incharge_teacher_id", table_name="classes")
    op.drop_column("classes", "incharge_teacher_id")
