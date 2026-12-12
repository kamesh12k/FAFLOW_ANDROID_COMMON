"""Multi-Department Support

Revision ID: 006
Revises: 005
Create Date: 2026-11-26

"""
from typing import Sequence, Union
from alembic import op
from sqlalchemy import text

revision: str = "006"
down_revision: Union[str, None] = "005"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

SQL_006 = """
ALTER TABLE users ADD COLUMN IF NOT EXISTS department_id INTEGER REFERENCES departments(id) ON DELETE RESTRICT;

INSERT INTO departments (name)
SELECT DISTINCT department
FROM users
WHERE department IS NOT NULL AND department NOT IN (SELECT name FROM departments)
ON CONFLICT (name) DO NOTHING;

UPDATE users u
SET department_id = d.id
FROM departments d
WHERE u.department = d.name AND u.department_id IS NULL;

UPDATE users
SET role = 'system_admin', admin_level = NULL, department = NULL, department_id = NULL
WHERE role = 'admin' AND admin_level = 'super_admin';

INSERT INTO users (name, username, password_hash, role, admin_level, department_id, must_change_credentials, is_active)
SELECT
    d.name || ' Admin' AS name,
    lower(replace(d.name, ' ', '_')) || '_admin' AS username,
    '$2b$12$oypj/qdkLe3Ujas2K8KKSeJ2aoTeAuFQoiHz4cQVVpPKeuAn4hmFe' AS password_hash,
    'admin' AS role,
    'super_admin' AS admin_level,
    d.id AS department_id,
    true AS must_change_credentials,
    true AS is_active
FROM departments d
WHERE d.id NOT IN (SELECT DISTINCT department_id FROM users WHERE role = 'admin' AND department_id IS NOT NULL)
ON CONFLICT (username) DO NOTHING;

ALTER TABLE subjects DROP CONSTRAINT IF EXISTS subjects_code_key;
ALTER TABLE subjects DROP CONSTRAINT IF EXISTS uq_subject_dept_code;
ALTER TABLE subjects ADD CONSTRAINT uq_subject_dept_code UNIQUE (department_id, code);

ALTER TABLE classes DROP CONSTRAINT IF EXISTS uq_class_name_section;
ALTER TABLE classes ADD CONSTRAINT uq_class_name_section UNIQUE (department_id, name, section);

ALTER TABLE system_settings DROP CONSTRAINT IF EXISTS system_settings_pkey;
ALTER TABLE system_settings ADD COLUMN IF NOT EXISTS id SERIAL PRIMARY KEY;
ALTER TABLE system_settings ADD COLUMN IF NOT EXISTS department_id INTEGER REFERENCES departments(id) ON DELETE CASCADE;
CREATE INDEX IF NOT EXISTS ix_system_settings_id ON system_settings(id);

ALTER TABLE system_settings DROP CONSTRAINT IF EXISTS uq_system_settings_key_dept;
DROP INDEX IF EXISTS uq_system_settings_key_dept;
ALTER TABLE system_settings ADD CONSTRAINT uq_system_settings_key_dept UNIQUE (key, department_id);

DROP INDEX IF EXISTS uq_system_settings_key_global;
CREATE UNIQUE INDEX uq_system_settings_key_global ON system_settings (key) WHERE department_id IS NULL;

ALTER TABLE audit_logs ADD COLUMN IF NOT EXISTS department_id INTEGER REFERENCES departments(id) ON DELETE SET NULL;

ALTER TABLE users DROP CONSTRAINT IF EXISTS chk_user_identity;
ALTER TABLE users DROP CONSTRAINT IF EXISTS chk_admin_level;
ALTER TABLE users DROP CONSTRAINT IF EXISTS chk_user_department;

ALTER TABLE users ADD CONSTRAINT chk_user_identity CHECK (
    (role = 'teacher' AND email IS NOT NULL) OR
    (role IN ('admin', 'system_admin', 'principal') AND username IS NOT NULL)
);

ALTER TABLE users ADD CONSTRAINT chk_admin_level CHECK (
    (role = 'admin' AND admin_level IS NOT NULL) OR
    (role IN ('teacher', 'system_admin', 'principal') AND admin_level IS NULL)
);

ALTER TABLE users ADD CONSTRAINT chk_user_department CHECK (
    (role IN ('system_admin', 'principal') AND department_id IS NULL) OR
    (role IN ('admin', 'teacher') AND department_id IS NOT NULL)
);
"""


def upgrade() -> None:
    conn = op.get_bind()
    with op.get_context().autocommit_block():
        conn.execute(text("ALTER TYPE user_role ADD VALUE IF NOT EXISTS 'system_admin'"))
        conn.execute(text("ALTER TYPE user_role ADD VALUE IF NOT EXISTS 'principal'"))
        has_legacy = conn.execute(text("SELECT 1 FROM pg_type WHERE typname = 'role'")).scalar()
        if has_legacy:
            conn.execute(text("ALTER TYPE role ADD VALUE IF NOT EXISTS 'system_admin'"))
            conn.execute(text("ALTER TYPE role ADD VALUE IF NOT EXISTS 'principal'"))

    conn.execute(text(SQL_006))


def downgrade() -> None:
    pass
