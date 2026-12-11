"""Leave Policies, Balances and Policy Enforcement Mode

Revision ID: 014
Revises: 013
Create Date: 2026-11-26

"""
from typing import Sequence, Union
from alembic import op
from sqlalchemy import text

revision: str = "014"
down_revision: Union[str, None] = "013"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

SQL_014 = """
CREATE TABLE IF NOT EXISTS leave_policies (
    id                  SERIAL PRIMARY KEY,
    code                VARCHAR(20) NOT NULL,
    name                VARCHAR(100) NOT NULL,
    description         TEXT,
    entitlement         DOUBLE PRECISION NOT NULL,
    period              VARCHAR(20) NOT NULL DEFAULT 'YEAR',
    monthly_limit       DOUBLE PRECISION,
    semester_limit      DOUBLE PRECISION,
    annual_limit        DOUBLE PRECISION,
    approval_required   BOOLEAN NOT NULL DEFAULT TRUE,
    document_required   BOOLEAN NOT NULL DEFAULT FALSE,
    is_on_duty          BOOLEAN NOT NULL DEFAULT FALSE,
    is_active           BOOLEAN NOT NULL DEFAULT TRUE,
    advisory_allowed    VARCHAR(20) NOT NULL DEFAULT 'ADVISORY',
    created_at          TIMESTAMPTZ DEFAULT NOW(),
    updated_at          TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_leave_policies_id ON leave_policies(id);
CREATE UNIQUE INDEX IF NOT EXISTS ix_leave_policies_code ON leave_policies(code);

CREATE TABLE IF NOT EXISTS teacher_leave_balances (
    id                  SERIAL PRIMARY KEY,
    teacher_id          INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    leave_policy_id     INTEGER NOT NULL REFERENCES leave_policies(id) ON DELETE RESTRICT,
    academic_year       VARCHAR(20) NOT NULL,
    entitlement         DOUBLE PRECISION NOT NULL,
    consumed            DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    remaining           DOUBLE PRECISION NOT NULL,
    created_at          TIMESTAMPTZ DEFAULT NOW(),
    updated_at          TIMESTAMPTZ DEFAULT NOW(),
    CONSTRAINT uq_teacher_policy_year UNIQUE (teacher_id, leave_policy_id, academic_year)
);
CREATE INDEX IF NOT EXISTS ix_teacher_leave_balances_id ON teacher_leave_balances(id);
CREATE INDEX IF NOT EXISTS ix_teacher_leave_balances_teacher_id ON teacher_leave_balances(teacher_id);
CREATE INDEX IF NOT EXISTS ix_teacher_leave_balances_leave_policy_id ON teacher_leave_balances(leave_policy_id);
CREATE INDEX IF NOT EXISTS idx_teacher_leave_balances_teacher_id ON teacher_leave_balances(teacher_id);
CREATE INDEX IF NOT EXISTS idx_teacher_leave_balances_policy_id ON teacher_leave_balances(leave_policy_id);

CREATE TABLE IF NOT EXISTS leave_balance_transactions (
    id                  SERIAL PRIMARY KEY,
    teacher_id          INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    leave_policy_id     INTEGER NOT NULL REFERENCES leave_policies(id) ON DELETE RESTRICT,
    leave_request_id    INTEGER REFERENCES leave_requests(id) ON DELETE SET NULL,
    transaction_type    VARCHAR(50) NOT NULL,
    days                DOUBLE PRECISION NOT NULL,
    balance_before      DOUBLE PRECISION NOT NULL,
    balance_after       DOUBLE PRECISION NOT NULL,
    reason              TEXT NOT NULL,
    created_by_id       INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at          TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_leave_balance_transactions_id ON leave_balance_transactions(id);
CREATE INDEX IF NOT EXISTS ix_leave_balance_transactions_teacher_id ON leave_balance_transactions(teacher_id);
CREATE INDEX IF NOT EXISTS ix_leave_balance_transactions_leave_policy_id ON leave_balance_transactions(leave_policy_id);
CREATE INDEX IF NOT EXISTS ix_leave_balance_transactions_leave_request_id ON leave_balance_transactions(leave_request_id);
CREATE INDEX IF NOT EXISTS idx_leave_balance_trans_teacher_id ON leave_balance_transactions(teacher_id);
CREATE INDEX IF NOT EXISTS idx_leave_balance_trans_leave_id ON leave_balance_transactions(leave_request_id);

ALTER TABLE leave_requests
    ADD COLUMN IF NOT EXISTS leave_policy_id INTEGER REFERENCES leave_policies(id) ON DELETE SET NULL,
    ADD COLUMN IF NOT EXISTS consumed_at TIMESTAMPTZ NULL,
    ADD COLUMN IF NOT EXISTS document_url VARCHAR(500) NULL,
    ADD COLUMN IF NOT EXISTS ood_details JSONB NULL,
    ADD COLUMN IF NOT EXISTS policy_compliant BOOLEAN NULL,
    ADD COLUMN IF NOT EXISTS policy_violation BOOLEAN NULL,
    ADD COLUMN IF NOT EXISTS policy_enforcement_mode VARCHAR(20) NULL,
    ADD COLUMN IF NOT EXISTS policy_warning_acknowledged BOOLEAN NOT NULL DEFAULT false,
    ADD COLUMN IF NOT EXISTS policy_warning_acknowledged_at TIMESTAMPTZ NULL,
    ADD COLUMN IF NOT EXISTS policy_evaluation_snapshot JSONB NULL,
    ADD COLUMN IF NOT EXISTS policy_version_id INTEGER REFERENCES leave_policies(id) ON DELETE SET NULL,
    ADD COLUMN IF NOT EXISTS exception_reason VARCHAR(500) NULL,
    ADD COLUMN IF NOT EXISTS exception_approved_by_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    ADD COLUMN IF NOT EXISTS exception_approved_at TIMESTAMPTZ NULL;

CREATE INDEX IF NOT EXISTS ix_leave_requests_leave_policy_id ON leave_requests(leave_policy_id);
CREATE INDEX IF NOT EXISTS idx_leave_requests_policy_id ON leave_requests(leave_policy_id);

CREATE TABLE IF NOT EXISTS policy_enforcement_audit (
    id              SERIAL PRIMARY KEY,
    actor_user_id   INTEGER REFERENCES users(id) ON DELETE SET NULL,
    previous_mode   VARCHAR(20) NOT NULL,
    new_mode        VARCHAR(20) NOT NULL,
    reason          VARCHAR(500),
    created_at      TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_policy_enforcement_audit_id ON policy_enforcement_audit(id);

INSERT INTO leave_policies (code, name, description, entitlement, period, monthly_limit, semester_limit, annual_limit, approval_required, document_required, is_on_duty, is_active, advisory_allowed)
VALUES
    ('AL', 'Applied Leave', 'Standard applied leave for academic faculty with monthly quota limit.', 12.0, 'YEAR', 1.0, 6.0, 12.0, TRUE, FALSE, FALSE, TRUE, 'ADVISORY'),
    ('IL', 'Informed Leave', 'Short-notice informed leave allocated per academic semester.', 2.0, 'SEMESTER', NULL, 2.0, 4.0, TRUE, FALSE, FALSE, TRUE, 'ADVISORY'),
    ('ML', 'Medical Leave', 'Medical absence leave requiring supporting physician documentation.', 5.0, 'YEAR', NULL, NULL, 5.0, TRUE, TRUE, FALSE, TRUE, 'ADVISORY'),
    ('WL', 'Wedding Leave', 'Special leave granted for marital occasions as per institutional guidelines.', 5.0, 'PER_EVENT', NULL, NULL, 5.0, TRUE, TRUE, FALSE, TRUE, 'ADVISORY'),
    ('VL', 'Vacation Leave', 'Semester break and academic vacation entitlement.', 10.0, 'YEAR', NULL, NULL, 10.0, TRUE, FALSE, FALSE, TRUE, 'ADVISORY'),
    ('OOD', 'Official On Duty', 'Authorized academic duty, conference attendance, workshop, or inspection.', 10.0, 'YEAR', NULL, NULL, 10.0, TRUE, TRUE, TRUE, TRUE, 'ADVISORY')
ON CONFLICT (code) DO UPDATE SET
    name = EXCLUDED.name,
    description = EXCLUDED.description,
    entitlement = EXCLUDED.entitlement,
    period = EXCLUDED.period,
    monthly_limit = EXCLUDED.monthly_limit,
    semester_limit = EXCLUDED.semester_limit,
    annual_limit = EXCLUDED.annual_limit,
    document_required = EXCLUDED.document_required,
    is_on_duty = EXCLUDED.is_on_duty,
    is_active = EXCLUDED.is_active;

INSERT INTO system_settings (key, value, department_id, updated_at)
SELECT 'policy_enforcement_mode', 'STRICT', NULL, NOW()
WHERE NOT EXISTS (
    SELECT 1 FROM system_settings WHERE key = 'policy_enforcement_mode' AND department_id IS NULL
);
"""


def upgrade() -> None:
    conn = op.get_bind()
    with op.get_context().autocommit_block():
        for val in ("consumed", "draft", "expired", "approved_with_exception"):
            conn.execute(text(f"ALTER TYPE leave_status ADD VALUE IF NOT EXISTS '{val}'"))

    conn.execute(text(SQL_014))


def downgrade() -> None:
    op.get_bind().execute(text("""
        DROP TABLE IF EXISTS policy_enforcement_audit CASCADE;
        DROP TABLE IF EXISTS leave_balance_transactions CASCADE;
        DROP TABLE IF EXISTS teacher_leave_balances CASCADE;
        DROP TABLE IF EXISTS leave_policies CASCADE;
    """))
