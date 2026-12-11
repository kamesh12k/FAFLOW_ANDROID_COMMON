"""Add RBAC and Audit

Revision ID: 002
Revises: 001
Create Date: 2026-11-26

"""
from typing import Sequence, Union
from alembic import op
from sqlalchemy import text

revision: str = "002"
down_revision: Union[str, None] = "001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

SQL_002 = """
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'admin_level') THEN
        CREATE TYPE admin_level AS ENUM ('super_admin', 'secondary_admin');
    END IF;
END $$;

ALTER TABLE users ALTER COLUMN email DROP NOT NULL;

ALTER TABLE users ADD COLUMN IF NOT EXISTS username VARCHAR(50);
CREATE UNIQUE INDEX IF NOT EXISTS ix_users_username ON users(username);

ALTER TABLE users ADD COLUMN IF NOT EXISTS admin_level admin_level;
ALTER TABLE users ADD COLUMN IF NOT EXISTS must_change_credentials BOOLEAN NOT NULL DEFAULT false;
ALTER TABLE users ADD COLUMN IF NOT EXISTS is_active BOOLEAN NOT NULL DEFAULT true;
ALTER TABLE users ADD COLUMN IF NOT EXISTS created_by_admin_id INTEGER REFERENCES users(id) ON DELETE SET NULL;

CREATE INDEX IF NOT EXISTS idx_users_admin_level ON users(admin_level);

UPDATE users SET admin_level = 'super_admin' WHERE role = 'admin' AND admin_level IS NULL;

ALTER TABLE users DROP CONSTRAINT IF EXISTS chk_user_identity;
ALTER TABLE users ADD CONSTRAINT chk_user_identity CHECK (
    (role = 'teacher' AND email IS NOT NULL) OR
    (role = 'admin' AND username IS NOT NULL)
);

ALTER TABLE users DROP CONSTRAINT IF EXISTS chk_admin_level;
ALTER TABLE users ADD CONSTRAINT chk_admin_level CHECK (
    (role = 'admin' AND admin_level IS NOT NULL) OR
    (role = 'teacher' AND admin_level IS NULL)
);

CREATE TABLE IF NOT EXISTS audit_logs (
    id              SERIAL PRIMARY KEY,
    actor_user_id   INTEGER REFERENCES users(id) ON DELETE SET NULL,
    action          VARCHAR(100) NOT NULL,
    target_type     VARCHAR(50),
    target_id       INTEGER,
    details         JSONB,
    created_at      TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_audit_logs_id ON audit_logs(id);
CREATE INDEX IF NOT EXISTS idx_audit_logs_actor ON audit_logs(actor_user_id);
CREATE INDEX IF NOT EXISTS idx_audit_logs_action ON audit_logs(action);

CREATE TABLE IF NOT EXISTS system_settings (
    key             VARCHAR(100) PRIMARY KEY,
    value           TEXT NOT NULL,
    updated_at      TIMESTAMPTZ DEFAULT now()
);
INSERT INTO system_settings (key, value) VALUES
    ('app_name', 'FAFLOW'),
    ('push_notifications_enabled', 'true'),
    ('max_secondary_admins', '3')
ON CONFLICT (key) DO NOTHING;
"""


def upgrade() -> None:
    op.get_bind().execute(text(SQL_002))


def downgrade() -> None:
    op.get_bind().execute(text("""
        DROP TABLE IF EXISTS system_settings CASCADE;
        DROP TABLE IF EXISTS audit_logs CASCADE;
    """))
