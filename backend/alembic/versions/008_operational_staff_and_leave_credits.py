"""Operational Staff and Leave Credits

Revision ID: 008
Revises: 007
Create Date: 2026-11-26

"""
from typing import Sequence, Union
from alembic import op
from sqlalchemy import text

revision: str = "008"
down_revision: Union[str, None] = "007"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

SQL_008 = """
ALTER TABLE users DROP CONSTRAINT IF EXISTS chk_user_department;
ALTER TABLE users DROP CONSTRAINT IF EXISTS chk_user_department_role;
ALTER TABLE users DROP CONSTRAINT IF EXISTS chk_user_identity;
ALTER TABLE users DROP CONSTRAINT IF EXISTS chk_admin_level;

ALTER TABLE users ADD CONSTRAINT chk_user_identity CHECK (
    (role = 'teacher' AND email IS NOT NULL) OR
    (role IN ('admin', 'system_admin', 'principal', 'manager', 'lab_staff', 'non_teaching_staff') AND username IS NOT NULL)
);

ALTER TABLE users ADD CONSTRAINT chk_admin_level CHECK (
    (role = 'admin' AND admin_level IS NOT NULL) OR
    (role IN ('teacher', 'system_admin', 'principal', 'manager', 'lab_staff', 'non_teaching_staff') AND admin_level IS NULL)
);

ALTER TABLE users ADD CONSTRAINT chk_user_department_role CHECK (
    (role IN ('admin', 'teacher') AND department_id IS NOT NULL) OR
    (role IN ('manager', 'lab_staff', 'non_teaching_staff')) OR
    (role IN ('system_admin', 'principal') AND department_id IS NULL)
);

DO $$ BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'staff_category') THEN
        CREATE TYPE staff_category AS ENUM ('laboratory', 'non_teaching');
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'employment_status') THEN
        CREATE TYPE employment_status AS ENUM ('active', 'on_leave', 'transferred', 'inactive');
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'shift_type') THEN
        CREATE TYPE shift_type AS ENUM ('general', 'morning', 'evening', 'night');
    END IF;
END $$;

CREATE TABLE IF NOT EXISTS operational_staff (
    id                      SERIAL PRIMARY KEY,
    employee_code           VARCHAR(50) NOT NULL,
    full_name               VARCHAR(150) NOT NULL,
    category                staff_category NOT NULL,
    designation             VARCHAR(100) NOT NULL,
    department_id           INTEGER REFERENCES departments(id) ON DELETE SET NULL,
    assigned_room_id        INTEGER REFERENCES rooms(id) ON DELETE SET NULL,
    assigned_room_ids       JSON DEFAULT '[]'::json,
    phone_number            VARCHAR(20),
    email                   VARCHAR(150),
    employment_status       employment_status NOT NULL DEFAULT 'active',
    shift_type              shift_type NOT NULL DEFAULT 'general',
    joining_date            DATE,
    user_id                 INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_by_manager_id   INTEGER REFERENCES users(id) ON DELETE SET NULL,
    notes                   TEXT,
    created_at              TIMESTAMPTZ DEFAULT now(),
    updated_at              TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_operational_staff_id ON operational_staff(id);
CREATE UNIQUE INDEX IF NOT EXISTS ix_operational_staff_employee_code ON operational_staff(employee_code);
CREATE INDEX IF NOT EXISTS ix_operational_staff_full_name ON operational_staff(full_name);
CREATE INDEX IF NOT EXISTS ix_operational_staff_category ON operational_staff(category);
CREATE INDEX IF NOT EXISTS ix_operational_staff_department_id ON operational_staff(department_id);
CREATE INDEX IF NOT EXISTS ix_operational_staff_assigned_room_id ON operational_staff(assigned_room_id);
CREATE INDEX IF NOT EXISTS ix_operational_staff_employment_status ON operational_staff(employment_status);

CREATE INDEX IF NOT EXISTS idx_operational_staff_code ON operational_staff(employee_code);
CREATE INDEX IF NOT EXISTS idx_operational_staff_name ON operational_staff(full_name);
CREATE INDEX IF NOT EXISTS idx_operational_staff_category ON operational_staff(category);
CREATE INDEX IF NOT EXISTS idx_operational_staff_dept ON operational_staff(department_id);
CREATE INDEX IF NOT EXISTS idx_operational_staff_room ON operational_staff(assigned_room_id);
CREATE INDEX IF NOT EXISTS idx_operational_staff_status ON operational_staff(employment_status);

CREATE TABLE IF NOT EXISTS staff_leave_requests (
    id                  SERIAL PRIMARY KEY,
    staff_id            INTEGER NOT NULL REFERENCES operational_staff(id) ON DELETE CASCADE,
    start_date          DATE NOT NULL,
    end_date            DATE NOT NULL,
    leave_type          VARCHAR(50) NOT NULL DEFAULT 'casual',
    is_half_day         BOOLEAN NOT NULL DEFAULT false,
    half_day_session    VARCHAR(20),
    days_count          DOUBLE PRECISION NOT NULL DEFAULT 1.0,
    reason              TEXT NOT NULL,
    status              VARCHAR(20) NOT NULL DEFAULT 'pending',
    approved_by_id      INTEGER REFERENCES users(id) ON DELETE SET NULL,
    approval_remarks    TEXT,
    created_at          TIMESTAMPTZ DEFAULT now(),
    updated_at          TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_staff_leave_requests_id ON staff_leave_requests(id);
CREATE INDEX IF NOT EXISTS ix_staff_leave_requests_staff_id ON staff_leave_requests(staff_id);
CREATE INDEX IF NOT EXISTS ix_staff_leave_requests_start_date ON staff_leave_requests(start_date);
CREATE INDEX IF NOT EXISTS ix_staff_leave_requests_end_date ON staff_leave_requests(end_date);
CREATE INDEX IF NOT EXISTS ix_staff_leave_requests_status ON staff_leave_requests(status);
CREATE INDEX IF NOT EXISTS idx_staff_leave_requests_staff ON staff_leave_requests(staff_id);
CREATE INDEX IF NOT EXISTS idx_staff_leave_requests_start ON staff_leave_requests(start_date);
CREATE INDEX IF NOT EXISTS idx_staff_leave_requests_end ON staff_leave_requests(end_date);
CREATE INDEX IF NOT EXISTS idx_staff_leave_requests_status ON staff_leave_requests(status);
CREATE INDEX IF NOT EXISTS idx_staff_leave_dates ON staff_leave_requests(start_date, end_date);

CREATE TABLE IF NOT EXISTS staff_credits (
    id              SERIAL PRIMARY KEY,
    staff_id        INTEGER NOT NULL REFERENCES operational_staff(id) ON DELETE CASCADE,
    annual_quota    DOUBLE PRECISION NOT NULL DEFAULT 12.0,
    balance         DOUBLE PRECISION NOT NULL DEFAULT 12.0,
    created_at      TIMESTAMPTZ DEFAULT now(),
    updated_at      TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_staff_credits_id ON staff_credits(id);
CREATE UNIQUE INDEX IF NOT EXISTS ix_staff_credits_staff_id ON staff_credits(staff_id);
CREATE INDEX IF NOT EXISTS idx_staff_credits_staff ON staff_credits(staff_id);

CREATE TABLE IF NOT EXISTS staff_credit_transactions (
    id                  SERIAL PRIMARY KEY,
    staff_id            INTEGER NOT NULL REFERENCES operational_staff(id) ON DELETE CASCADE,
    change              DOUBLE PRECISION NOT NULL,
    balance_after       DOUBLE PRECISION NOT NULL,
    category            VARCHAR(50) NOT NULL DEFAULT 'manual_adjustment',
    reason              TEXT NOT NULL,
    related_leave_id    INTEGER REFERENCES staff_leave_requests(id) ON DELETE SET NULL,
    created_by_user_id  INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at          TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_staff_credit_transactions_id ON staff_credit_transactions(id);
CREATE INDEX IF NOT EXISTS ix_staff_credit_transactions_staff_id ON staff_credit_transactions(staff_id);
CREATE INDEX IF NOT EXISTS ix_staff_credit_transactions_created_at ON staff_credit_transactions(created_at);
CREATE INDEX IF NOT EXISTS idx_staff_credit_tx_staff ON staff_credit_transactions(staff_id);
CREATE INDEX IF NOT EXISTS idx_staff_credit_tx_created ON staff_credit_transactions(created_at);

CREATE INDEX IF NOT EXISTS idx_timetable_submissions_teacher ON timetable_submissions(teacher_id);
CREATE INDEX IF NOT EXISTS idx_timetable_submissions_status ON timetable_submissions(status);
"""


def upgrade() -> None:
    conn = op.get_bind()
    with op.get_context().autocommit_block():
        for val in ("manager", "lab_staff", "non_teaching_staff"):
            conn.execute(text(f"ALTER TYPE user_role ADD VALUE IF NOT EXISTS '{val}'"))
            has_legacy = conn.execute(text("SELECT 1 FROM pg_type WHERE typname = 'role'")).scalar()
            if has_legacy:
                conn.execute(text(f"ALTER TYPE role ADD VALUE IF NOT EXISTS '{val}'"))

    conn.execute(text(SQL_008))


def downgrade() -> None:
    op.get_bind().execute(text("""
        DROP TABLE IF EXISTS staff_credit_transactions CASCADE;
        DROP TABLE IF EXISTS staff_credits CASCADE;
        DROP TABLE IF EXISTS staff_leave_requests CASCADE;
        DROP TABLE IF EXISTS operational_staff CASCADE;
        DROP TYPE IF EXISTS shift_type;
        DROP TYPE IF EXISTS employment_status;
        DROP TYPE IF EXISTS staff_category;
    """))
