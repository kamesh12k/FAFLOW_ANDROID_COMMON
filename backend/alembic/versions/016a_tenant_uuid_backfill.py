"""Tenant UUID Backfill, Composite Rule PKs & Extended Role Constraints

Revision ID: 016a
Revises: 015
Create Date: 2026-11-26

"""
from typing import Sequence, Union
from alembic import op
from sqlalchemy import text

revision: str = "016a"
down_revision: Union[str, None] = "015"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

DEFAULT_TENANT_UUID = "00000000-0000-4000-8000-000000000001"

# 3 tables with institution_id FK to institutions (backfill tenant_id from institutions)
INSTITUTION_FK_TABLES = [
    "feature_entitlements",
    "biometric_policies",
    "system_audit_logs",
]

# Remaining 57 tenant-scoped ERP tables (all 62 minus institutions, announcements, and the 3 above)
STANDARD_TENANT_TABLES = [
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

assert len(INSTITUTION_FK_TABLES) + len(STANDARD_TENANT_TABLES) == 60
assert len(set(INSTITUTION_FK_TABLES) | set(STANDARD_TENANT_TABLES)) == 60
assert "plan_definitions" not in INSTITUTION_FK_TABLES and "plan_definitions" not in STANDARD_TENANT_TABLES
assert "student_attendance" in STANDARD_TENANT_TABLES

NEW_ROLES = (
    "student",
    "parent",
    "controller_of_exams",
    "finance_officer",
    "hod",
    "dean",
)


def upgrade() -> None:
    conn = op.get_bind()

    # 1. Extend user_role (and legacy role if present) in autocommit_block
    with op.get_context().autocommit_block():
        has_legacy = conn.execute(text("SELECT 1 FROM pg_type WHERE typname = 'role'")).scalar()
        for role_val in NEW_ROLES:
            conn.execute(text(f"ALTER TYPE user_role ADD VALUE IF NOT EXISTS '{role_val}'"))
            if has_legacy:
                conn.execute(text(f"ALTER TYPE role ADD VALUE IF NOT EXISTS '{role_val}'"))

    # 2. UUID bridge on institutions
    conn.execute(text("ALTER TABLE institutions ADD COLUMN IF NOT EXISTS tenant_id UUID;"))
    conn.execute(text(f"""
        UPDATE institutions
        SET tenant_id = '{DEFAULT_TENANT_UUID}'::uuid
        WHERE id = (SELECT id FROM institutions ORDER BY id ASC LIMIT 1)
          AND tenant_id IS NULL
          AND NOT EXISTS (
              SELECT 1 FROM institutions WHERE tenant_id = '{DEFAULT_TENANT_UUID}'::uuid
          );
    """))
    conn.execute(text("""
        UPDATE institutions
        SET tenant_id = gen_random_uuid()
        WHERE tenant_id IS NULL;
    """))
    conn.execute(text("ALTER TABLE institutions ALTER COLUMN tenant_id SET NOT NULL;"))
    conn.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS ix_institutions_tenant_id ON institutions(tenant_id);"))

    # 3. Convert announcements.tenant_id (VARCHAR(50) -> UUID NOT NULL)
    ann_type = conn.execute(text("""
        SELECT data_type
        FROM information_schema.columns
        WHERE table_schema = 'public'
          AND table_name = 'announcements'
          AND column_name = 'tenant_id'
    """)).scalar()

    if ann_type and ann_type.lower() != "uuid":
        conn.execute(text("ALTER TABLE announcements ADD COLUMN IF NOT EXISTS tenant_uuid UUID;"))
        conn.execute(text(f"""
            UPDATE announcements
            SET tenant_uuid = CASE
                WHEN tenant_id ~* '^[0-9a-f]{{8}}-[0-9a-f]{{4}}-[0-9a-f]{{4}}-[0-9a-f]{{4}}-[0-9a-f]{{12}}$'
                THEN tenant_id::uuid
                ELSE '{DEFAULT_TENANT_UUID}'::uuid
            END
            WHERE tenant_uuid IS NULL;
        """))
        conn.execute(text("DROP INDEX IF EXISTS idx_announcements_feed;"))
        conn.execute(text("DROP INDEX IF EXISTS idx_announcements_tenant_status;"))
        conn.execute(text("DROP INDEX IF EXISTS ix_announcements_tenant_id;"))
        conn.execute(text("ALTER TABLE announcements DROP COLUMN tenant_id;"))
        conn.execute(text("ALTER TABLE announcements RENAME COLUMN tenant_uuid TO tenant_id;"))

    conn.execute(text("ALTER TABLE announcements ALTER COLUMN tenant_id SET NOT NULL;"))
    conn.execute(text(f"ALTER TABLE announcements ALTER COLUMN tenant_id SET DEFAULT '{DEFAULT_TENANT_UUID}'::uuid;"))
    conn.execute(text("CREATE INDEX IF NOT EXISTS ix_announcements_tenant_id ON announcements(tenant_id);"))
    conn.execute(text("CREATE INDEX IF NOT EXISTS idx_announcements_feed ON announcements(tenant_id, status, published_at);"))
    conn.execute(text("CREATE INDEX IF NOT EXISTS idx_announcements_tenant_status ON announcements(tenant_id, status, published_at);"))

    # 4a. Backfill 3 governance_control tables with institution_id FK
    for tbl in INSTITUTION_FK_TABLES:
        conn.execute(text(f"ALTER TABLE {tbl} ADD COLUMN IF NOT EXISTS tenant_id UUID;"))
        conn.execute(text(f"""
            UPDATE {tbl} t
            SET tenant_id = COALESCE(
                (SELECT i.tenant_id FROM institutions i WHERE i.id = t.institution_id),
                '{DEFAULT_TENANT_UUID}'::uuid
            )
            WHERE t.tenant_id IS NULL;
        """))
        conn.execute(text(f"ALTER TABLE {tbl} ALTER COLUMN tenant_id SET NOT NULL;"))
        conn.execute(text(f"ALTER TABLE {tbl} ALTER COLUMN tenant_id SET DEFAULT '{DEFAULT_TENANT_UUID}'::uuid;"))
        conn.execute(text(f"CREATE INDEX IF NOT EXISTS ix_{tbl}_tenant_id ON {tbl}(tenant_id);"))
        conn.execute(text(f"CREATE INDEX IF NOT EXISTS idx_{tbl}_tenant_id ON {tbl}(tenant_id);"))

    # 4b. Backfill remaining 57 tenant-scoped tables
    for tbl in STANDARD_TENANT_TABLES:
        conn.execute(text(f"ALTER TABLE {tbl} ADD COLUMN IF NOT EXISTS tenant_id UUID;"))
        conn.execute(text(f"""
            UPDATE {tbl}
            SET tenant_id = '{DEFAULT_TENANT_UUID}'::uuid
            WHERE tenant_id IS NULL;
        """))
        conn.execute(text(f"ALTER TABLE {tbl} ALTER COLUMN tenant_id SET NOT NULL;"))
        conn.execute(text(f"ALTER TABLE {tbl} ALTER COLUMN tenant_id SET DEFAULT '{DEFAULT_TENANT_UUID}'::uuid;"))
        conn.execute(text(f"CREATE INDEX IF NOT EXISTS ix_{tbl}_tenant_id ON {tbl}(tenant_id);"))
        conn.execute(text(f"CREATE INDEX IF NOT EXISTS idx_{tbl}_tenant_id ON {tbl}(tenant_id);"))

    # 5. Composite PKs and FKs on period_configs, business_rules, business_rule_history
    conn.execute(text("ALTER TABLE business_rule_history DROP CONSTRAINT IF EXISTS business_rule_history_rule_key_fkey;"))
    conn.execute(text("ALTER TABLE period_configs DROP CONSTRAINT IF EXISTS period_configs_pkey;"))
    conn.execute(text("ALTER TABLE period_configs ADD CONSTRAINT period_configs_pkey PRIMARY KEY (tenant_id, period_number);"))
    conn.execute(text("ALTER TABLE business_rules DROP CONSTRAINT IF EXISTS business_rules_pkey;"))
    conn.execute(text("ALTER TABLE business_rules ADD CONSTRAINT business_rules_pkey PRIMARY KEY (tenant_id, key);"))
    conn.execute(text("""
        ALTER TABLE business_rule_history
        ADD CONSTRAINT business_rule_history_rule_key_fkey
        FOREIGN KEY (tenant_id, rule_key)
        REFERENCES business_rules(tenant_id, key)
        ON DELETE CASCADE;
    """))

    # 6. Update users CHECK constraints for extended Role values
    conn.execute(text("ALTER TABLE users DROP CONSTRAINT IF EXISTS chk_user_identity;"))
    conn.execute(text("ALTER TABLE users DROP CONSTRAINT IF EXISTS chk_admin_level;"))
    conn.execute(text("ALTER TABLE users DROP CONSTRAINT IF EXISTS chk_user_department_role;"))

    conn.execute(text("""
        ALTER TABLE users ADD CONSTRAINT chk_user_identity CHECK (
            (role = 'teacher' AND email IS NOT NULL) OR
            (role IN ('admin', 'system_admin', 'principal', 'manager', 'lab_staff', 'non_teaching_staff', 'governance') AND username IS NOT NULL) OR
            (role IN ('student', 'parent', 'controller_of_exams', 'finance_officer', 'hod', 'dean') AND (email IS NOT NULL OR username IS NOT NULL))
        );
    """))
    conn.execute(text("""
        ALTER TABLE users ADD CONSTRAINT chk_admin_level CHECK (
            (role = 'admin' AND admin_level IS NOT NULL) OR
            (role IN ('teacher', 'system_admin', 'principal', 'manager', 'lab_staff', 'non_teaching_staff', 'governance', 'student', 'parent', 'controller_of_exams', 'finance_officer', 'hod', 'dean') AND admin_level IS NULL)
        );
    """))
    conn.execute(text("""
        ALTER TABLE users ADD CONSTRAINT chk_user_department_role CHECK (
            (role IN ('admin', 'teacher') AND department_id IS NOT NULL) OR
            (role IN ('manager', 'lab_staff', 'non_teaching_staff', 'student', 'parent', 'controller_of_exams', 'finance_officer', 'hod', 'dean')) OR
            (role IN ('system_admin', 'principal', 'governance') AND department_id IS NULL)
        );
    """))


def downgrade() -> None:
    conn = op.get_bind()

    # Restore pre-016a users CHECK constraints
    conn.execute(text("ALTER TABLE users DROP CONSTRAINT IF EXISTS chk_user_identity;"))
    conn.execute(text("ALTER TABLE users DROP CONSTRAINT IF EXISTS chk_admin_level;"))
    conn.execute(text("ALTER TABLE users DROP CONSTRAINT IF EXISTS chk_user_department_role;"))

    conn.execute(text("""
        ALTER TABLE users ADD CONSTRAINT chk_user_identity CHECK (
            (role = 'teacher' AND email IS NOT NULL) OR
            (role IN ('admin', 'system_admin', 'principal', 'manager', 'lab_staff', 'non_teaching_staff', 'governance') AND username IS NOT NULL)
        );
    """))
    conn.execute(text("""
        ALTER TABLE users ADD CONSTRAINT chk_admin_level CHECK (
            (role = 'admin' AND admin_level IS NOT NULL) OR
            (role IN ('teacher', 'system_admin', 'principal', 'manager', 'lab_staff', 'non_teaching_staff', 'governance') AND admin_level IS NULL)
        );
    """))
    conn.execute(text("""
        ALTER TABLE users ADD CONSTRAINT chk_user_department_role CHECK (
            (role IN ('admin', 'teacher') AND department_id IS NOT NULL) OR
            (role IN ('manager', 'lab_staff', 'non_teaching_staff')) OR
            (role IN ('system_admin', 'principal', 'governance') AND department_id IS NULL)
        );
    """))

    # Restore single-column PKs & FK on period_configs / business_rules / business_rule_history
    conn.execute(text("ALTER TABLE business_rule_history DROP CONSTRAINT IF EXISTS business_rule_history_rule_key_fkey;"))
    conn.execute(text("ALTER TABLE business_rules DROP CONSTRAINT IF EXISTS business_rules_pkey;"))
    conn.execute(text("ALTER TABLE business_rules ADD CONSTRAINT business_rules_pkey PRIMARY KEY (key);"))
    conn.execute(text("ALTER TABLE period_configs DROP CONSTRAINT IF EXISTS period_configs_pkey;"))
    conn.execute(text("ALTER TABLE period_configs ADD CONSTRAINT period_configs_pkey PRIMARY KEY (period_number);"))
    conn.execute(text("""
        ALTER TABLE business_rule_history
        ADD CONSTRAINT business_rule_history_rule_key_fkey
        FOREIGN KEY (rule_key) REFERENCES business_rules(key) ON DELETE CASCADE;
    """))

    # Drop tenant_id from 60 tables
    for tbl in reversed(STANDARD_TENANT_TABLES + INSTITUTION_FK_TABLES):
        conn.execute(text(f"DROP INDEX IF EXISTS idx_{tbl}_tenant_id;"))
        conn.execute(text(f"DROP INDEX IF EXISTS ix_{tbl}_tenant_id;"))
        conn.execute(text(f"ALTER TABLE {tbl} DROP COLUMN IF EXISTS tenant_id;"))

    # Convert announcements.tenant_id back to VARCHAR(50)
    conn.execute(text("DROP INDEX IF EXISTS idx_announcements_feed;"))
    conn.execute(text("DROP INDEX IF EXISTS idx_announcements_tenant_status;"))
    conn.execute(text("DROP INDEX IF EXISTS ix_announcements_tenant_id;"))
    conn.execute(text("ALTER TABLE announcements ADD COLUMN IF NOT EXISTS tenant_str VARCHAR(50);"))
    conn.execute(text(f"""
        UPDATE announcements
        SET tenant_str = CASE
            WHEN tenant_id = '{DEFAULT_TENANT_UUID}'::uuid THEN 'default'
            ELSE tenant_id::text
        END;
    """))
    conn.execute(text("ALTER TABLE announcements DROP COLUMN IF EXISTS tenant_id;"))
    conn.execute(text("ALTER TABLE announcements RENAME COLUMN tenant_str TO tenant_id;"))
    conn.execute(text("ALTER TABLE announcements ALTER COLUMN tenant_id SET NOT NULL;"))
    conn.execute(text("ALTER TABLE announcements ALTER COLUMN tenant_id SET DEFAULT 'default';"))
    conn.execute(text("CREATE INDEX IF NOT EXISTS ix_announcements_tenant_id ON announcements(tenant_id);"))
    conn.execute(text("CREATE INDEX IF NOT EXISTS idx_announcements_feed ON announcements(tenant_id, status, published_at);"))
    conn.execute(text("CREATE INDEX IF NOT EXISTS idx_announcements_tenant_status ON announcements(tenant_id, status, published_at);"))

    # Drop institutions.tenant_id
    conn.execute(text("DROP INDEX IF EXISTS ix_institutions_tenant_id;"))
    conn.execute(text("ALTER TABLE institutions DROP COLUMN IF EXISTS tenant_id;"))
