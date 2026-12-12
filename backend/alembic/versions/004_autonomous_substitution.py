"""Autonomous Substitution

Revision ID: 004
Revises: 003
Create Date: 2026-11-26

"""
from typing import Sequence, Union
from alembic import op
from sqlalchemy import text

revision: str = "004"
down_revision: Union[str, None] = "003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

SQL_004 = """
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'assignment_type') THEN
        CREATE TYPE assignment_type AS ENUM (
            'auto_assigned', 'faculty_recommended', 'admin_assigned',
            'auto_swapped', 'overridden', 'emergency',
            'teacher_assigned', 'combined_class'
        );
    END IF;
END $$;

ALTER TABLE leave_requests ADD COLUMN IF NOT EXISTS is_emergency BOOLEAN NOT NULL DEFAULT false;

ALTER TABLE alter_assignments ADD COLUMN IF NOT EXISTS assignment_type assignment_type NOT NULL DEFAULT 'admin_assigned';
ALTER TABLE alter_assignments ADD COLUMN IF NOT EXISTS compatibility_score DOUBLE PRECISION;
ALTER TABLE alter_assignments ADD COLUMN IF NOT EXISTS is_locked BOOLEAN NOT NULL DEFAULT false;

CREATE INDEX IF NOT EXISTS idx_alter_assignments_type ON alter_assignments(assignment_type);

CREATE TABLE IF NOT EXISTS substitution_preferences (
    id                          SERIAL PRIMARY KEY,
    teacher_id                  INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
    accept_auto_assignments     BOOLEAN NOT NULL DEFAULT true,
    allow_emergency_assignments BOOLEAN NOT NULL DEFAULT true,
    max_weekly_substitutions    INTEGER,
    prefer_morning_classes      BOOLEAN NOT NULL DEFAULT false,
    prefer_same_department      BOOLEAN NOT NULL DEFAULT true,
    only_my_classes             BOOLEAN NOT NULL DEFAULT false
);
CREATE INDEX IF NOT EXISTS ix_substitution_preferences_id ON substitution_preferences(id);

INSERT INTO system_settings (key, value) VALUES
    ('campus_operations_mode', 'manual'),
    ('emergency_window_hours', '2')
ON CONFLICT (key) DO NOTHING;
"""


def upgrade() -> None:
    op.get_bind().execute(text(SQL_004))


def downgrade() -> None:
    op.get_bind().execute(text("""
        DROP TABLE IF EXISTS substitution_preferences CASCADE;
    """))
