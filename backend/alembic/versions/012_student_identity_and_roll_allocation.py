"""Student Identity and Roll Allocation

Revision ID: 012
Revises: 011
Create Date: 2026-11-26

"""
from typing import Sequence, Union
from alembic import op
from sqlalchemy import text

revision: str = "012"
down_revision: Union[str, None] = "011"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

SQL_012 = """
DO $$ BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'student_enrollment_status') THEN
        CREATE TYPE student_enrollment_status AS ENUM ('active', 'promoted', 'repeated', 'transferred', 'withdrawn', 'graduated');
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'roll_exception_type') THEN
        CREATE TYPE roll_exception_type AS ENUM ('INCLUDE', 'EXCLUDE');
    END IF;
END $$;

ALTER TABLE students ADD COLUMN IF NOT EXISTS admission_year INTEGER;
ALTER TABLE students ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ DEFAULT now();
CREATE INDEX IF NOT EXISTS ix_students_admission_year ON students(admission_year);

CREATE TABLE IF NOT EXISTS student_enrollments (
    id                  SERIAL PRIMARY KEY,
    student_id          INTEGER NOT NULL REFERENCES students(id) ON DELETE RESTRICT,
    academic_year_id    INTEGER NOT NULL REFERENCES academic_years(id) ON DELETE RESTRICT,
    class_id            INTEGER NOT NULL REFERENCES classes(id) ON DELETE RESTRICT,
    roll_number         VARCHAR(50) NOT NULL,
    status              VARCHAR(20) NOT NULL DEFAULT 'active',
    joined_at           TIMESTAMPTZ DEFAULT now(),
    left_at             TIMESTAMPTZ,
    created_at          TIMESTAMPTZ DEFAULT now(),
    updated_at          TIMESTAMPTZ DEFAULT now(),
    CONSTRAINT uq_student_academic_year UNIQUE (student_id, academic_year_id)
);
CREATE INDEX IF NOT EXISTS ix_student_enrollments_id ON student_enrollments(id);
CREATE INDEX IF NOT EXISTS ix_student_enrollments_student_id ON student_enrollments(student_id);
CREATE INDEX IF NOT EXISTS ix_student_enrollments_academic_year_id ON student_enrollments(academic_year_id);
CREATE INDEX IF NOT EXISTS ix_student_enrollments_class_id ON student_enrollments(class_id);
CREATE INDEX IF NOT EXISTS ix_student_enrollments_roll_number ON student_enrollments(roll_number);
CREATE INDEX IF NOT EXISTS idx_enrollment_student ON student_enrollments(student_id);
CREATE INDEX IF NOT EXISTS idx_enrollment_class_year ON student_enrollments(class_id, academic_year_id);
CREATE INDEX IF NOT EXISTS idx_enrollment_roll ON student_enrollments(roll_number);

CREATE TABLE IF NOT EXISTS class_roll_rules (
    id                  SERIAL PRIMARY KEY,
    class_id            INTEGER NOT NULL REFERENCES classes(id) ON DELETE CASCADE,
    academic_year_id    INTEGER NOT NULL REFERENCES academic_years(id) ON DELETE CASCADE,
    prefix              VARCHAR(20) NOT NULL,
    start_number        INTEGER NOT NULL,
    end_number          INTEGER NOT NULL,
    padding             INTEGER NOT NULL DEFAULT 3,
    is_active           BOOLEAN NOT NULL DEFAULT true,
    created_by_id       INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at          TIMESTAMPTZ DEFAULT now(),
    updated_at          TIMESTAMPTZ DEFAULT now(),
    CONSTRAINT uq_class_academic_year_rule UNIQUE (class_id, academic_year_id)
);
CREATE INDEX IF NOT EXISTS ix_class_roll_rules_id ON class_roll_rules(id);
CREATE INDEX IF NOT EXISTS ix_class_roll_rules_class_id ON class_roll_rules(class_id);
CREATE INDEX IF NOT EXISTS ix_class_roll_rules_academic_year_id ON class_roll_rules(academic_year_id);
CREATE INDEX IF NOT EXISTS idx_class_roll_rules_class_year ON class_roll_rules(class_id, academic_year_id);

CREATE TABLE IF NOT EXISTS class_roll_exceptions (
    id                  SERIAL PRIMARY KEY,
    class_roll_rule_id  INTEGER NOT NULL REFERENCES class_roll_rules(id) ON DELETE CASCADE,
    roll_number         VARCHAR(50) NOT NULL,
    exception_type      VARCHAR(20) NOT NULL,
    reason              VARCHAR(255),
    student_id          INTEGER REFERENCES students(id) ON DELETE SET NULL,
    created_by_id       INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at          TIMESTAMPTZ DEFAULT now(),
    CONSTRAINT uq_rule_roll_exception UNIQUE (class_roll_rule_id, roll_number)
);
CREATE INDEX IF NOT EXISTS ix_class_roll_exceptions_id ON class_roll_exceptions(id);
CREATE INDEX IF NOT EXISTS ix_class_roll_exceptions_class_roll_rule_id ON class_roll_exceptions(class_roll_rule_id);
CREATE INDEX IF NOT EXISTS ix_class_roll_exceptions_roll_number ON class_roll_exceptions(roll_number);
CREATE INDEX IF NOT EXISTS idx_roll_exceptions_rule ON class_roll_exceptions(class_roll_rule_id);
CREATE INDEX IF NOT EXISTS idx_roll_exceptions_roll ON class_roll_exceptions(roll_number);

DO $$
DECLARE
    active_year_id INTEGER;
BEGIN
    SELECT id INTO active_year_id FROM academic_years WHERE is_active = true ORDER BY start_date DESC LIMIT 1;
    IF active_year_id IS NOT NULL THEN
        INSERT INTO student_enrollments (student_id, academic_year_id, class_id, roll_number, status, joined_at)
        SELECT s.id, active_year_id, s.class_id, s.roll_number, 'active', COALESCE(s.created_at, now())
        FROM students s
        WHERE s.class_id IS NOT NULL AND s.is_active = true
        ON CONFLICT (student_id, academic_year_id) DO NOTHING;
    END IF;
END $$;
"""


def upgrade() -> None:
    op.get_bind().execute(text(SQL_012))


def downgrade() -> None:
    op.get_bind().execute(text("""
        DROP TABLE IF EXISTS class_roll_exceptions CASCADE;
        DROP TABLE IF EXISTS class_roll_rules CASCADE;
        DROP TABLE IF EXISTS student_enrollments CASCADE;
        DROP TYPE IF EXISTS roll_exception_type;
        DROP TYPE IF EXISTS student_enrollment_status;
    """))
