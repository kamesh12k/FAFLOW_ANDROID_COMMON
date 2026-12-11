"""Academic Calendar

Revision ID: 003
Revises: 002
Create Date: 2026-11-26

"""
from typing import Sequence, Union
from alembic import op
from sqlalchemy import text

revision: str = "003"
down_revision: Union[str, None] = "002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

SQL_003 = """
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'day_type') THEN
        CREATE TYPE day_type AS ENUM (
            'working', 'holiday', 'college_leave', 'government_holiday',
            'exam_day', 'special_event', 'department_activity', 'non_working'
        );
    END IF;
END $$;

CREATE TABLE IF NOT EXISTS academic_years (
    id              SERIAL PRIMARY KEY,
    name            VARCHAR(20) NOT NULL UNIQUE,
    start_date      DATE NOT NULL,
    end_date        DATE NOT NULL,
    is_active       BOOLEAN NOT NULL DEFAULT true,
    created_at      TIMESTAMPTZ DEFAULT now(),
    CONSTRAINT chk_academic_year_dates CHECK (end_date > start_date)
);
CREATE INDEX IF NOT EXISTS ix_academic_years_id ON academic_years(id);

CREATE TABLE IF NOT EXISTS semesters (
    id                  SERIAL PRIMARY KEY,
    academic_year_id    INTEGER NOT NULL REFERENCES academic_years(id) ON DELETE CASCADE,
    name                VARCHAR(50) NOT NULL,
    start_date          DATE NOT NULL,
    end_date            DATE NOT NULL,
    is_active           BOOLEAN NOT NULL DEFAULT true,
    created_at          TIMESTAMPTZ DEFAULT now(),
    CONSTRAINT chk_semester_dates CHECK (end_date > start_date)
);
CREATE INDEX IF NOT EXISTS ix_semesters_id ON semesters(id);
CREATE INDEX IF NOT EXISTS idx_semesters_academic_year ON semesters(academic_year_id);

CREATE TABLE IF NOT EXISTS calendar_days (
    id                      SERIAL PRIMARY KEY,
    date                    DATE NOT NULL UNIQUE,
    day_type                day_type NOT NULL DEFAULT 'working',
    day_order               INTEGER CHECK (day_order BETWEEN 1 AND 6),
    academic_year_id        INTEGER REFERENCES academic_years(id) ON DELETE SET NULL,
    semester_id             INTEGER REFERENCES semesters(id) ON DELETE SET NULL,
    is_manual_override      BOOLEAN NOT NULL DEFAULT false,
    label                   VARCHAR(200),
    notes                   VARCHAR(500),
    created_by_admin_id     INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at              TIMESTAMPTZ DEFAULT now(),
    updated_at              TIMESTAMPTZ DEFAULT now(),
    CONSTRAINT uq_calendar_day_date UNIQUE (date),
    CONSTRAINT chk_calendar_day_order CHECK (
        (day_type = 'working') OR (day_order IS NULL)
    )
);
CREATE INDEX IF NOT EXISTS ix_calendar_days_id ON calendar_days(id);
CREATE INDEX IF NOT EXISTS idx_calendar_days_date      ON calendar_days(date);
CREATE INDEX IF NOT EXISTS idx_calendar_days_day_type  ON calendar_days(day_type);
CREATE INDEX IF NOT EXISTS idx_calendar_days_day_order ON calendar_days(day_order);

CREATE OR REPLACE FUNCTION fn_calendar_days_touch_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = now();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_calendar_days_touch_updated_at ON calendar_days;
CREATE TRIGGER trg_calendar_days_touch_updated_at
    BEFORE UPDATE ON calendar_days
    FOR EACH ROW
    EXECUTE FUNCTION fn_calendar_days_touch_updated_at();

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM information_schema.tables WHERE table_name = 'day_order_calendar') THEN
        INSERT INTO calendar_days (date, day_type, day_order, is_manual_override, created_at)
        SELECT date, 'working', day_order, true, created_at
        FROM day_order_calendar
        ON CONFLICT (date) DO NOTHING;
    END IF;
END $$;

ALTER TABLE timetable_slots DROP CONSTRAINT IF EXISTS timetable_slots_period_number_check;
ALTER TABLE timetable_slots DROP CONSTRAINT IF EXISTS chk_timetable_period_number;
ALTER TABLE timetable_slots ADD CONSTRAINT chk_timetable_period_number
    CHECK (period_number BETWEEN 1 AND 5) NOT VALID;

ALTER TABLE leave_requests DROP CONSTRAINT IF EXISTS leave_requests_period_number_check;
ALTER TABLE leave_requests DROP CONSTRAINT IF EXISTS chk_leave_period_number;
ALTER TABLE leave_requests ADD CONSTRAINT chk_leave_period_number
    CHECK (period_number BETWEEN 1 AND 5) NOT VALID;

INSERT INTO system_settings (key, value) VALUES
    ('periods_per_day', '5'),
    ('day_order_max', '6')
ON CONFLICT (key) DO NOTHING;
"""


def upgrade() -> None:
    op.get_bind().execute(text(SQL_003))


def downgrade() -> None:
    op.get_bind().execute(text("""
        DROP TRIGGER IF EXISTS trg_calendar_days_touch_updated_at ON calendar_days;
        DROP FUNCTION IF EXISTS fn_calendar_days_touch_updated_at();
        DROP TABLE IF EXISTS calendar_days CASCADE;
        DROP TABLE IF EXISTS semesters CASCADE;
        DROP TABLE IF EXISTS academic_years CASCADE;
        DROP TYPE IF EXISTS day_type;
    """))
