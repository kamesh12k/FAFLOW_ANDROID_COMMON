"""Enable PostgreSQL Forced Row-Level Security and Non-Superuser Role

Revision ID: 016b
Revises: 016a
Create Date: 2026-11-26

"""
from typing import Sequence, Union
from alembic import op
from sqlalchemy import text

revision: str = "016b"
down_revision: Union[str, None] = "016a"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# All 62 tenant-scoped tables (explicitly including singular `student_attendance`;
# excluding global `plan_definitions` and `alembic_version`).
TENANT_SCOPED_TABLES = [
    "institutions",
    "announcements",
    "feature_entitlements",
    "biometric_policies",
    "system_audit_logs",
    "departments",
    "users",
    "subjects",
    "classes",
    "rooms",
    "academic_years",
    "semesters",
    "calendar_days",
    "timetable_slots",
    "timetable_submissions",
    "leave_requests",
    "alter_assignments",
    "policy_enforcement_audit",
    "leave_policies",
    "teacher_leave_balances",
    "leave_balance_transactions",
    "teacher_credits",
    "credit_transactions",
    "notifications",
    "push_subscriptions",
    "audit_logs",
    "system_settings",
    "substitution_preferences",
    "operational_staff",
    "staff_leave_requests",
    "staff_credits",
    "staff_credit_transactions",
    "campus_geofences",
    "staff_attendance_records",
    "campus_blocks",
    "campus_floors",
    "campus_areas",
    "duty_break_periods",
    "campus_duties",
    "duty_assignments",
    "duty_assignment_runs",
    "students",
    "attendance_sessions",
    "student_attendance",
    "attendance_correction_audits",
    "student_enrollments",
    "class_roll_rules",
    "class_roll_exceptions",
    "academic_intelligence_events",
    "announcement_targets",
    "announcement_attachments",
    "announcement_reads",
    "announcement_acknowledgements",
    "announcement_messages",
    "message_reactions",
    "message_mentions",
    "period_configs",
    "business_rules",
    "business_rule_history",
    "import_batches",
    "import_batch_rows",
    "import_saved_mappings",
]

assert len(TENANT_SCOPED_TABLES) == 62
assert len(set(TENANT_SCOPED_TABLES)) == 62
assert "plan_definitions" not in TENANT_SCOPED_TABLES
assert "alembic_version" not in TENANT_SCOPED_TABLES
assert "student_attendance" in TENANT_SCOPED_TABLES


def upgrade() -> None:
    conn = op.get_bind()

    # 1. Provision non-superuser runtime role `faflow_app`
    conn.execute(text("""
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'faflow_app') THEN
                CREATE ROLE faflow_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
            ELSE
                ALTER ROLE faflow_app WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
            END IF;
        END $$;
    """))
    conn.execute(text("GRANT USAGE ON SCHEMA public TO faflow_app;"))
    conn.execute(text("GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO faflow_app;"))
    conn.execute(text("GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO faflow_app;"))
    conn.execute(text("ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO faflow_app;"))
    conn.execute(text("ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT USAGE, SELECT ON SEQUENCES TO faflow_app;"))

    # 2. Enable and FORCE Row-Level Security across all 62 tenant-scoped tables
    for tbl in TENANT_SCOPED_TABLES:
        conn.execute(text(f"ALTER TABLE {tbl} ENABLE ROW LEVEL SECURITY;"))
        conn.execute(text(f"ALTER TABLE {tbl} FORCE ROW LEVEL SECURITY;"))
        conn.execute(text(f"DROP POLICY IF EXISTS tenant_isolation_policy ON {tbl};"))

        if tbl == "institutions":
            conn.execute(text("""
                CREATE POLICY tenant_isolation_policy ON institutions
                    FOR ALL
                    USING (
                        tenant_id = NULLIF(current_setting('governence.tenant_id', true), '')::uuid
                        OR UPPER(COALESCE(current_setting('governence.active_role', true), '')) = 'SYSTEM_ADMIN'
                    )
                    WITH CHECK (
                        tenant_id = NULLIF(current_setting('governence.tenant_id', true), '')::uuid
                        OR UPPER(COALESCE(current_setting('governence.active_role', true), '')) = 'SYSTEM_ADMIN'
                    );
            """))
        else:
            conn.execute(text(f"""
                CREATE POLICY tenant_isolation_policy ON {tbl}
                    FOR ALL
                    USING (tenant_id = NULLIF(current_setting('governence.tenant_id', true), '')::uuid)
                    WITH CHECK (tenant_id = NULLIF(current_setting('governence.tenant_id', true), '')::uuid);
            """))

    # 3. Restrictive departmental isolation policy on `students` (integer department_id)
    conn.execute(text("DROP POLICY IF EXISTS student_department_isolation ON students;"))
    conn.execute(text("""
        CREATE POLICY student_department_isolation ON students
            AS RESTRICTIVE
            FOR SELECT
            USING (
                UPPER(COALESCE(current_setting('governence.active_role', true), '')) IN (
                    'SYSTEM_ADMIN', 'ADMIN', 'PRINCIPAL', 'CONTROLLER_OF_EXAMS', 'GOVERNANCE'
                )
                OR (
                    COALESCE(current_setting('governence.active_role', true), '') = ''
                    AND COALESCE(current_setting('governence.active_department_id', true), '') = ''
                )
                OR (
                    CASE
                        WHEN COALESCE(current_setting('governence.active_department_id', true), '') ~ '^[0-9]+$'
                        THEN department_id = current_setting('governence.active_department_id', true)::integer
                        ELSE false
                    END
                )
            );
    """))


def downgrade() -> None:
    conn = op.get_bind()

    conn.execute(text("DROP POLICY IF EXISTS student_department_isolation ON students;"))
    for tbl in reversed(TENANT_SCOPED_TABLES):
        conn.execute(text(f"DROP POLICY IF EXISTS tenant_isolation_policy ON {tbl};"))
        conn.execute(text(f"ALTER TABLE {tbl} NO FORCE ROW LEVEL SECURITY;"))
        conn.execute(text(f"ALTER TABLE {tbl} DISABLE ROW LEVEL SECURITY;"))
