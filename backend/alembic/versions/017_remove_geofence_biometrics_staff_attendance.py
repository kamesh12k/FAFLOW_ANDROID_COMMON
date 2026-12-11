"""Remove geofences, biometric policies, face enrollment fields, and staff attendance tables.

Revision ID: 017
Revises: 016c
Create Date: 2026-12-07

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


revision: str = "017"
down_revision: Union[str, None] = "016c"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("DROP TABLE IF EXISTS staff_attendance_records CASCADE")
    op.execute("DROP TABLE IF EXISTS campus_geofences CASCADE")
    op.execute("DROP TABLE IF EXISTS biometric_policies CASCADE")
    op.execute("ALTER TABLE users DROP COLUMN IF EXISTS has_face_enrolled")
    op.execute("ALTER TABLE users DROP COLUMN IF EXISTS face_enrolled_at")


def downgrade() -> None:
    op.add_column("users", sa.Column("face_enrolled_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column(
        "users",
        sa.Column("has_face_enrolled", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )
