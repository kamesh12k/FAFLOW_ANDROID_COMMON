"""Flexible Operations Mode, Geofencing, Staff Attendance & Governance Control Plane

Revision ID: 009
Revises: 008
Create Date: 2026-11-26

"""
from typing import Sequence, Union
from alembic import op
from sqlalchemy import text

revision: str = "009"
down_revision: Union[str, None] = "008"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

SQL_009 = """
-- Dir A 009: Flexible campus operations mode
ALTER TABLE leave_requests ADD COLUMN IF NOT EXISTS proposed_substitute_id INTEGER REFERENCES users(id) ON DELETE SET NULL;
CREATE INDEX IF NOT EXISTS ix_leave_requests_proposed_substitute_id ON leave_requests(proposed_substitute_id);

-- Extended user columns & constraints (matching models/user.py pre-016a)
ALTER TABLE users ADD COLUMN IF NOT EXISTS policy_version_accepted VARCHAR(20);
ALTER TABLE users ADD COLUMN IF NOT EXISTS policy_accepted_at TIMESTAMPTZ;
ALTER TABLE users ADD COLUMN IF NOT EXISTS onboarding_completed BOOLEAN DEFAULT false;
ALTER TABLE users ADD COLUMN IF NOT EXISTS has_face_enrolled BOOLEAN NOT NULL DEFAULT false;
ALTER TABLE users ADD COLUMN IF NOT EXISTS face_enrolled_at TIMESTAMPTZ;

ALTER TABLE users DROP CONSTRAINT IF EXISTS chk_user_department_role;
ALTER TABLE users DROP CONSTRAINT IF EXISTS chk_user_identity;
ALTER TABLE users DROP CONSTRAINT IF EXISTS chk_admin_level;

ALTER TABLE users ADD CONSTRAINT chk_user_identity CHECK (
    (role = 'teacher' AND email IS NOT NULL) OR
    (role IN ('admin', 'system_admin', 'principal', 'manager', 'lab_staff', 'non_teaching_staff', 'governance') AND username IS NOT NULL)
);

ALTER TABLE users ADD CONSTRAINT chk_admin_level CHECK (
    (role = 'admin' AND admin_level IS NOT NULL) OR
    (role IN ('teacher', 'system_admin', 'principal', 'manager', 'lab_staff', 'non_teaching_staff', 'governance') AND admin_level IS NULL)
);

ALTER TABLE users ADD CONSTRAINT chk_user_department_role CHECK (
    (role IN ('admin', 'teacher') AND department_id IS NOT NULL) OR
    (role IN ('manager', 'lab_staff', 'non_teaching_staff')) OR
    (role IN ('system_admin', 'principal', 'governance') AND department_id IS NULL)
);

-- Campus Geofences
CREATE TABLE IF NOT EXISTS campus_geofences (
    id                  SERIAL PRIMARY KEY,
    name                VARCHAR(100) NOT NULL,
    description         VARCHAR(255),
    type                VARCHAR(20) NOT NULL DEFAULT 'circle',
    center_latitude     DOUBLE PRECISION NOT NULL,
    center_longitude    DOUBLE PRECISION NOT NULL,
    radius_meters       DOUBLE PRECISION DEFAULT 150.0,
    geometry            JSONB NOT NULL,
    tolerance_meters    DOUBLE PRECISION NOT NULL DEFAULT 15.0,
    area_sq_meters      DOUBLE PRECISION,
    perimeter_meters    DOUBLE PRECISION,
    is_active           BOOLEAN NOT NULL DEFAULT true,
    created_by          INTEGER REFERENCES users(id) ON DELETE SET NULL,
    updated_by          INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at          TIMESTAMPTZ DEFAULT now(),
    updated_at          TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_campus_geofences_id ON campus_geofences(id);
CREATE UNIQUE INDEX IF NOT EXISTS ix_campus_geofences_name ON campus_geofences(name);
CREATE INDEX IF NOT EXISTS ix_campus_geofences_is_active ON campus_geofences(is_active);

-- Staff Attendance Records
CREATE TABLE IF NOT EXISTS staff_attendance_records (
    id                      SERIAL PRIMARY KEY,
    user_id                 INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    attendance_date         DATE NOT NULL,
    check_in_time           TIMESTAMPTZ,
    check_out_time          TIMESTAMPTZ,
    status                  VARCHAR(20) NOT NULL DEFAULT 'PRESENT',
    check_in_latitude       DOUBLE PRECISION,
    check_in_longitude      DOUBLE PRECISION,
    check_in_accuracy       DOUBLE PRECISION,
    check_in_geofence_id    INTEGER REFERENCES campus_geofences(id) ON DELETE SET NULL,
    check_out_latitude      DOUBLE PRECISION,
    check_out_longitude     DOUBLE PRECISION,
    check_out_accuracy      DOUBLE PRECISION,
    check_out_geofence_id   INTEGER REFERENCES campus_geofences(id) ON DELETE SET NULL,
    face_similarity_score   DOUBLE PRECISION,
    liveness_verified       BOOLEAN NOT NULL DEFAULT false,
    verification_method     VARCHAR(50) NOT NULL DEFAULT 'FACE_ON_DEVICE',
    idempotency_key         VARCHAR(64),
    device_reference        VARCHAR(100),
    sync_source             VARCHAR(20) NOT NULL DEFAULT 'DIRECT',
    working_hours           VARCHAR(50),
    created_at              TIMESTAMPTZ DEFAULT now(),
    updated_at              TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_staff_attendance_records_id ON staff_attendance_records(id);
CREATE INDEX IF NOT EXISTS ix_staff_attendance_records_user_id ON staff_attendance_records(user_id);
CREATE INDEX IF NOT EXISTS ix_staff_attendance_records_attendance_date ON staff_attendance_records(attendance_date);
CREATE UNIQUE INDEX IF NOT EXISTS ix_staff_attendance_records_idempotency_key ON staff_attendance_records(idempotency_key);

-- Governance Control Plane enums & tables
DO $$ BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'plan_tier') THEN
        CREATE TYPE plan_tier AS ENUM ('free', 'basic', 'pro', 'enterprise', 'custom');
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'institution_status') THEN
        CREATE TYPE institution_status AS ENUM ('active', 'suspended', 'trial', 'deactivated');
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'feature_key') THEN
        CREATE TYPE feature_key AS ENUM (
            'ATTENDANCE', 'GEOFENCING', 'FACE_DETECTION', 'FACE_ENROLLMENT',
            'FACE_UPDATE', 'BIOMETRIC_ATTENDANCE', 'LIVENESS', 'OFFLINE_SYNC',
            'SUPERVISOR_DASHBOARD', 'REPORTS', 'ADVANCED_ANALYTICS', 'API_ACCESS',
            'MULTI_CAMPUS', 'ADVANCED_GEOFENCING'
        );
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'feature_status') THEN
        CREATE TYPE feature_status AS ENUM ('ENABLED', 'DISABLED', 'LOCKED', 'TRIAL', 'EXPIRED');
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'system_audit_action') THEN
        CREATE TYPE system_audit_action AS ENUM (
            'SYSTEM_GEOFENCE_CREATED', 'SYSTEM_GEOFENCE_UPDATED', 'SYSTEM_GEOFENCE_DELETED',
            'SYSTEM_GEOFENCE_ENABLED', 'SYSTEM_GEOFENCE_DISABLED', 'FACE_ENROLLMENT_ENABLED',
            'FACE_ENROLLMENT_DISABLED', 'FACE_UPDATE_ENABLED', 'FACE_UPDATE_DISABLED',
            'FACE_REENROLLMENT_ENABLED', 'FACE_REENROLLMENT_DISABLED', 'FEATURE_ENABLED',
            'FEATURE_DISABLED', 'FEATURE_LOCKED', 'FEATURE_UNLOCKED', 'PLAN_ASSIGNED',
            'PLAN_CHANGED', 'INSTITUTION_CREATED', 'INSTITUTION_UPDATED',
            'INSTITUTION_ACTIVATED', 'INSTITUTION_SUSPENDED'
        );
    END IF;
END $$;

CREATE TABLE IF NOT EXISTS institutions (
    id                  SERIAL PRIMARY KEY,
    name                VARCHAR(200) NOT NULL UNIQUE,
    short_code          VARCHAR(20) NOT NULL UNIQUE,
    contact_email       VARCHAR(150),
    contact_phone       VARCHAR(30),
    status              institution_status NOT NULL DEFAULT 'active',
    plan                plan_tier NOT NULL DEFAULT 'basic',
    plan_assigned_at    TIMESTAMPTZ,
    plan_expires_at     TIMESTAMPTZ,
    created_at          TIMESTAMPTZ DEFAULT now(),
    updated_at          TIMESTAMPTZ DEFAULT now(),
    created_by_id       INTEGER REFERENCES users(id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_institutions_id ON institutions(id);

CREATE TABLE IF NOT EXISTS plan_definitions (
    id                  SERIAL PRIMARY KEY,
    plan_tier           plan_tier NOT NULL UNIQUE,
    display_name        VARCHAR(100) NOT NULL,
    description         TEXT,
    included_features   TEXT,
    created_at          TIMESTAMPTZ DEFAULT now(),
    updated_at          TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_plan_definitions_id ON plan_definitions(id);

CREATE TABLE IF NOT EXISTS feature_entitlements (
    id              SERIAL PRIMARY KEY,
    institution_id  INTEGER NOT NULL REFERENCES institutions(id) ON DELETE CASCADE,
    feature_key     feature_key NOT NULL,
    status          feature_status NOT NULL DEFAULT 'ENABLED',
    display_name    VARCHAR(100),
    description     TEXT,
    activation_date TIMESTAMPTZ,
    expiry_date     TIMESTAMPTZ,
    locked_by_id    INTEGER REFERENCES users(id) ON DELETE SET NULL,
    updated_at      TIMESTAMPTZ DEFAULT now(),
    CONSTRAINT uq_institution_feature UNIQUE (institution_id, feature_key)
);
CREATE INDEX IF NOT EXISTS ix_feature_entitlements_id ON feature_entitlements(id);
CREATE INDEX IF NOT EXISTS ix_feature_entitlements_institution_id ON feature_entitlements(institution_id);

CREATE TABLE IF NOT EXISTS biometric_policies (
    id                                      SERIAL PRIMARY KEY,
    institution_id                          INTEGER NOT NULL REFERENCES institutions(id) ON DELETE CASCADE,
    allow_face_enrollment                   BOOLEAN NOT NULL DEFAULT true,
    allow_face_enrollment_update            BOOLEAN NOT NULL DEFAULT true,
    allow_face_reenrollment                 BOOLEAN NOT NULL DEFAULT false,
    require_admin_approval_for_enrollment   BOOLEAN NOT NULL DEFAULT false,
    require_admin_approval_for_update       BOOLEAN NOT NULL DEFAULT false,
    updated_at                              TIMESTAMPTZ DEFAULT now(),
    updated_by_id                           INTEGER REFERENCES users(id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_biometric_policies_id ON biometric_policies(id);
CREATE UNIQUE INDEX IF NOT EXISTS ix_biometric_policies_institution_id ON biometric_policies(institution_id);

CREATE TABLE IF NOT EXISTS system_audit_logs (
    id                  SERIAL PRIMARY KEY,
    event_id            VARCHAR(36) NOT NULL,
    timestamp           TIMESTAMPTZ NOT NULL DEFAULT now(),
    system_admin_id     INTEGER REFERENCES users(id) ON DELETE SET NULL,
    institution_id      INTEGER REFERENCES institutions(id) ON DELETE SET NULL,
    action              system_audit_action NOT NULL,
    affected_resource   VARCHAR(200),
    old_value           TEXT,
    new_value           TEXT,
    request_id          VARCHAR(36),
    ip_address          VARCHAR(50),
    notes               TEXT
);
CREATE INDEX IF NOT EXISTS ix_system_audit_logs_id ON system_audit_logs(id);
CREATE UNIQUE INDEX IF NOT EXISTS ix_system_audit_logs_event_id ON system_audit_logs(event_id);
CREATE INDEX IF NOT EXISTS ix_system_audit_logs_timestamp ON system_audit_logs(timestamp);
CREATE INDEX IF NOT EXISTS ix_system_audit_logs_system_admin_id ON system_audit_logs(system_admin_id);
CREATE INDEX IF NOT EXISTS ix_system_audit_logs_institution_id ON system_audit_logs(institution_id);
"""


def upgrade() -> None:
    conn = op.get_bind()
    with op.get_context().autocommit_block():
        conn.execute(text("ALTER TYPE user_role ADD VALUE IF NOT EXISTS 'governance'"))
        has_legacy = conn.execute(text("SELECT 1 FROM pg_type WHERE typname = 'role'")).scalar()
        if has_legacy:
            conn.execute(text("ALTER TYPE role ADD VALUE IF NOT EXISTS 'governance'"))

    conn.execute(text(SQL_009))


def downgrade() -> None:
    op.get_bind().execute(text("""
        DROP TABLE IF EXISTS system_audit_logs CASCADE;
        DROP TABLE IF EXISTS biometric_policies CASCADE;
        DROP TABLE IF EXISTS feature_entitlements CASCADE;
        DROP TABLE IF EXISTS plan_definitions CASCADE;
        DROP TABLE IF EXISTS institutions CASCADE;
        DROP TABLE IF EXISTS staff_attendance_records CASCADE;
        DROP TABLE IF EXISTS campus_geofences CASCADE;
        DROP TYPE IF EXISTS system_audit_action;
        DROP TYPE IF EXISTS feature_status;
        DROP TYPE IF EXISTS feature_key;
        DROP TYPE IF EXISTS institution_status;
        DROP TYPE IF EXISTS plan_tier;
    """))
