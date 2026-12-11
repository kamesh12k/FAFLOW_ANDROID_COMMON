"""Add narrow SECURITY DEFINER auth tenant lookup and SYSTEM_ADMIN control-plane RLS parity

Revision ID: 016c
Revises: 016b
Create Date: 2026-11-27

"""
from typing import Sequence, Union
from alembic import op
from sqlalchemy import text

revision: str = "016c"
down_revision: Union[str, None] = "016b"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_CONTROL_PLANE_CHILD_TABLES = (
    "biometric_policies",
    "feature_entitlements",
    "system_audit_logs",
)


def upgrade() -> None:
    conn = op.get_bind()

    # 1. Narrow SECURITY DEFINER lookup returning ONLY tenant UUID for login / duplicate-email checks
    #    while preserving FORCE ROW LEVEL SECURITY on public.users.
    conn.execute(text("""
        CREATE OR REPLACE FUNCTION public.resolve_auth_tenant(p_identifier TEXT)
        RETURNS UUID
        LANGUAGE sql
        STABLE
        SECURITY DEFINER
        SET search_path = public, pg_temp
        AS $$
            SELECT tenant_id
            FROM public.users
            WHERE p_identifier IS NOT NULL
              AND btrim(p_identifier) <> ''
              AND (
                  lower(username) = lower(btrim(p_identifier))
                  OR lower(email) = lower(btrim(p_identifier))
              )
            LIMIT 1;
        $$;
    """))
    conn.execute(text("REVOKE ALL ON FUNCTION public.resolve_auth_tenant(TEXT) FROM PUBLIC;"))
    conn.execute(text("GRANT EXECUTE ON FUNCTION public.resolve_auth_tenant(TEXT) TO faflow_app;"))

    # 2. Align control-plane child tables with `institutions` (016b) so SYSTEM_ADMIN
    #    can seed and manage cross-tenant institution policies, entitlements, and audit logs.
    for tbl in _CONTROL_PLANE_CHILD_TABLES:
        conn.execute(text(f"DROP POLICY IF EXISTS tenant_isolation_policy ON {tbl};"))
        conn.execute(text(f"""
            CREATE POLICY tenant_isolation_policy ON {tbl}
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


def downgrade() -> None:
    conn = op.get_bind()

    for tbl in reversed(_CONTROL_PLANE_CHILD_TABLES):
        conn.execute(text(f"DROP POLICY IF EXISTS tenant_isolation_policy ON {tbl};"))
        conn.execute(text(f"""
            CREATE POLICY tenant_isolation_policy ON {tbl}
                FOR ALL
                USING (tenant_id = NULLIF(current_setting('governence.tenant_id', true), '')::uuid)
                WITH CHECK (tenant_id = NULLIF(current_setting('governence.tenant_id', true), '')::uuid);
        """))

    conn.execute(text("DROP FUNCTION IF EXISTS public.resolve_auth_tenant(TEXT);"))
