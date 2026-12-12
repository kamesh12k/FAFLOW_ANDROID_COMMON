"""Data Import Module and Performance Index Reconciliation

Revision ID: 015
Revises: 014
Create Date: 2026-11-26

"""
from typing import Sequence, Union
from alembic import op
from sqlalchemy import text

revision: str = "015"
down_revision: Union[str, None] = "014"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

SQL_015 = """
-- 1. Student Master Extension (University Register Number)
ALTER TABLE students ADD COLUMN IF NOT EXISTS register_number VARCHAR(50);
CREATE UNIQUE INDEX IF NOT EXISTS ix_students_register_number ON students(register_number);
CREATE UNIQUE INDEX IF NOT EXISTS uq_students_register_number ON students(register_number) WHERE register_number IS NOT NULL;

-- 2. Import Batches Table
CREATE TABLE IF NOT EXISTS import_batches (
    id                  SERIAL PRIMARY KEY,
    batch_uuid          VARCHAR(36) NOT NULL,
    module_name         VARCHAR(50) NOT NULL,
    file_name           VARCHAR(255) NOT NULL,
    file_format         VARCHAR(10) NOT NULL,
    file_size_bytes     BIGINT,
    import_mode         VARCHAR(20) NOT NULL DEFAULT 'insert_only',
    status              VARCHAR(30) NOT NULL DEFAULT 'pending',
    total_rows          INTEGER NOT NULL DEFAULT 0,
    valid_rows          INTEGER NOT NULL DEFAULT 0,
    created_count       INTEGER NOT NULL DEFAULT 0,
    updated_count       INTEGER NOT NULL DEFAULT 0,
    skipped_count       INTEGER NOT NULL DEFAULT 0,
    error_count         INTEGER NOT NULL DEFAULT 0,
    warning_count       INTEGER NOT NULL DEFAULT 0,
    created_by_id       INTEGER REFERENCES users(id) ON DELETE SET NULL,
    department_id       INTEGER REFERENCES departments(id) ON DELETE SET NULL,
    backup_file_path    VARCHAR(500),
    mapping_config      JSONB,
    options             JSONB,
    summary_report      JSONB,
    error_details       JSONB,
    started_at          TIMESTAMPTZ,
    completed_at        TIMESTAMPTZ,
    created_at          TIMESTAMPTZ DEFAULT NOW(),
    updated_at          TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_import_batches_id ON import_batches(id);
CREATE UNIQUE INDEX IF NOT EXISTS ix_import_batches_batch_uuid ON import_batches(batch_uuid);
CREATE INDEX IF NOT EXISTS ix_import_batches_module_name ON import_batches(module_name);
CREATE INDEX IF NOT EXISTS ix_import_batches_status ON import_batches(status);
CREATE INDEX IF NOT EXISTS ix_import_batches_created_by_id ON import_batches(created_by_id);
CREATE INDEX IF NOT EXISTS ix_import_batches_department_id ON import_batches(department_id);

-- 3. Import Batch Rows Table
CREATE TABLE IF NOT EXISTS import_batch_rows (
    id                  SERIAL PRIMARY KEY,
    batch_id            INTEGER NOT NULL REFERENCES import_batches(id) ON DELETE CASCADE,
    row_number          INTEGER NOT NULL,
    raw_data            JSONB NOT NULL,
    status              VARCHAR(20) NOT NULL DEFAULT 'valid',
    action_taken        VARCHAR(20),
    target_entity_id    INTEGER,
    target_entity_type  VARCHAR(50),
    errors              JSONB,
    warnings            JSONB,
    created_at          TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_import_batch_rows_id ON import_batch_rows(id);
CREATE INDEX IF NOT EXISTS ix_import_batch_rows_batch_id ON import_batch_rows(batch_id);
CREATE INDEX IF NOT EXISTS ix_import_batch_rows_status ON import_batch_rows(status);

-- 4. Saved Column Mappings
CREATE TABLE IF NOT EXISTS import_saved_mappings (
    id              SERIAL PRIMARY KEY,
    module_name     VARCHAR(50) NOT NULL,
    name            VARCHAR(100) NOT NULL,
    mapping_config  JSONB NOT NULL,
    created_by_id   INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at      TIMESTAMPTZ DEFAULT NOW(),
    updated_at      TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_import_saved_mappings_id ON import_saved_mappings(id);
CREATE INDEX IF NOT EXISTS ix_import_saved_mappings_module_name ON import_saved_mappings(module_name);

-- Dir A 014 Performance Indexes
CREATE INDEX IF NOT EXISTS idx_import_batches_module_status ON import_batches(module_name, status);
CREATE INDEX IF NOT EXISTS idx_import_batches_created_by ON import_batches(created_by_id);
CREATE INDEX IF NOT EXISTS idx_import_batches_dept ON import_batches(department_id);
CREATE INDEX IF NOT EXISTS idx_import_batches_created_at ON import_batches(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_import_batch_rows_batch_id ON import_batch_rows(batch_id);
CREATE INDEX IF NOT EXISTS idx_import_batch_rows_status ON import_batch_rows(batch_id, status);
CREATE INDEX IF NOT EXISTS idx_import_saved_mappings_module ON import_saved_mappings(module_name);

-- 5. Timetable Slots Unique Constraint Reconciliation (Dir A 013 / main.py)
ALTER TABLE timetable_slots DROP CONSTRAINT IF EXISTS uq_teacher_day_period;
ALTER TABLE timetable_slots DROP CONSTRAINT IF EXISTS uq_class_day_period;
ALTER TABLE timetable_slots DROP CONSTRAINT IF EXISTS uq_room_day_period;
DO $$ BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'uq_teacher_class_day_period') THEN
        ALTER TABLE timetable_slots ADD CONSTRAINT uq_teacher_class_day_period UNIQUE (teacher_id, class_id, day_order, period_number);
    END IF;
END $$;

-- 6. Dir A 013 Performance Indexes (including 4 fixed column names)
CREATE INDEX IF NOT EXISTS idx_attendance_sessions_date_teacher ON attendance_sessions(attendance_date, actual_teacher_id);
CREATE INDEX IF NOT EXISTS idx_attendance_sessions_sched_teacher ON attendance_sessions(scheduled_teacher_id);
CREATE INDEX IF NOT EXISTS idx_attendance_sessions_cal_day ON attendance_sessions(calendar_day_id);
CREATE INDEX IF NOT EXISTS idx_attendance_sessions_slot ON attendance_sessions(timetable_slot_id);
CREATE INDEX IF NOT EXISTS idx_attendance_sessions_sub ON attendance_sessions(substitution_id);
CREATE INDEX IF NOT EXISTS idx_attendance_sessions_status_date ON attendance_sessions(status, attendance_date);
CREATE INDEX IF NOT EXISTS idx_student_attendance_session_student ON student_attendance(attendance_session_id, student_id);
CREATE INDEX IF NOT EXISTS idx_student_attendance_student_status ON student_attendance(student_id, status);
CREATE INDEX IF NOT EXISTS idx_students_class_active ON students(class_id, is_active);
CREATE INDEX IF NOT EXISTS idx_attendance_correction_audits_session ON attendance_correction_audits(attendance_session_id);

CREATE INDEX IF NOT EXISTS idx_campus_duties_date_type ON campus_duties(duty_date, duty_type);
CREATE INDEX IF NOT EXISTS idx_campus_duties_dept ON campus_duties(department_id);
CREATE INDEX IF NOT EXISTS idx_campus_duties_break ON campus_duties(break_period_id);
CREATE INDEX IF NOT EXISTS idx_campus_duties_area ON campus_duties(area_id);
CREATE INDEX IF NOT EXISTS idx_campus_duties_locked_by ON campus_duties(locked_by_user_id);
CREATE INDEX IF NOT EXISTS idx_duty_assignments_teacher_status ON duty_assignments(teacher_id, status);
CREATE INDEX IF NOT EXISTS idx_duty_assignments_duty_teacher ON duty_assignments(duty_id, teacher_id);
CREATE INDEX IF NOT EXISTS idx_duty_assignments_replaced ON duty_assignments(replaced_assignment_id);
CREATE INDEX IF NOT EXISTS idx_duty_break_periods_dept ON duty_break_periods(department_id);
CREATE INDEX IF NOT EXISTS idx_campus_areas_dept ON campus_areas(department_id);
CREATE INDEX IF NOT EXISTS idx_campus_blocks_dept ON campus_blocks(department_id);

CREATE INDEX IF NOT EXISTS idx_timetable_slots_subject_id ON timetable_slots(subject_id);
CREATE INDEX IF NOT EXISTS idx_timetable_slots_room_id ON timetable_slots(room_id);
CREATE INDEX IF NOT EXISTS idx_classes_dept_id ON classes(department_id);
CREATE INDEX IF NOT EXISTS idx_classes_default_room ON classes(default_room_id);
CREATE INDEX IF NOT EXISTS idx_subjects_dept_id ON subjects(department_id);
CREATE INDEX IF NOT EXISTS idx_rooms_block_floor ON rooms(block_id, floor_id);

CREATE INDEX IF NOT EXISTS idx_users_dept_role_active ON users(department_id, role, is_active);
CREATE INDEX IF NOT EXISTS idx_users_created_by_admin ON users(created_by_admin_id);
CREATE INDEX IF NOT EXISTS idx_push_subscriptions_user ON push_subscriptions(user_id);
CREATE INDEX IF NOT EXISTS idx_operational_staff_user ON operational_staff(user_id);
CREATE INDEX IF NOT EXISTS idx_operational_staff_created_by ON operational_staff(created_by_manager_id);
CREATE INDEX IF NOT EXISTS idx_timetable_submissions_teacher_status ON timetable_submissions(teacher_id, status);
CREATE INDEX IF NOT EXISTS idx_timetable_submissions_reviewed_by ON timetable_submissions(reviewed_by_id);

CREATE INDEX IF NOT EXISTS idx_policy_enforcement_audit_actor ON policy_enforcement_audit(actor_user_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_academic_intelligence_events_dept_type ON academic_intelligence_events(department_id, event_type, detected_at DESC);
CREATE INDEX IF NOT EXISTS idx_announcements_status_role ON announcements(status, target_summary, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_announcement_attachments_uploaded_by ON announcement_attachments(uploaded_by_id);
CREATE INDEX IF NOT EXISTS idx_class_roll_exceptions_class_student ON class_roll_exceptions(class_roll_rule_id, student_id);
CREATE INDEX IF NOT EXISTS idx_leave_balance_transactions_teacher ON leave_balance_transactions(teacher_id, created_at DESC);
"""


def upgrade() -> None:
    op.get_bind().execute(text(SQL_015))


def downgrade() -> None:
    op.get_bind().execute(text("""
        DROP TABLE IF EXISTS import_saved_mappings CASCADE;
        DROP TABLE IF EXISTS import_batch_rows CASCADE;
        DROP TABLE IF EXISTS import_batches CASCADE;
    """))
