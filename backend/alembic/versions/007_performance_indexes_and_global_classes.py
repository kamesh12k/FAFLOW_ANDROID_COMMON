"""Performance Indexes and Global Classes

Revision ID: 007
Revises: 006
Create Date: 2026-11-26

"""
from typing import Sequence, Union
from alembic import op
from sqlalchemy import text

revision: str = "007"
down_revision: Union[str, None] = "006"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

SQL_007 = """
-- Dir A 007: Performance indexes
CREATE INDEX IF NOT EXISTS idx_leave_requests_teacher_id      ON leave_requests(teacher_id);
CREATE INDEX IF NOT EXISTS idx_leave_requests_date            ON leave_requests(date);
CREATE INDEX IF NOT EXISTS idx_leave_requests_status          ON leave_requests(status);
CREATE INDEX IF NOT EXISTS idx_leave_requests_teacher_date    ON leave_requests(teacher_id, date);
CREATE INDEX IF NOT EXISTS idx_leave_requests_day_order       ON leave_requests(day_order);

CREATE INDEX IF NOT EXISTS idx_alter_assignments_leave_id     ON alter_assignments(leave_request_id);
CREATE INDEX IF NOT EXISTS idx_alter_assignments_substitute   ON alter_assignments(substitute_teacher_id);

CREATE INDEX IF NOT EXISTS idx_credit_transactions_teacher_id ON credit_transactions(teacher_id);
CREATE INDEX IF NOT EXISTS idx_credit_transactions_created_at ON credit_transactions(created_at DESC);

CREATE INDEX IF NOT EXISTS idx_timetable_slots_teacher_id     ON timetable_slots(teacher_id);
CREATE INDEX IF NOT EXISTS idx_timetable_slots_class_id       ON timetable_slots(class_id);
CREATE INDEX IF NOT EXISTS idx_timetable_slots_day_period     ON timetable_slots(day_order, period_number);
CREATE INDEX IF NOT EXISTS idx_timetable_slots_teacher_day_p  ON timetable_slots(teacher_id, day_order, period_number);

CREATE INDEX IF NOT EXISTS idx_notifications_user_read        ON notifications(user_id, is_read);
CREATE INDEX IF NOT EXISTS idx_notifications_user_created     ON notifications(user_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_users_department_id            ON users(department_id);
CREATE INDEX IF NOT EXISTS idx_users_role                     ON users(role);
CREATE INDEX IF NOT EXISTS idx_users_is_active                ON users(is_active);

CREATE INDEX IF NOT EXISTS idx_calendar_days_date             ON calendar_days(date);
CREATE INDEX IF NOT EXISTS idx_calendar_days_day_type         ON calendar_days(day_type);
CREATE INDEX IF NOT EXISTS idx_calendar_days_day_order        ON calendar_days(day_order);

CREATE INDEX IF NOT EXISTS idx_audit_logs_actor               ON audit_logs(actor_user_id);
CREATE INDEX IF NOT EXISTS idx_audit_logs_department          ON audit_logs(department_id);
CREATE INDEX IF NOT EXISTS idx_audit_logs_created_at          ON audit_logs(created_at DESC);

-- Dir B 007: Global classes & teacher timetable submissions
ALTER TABLE classes DROP CONSTRAINT IF EXISTS uq_class_name_section;
ALTER TABLE classes DROP CONSTRAINT IF EXISTS uq_global_class_name_section;
ALTER TABLE classes ADD CONSTRAINT uq_global_class_name_section UNIQUE (name, section);

DO $$ BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'timetable_submission_status') THEN
        CREATE TYPE timetable_submission_status AS ENUM ('pending', 'approved', 'rejected', 'withdrawn');
    END IF;
END $$;

CREATE TABLE IF NOT EXISTS timetable_submissions (
    id              SERIAL PRIMARY KEY,
    teacher_id      INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    subject_id      INTEGER REFERENCES subjects(id) ON DELETE SET NULL,
    class_id        INTEGER NOT NULL REFERENCES classes(id) ON DELETE RESTRICT,
    room_id         INTEGER REFERENCES rooms(id) ON DELETE SET NULL,
    day_order       INTEGER NOT NULL CHECK (day_order BETWEEN 1 AND 6),
    period_number   INTEGER NOT NULL CHECK (period_number BETWEEN 1 AND 5),
    status          timetable_submission_status NOT NULL DEFAULT 'pending',
    review_note     VARCHAR(500),
    reviewed_by_id  INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at      TIMESTAMPTZ DEFAULT now(),
    reviewed_at     TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS ix_timetable_submissions_id ON timetable_submissions(id);
CREATE INDEX IF NOT EXISTS idx_timetable_submissions_teacher_status ON timetable_submissions(teacher_id, status);

INSERT INTO system_settings (key, value, department_id)
SELECT 'cross_department_substitutions_enabled', 'false', NULL
WHERE NOT EXISTS (SELECT 1 FROM system_settings WHERE key = 'cross_department_substitutions_enabled' AND department_id IS NULL);

INSERT INTO system_settings (key, value, department_id)
SELECT 'teacher_timetable_entry_mode', 'approval', NULL
WHERE NOT EXISTS (SELECT 1 FROM system_settings WHERE key = 'teacher_timetable_entry_mode' AND department_id IS NULL);
"""


def upgrade() -> None:
    op.get_bind().execute(text(SQL_007))


def downgrade() -> None:
    op.get_bind().execute(text("""
        DROP TABLE IF EXISTS timetable_submissions CASCADE;
        DROP TYPE IF EXISTS timetable_submission_status;
    """))
