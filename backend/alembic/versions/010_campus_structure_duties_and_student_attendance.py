"""Campus Structure, ORM-Aligned Duties, Student Attendance & Academic Intelligence

Revision ID: 010
Revises: 009
Create Date: 2026-11-26

"""
from typing import Sequence, Union
from alembic import op
from sqlalchemy import text

revision: str = "010"
down_revision: Union[str, None] = "009"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

SQL_010 = """
-- 1. Campus Blocks & Floors
CREATE TABLE IF NOT EXISTS campus_blocks (
    id              SERIAL PRIMARY KEY,
    name            VARCHAR(100) NOT NULL,
    code            VARCHAR(50) NOT NULL,
    floors_count    INTEGER NOT NULL DEFAULT 1,
    description     TEXT,
    department_id   INTEGER REFERENCES departments(id) ON DELETE SET NULL,
    is_active       BOOLEAN NOT NULL DEFAULT true,
    created_at      TIMESTAMPTZ DEFAULT now(),
    updated_at      TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_campus_blocks_id ON campus_blocks(id);
CREATE UNIQUE INDEX IF NOT EXISTS ix_campus_blocks_code ON campus_blocks(code);

CREATE TABLE IF NOT EXISTS campus_floors (
    id              SERIAL PRIMARY KEY,
    block_id        INTEGER NOT NULL REFERENCES campus_blocks(id) ON DELETE CASCADE,
    floor_number    INTEGER NOT NULL,
    floor_name      VARCHAR(100) NOT NULL,
    display_order   INTEGER NOT NULL DEFAULT 0,
    is_active       BOOLEAN NOT NULL DEFAULT true,
    created_at      TIMESTAMPTZ DEFAULT now(),
    CONSTRAINT uq_block_floor_number UNIQUE (block_id, floor_number)
);
CREATE INDEX IF NOT EXISTS ix_campus_floors_id ON campus_floors(id);
CREATE INDEX IF NOT EXISTS ix_campus_floors_block_id ON campus_floors(block_id);

-- 2. ORM-Aligned Campus Duty Tables
CREATE TABLE IF NOT EXISTS campus_areas (
    id                  SERIAL PRIMARY KEY,
    name                VARCHAR(150) NOT NULL,
    code                VARCHAR(50) NOT NULL,
    duty_type           VARCHAR(50) NOT NULL DEFAULT 'WING_DUTY',
    block_id            INTEGER REFERENCES campus_blocks(id) ON DELETE SET NULL,
    floor_id            INTEGER REFERENCES campus_floors(id) ON DELETE SET NULL,
    building_or_block   VARCHAR(100),
    floor               VARCHAR(50),
    required_teachers   INTEGER NOT NULL DEFAULT 1,
    department_id       INTEGER REFERENCES departments(id) ON DELETE SET NULL,
    is_active           BOOLEAN NOT NULL DEFAULT true,
    created_at          TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_campus_areas_id ON campus_areas(id);
CREATE UNIQUE INDEX IF NOT EXISTS ix_campus_areas_code ON campus_areas(code);
CREATE INDEX IF NOT EXISTS ix_campus_areas_block_id ON campus_areas(block_id);
CREATE INDEX IF NOT EXISTS ix_campus_areas_floor_id ON campus_areas(floor_id);

CREATE TABLE IF NOT EXISTS duty_break_periods (
    id                      SERIAL PRIMARY KEY,
    name                    VARCHAR(100) NOT NULL,
    start_time              TIME WITHOUT TIME ZONE NOT NULL,
    end_time                TIME WITHOUT TIME ZONE NOT NULL,
    duty_type               VARCHAR(50) NOT NULL DEFAULT 'DISCIPLINE_DUTY',
    required_teachers       INTEGER NOT NULL DEFAULT 3,
    min_teachers            INTEGER NOT NULL DEFAULT 1,
    max_teachers            INTEGER NOT NULL DEFAULT 10,
    preceding_period_number INTEGER,
    applicable_day_orders   VARCHAR(100) NOT NULL DEFAULT '1,2,3,4,5,6',
    department_id           INTEGER REFERENCES departments(id) ON DELETE CASCADE,
    is_active               BOOLEAN NOT NULL DEFAULT true,
    created_at              TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_duty_break_periods_id ON duty_break_periods(id);

-- 3. Extend rooms & classes with campus hierarchy and exam/lab fields
ALTER TABLE rooms ADD COLUMN IF NOT EXISTS room_name VARCHAR(150);
ALTER TABLE rooms ADD COLUMN IF NOT EXISTS block_id INTEGER REFERENCES campus_blocks(id) ON DELETE SET NULL;
ALTER TABLE rooms ADD COLUMN IF NOT EXISTS floor_id INTEGER REFERENCES campus_floors(id) ON DELETE SET NULL;
ALTER TABLE rooms ADD COLUMN IF NOT EXISTS area_id INTEGER REFERENCES campus_areas(id) ON DELETE SET NULL;
ALTER TABLE rooms ADD COLUMN IF NOT EXISTS department_id INTEGER REFERENCES departments(id) ON DELETE SET NULL;
ALTER TABLE rooms ADD COLUMN IF NOT EXISTS primary_class_id INTEGER;
ALTER TABLE rooms ADD COLUMN IF NOT EXISTS is_exam_eligible BOOLEAN NOT NULL DEFAULT false;
ALTER TABLE rooms ADD COLUMN IF NOT EXISTS exam_capacity INTEGER;
ALTER TABLE rooms ADD COLUMN IF NOT EXISTS required_invigilators INTEGER NOT NULL DEFAULT 1;
ALTER TABLE rooms ADD COLUMN IF NOT EXISTS lab_type VARCHAR(100);
ALTER TABLE rooms ADD COLUMN IF NOT EXISTS equipment_category VARCHAR(100);
ALTER TABLE rooms ADD COLUMN IF NOT EXISTS is_timetable_eligible BOOLEAN NOT NULL DEFAULT true;
ALTER TABLE rooms ADD COLUMN IF NOT EXISTS is_active BOOLEAN NOT NULL DEFAULT true;
ALTER TABLE rooms ADD COLUMN IF NOT EXISTS notes TEXT;
ALTER TABLE rooms ADD COLUMN IF NOT EXISTS created_at TIMESTAMPTZ DEFAULT now();
ALTER TABLE rooms ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ DEFAULT now();

DO $$ BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'fk_rooms_primary_class_id') THEN
        ALTER TABLE rooms ADD CONSTRAINT fk_rooms_primary_class_id
            FOREIGN KEY (primary_class_id) REFERENCES classes(id) ON DELETE SET NULL;
    END IF;
END $$;

CREATE INDEX IF NOT EXISTS ix_rooms_block_id ON rooms(block_id);
CREATE INDEX IF NOT EXISTS ix_rooms_floor_id ON rooms(floor_id);
CREATE INDEX IF NOT EXISTS ix_rooms_area_id ON rooms(area_id);
CREATE INDEX IF NOT EXISTS ix_rooms_department_id ON rooms(department_id);
CREATE INDEX IF NOT EXISTS ix_rooms_primary_class_id ON rooms(primary_class_id);
CREATE INDEX IF NOT EXISTS ix_rooms_is_exam_eligible ON rooms(is_exam_eligible);
CREATE INDEX IF NOT EXISTS ix_rooms_is_active ON rooms(is_active);

ALTER TABLE classes ADD COLUMN IF NOT EXISTS default_room_id INTEGER REFERENCES rooms(id) ON DELETE SET NULL;

CREATE TABLE IF NOT EXISTS campus_duties (
    id                  SERIAL PRIMARY KEY,
    duty_type           VARCHAR(15) NOT NULL,
    title               VARCHAR(150) NOT NULL,
    duty_date           DATE NOT NULL,
    start_time          TIME WITHOUT TIME ZONE NOT NULL,
    end_time            TIME WITHOUT TIME ZONE NOT NULL,
    break_period_id     INTEGER REFERENCES duty_break_periods(id) ON DELETE SET NULL,
    area_id             INTEGER REFERENCES campus_areas(id) ON DELETE SET NULL,
    room_id             INTEGER REFERENCES rooms(id) ON DELETE SET NULL,
    department_id       INTEGER REFERENCES departments(id) ON DELETE CASCADE,
    day_order           INTEGER,
    required_teachers   INTEGER NOT NULL DEFAULT 1,
    status              VARCHAR(9) NOT NULL DEFAULT 'PUBLISHED',
    is_locked           BOOLEAN NOT NULL DEFAULT false,
    locked_by_user_id   INTEGER REFERENCES users(id) ON DELETE SET NULL,
    locked_at           TIMESTAMPTZ,
    lock_reason         VARCHAR(255),
    created_by_user_id  INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at          TIMESTAMPTZ DEFAULT now(),
    updated_at          TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_campus_duties_id ON campus_duties(id);
CREATE INDEX IF NOT EXISTS ix_campus_duties_duty_type ON campus_duties(duty_type);
CREATE INDEX IF NOT EXISTS ix_campus_duties_duty_date ON campus_duties(duty_date);
CREATE INDEX IF NOT EXISTS ix_campus_duties_room_id ON campus_duties(room_id);
CREATE INDEX IF NOT EXISTS ix_campus_duties_status ON campus_duties(status);

CREATE TABLE IF NOT EXISTS duty_assignments (
    id                      SERIAL PRIMARY KEY,
    duty_id                 INTEGER NOT NULL REFERENCES campus_duties(id) ON DELETE CASCADE,
    teacher_id              INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    status                  VARCHAR(10) NOT NULL DEFAULT 'ASSIGNED',
    role                    VARCHAR(50) NOT NULL DEFAULT 'GENERAL',
    assigned_by_user_id     INTEGER REFERENCES users(id) ON DELETE SET NULL,
    is_manual               BOOLEAN NOT NULL DEFAULT false,
    is_locked               BOOLEAN NOT NULL DEFAULT false,
    selection_reason        JSONB,
    score                   DOUBLE PRECISION,
    overridden_by_user_id   INTEGER REFERENCES users(id) ON DELETE SET NULL,
    overridden_reason       VARCHAR(255),
    replaced_assignment_id  INTEGER REFERENCES duty_assignments(id) ON DELETE SET NULL,
    replacement_reason      VARCHAR(255),
    created_at              TIMESTAMPTZ DEFAULT now(),
    updated_at              TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_duty_assignments_id ON duty_assignments(id);
CREATE INDEX IF NOT EXISTS ix_duty_assignments_duty_id ON duty_assignments(duty_id);
CREATE INDEX IF NOT EXISTS ix_duty_assignments_teacher_id ON duty_assignments(teacher_id);
CREATE INDEX IF NOT EXISTS ix_duty_assignments_status ON duty_assignments(status);

CREATE TABLE IF NOT EXISTS duty_assignment_runs (
    id                      SERIAL PRIMARY KEY,
    run_date                DATE NOT NULL,
    duty_type               VARCHAR(50) NOT NULL,
    triggered_by_user_id    INTEGER REFERENCES users(id) ON DELETE SET NULL,
    total_duties            INTEGER NOT NULL DEFAULT 0,
    total_assigned          INTEGER NOT NULL DEFAULT 0,
    total_unfilled          INTEGER NOT NULL DEFAULT 0,
    details                 JSONB,
    created_at              TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_duty_assignment_runs_id ON duty_assignment_runs(id);
CREATE INDEX IF NOT EXISTS ix_duty_assignment_runs_run_date ON duty_assignment_runs(run_date);

-- Seed initial campus break periods & areas (Dir A 010 seeds adapted to ORM schema)
INSERT INTO duty_break_periods (name, start_time, end_time, duty_type, required_teachers, min_teachers, max_teachers, preceding_period_number, applicable_day_orders, is_active)
SELECT 'Morning Interval', TIME '11:15:00', TIME '11:35:00', 'DISCIPLINE_DUTY', 3, 1, 6, 2, '1,2,3,4,5,6', true
WHERE NOT EXISTS (SELECT 1 FROM duty_break_periods WHERE name = 'Morning Interval');

INSERT INTO duty_break_periods (name, start_time, end_time, duty_type, required_teachers, min_teachers, max_teachers, preceding_period_number, applicable_day_orders, is_active)
SELECT 'Lunch Break', TIME '12:35:00', TIME '13:15:00', 'DISCIPLINE_DUTY', 5, 2, 10, 3, '1,2,3,4,5,6', true
WHERE NOT EXISTS (SELECT 1 FROM duty_break_periods WHERE name = 'Lunch Break');

INSERT INTO campus_areas (name, code, duty_type, building_or_block, required_teachers, is_active)
SELECT 'Main Block Ground Floor', 'MB-GF', 'WING_DUTY', 'Main Block', 1, true
WHERE NOT EXISTS (SELECT 1 FROM campus_areas WHERE code = 'MB-GF');

INSERT INTO campus_areas (name, code, duty_type, building_or_block, required_teachers, is_active)
SELECT 'Science & Engineering Wing', 'SE-W1', 'WING_DUTY', 'Science & Engineering Wing', 1, true
WHERE NOT EXISTS (SELECT 1 FROM campus_areas WHERE code = 'SE-W1');

INSERT INTO campus_areas (name, code, duty_type, building_or_block, required_teachers, is_active)
SELECT 'Library & Auditorium Promenade', 'LIB-AUD', 'WING_DUTY', 'Library & Auditorium', 1, true
WHERE NOT EXISTS (SELECT 1 FROM campus_areas WHERE code = 'LIB-AUD');

-- 4. Dir B 010: Student Master & Per-Period Student Attendance
DO $$ BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'student_attendance_type') THEN
        CREATE TYPE student_attendance_type AS ENUM ('normal', 'registered_substitution', 'emergency');
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'student_session_status') THEN
        CREATE TYPE student_session_status AS ENUM ('not_open', 'open', 'submitted', 'submitted_late', 'missed', 'locked', 'cancelled', 'not_conducted');
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'student_attendance_status') THEN
        CREATE TYPE student_attendance_status AS ENUM ('present', 'absent', 'late', 'on_duty', 'leave', 'medical');
    END IF;
END $$;

CREATE TABLE IF NOT EXISTS students (
    id              SERIAL PRIMARY KEY,
    roll_number     VARCHAR(50) NOT NULL,
    name            VARCHAR(150) NOT NULL,
    class_id        INTEGER NOT NULL REFERENCES classes(id) ON DELETE RESTRICT,
    department_id   INTEGER NOT NULL REFERENCES departments(id) ON DELETE RESTRICT,
    is_active       BOOLEAN NOT NULL DEFAULT true,
    created_at      TIMESTAMPTZ DEFAULT now(),
    CONSTRAINT uq_class_roll_number UNIQUE (class_id, roll_number)
);
CREATE INDEX IF NOT EXISTS ix_students_id ON students(id);
CREATE UNIQUE INDEX IF NOT EXISTS ix_students_roll_number ON students(roll_number);
CREATE INDEX IF NOT EXISTS ix_students_class_id ON students(class_id);
CREATE INDEX IF NOT EXISTS ix_students_department_id ON students(department_id);
CREATE INDEX IF NOT EXISTS idx_students_class_id ON students(class_id);
CREATE INDEX IF NOT EXISTS idx_students_dept_id ON students(department_id);
CREATE INDEX IF NOT EXISTS idx_students_roll_number ON students(roll_number);

CREATE TABLE IF NOT EXISTS attendance_sessions (
    id                      SERIAL PRIMARY KEY,
    attendance_date         DATE NOT NULL,
    calendar_day_id         INTEGER REFERENCES calendar_days(id) ON DELETE SET NULL,
    timetable_slot_id       INTEGER REFERENCES timetable_slots(id) ON DELETE SET NULL,
    class_id                INTEGER NOT NULL REFERENCES classes(id) ON DELETE RESTRICT,
    subject_id              INTEGER REFERENCES subjects(id) ON DELETE SET NULL,
    period_number           INTEGER NOT NULL,
    day_order               INTEGER,
    scheduled_teacher_id    INTEGER REFERENCES users(id) ON DELETE SET NULL,
    actual_teacher_id       INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    substitution_id         INTEGER REFERENCES alter_assignments(id) ON DELETE SET NULL,
    attendance_type         student_attendance_type NOT NULL DEFAULT 'normal',
    status                  student_session_status NOT NULL DEFAULT 'open',
    scheduled_start_time    TIMESTAMPTZ,
    scheduled_end_time      TIMESTAMPTZ,
    submitted_at            TIMESTAMPTZ,
    submitted_by_id         INTEGER REFERENCES users(id) ON DELETE SET NULL,
    correction_deadline     TIMESTAMPTZ,
    idempotency_key         VARCHAR(100),
    notes                   VARCHAR(500),
    created_at              TIMESTAMPTZ DEFAULT now(),
    updated_at              TIMESTAMPTZ DEFAULT now(),
    CONSTRAINT uq_session_date_class_period UNIQUE (attendance_date, class_id, period_number),
    CONSTRAINT chk_session_period_number CHECK (period_number BETWEEN 1 AND 5)
);
CREATE INDEX IF NOT EXISTS ix_attendance_sessions_id ON attendance_sessions(id);
CREATE INDEX IF NOT EXISTS ix_attendance_sessions_attendance_date ON attendance_sessions(attendance_date);
CREATE INDEX IF NOT EXISTS ix_attendance_sessions_class_id ON attendance_sessions(class_id);
CREATE INDEX IF NOT EXISTS ix_attendance_sessions_subject_id ON attendance_sessions(subject_id);
CREATE INDEX IF NOT EXISTS ix_attendance_sessions_scheduled_teacher_id ON attendance_sessions(scheduled_teacher_id);
CREATE INDEX IF NOT EXISTS ix_attendance_sessions_actual_teacher_id ON attendance_sessions(actual_teacher_id);
CREATE UNIQUE INDEX IF NOT EXISTS ix_attendance_sessions_idempotency_key ON attendance_sessions(idempotency_key);
CREATE INDEX IF NOT EXISTS idx_att_sessions_date ON attendance_sessions(attendance_date);
CREATE INDEX IF NOT EXISTS idx_att_sessions_class_id ON attendance_sessions(class_id);
CREATE INDEX IF NOT EXISTS idx_att_sessions_subject_id ON attendance_sessions(subject_id);
CREATE INDEX IF NOT EXISTS idx_att_sessions_sched_teacher ON attendance_sessions(scheduled_teacher_id);
CREATE INDEX IF NOT EXISTS idx_att_sessions_actual_teacher ON attendance_sessions(actual_teacher_id);
CREATE INDEX IF NOT EXISTS idx_att_sessions_status ON attendance_sessions(status);
CREATE INDEX IF NOT EXISTS idx_att_sessions_submitted_at ON attendance_sessions(submitted_at);

CREATE TABLE IF NOT EXISTS student_attendance (
    id                      SERIAL PRIMARY KEY,
    attendance_session_id   INTEGER NOT NULL REFERENCES attendance_sessions(id) ON DELETE CASCADE,
    student_id              INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    status                  student_attendance_status NOT NULL DEFAULT 'present',
    marked_at               TIMESTAMPTZ DEFAULT now(),
    created_at              TIMESTAMPTZ DEFAULT now(),
    updated_at              TIMESTAMPTZ DEFAULT now(),
    CONSTRAINT uq_session_student UNIQUE (attendance_session_id, student_id)
);
CREATE INDEX IF NOT EXISTS ix_student_attendance_id ON student_attendance(id);
CREATE INDEX IF NOT EXISTS ix_student_attendance_attendance_session_id ON student_attendance(attendance_session_id);
CREATE INDEX IF NOT EXISTS ix_student_attendance_student_id ON student_attendance(student_id);
CREATE INDEX IF NOT EXISTS idx_student_att_session_id ON student_attendance(attendance_session_id);
CREATE INDEX IF NOT EXISTS idx_student_att_student_id ON student_attendance(student_id);
CREATE INDEX IF NOT EXISTS idx_student_att_status ON student_attendance(status);

CREATE TABLE IF NOT EXISTS attendance_correction_audits (
    id                      SERIAL PRIMARY KEY,
    attendance_session_id   INTEGER NOT NULL REFERENCES attendance_sessions(id) ON DELETE CASCADE,
    student_id              INTEGER REFERENCES students(id) ON DELETE CASCADE,
    old_status              VARCHAR(50) NOT NULL,
    new_status              VARCHAR(50) NOT NULL,
    changed_by_id           INTEGER REFERENCES users(id) ON DELETE SET NULL,
    reason                  VARCHAR(500),
    device_id               VARCHAR(100),
    changed_at              TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_attendance_correction_audits_id ON attendance_correction_audits(id);
CREATE INDEX IF NOT EXISTS ix_attendance_correction_audits_attendance_session_id ON attendance_correction_audits(attendance_session_id);
CREATE INDEX IF NOT EXISTS ix_attendance_correction_audits_student_id ON attendance_correction_audits(student_id);
CREATE INDEX IF NOT EXISTS idx_corr_audit_session_id ON attendance_correction_audits(attendance_session_id);
CREATE INDEX IF NOT EXISTS idx_corr_audit_student_id ON attendance_correction_audits(student_id);

-- 5. Academic Intelligence Events
DO $$ BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'intelligence_event_type') THEN
        CREATE TYPE intelligence_event_type AS ENUM (
            'group_absenteeism', 'attendance_drop', 'coverage_issue', 'late_submission',
            'missed_attendance', 'student_shortage', 'substitution_coverage', 'subject_attendance_pattern'
        );
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'intelligence_severity') THEN
        CREATE TYPE intelligence_severity AS ENUM ('critical', 'high', 'medium', 'info');
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'intelligence_event_state') THEN
        CREATE TYPE intelligence_event_state AS ENUM ('active', 'resolved', 'acknowledged');
    END IF;
END $$;

CREATE TABLE IF NOT EXISTS academic_intelligence_events (
    id                      SERIAL PRIMARY KEY,
    department_id           INTEGER NOT NULL REFERENCES departments(id) ON DELETE CASCADE,
    class_id                INTEGER REFERENCES classes(id) ON DELETE CASCADE,
    attendance_session_id   INTEGER REFERENCES attendance_sessions(id) ON DELETE SET NULL,
    timetable_slot_id       INTEGER REFERENCES timetable_slots(id) ON DELETE SET NULL,
    event_type              intelligence_event_type NOT NULL,
    severity                intelligence_severity NOT NULL DEFAULT 'medium',
    state                   intelligence_event_state NOT NULL DEFAULT 'active',
    source_key              VARCHAR(160) NOT NULL,
    title                   VARCHAR(255) NOT NULL,
    detail                  VARCHAR(1000),
    attendance_percentage   DOUBLE PRECISION,
    absent_count            INTEGER,
    total_count             INTEGER,
    relevant_date           DATE NOT NULL,
    period_number           INTEGER,
    detected_at             TIMESTAMPTZ DEFAULT now(),
    last_evaluated_at       TIMESTAMPTZ DEFAULT now(),
    resolved_at             TIMESTAMPTZ,
    acknowledged_at         TIMESTAMPTZ,
    acknowledged_by_id      INTEGER REFERENCES users(id) ON DELETE SET NULL,
    notified_at             TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS ix_academic_intelligence_events_id ON academic_intelligence_events(id);
CREATE INDEX IF NOT EXISTS ix_academic_intelligence_events_department_id ON academic_intelligence_events(department_id);
CREATE INDEX IF NOT EXISTS ix_academic_intelligence_events_class_id ON academic_intelligence_events(class_id);
CREATE INDEX IF NOT EXISTS ix_academic_intelligence_events_attendance_session_id ON academic_intelligence_events(attendance_session_id);
CREATE INDEX IF NOT EXISTS ix_academic_intelligence_events_timetable_slot_id ON academic_intelligence_events(timetable_slot_id);
CREATE INDEX IF NOT EXISTS ix_academic_intelligence_events_event_type ON academic_intelligence_events(event_type);
CREATE INDEX IF NOT EXISTS ix_academic_intelligence_events_severity ON academic_intelligence_events(severity);
CREATE INDEX IF NOT EXISTS ix_academic_intelligence_events_state ON academic_intelligence_events(state);
CREATE UNIQUE INDEX IF NOT EXISTS ix_academic_intelligence_events_source_key ON academic_intelligence_events(source_key);
CREATE INDEX IF NOT EXISTS ix_academic_intelligence_events_relevant_date ON academic_intelligence_events(relevant_date);
"""


def upgrade() -> None:
    op.get_bind().execute(text(SQL_010))


def downgrade() -> None:
    op.get_bind().execute(text("""
        DROP TABLE IF EXISTS academic_intelligence_events CASCADE;
        DROP TABLE IF EXISTS attendance_correction_audits CASCADE;
        DROP TABLE IF EXISTS student_attendance CASCADE;
        DROP TABLE IF EXISTS attendance_sessions CASCADE;
        DROP TABLE IF EXISTS students CASCADE;
        DROP TABLE IF EXISTS duty_assignment_runs CASCADE;
        DROP TABLE IF EXISTS duty_assignments CASCADE;
        DROP TABLE IF EXISTS campus_duties CASCADE;
        DROP TABLE IF EXISTS duty_break_periods CASCADE;
        DROP TABLE IF EXISTS campus_areas CASCADE;
        DROP TABLE IF EXISTS campus_floors CASCADE;
        DROP TABLE IF EXISTS campus_blocks CASCADE;
        DROP TYPE IF EXISTS intelligence_event_state;
        DROP TYPE IF EXISTS intelligence_severity;
        DROP TYPE IF EXISTS intelligence_event_type;
        DROP TYPE IF EXISTS student_attendance_status;
        DROP TYPE IF EXISTS student_session_status;
        DROP TYPE IF EXISTS student_attendance_type;
    """))
