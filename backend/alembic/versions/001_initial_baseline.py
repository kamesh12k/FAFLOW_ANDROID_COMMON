"""Initial Baseline (Pre-002 v1 Schema)

Revision ID: 001
Revises:
Create Date: 2026-11-26

"""
from typing import Sequence, Union
from alembic import op
from sqlalchemy import text

revision: str = "001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

BASELINE_SQL = """
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pgcrypto";

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'subject_type') THEN
        CREATE TYPE subject_type AS ENUM ('theory', 'lab');
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'user_role') THEN
        CREATE TYPE user_role AS ENUM ('admin', 'teacher');
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'leave_status') THEN
        CREATE TYPE leave_status AS ENUM ('pending', 'approved', 'rejected');
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'room_type') THEN
        CREATE TYPE room_type AS ENUM (
            'classroom', 'lab', 'laboratory', 'seminar_hall',
            'examination_hall', 'staff_room', 'office', 'auditorium',
            'meeting_room', 'store_room', 'other'
        );
    END IF;
END $$;

CREATE TABLE IF NOT EXISTS departments (
    id          SERIAL PRIMARY KEY,
    name        VARCHAR(100) NOT NULL UNIQUE,
    code        VARCHAR(20) UNIQUE,
    created_at  TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_departments_id ON departments(id);

CREATE TABLE IF NOT EXISTS users (
    id              SERIAL PRIMARY KEY,
    name            VARCHAR(100) NOT NULL,
    email           VARCHAR(150) NOT NULL,
    password_hash   VARCHAR(255) NOT NULL,
    role            user_role NOT NULL DEFAULT 'teacher',
    department      VARCHAR(100),
    created_at      TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_users_id ON users(id);
CREATE UNIQUE INDEX IF NOT EXISTS ix_users_email ON users(email);

CREATE TABLE IF NOT EXISTS subjects (
    id              SERIAL PRIMARY KEY,
    code            VARCHAR(20) NOT NULL UNIQUE,
    name            VARCHAR(150) NOT NULL,
    subject_type    subject_type NOT NULL DEFAULT 'theory',
    credits         INTEGER NOT NULL,
    department_id   INTEGER NOT NULL REFERENCES departments(id) ON DELETE RESTRICT,
    semester        INTEGER NOT NULL,
    is_archived     BOOLEAN NOT NULL DEFAULT false,
    created_at      TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_subjects_id ON subjects(id);

CREATE TABLE IF NOT EXISTS classes (
    id              SERIAL PRIMARY KEY,
    name            VARCHAR(100) NOT NULL,
    section         VARCHAR(10) NOT NULL,
    department_id   INTEGER NOT NULL REFERENCES departments(id) ON DELETE RESTRICT,
    semester        INTEGER NOT NULL,
    created_at      TIMESTAMPTZ DEFAULT now(),
    CONSTRAINT uq_class_name_section UNIQUE (department_id, name, section)
);
CREATE INDEX IF NOT EXISTS ix_classes_id ON classes(id);

CREATE TABLE IF NOT EXISTS rooms (
    id              SERIAL PRIMARY KEY,
    room_number     VARCHAR(50) NOT NULL,
    room_type       room_type NOT NULL DEFAULT 'classroom',
    capacity        INTEGER NOT NULL DEFAULT 60
);
CREATE INDEX IF NOT EXISTS ix_rooms_id ON rooms(id);
CREATE UNIQUE INDEX IF NOT EXISTS ix_rooms_room_number ON rooms(room_number);

CREATE TABLE IF NOT EXISTS timetable_slots (
    id              SERIAL PRIMARY KEY,
    teacher_id      INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    subject_id      INTEGER REFERENCES subjects(id) ON DELETE SET NULL,
    class_id        INTEGER NOT NULL REFERENCES classes(id) ON DELETE RESTRICT,
    room_id         INTEGER REFERENCES rooms(id) ON DELETE SET NULL,
    day_order       INTEGER NOT NULL,
    period_number   INTEGER NOT NULL,
    CONSTRAINT uq_teacher_day_period UNIQUE (teacher_id, day_order, period_number),
    CONSTRAINT uq_class_day_period UNIQUE (class_id, day_order, period_number),
    CONSTRAINT uq_room_day_period UNIQUE (room_id, day_order, period_number),
    CONSTRAINT chk_timetable_day_order CHECK (day_order BETWEEN 1 AND 6),
    CONSTRAINT timetable_slots_period_number_check CHECK (period_number BETWEEN 1 AND 8)
);
CREATE INDEX IF NOT EXISTS ix_timetable_slots_id ON timetable_slots(id);

CREATE TABLE IF NOT EXISTS leave_requests (
    id              SERIAL PRIMARY KEY,
    teacher_id      INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    date            DATE NOT NULL,
    day_order       INTEGER NOT NULL,
    period_number   INTEGER NOT NULL,
    reason          VARCHAR(500) NOT NULL,
    status          leave_status NOT NULL DEFAULT 'pending',
    created_at      TIMESTAMPTZ DEFAULT now(),
    batch_id        UUID,
    CONSTRAINT leave_requests_period_number_check CHECK (period_number BETWEEN 1 AND 8)
);
CREATE INDEX IF NOT EXISTS ix_leave_requests_id ON leave_requests(id);

CREATE TABLE IF NOT EXISTS alter_assignments (
    id                      SERIAL PRIMARY KEY,
    leave_request_id        INTEGER NOT NULL UNIQUE REFERENCES leave_requests(id) ON DELETE CASCADE,
    substitute_teacher_id   INTEGER NOT NULL REFERENCES users(id),
    assigned_at             TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_alter_assignments_id ON alter_assignments(id);

CREATE TABLE IF NOT EXISTS teacher_credits (
    id          SERIAL PRIMARY KEY,
    teacher_id  INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
    balance     INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS ix_teacher_credits_id ON teacher_credits(id);

CREATE TABLE IF NOT EXISTS credit_transactions (
    id                  SERIAL PRIMARY KEY,
    teacher_id          INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    change              INTEGER NOT NULL,
    reason              VARCHAR(255) NOT NULL,
    category            VARCHAR(50) DEFAULT 'other',
    related_leave_id    INTEGER REFERENCES leave_requests(id) ON DELETE SET NULL,
    created_at          TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_credit_transactions_id ON credit_transactions(id);

CREATE TABLE IF NOT EXISTS notifications (
    id                  SERIAL PRIMARY KEY,
    user_id             INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title               VARCHAR(150) NOT NULL,
    body                VARCHAR(500) NOT NULL,
    event_type          VARCHAR(50) NOT NULL,
    related_leave_id    INTEGER REFERENCES leave_requests(id) ON DELETE SET NULL,
    is_read             BOOLEAN NOT NULL DEFAULT false,
    created_at          TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_notifications_id ON notifications(id);

CREATE TABLE IF NOT EXISTS push_subscriptions (
    id          SERIAL PRIMARY KEY,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    endpoint    TEXT NOT NULL UNIQUE,
    p256dh_key  VARCHAR(255) NOT NULL,
    auth_key    VARCHAR(255) NOT NULL,
    created_at  TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_push_subscriptions_id ON push_subscriptions(id);
"""


def upgrade() -> None:
    op.get_bind().execute(text(BASELINE_SQL))


def downgrade() -> None:
    op.get_bind().execute(text("""
        DROP TABLE IF EXISTS push_subscriptions CASCADE;
        DROP TABLE IF EXISTS notifications CASCADE;
        DROP TABLE IF EXISTS credit_transactions CASCADE;
        DROP TABLE IF EXISTS teacher_credits CASCADE;
        DROP TABLE IF EXISTS alter_assignments CASCADE;
        DROP TABLE IF EXISTS leave_requests CASCADE;
        DROP TABLE IF EXISTS timetable_slots CASCADE;
        DROP TABLE IF EXISTS rooms CASCADE;
        DROP TABLE IF EXISTS classes CASCADE;
        DROP TABLE IF EXISTS subjects CASCADE;
        DROP TABLE IF EXISTS users CASCADE;
        DROP TABLE IF EXISTS departments CASCADE;
        DROP TYPE IF EXISTS room_type;
        DROP TYPE IF EXISTS leave_status;
        DROP TYPE IF EXISTS user_role;
        DROP TYPE IF EXISTS subject_type;
    """))
