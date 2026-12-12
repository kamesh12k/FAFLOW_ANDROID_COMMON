"""Milestone M4-2 Verification Suite:
- Consolidated ORM 62+1 tenant_id invariants & composite PK/FK isolation
- Extended Role enum & User CHECK constraints (student, parent, COE, finance, HOD, dean)
- Announcement UUID schema compatibility
- database.py ContextVar / set_rls_context / get_db lifecycle & cleanup
- Startup DDL removal & retired run_migration.py checks
- Live PostgreSQL Forced RLS isolation tests (executed when FAFLOW_PG_TEST_URL is set)
"""
from __future__ import annotations

import os
import subprocess
import sys
import uuid
from datetime import date

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError, ProgrammingError
from sqlalchemy.orm import sessionmaker
from starlette.requests import Request

from app.core.security import hash_password
from app.database import (
    Base,
    DEFAULT_TENANT_STR,
    DEFAULT_TENANT_UUID,
    _apply_rls_gucs_on_begin,
    _extract_rls_context_from_request,
    get_current_tenant_uuid,
    get_db,
    set_rls_context,
)
from app.models.announcement import Announcement
from app.models.governance_control import (
    FeatureEntitlement,
    FeatureKey,
    Institution,
    PlanTier,
    SystemAuditAction,
    SystemAuditLog,
)
from app.models.governance_rule import BusinessRule, BusinessRuleHistory, PeriodConfig
from app.models.user import AdminLevel, Role, User
from app.schemas.announcement import AnnouncementDetailOut, AnnouncementListItemOut
from app.schemas.governance_control import InstitutionCreate


# ---------------------------------------------------------------------------
# 1. ORM Metadata & Model Invariants
# ---------------------------------------------------------------------------


def test_metadata_tenant_scopes_every_table_except_plan_definitions():
    tables = Base.metadata.tables
    assert {"import_batches", "import_batch_rows", "import_saved_mappings"} <= set(tables)
    assert "plan_definitions" in tables
    assert "tenant_id" not in tables["plan_definitions"].columns
    assert "student_attendance" in tables
    assert "tenant_id" in tables["student_attendance"].columns

    missing = [
        name
        for name, tbl in tables.items()
        if name != "plan_definitions" and "tenant_id" not in tbl.columns
    ]
    assert not missing, f"Tenant-scoped tables missing tenant_id: {missing}"


def test_institution_tenant_id_defaults_to_distinct_uuids():
    inst1 = Institution(name="Alpha College", short_code="ALPHA")
    inst2 = Institution(name="Beta College", short_code="BETA")
    # Default callable runs on flush/insert or explicit evaluation
    assert Institution.tenant_id.default.arg is not None
    # Simulate SQLAlchemy default invocation
    t1 = inst1.tenant_id or Institution.tenant_id.default.arg(None)
    t2 = inst2.tenant_id or Institution.tenant_id.default.arg(None)
    assert isinstance(t1, uuid.UUID)
    assert isinstance(t2, uuid.UUID)
    assert t1 != t2


def test_announcement_schemas_accept_uuid_and_return_str():
    from datetime import datetime, timezone

    now = datetime.now(timezone.utc)
    tid = uuid.UUID("11111111-2222-4333-8444-555555555555")
    item = AnnouncementListItemOut(
        id=1,
        tenant_id=tid,
        title="Exam Notice",
        body_snippet="Schedule published",
        type="GENERAL",
        priority="NORMAL",
        status="PUBLISHED",
        target_summary="COLLEGE",
        is_pinned=False,
        requires_acknowledgement=False,
        allow_replies=True,
        allow_reactions=True,
        is_locked=False,
        version=1,
        created_at=now,
        author_name="Admin",
        author_role="System Admin",
    )
    assert item.tenant_id == str(tid)
    assert isinstance(item.tenant_id, str)

    detail = AnnouncementDetailOut(
        id=1,
        tenant_id=tid,
        title="Exam Notice",
        body="Full schedule published",
        type="GENERAL",
        priority="NORMAL",
        status="PUBLISHED",
        target_summary="COLLEGE",
        is_pinned=False,
        requires_acknowledgement=False,
        allow_replies=True,
        allow_reactions=True,
        allow_download=True,
        is_locked=False,
        version=1,
        created_at=now,
        updated_at=now,
        author_name="Admin",
        author_role="System Admin",
    )
    assert detail.tenant_id == str(tid)


def test_period_config_and_business_rule_composite_pk_isolation(db_session):
    tenant_a = uuid.UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
    tenant_b = uuid.UUID("bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb")

    p_a = PeriodConfig(
        tenant_id=tenant_a,
        period_number=1,
        name="Tenant A P1",
        start_time="08:30",
        end_time="09:20",
        sort_order=1,
    )
    p_b = PeriodConfig(
        tenant_id=tenant_b,
        period_number=1,
        name="Tenant B P1",
        start_time="09:00",
        end_time="09:50",
        sort_order=1,
    )
    db_session.add_all([p_a, p_b])
    db_session.commit()

    assert db_session.query(PeriodConfig).filter(PeriodConfig.period_number == 1).count() == 2

    r_a = BusinessRule(
        tenant_id=tenant_a,
        key="periods_per_day",
        category="limits",
        display_name="Periods",
        description="Desc",
        value="5",
        data_type="integer",
        default_value="5",
    )
    r_b = BusinessRule(
        tenant_id=tenant_b,
        key="periods_per_day",
        category="limits",
        display_name="Periods",
        description="Desc",
        value="6",
        data_type="integer",
        default_value="6",
    )
    db_session.add_all([r_a, r_b])
    db_session.flush()

    h_a = BusinessRuleHistory(
        tenant_id=tenant_a,
        rule_key="periods_per_day",
        version=1,
        old_value="5",
        new_value="7",
        reason="Tenant A adjustment",
    )
    h_b = BusinessRuleHistory(
        tenant_id=tenant_b,
        rule_key="periods_per_day",
        version=1,
        old_value="6",
        new_value="8",
        reason="Tenant B adjustment",
    )
    db_session.add_all([h_a, h_b])
    db_session.commit()

    assert len(r_a.history) == 1
    assert r_a.history[0].new_value == "7"
    assert len(r_b.history) == 1
    assert r_b.history[0].new_value == "8"

    # Deleting tenant_a rule cascades only tenant_a history
    db_session.delete(r_a)
    db_session.commit()
    remaining = db_session.query(BusinessRuleHistory).all()
    assert len(remaining) == 1
    assert uuid.UUID(str(remaining[0].tenant_id)) == tenant_b


def test_extended_roles_enum_and_user_creation(db_session):
    expected_new = {
        "student",
        "parent",
        "controller_of_exams",
        "finance_officer",
        "hod",
        "dean",
    }
    assert expected_new.issubset({r.value for r in Role})

    for role in (
        Role.student,
        Role.parent,
        Role.controller_of_exams,
        Role.finance_officer,
        Role.hod,
        Role.dean,
    ):
        u = User(
            name=f"User {role.value}",
            email=f"{role.value}@college.edu",
            username=f"user_{role.value}",
            password_hash=hash_password("Pass1234"),
            role=role,
            admin_level=None,
            is_active=True,
        )
        db_session.add(u)
    db_session.commit()
    assert db_session.query(User).count() == 6


# ---------------------------------------------------------------------------
# 2. database.py ContextVar, set_rls_context & get_db Lifecycle
# ---------------------------------------------------------------------------


def test_get_db_contextvar_isolation_and_reset():
    assert get_current_tenant_uuid() == DEFAULT_TENANT_UUID

    custom_tid = "12345678-1234-4123-8123-123456789abc"
    scope = {
        "type": "http",
        "method": "GET",
        "path": "/",
        "headers": [],
    }
    req = Request(scope)
    req.state.tenant_id = custom_tid
    req.state.active_role = "teacher"
    req.state.active_department_id = 42

    gen = get_db(req)
    db = next(gen)
    try:
        assert get_current_tenant_uuid() == uuid.UUID(custom_tid)
        assert db.info["rls_tenant_id"] == custom_tid
        assert db.info["rls_active_role"] == "TEACHER"
        assert db.info["rls_active_department_id"] == "42"
    finally:
        gen.close()

    # ContextVar must be reset back to default after generator closes
    assert get_current_tenant_uuid() == DEFAULT_TENANT_UUID


def test_extract_rls_context_ignores_unauthenticated_x_tenant_id_header():
    spoofed_tid = "99999999-1111-4111-8111-999999999999"
    auth_tid = "22222222-3333-4444-8555-666666666666"

    # Unauthenticated request with raw X-Tenant-ID header and no request.state.tenant_id
    unauth_req = Request(
        {
            "type": "http",
            "method": "GET",
            "path": "/system/governance/public-config",
            "headers": [(b"x-tenant-id", spoofed_tid.encode("ascii"))],
        }
    )
    tid_uuid, role_str, dept_str = _extract_rls_context_from_request(unauth_req)
    assert tid_uuid == DEFAULT_TENANT_UUID
    assert role_str == ""
    assert dept_str == ""

    # get_db() must also ignore raw X-Tenant-ID when request.state.tenant_id is unset
    gen = get_db(unauth_req)
    db = next(gen)
    try:
        assert get_current_tenant_uuid() == DEFAULT_TENANT_UUID
        assert db.info["rls_tenant_id"] == DEFAULT_TENANT_STR
    finally:
        gen.close()

    # When request.state.tenant_id IS set by auth middleware, it takes precedence over header
    auth_req = Request(
        {
            "type": "http",
            "method": "GET",
            "path": "/",
            "headers": [(b"x-tenant-id", spoofed_tid.encode("ascii"))],
        }
    )
    auth_req.state.tenant_id = auth_tid
    tid_uuid, _, _ = _extract_rls_context_from_request(auth_req)
    assert tid_uuid == uuid.UUID(auth_tid)


def test_set_rls_context_updates_context_and_db_info(db_session):
    tid = uuid.UUID("99999999-8888-4777-8666-555555555555")
    gen = get_db()
    db = next(gen)
    try:
        set_rls_context(db, tid, active_role="controller_of_exams", department_id=7)
        assert get_current_tenant_uuid() == tid
        assert db.info["rls_tenant_id"] == str(tid)
        assert db.info["rls_active_role"] == "CONTROLLER_OF_EXAMS"
        assert db.info["rls_active_department_id"] == "7"
    finally:
        gen.close()
    assert get_current_tenant_uuid() == DEFAULT_TENANT_UUID


# ---------------------------------------------------------------------------
# 2b. Multi-Tenant Service Propagation & Per-Tenant Cache Isolation
# ---------------------------------------------------------------------------


def test_governance_control_service_propagates_institution_tenant_id(db_session):
    from app.services import governance_control_service as ctrl_svc

    sa = User(
        name="Control SysAdmin",
        username="ctrl_sysadmin",
        password_hash=hash_password("Pass1234"),
        role=Role.system_admin,
        is_active=True,
    )
    db_session.add(sa)
    db_session.commit()
    db_session.refresh(sa)

    inst = ctrl_svc.create_institution(
        db_session,
        InstitutionCreate(
            name="Multi Tenant Institute",
            short_code="MTI",
            plan=PlanTier.pro,
        ),
        admin=sa,
    )
    assert inst.tenant_id is not None
    assert inst.tenant_id != DEFAULT_TENANT_UUID

    entitlements = (
        db_session.query(FeatureEntitlement)
        .filter(FeatureEntitlement.institution_id == inst.id)
        .all()
    )
    assert len(entitlements) >= 4
    assert all(e.tenant_id == inst.tenant_id for e in entitlements)

    audit_logs = (
        db_session.query(SystemAuditLog)
        .filter(SystemAuditLog.institution_id == inst.id)
        .all()
    )
    assert len(audit_logs) == 1
    assert audit_logs[0].tenant_id == inst.tenant_id

    # Non-default feature entitlement created on demand also inherits inst.tenant_id
    api_ent = ctrl_svc.disable_feature(
        db_session,
        inst.id,
        FeatureKey.API_ACCESS,
        admin=sa,
    )
    assert api_ent.tenant_id == inst.tenant_id

    # Audit log written with institution=None falls back to get_current_tenant_uuid()
    fallback_log = ctrl_svc._write_system_audit(
        db_session,
        admin=sa,
        institution=None,
        action=SystemAuditAction.FEATURE_ENABLED,
        affected_resource="feature:REPORTS",
    )
    db_session.commit()
    assert fallback_log.tenant_id == get_current_tenant_uuid()


def test_governance_rule_service_per_tenant_cache_isolation(db_session):
    from app.services import governance_rule_service as rule_svc

    tenant_a = uuid.UUID("aaaaaaaa-1111-4111-8111-111111111111")
    tenant_b = uuid.UUID("bbbbbbbb-2222-4222-8222-222222222222")

    db_session.add_all(
        [
            PeriodConfig(
                tenant_id=tenant_a,
                period_number=1,
                name="Tenant A P1",
                start_time="08:00",
                end_time="08:50",
                is_break=False,
                is_enabled=True,
                sort_order=1,
            ),
            PeriodConfig(
                tenant_id=tenant_b,
                period_number=1,
                name="Tenant B P1",
                start_time="09:30",
                end_time="10:20",
                is_break=False,
                is_enabled=True,
                sort_order=1,
            ),
            BusinessRule(
                tenant_id=tenant_a,
                key="periods_per_day",
                category="limits",
                display_name="Periods Per Day",
                description="Periods per day",
                value="6",
                data_type="integer",
                default_value="5",
            ),
            BusinessRule(
                tenant_id=tenant_b,
                key="periods_per_day",
                category="limits",
                display_name="Periods Per Day",
                description="Periods per day",
                value="8",
                data_type="integer",
                default_value="5",
            ),
        ]
    )
    db_session.commit()
    rule_svc._invalidate_cache()

    try:
        # Warm Tenant A cache
        set_rls_context(db_session, tenant_a)
        assert rule_svc.get_rule_int(db_session, "periods_per_day") == 6
        assert rule_svc.get_period_schedule(db_session) == {1: ("08:00", "08:50")}

        # Switch to Tenant B — must NOT read Tenant A's cached rule/schedule
        set_rls_context(db_session, tenant_b)
        assert rule_svc.get_rule_int(db_session, "periods_per_day") == 8
        assert rule_svc.get_period_schedule(db_session) == {1: ("09:30", "10:20")}

        # Update Tenant B's periods & rule; Tenant B sees updates, Tenant A stays isolated
        rule_svc.update_periods(
            db_session,
            [
                {
                    "period_number": 1,
                    "name": "Tenant B P1 Updated",
                    "start_time": "10:00",
                    "end_time": "10:50",
                    "is_break": False,
                    "is_enabled": True,
                    "sort_order": 1,
                },
                {
                    "period_number": 2,
                    "name": "Tenant B P2",
                    "start_time": "11:00",
                    "end_time": "11:50",
                    "is_break": False,
                    "is_enabled": True,
                    "sort_order": 2,
                },
            ],
        )
        updated_b_p2 = (
            db_session.query(PeriodConfig)
            .filter(PeriodConfig.tenant_id == tenant_b, PeriodConfig.period_number == 2)
            .one()
        )
        assert updated_b_p2.tenant_id == tenant_b

        rule_svc.update_rule(
            db_session,
            "periods_per_day",
            "7",
            reason="Tenant B schedule adjustment",
        )
        assert rule_svc.get_rule_int(db_session, "periods_per_day") == 7
        assert rule_svc.get_period_schedule(db_session) == {
            1: ("10:00", "10:50"),
            2: ("11:00", "11:50"),
        }

        # Switch back to Tenant A — still holds Tenant A's own cached values
        set_rls_context(db_session, tenant_a)
        assert rule_svc.get_rule_int(db_session, "periods_per_day") == 6
        assert rule_svc.get_period_schedule(db_session) == {1: ("08:00", "08:50")}
    finally:
        set_rls_context(db_session, DEFAULT_TENANT_UUID)
        rule_svc._invalidate_cache()


# ---------------------------------------------------------------------------
# 3. Startup DDL Removal & Retired run_migration.py
# ---------------------------------------------------------------------------


def test_startup_ddl_removed_and_run_migration_retired():
    import app.main as main_mod
    import app.services.governance_service as gov_svc
    import inspect

    assert not hasattr(main_mod, "sync_postgres_enums")
    assert not hasattr(main_mod, "sync_table_constraints_and_columns")
    assert not hasattr(main_mod, "wait_for_db_and_init")
    assert hasattr(main_mod, "wait_for_db_and_bootstrap")
    assert "ALTER TYPE" not in inspect.getsource(gov_svc.bootstrap_governance_user)

    backend_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    proc = subprocess.run(
        [sys.executable, os.path.join(backend_root, "run_migration.py")],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 1
    assert "alembic upgrade head" in (proc.stderr + proc.stdout)


# ---------------------------------------------------------------------------
# 4. Live PostgreSQL Forced RLS Verification (FAFLOW_PG_TEST_URL)
# ---------------------------------------------------------------------------


def _pg_app_url() -> str | None:
    return os.environ.get("FAFLOW_PG_TEST_URL")


@pytest.mark.skipif(not _pg_app_url(), reason="FAFLOW_PG_TEST_URL not configured")
def test_live_postgres_forced_rls_isolation():
    """Verifies real PostgreSQL Forced RLS under non-superuser `faflow_app`."""
    app_url = _pg_app_url()
    admin_url = os.environ.get("FAFLOW_PG_ADMIN_URL") or app_url.replace("faflow_app", "postgres")

    admin_eng = create_engine(admin_url)
    app_eng = create_engine(app_url)
    AppSession = sessionmaker(autocommit=False, autoflush=False, bind=app_eng)
    from sqlalchemy import event

    event.listen(AppSession, "after_begin", _apply_rls_gucs_on_begin)

    tenant_a = str(DEFAULT_TENANT_UUID)
    tenant_b = "11111111-1111-4000-8000-111111111111"

    # Verify 62 forced RLS tables and faflow_app role attributes
    with admin_eng.connect() as conn:
        role_row = conn.execute(
            text("SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname = 'faflow_app'")
        ).fetchone()
        assert role_row == (False, False)

        rls_rows = conn.execute(
            text(
                """
                SELECT t.tablename, t.rowsecurity, c.relforcerowsecurity
                FROM pg_tables t
                JOIN pg_class c ON c.relname = t.tablename
                JOIN pg_namespace n ON n.oid = c.relnamespace AND n.nspname = t.schemaname
                WHERE t.schemaname = 'public'
                """
            )
        ).fetchall()
        forced = {r[0] for r in rls_rows if r[1] and r[2]}
        exempt = {r[0] for r in rls_rows if not r[1] and not r[2]}
        assert len(forced) == 62
        assert "student_attendance" in forced
        assert exempt == {"plan_definitions", "alembic_version"}

    # Seed Tenant A and Tenant B fixtures as admin (super/owner bypasses only for setup)
    with admin_eng.begin() as conn:
        conn.execute(text("DELETE FROM student_attendance"))
        conn.execute(text("DELETE FROM attendance_sessions"))
        conn.execute(text("DELETE FROM students"))
        conn.execute(text("DELETE FROM classes"))
        conn.execute(text("DELETE FROM departments WHERE code IN ('RLS_A1', 'RLS_A2', 'RLS_B1')"))
        conn.execute(text("DELETE FROM users WHERE username IN ('rls_teacher_a', 'rls_teacher_b')"))
        conn.execute(text("DELETE FROM plan_definitions WHERE plan_tier = 'custom'"))

        d_a1 = conn.execute(
            text(
                "INSERT INTO departments (tenant_id, name, code) "
                "VALUES (:tid, 'RLS Dept A1', 'RLS_A1') RETURNING id"
            ),
            {"tid": tenant_a},
        ).scalar_one()
        d_a2 = conn.execute(
            text(
                "INSERT INTO departments (tenant_id, name, code) "
                "VALUES (:tid, 'RLS Dept A2', 'RLS_A2') RETURNING id"
            ),
            {"tid": tenant_a},
        ).scalar_one()
        d_b1 = conn.execute(
            text(
                "INSERT INTO departments (tenant_id, name, code) "
                "VALUES (:tid, 'RLS Dept B1', 'RLS_B1') RETURNING id"
            ),
            {"tid": tenant_b},
        ).scalar_one()

        c_a1 = conn.execute(
            text(
                "INSERT INTO classes (tenant_id, name, section, department_id, semester) "
                "VALUES (:tid, 'RLS-A1', 'A', :did, 1) RETURNING id"
            ),
            {"tid": tenant_a, "did": d_a1},
        ).scalar_one()
        c_a2 = conn.execute(
            text(
                "INSERT INTO classes (tenant_id, name, section, department_id, semester) "
                "VALUES (:tid, 'RLS-A2', 'A', :did, 1) RETURNING id"
            ),
            {"tid": tenant_a, "did": d_a2},
        ).scalar_one()
        c_b1 = conn.execute(
            text(
                "INSERT INTO classes (tenant_id, name, section, department_id, semester) "
                "VALUES (:tid, 'RLS-B1', 'A', :did, 1) RETURNING id"
            ),
            {"tid": tenant_b, "did": d_b1},
        ).scalar_one()

        conn.execute(
            text(
                "INSERT INTO students (tenant_id, roll_number, name, class_id, department_id, is_active) "
                "VALUES (:ta, 'RLSA1001', 'Student A1', :ca1, :da1, true), "
                "(:ta, 'RLSA2001', 'Student A2', :ca2, :da2, true), "
                "(:tb, 'RLSB1001', 'Student B1', :cb1, :db1, true)"
            ),
            {
                "ta": tenant_a,
                "tb": tenant_b,
                "ca1": c_a1,
                "ca2": c_a2,
                "cb1": c_b1,
                "da1": d_a1,
                "da2": d_a2,
                "db1": d_b1,
            },
        )
        conn.execute(
            text(
                "INSERT INTO plan_definitions (plan_tier, display_name) "
                "VALUES ('custom', 'Global Custom Plan') ON CONFLICT (plan_tier) DO NOTHING"
            )
        )

    try:
        # 4a. Unset GUC -> zero rows visible & insert rejected
        with app_eng.connect() as raw_conn:
            assert raw_conn.execute(text("SELECT count(*) FROM students")).scalar_one() == 0
            # Global plan_definitions remains readable without tenant_id
            assert raw_conn.execute(text("SELECT count(*) FROM plan_definitions")).scalar_one() >= 1
            with pytest.raises(ProgrammingError):
                raw_conn.execute(
                    text(
                        "INSERT INTO departments (tenant_id, name, code) "
                        "VALUES (:tid, 'Fail', 'FAIL01')"
                    ),
                    {"tid": tenant_a},
                )

        # 4b. Tenant A teacher scoped to Dept A1 sees ONLY Student A1 (not A2, not B1)
        with AppSession() as s:
            set_rls_context(s, tenant_a, active_role="TEACHER", department_id=d_a1)
            rolls = [
                r[0]
                for r in s.execute(text("SELECT roll_number FROM students ORDER BY roll_number")).fetchall()
            ]
            assert rolls == ["RLSA1001"]

        # 4c. Tenant A ADMIN sees both A1 and A2, still NOT Tenant B's B1
        with AppSession() as s:
            set_rls_context(s, tenant_a, active_role="ADMIN", department_id=None)
            rolls = [
                r[0]
                for r in s.execute(text("SELECT roll_number FROM students ORDER BY roll_number")).fetchall()
            ]
            assert rolls == ["RLSA1001", "RLSA2001"]

            # Cross-tenant UPDATE / DELETE affects 0 rows; cross-tenant INSERT fails RLS WITH CHECK
            upd = s.execute(
                text("UPDATE students SET name = 'Hacked' WHERE roll_number = 'RLSB1001'")
            )
            assert upd.rowcount == 0
            dele = s.execute(text("DELETE FROM students WHERE roll_number = 'RLSB1001'"))
            assert dele.rowcount == 0

            with pytest.raises(ProgrammingError):
                s.execute(
                    text(
                        "INSERT INTO departments (tenant_id, name, code) "
                        "VALUES (:tb, 'Cross Tenant', 'XTEN')"
                    ),
                    {"tb": tenant_b},
                )
            s.rollback()

        # 4d. Tenant B sees only Tenant B + after_begin preserves GUCs across commit()
        with AppSession() as s:
            set_rls_context(s, tenant_b, active_role="ADMIN", department_id=None)
            ann = Announcement(tenant_id=uuid.UUID(tenant_b), title="Tenant B Only", body="Isolated body")
            s.add(ann)
            s.commit()
            s.refresh(ann)  # runs in new transaction via after_begin listener!
            assert str(ann.tenant_id) == tenant_b

            rolls = [
                r[0]
                for r in s.execute(text("SELECT roll_number FROM students ORDER BY roll_number")).fetchall()
            ]
            assert rolls == ["RLSB1001"]
            s.delete(ann)
            s.commit()
    finally:
        with admin_eng.begin() as conn:
            conn.execute(text("DELETE FROM students WHERE roll_number IN ('RLSA1001', 'RLSA2001', 'RLSB1001')"))
            conn.execute(text("DELETE FROM classes WHERE name IN ('RLS-A1', 'RLS-A2', 'RLS-B1')"))
            conn.execute(text("DELETE FROM departments WHERE code IN ('RLS_A1', 'RLS_A2', 'RLS_B1')"))
            conn.execute(text("DELETE FROM plan_definitions WHERE plan_tier = 'custom'"))
        admin_eng.dispose()
        app_eng.dispose()


@pytest.mark.skipif(not _pg_app_url(), reason="FAFLOW_PG_TEST_URL not configured")
def test_live_postgres_fastapi_testclient_without_get_db_override(monkeypatch, tmp_path):
    """Exercises FastAPI TestClient(app) WITHOUT overriding get_db against live PostgreSQL Forced RLS."""
    import logging
    from datetime import date, timedelta
    from fastapi.testclient import TestClient
    from sqlalchemy import event
    import app.database as app_db_mod
    import app.main as app_main_mod
    from app.core.security import build_user_claims, create_access_token
    from app.services import backup_service, governance_control_service as ctrl_svc

    monkeypatch.setattr(backup_service, "_backup_dir", lambda: tmp_path)

    app_url = _pg_app_url()
    admin_url = os.environ.get("FAFLOW_PG_ADMIN_URL") or app_url.replace("faflow_app", "postgres")

    admin_eng = create_engine(admin_url)
    app_eng = create_engine(app_url)
    AppSession = sessionmaker(autocommit=False, autoflush=False, bind=app_eng)
    event.listen(AppSession, "after_begin", _apply_rls_gucs_on_begin)

    monkeypatch.setattr(app_db_mod, "engine", app_eng)
    monkeypatch.setattr(app_db_mod, "SessionLocal", AppSession)
    monkeypatch.setattr(app_main_mod, "engine", app_eng)
    monkeypatch.setenv("SKIP_DB_INIT", "1")
    monkeypatch.setenv("GOVERNANCE_OS_BASE_URL", "")
    monkeypatch.setenv("OPA_URL", "")

    app = app_main_mod.app
    saved_overrides = dict(app.dependency_overrides)
    app.dependency_overrides.clear()

    tenant_a = str(DEFAULT_TENANT_UUID)
    tenant_b = "22222222-2222-4222-8222-222222222222"
    pw_hash = hash_password("StrongPass1")

    exc_records: list[logging.LogRecord] = []

    class _ListHandler(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            exc_records.append(record)

    exc_logger = logging.getLogger("app.exceptions")
    list_handler = _ListHandler()
    exc_logger.addHandler(list_handler)

    try:
        today = date.today()
        locked_date = today - timedelta(days=2)
        with admin_eng.begin() as conn:
            conn.execute(text("DELETE FROM system_audit_logs WHERE affected_resource LIKE 'institution:%'"))
            conn.execute(text("DELETE FROM feature_entitlements WHERE institution_id IN (SELECT id FROM institutions WHERE short_code IN ('LPGT', 'LPGD'))"))
            conn.execute(text("DELETE FROM biometric_policies WHERE institution_id IN (SELECT id FROM institutions WHERE short_code IN ('LPGT', 'LPGD'))"))
            conn.execute(text("DELETE FROM institutions WHERE short_code IN ('LPGT', 'LPGD')"))
            conn.execute(text("DELETE FROM import_batch_rows WHERE batch_id IN (SELECT id FROM import_batches WHERE file_name = 'live_a2_other_dept.csv')"))
            conn.execute(text("DELETE FROM import_batches WHERE file_name = 'live_a2_other_dept.csv'"))
            conn.execute(text("DELETE FROM system_settings WHERE key IN ('auto_backup_enabled', 'auto_backup_interval_days', 'last_auto_backup_at')"))
            conn.execute(text("DELETE FROM academic_intelligence_events WHERE source_key IN ('live_intel_a1', 'live_intel_a2')"))
            conn.execute(text("DELETE FROM attendance_correction_audits WHERE attendance_session_id IN (SELECT id FROM attendance_sessions WHERE class_id IN (SELECT id FROM classes WHERE name IN ('LIVE-A1', 'LIVE-A2', 'LIVE-SCOPED-A1')))"))
            conn.execute(text("DELETE FROM student_attendance WHERE attendance_session_id IN (SELECT id FROM attendance_sessions WHERE class_id IN (SELECT id FROM classes WHERE name IN ('LIVE-A1', 'LIVE-A2', 'LIVE-SCOPED-A1')))"))
            conn.execute(text("DELETE FROM attendance_sessions WHERE class_id IN (SELECT id FROM classes WHERE name IN ('LIVE-A1', 'LIVE-A2', 'LIVE-SCOPED-A1'))"))
            conn.execute(text("DELETE FROM class_roll_rules WHERE class_id IN (SELECT id FROM classes WHERE name IN ('LIVE-A1', 'LIVE-A2', 'LIVE-SCOPED-A1'))"))
            conn.execute(text("DELETE FROM students WHERE roll_number IN ('LIVEA1001', 'LIVEA2001')"))
            conn.execute(text("DELETE FROM subjects WHERE code IN ('LVSA101', 'LVSA201')"))
            conn.execute(text("DELETE FROM classes WHERE name IN ('LIVE-A1', 'LIVE-A2', 'LIVE-SCOPED-A1')"))
            conn.execute(text("DELETE FROM teacher_credits WHERE teacher_id IN (SELECT id FROM users WHERE email = 'live_teacher_a2@test.com')"))
            conn.execute(text("DELETE FROM audit_logs WHERE actor_user_id IN (SELECT id FROM users WHERE username IN ('live_admin_a', 'live_sysadmin_a', 'live_principal_a', 'live_hod_b') OR email IN ('live_teacher_a@test.com', 'live_teacher_a2@test.com', 'live_teacher_b@test.com', 'live_hod_b@test.com'))"))
            conn.execute(text("DELETE FROM notifications WHERE user_id IN (SELECT id FROM users WHERE username IN ('live_admin_a', 'live_sysadmin_a', 'live_principal_a', 'live_hod_b') OR email IN ('live_teacher_a@test.com', 'live_teacher_a2@test.com', 'live_teacher_b@test.com', 'live_hod_b@test.com'))"))
            conn.execute(text("DELETE FROM users WHERE username IN ('live_admin_a', 'live_sysadmin_a', 'live_principal_a', 'live_hod_b') OR email IN ('live_teacher_a@test.com', 'live_teacher_a2@test.com', 'live_teacher_b@test.com', 'live_hod_b@test.com')"))
            conn.execute(text("DELETE FROM departments WHERE code IN ('LIVE_A', 'LIVE_A2', 'LIVE_B')"))

            d_a = conn.execute(
                text("INSERT INTO departments (tenant_id, name, code) VALUES (:tid, 'Live Dept A', 'LIVE_A') RETURNING id"),
                {"tid": tenant_a},
            ).scalar_one()
            d_a2 = conn.execute(
                text("INSERT INTO departments (tenant_id, name, code) VALUES (:tid, 'Live Dept A2', 'LIVE_A2') RETURNING id"),
                {"tid": tenant_a},
            ).scalar_one()
            d_b = conn.execute(
                text("INSERT INTO departments (tenant_id, name, code) VALUES (:tid, 'Live Dept B', 'LIVE_B') RETURNING id"),
                {"tid": tenant_b},
            ).scalar_one()

            u_a_teacher = conn.execute(
                text(
                    "INSERT INTO users (tenant_id, name, email, password_hash, role, department_id, must_change_credentials, is_active) "
                    "VALUES (:tid, 'Live Teacher A', 'live_teacher_a@test.com', :ph, 'teacher', :did, false, true) RETURNING id"
                ),
                {"tid": tenant_a, "ph": pw_hash, "did": d_a},
            ).scalar_one()
            u_a2_teacher = conn.execute(
                text(
                    "INSERT INTO users (tenant_id, name, email, password_hash, role, department_id, must_change_credentials, is_active) "
                    "VALUES (:tid, 'Live Teacher A2', 'live_teacher_a2@test.com', :ph, 'teacher', :did, false, true) RETURNING id"
                ),
                {"tid": tenant_a, "ph": pw_hash, "did": d_a2},
            ).scalar_one()
            conn.execute(
                text(
                    "INSERT INTO teacher_credits (tenant_id, teacher_id, balance) "
                    "VALUES (:tid, :uid, 42)"
                ),
                {"tid": tenant_a, "uid": u_a2_teacher},
            )
            conn.execute(
                text(
                    "INSERT INTO import_batches "
                    "(tenant_id, batch_uuid, module_name, file_name, file_format, import_mode, status, total_rows, valid_rows, created_count, updated_count, skipped_count, error_count, warning_count, department_id) "
                    "VALUES (:tid, :buuid, 'teachers', 'live_a2_other_dept.csv', 'csv', 'insert_only', 'completed', 1, 1, 1, 0, 0, 0, 0, :did)"
                ),
                {"tid": tenant_a, "buuid": str(uuid.uuid4()), "did": d_a2},
            )
            u_a_admin = conn.execute(
                text(
                    "INSERT INTO users (tenant_id, name, username, password_hash, role, admin_level, department_id, must_change_credentials, is_active) "
                    "VALUES (:tid, 'Live Admin A', 'live_admin_a', :ph, 'admin', 'super_admin', :did, false, true) RETURNING id"
                ),
                {"tid": tenant_a, "ph": pw_hash, "did": d_a},
            ).scalar_one()
            u_a_sysadmin = conn.execute(
                text(
                    "INSERT INTO users (tenant_id, name, username, password_hash, role, must_change_credentials, is_active) "
                    "VALUES (:tid, 'Live SysAdmin A', 'live_sysadmin_a', :ph, 'system_admin', false, true) RETURNING id"
                ),
                {"tid": tenant_a, "ph": pw_hash},
            ).scalar_one()
            u_a_principal = conn.execute(
                text(
                    "INSERT INTO users (tenant_id, name, username, password_hash, role, must_change_credentials, is_active) "
                    "VALUES (:tid, 'Live Principal A', 'live_principal_a', :ph, 'principal', false, true) RETURNING id"
                ),
                {"tid": tenant_a, "ph": pw_hash},
            ).scalar_one()
            c_a1 = conn.execute(
                text(
                    "INSERT INTO classes (tenant_id, name, section, department_id, semester) "
                    "VALUES (:tid, 'LIVE-A1', 'A', :did, 1) RETURNING id"
                ),
                {"tid": tenant_a, "did": d_a},
            ).scalar_one()
            c_a2 = conn.execute(
                text(
                    "INSERT INTO classes (tenant_id, name, section, department_id, semester) "
                    "VALUES (:tid, 'LIVE-A2', 'A', :did, 1) RETURNING id"
                ),
                {"tid": tenant_a, "did": d_a2},
            ).scalar_one()
            s_a1 = conn.execute(
                text(
                    "INSERT INTO students (tenant_id, roll_number, name, class_id, department_id, is_active) "
                    "VALUES (:tid, 'LIVEA1001', 'Live Student A1', :cid, :did, true) RETURNING id"
                ),
                {"tid": tenant_a, "cid": c_a1, "did": d_a},
            ).scalar_one()
            s_a2 = conn.execute(
                text(
                    "INSERT INTO students (tenant_id, roll_number, name, class_id, department_id, is_active) "
                    "VALUES (:tid, 'LIVEA2001', 'Live Student A2', :cid, :did, true) RETURNING id"
                ),
                {"tid": tenant_a, "cid": c_a2, "did": d_a2},
            ).scalar_one()
            conn.execute(
                text(
                    "INSERT INTO calendar_days (tenant_id, date, day_type, day_order) "
                    "VALUES (:tid, :dt, 'working', 1) ON CONFLICT (date) DO NOTHING"
                ),
                {"tid": tenant_a, "dt": today},
            )
            sess_locked_a2 = conn.execute(
                text(
                    "INSERT INTO attendance_sessions "
                    "(tenant_id, attendance_date, class_id, period_number, day_order, actual_teacher_id, attendance_type, status) "
                    "VALUES (:tid, :dt, :cid, 1, 1, :uid, 'normal', 'locked') RETURNING id"
                ),
                {"tid": tenant_a, "dt": locked_date, "cid": c_a2, "uid": u_a2_teacher},
            ).scalar_one()
            conn.execute(
                text(
                    "INSERT INTO student_attendance (tenant_id, attendance_session_id, student_id, status) "
                    "VALUES (:tid, :sid, :stid, 'absent')"
                ),
                {"tid": tenant_a, "sid": sess_locked_a2, "stid": s_a2},
            )
            sess_sub_a2 = conn.execute(
                text(
                    "INSERT INTO attendance_sessions "
                    "(tenant_id, attendance_date, class_id, period_number, day_order, actual_teacher_id, attendance_type, status) "
                    "VALUES (:tid, :dt, :cid, 1, 1, :uid, 'normal', 'submitted') RETURNING id"
                ),
                {"tid": tenant_a, "dt": today, "cid": c_a2, "uid": u_a2_teacher},
            ).scalar_one()
            conn.execute(
                text(
                    "INSERT INTO student_attendance (tenant_id, attendance_session_id, student_id, status) "
                    "VALUES (:tid, :sid, :stid, 'absent')"
                ),
                {"tid": tenant_a, "sid": sess_sub_a2, "stid": s_a2},
            )
            conn.execute(
                text(
                    "INSERT INTO academic_intelligence_events "
                    "(tenant_id, department_id, class_id, event_type, severity, state, source_key, title, relevant_date) "
                    "VALUES "
                    "(:tid, :da1, :ca1, 'group_absenteeism', 'high', 'active', 'live_intel_a1', 'Live A1 Alert', :dt), "
                    "(:tid, :da2, :ca2, 'group_absenteeism', 'critical', 'active', 'live_intel_a2', 'Live A2 Alert', :dt)"
                ),
                {"tid": tenant_a, "da1": d_a, "ca1": c_a1, "da2": d_a2, "ca2": c_a2, "dt": today},
            )
            u_b_teacher = conn.execute(
                text(
                    "INSERT INTO users (tenant_id, name, email, password_hash, role, department_id, must_change_credentials, is_active) "
                    "VALUES (:tid, 'Live Teacher B', 'live_teacher_b@test.com', :ph, 'teacher', :did, false, true) RETURNING id"
                ),
                {"tid": tenant_b, "ph": pw_hash, "did": d_b},
            ).scalar_one()
            u_b_hod = conn.execute(
                text(
                    "INSERT INTO users (tenant_id, name, email, username, password_hash, role, department_id, must_change_credentials, is_active) "
                    "VALUES (:tid, 'Live HOD B', 'live_hod_b@test.com', 'live_hod_b', :ph, 'hod', :did, false, true) RETURNING id"
                ),
                {"tid": tenant_b, "ph": pw_hash, "did": d_b},
            ).scalar_one()

        assert get_db not in app.dependency_overrides

        with TestClient(app) as live_client:
            # 1. Bug 1: 401/403 paths must NOT trigger ContextVar ValueError -> HTTP 500
            assert live_client.get("/auth/me").status_code == 401
            bad_login = live_client.post("/auth/login", json={"identifier": "nobody@test.com", "password": "wrong"})
            assert bad_login.status_code == 401

            # 2. Bug 2: Tenant B login, /auth/me, /auth/refresh, /auth/switch-role, /data-import template
            login_b = live_client.post(
                "/auth/login",
                json={"identifier": "live_hod_b@test.com", "password": "StrongPass1"},
            )
            assert login_b.status_code == 200, login_b.text
            login_b_json = login_b.json()
            assert login_b_json["tenant_id"] == tenant_b
            assert login_b_json["active_role"] == "HOD"
            hod_b_tok = login_b_json["access_token"]

            me_b = live_client.get("/auth/me")
            assert me_b.status_code == 200, me_b.text
            assert me_b.json()["user"]["id"] == u_b_hod
            assert me_b.json()["tenant_id"] == tenant_b

            # Reviewer #2 & Bug 2: data-import template succeeds for Tenant B HOD under Forced RLS
            tpl_ok = live_client.get(
                "/data-import/modules/departments/template?format=csv",
                headers={"Authorization": f"Bearer {hod_b_tok}"},
            )
            assert tpl_ok.status_code == 200, tpl_ok.text
            assert "code,name" in tpl_ok.text

            # Switch HOD -> TEACHER and verify refresh + downgraded data-import block
            sw_b = live_client.post("/auth/switch-role", json={"target_role": "TEACHER"})
            assert sw_b.status_code == 200, sw_b.text
            assert sw_b.json()["active_role"] == "TEACHER"
            switched_b_tok = sw_b.json()["access_token"]

            ref_b = live_client.post("/auth/refresh")
            assert ref_b.status_code == 200, ref_b.text
            assert ref_b.json()["tenant_id"] == tenant_b
            assert ref_b.json()["active_role"] == "TEACHER"

            tpl_denied = live_client.get(
                "/data-import/modules/departments/template?format=csv",
                headers={"Authorization": f"Bearer {switched_b_tok}"},
            )
            assert tpl_denied.status_code == 403

            # 3. Bug 3: SYSTEM_ADMIN create_institution via HTTP & service under live PG Forced RLS
            sysadmin_tok = create_access_token(
                {
                    "sub": str(u_a_sysadmin),
                    "tenant_id": tenant_a,
                    "role": "system_admin",
                    "active_role": "SYSTEM_ADMIN",
                    "roles": ["SYSTEM_ADMIN", "ADMIN"],
                }
            )
            inst_resp = live_client.post(
                "/system/institutions",
                headers={"Authorization": f"Bearer {sysadmin_tok}"},
                json={"name": "Live PG Test Inst", "short_code": "LPGT", "plan": "pro"},
            )
            assert inst_resp.status_code == 201, inst_resp.text
            inst_json = inst_resp.json()
            inst_id = inst_json["id"]

            with AppSession() as s:
                set_rls_context(s, tenant_a, active_role="SYSTEM_ADMIN")
                sa_user = s.query(User).filter(User.id == u_a_sysadmin).one()
                direct_inst = ctrl_svc.create_institution(
                    s,
                    InstitutionCreate(name="Live PG Direct Inst", short_code="LPGD", plan=PlanTier.basic),
                    admin=sa_user,
                )
                assert direct_inst.tenant_id is not None

            with admin_eng.connect() as conn:
                inst_tid = conn.execute(
                    text("SELECT tenant_id FROM institutions WHERE id = :iid"),
                    {"iid": inst_id},
                ).scalar_one()
                assert inst_tid is not None and str(inst_tid) != tenant_a
                bp_cnt = conn.execute(
                    text("SELECT count(*) FROM biometric_policies WHERE tenant_id = :tid"),
                    {"tid": str(inst_tid)},
                ).scalar_one()
                fe_cnt = conn.execute(
                    text("SELECT count(*) FROM feature_entitlements WHERE tenant_id = :tid"),
                    {"tid": str(inst_tid)},
                ).scalar_one()
                sal_cnt = conn.execute(
                    text("SELECT count(*) FROM system_audit_logs WHERE tenant_id = :tid"),
                    {"tid": str(inst_tid)},
                ).scalar_one()
                assert bp_cnt == 1
                assert fe_cnt >= 10
                assert sal_cnt == 1

            # 4. Bug 5: DEFAULT_TENANT_STR TEACHER presenting Tenant B JWT gets 403 Tenant mismatch
            forged_a_tok = create_access_token(
                {
                    "sub": str(u_a_teacher),
                    "tenant_id": tenant_b,
                    "role": "teacher",
                    "active_role": "TEACHER",
                }
            )
            mismatch_resp = live_client.get(
                "/auth/me",
                headers={"Authorization": f"Bearer {forged_a_tok}"},
            )
            assert mismatch_resp.status_code == 403
            assert "Tenant mismatch" in mismatch_resp.text

            # 5. Bug 6: ADMIN switched to TEACHER gets 403 on GET /admin/audit-logs
            live_client.cookies.clear()
            admin_login = live_client.post(
                "/auth/login",
                json={"identifier": "live_admin_a", "password": "StrongPass1"},
            )
            assert admin_login.status_code == 200, admin_login.text
            admin_tok = admin_login.json()["access_token"]
            assert live_client.get(
                "/admin/audit-logs",
                headers={"Authorization": f"Bearer {admin_tok}"},
            ).status_code == 200

            sw_admin = live_client.post(
                "/auth/switch-role",
                headers={"Authorization": f"Bearer {admin_tok}"},
                json={"target_role": "TEACHER"},
            )
            assert sw_admin.status_code == 200, sw_admin.text
            downgraded_tok = sw_admin.json()["access_token"]
            audit_denied = live_client.get(
                "/admin/audit-logs",
                headers={"Authorization": f"Bearer {downgraded_tok}"},
            )
            assert audit_denied.status_code == 403

            # 6. Iter2-Bug-1: super_admin (d_a) switched to TEACHER cannot spoof X-Department-ID to read d_a2 teacher credits
            credits_denied = live_client.get(
                f"/teachers/{u_a2_teacher}/credits",
                headers={
                    "Authorization": f"Bearer {downgraded_tok}",
                    "X-Department-ID": str(d_a2),
                },
            )
            assert credits_denied.status_code == 403, credits_denied.text

            # 7. Iter2-Bug-2: super_admin (d_a) switched to HOD is scoped to d_a and blocked from root modules
            assert live_client.get(
                "/data-import/dashboard",
                headers={"Authorization": f"Bearer {admin_tok}"},
            ).json()["total_batches"] >= 1

            sw_hod = live_client.post(
                "/auth/switch-role",
                headers={"Authorization": f"Bearer {admin_tok}"},
                json={"target_role": "HOD"},
            )
            assert sw_hod.status_code == 200, sw_hod.text
            assert sw_hod.json()["active_role"] == "HOD"
            hod_a_tok = sw_hod.json()["access_token"]

            hod_dash = live_client.get(
                "/data-import/dashboard",
                headers={"Authorization": f"Bearer {hod_a_tok}"},
            )
            assert hod_dash.status_code == 200, hod_dash.text
            assert hod_dash.json()["total_batches"] == 0

            hod_inspect = live_client.post(
                "/data-import/inspect",
                headers={"Authorization": f"Bearer {hod_a_tok}"},
                data={"module_name": "departments"},
                files={"file": ("depts.csv", b"code,name\nCSE,Computer Science\n", "text/csv")},
            )
            assert hod_inspect.status_code == 403, hod_inspect.text

            # 8. Iter3-Bug-1: sa_d1 -> TEACHER cannot mutate locked dept2 session or submit unscheduled class
            patch_locked = live_client.patch(
                f"/student-attendance/sessions/{sess_locked_a2}/students/{s_a2}",
                headers={"Authorization": f"Bearer {downgraded_tok}"},
                json={"new_status": "present", "reason": "Unauthorized cross-dept edit"},
            )
            assert patch_locked.status_code == 403, patch_locked.text

            submit_unsched = live_client.post(
                "/student-attendance/sessions/submit",
                headers={"Authorization": f"Bearer {downgraded_tok}"},
                json={
                    "class_id": c_a1,
                    "period_number": 3,
                    "attendance_date": today.isoformat(),
                    "absent_roll_suffixes": ["001"],
                },
            )
            assert submit_unsched.status_code == 403, submit_unsched.text

            # 9. Iter3-Bug-2: sa_d1 -> HOD on /student-attendance/principal/overview & /export is strictly scoped to d_a
            prin_ov = live_client.get(
                f"/student-attendance/principal/overview?target_date={today.isoformat()}&department_id={d_a2}",
                headers={"Authorization": f"Bearer {hod_a_tok}"},
            )
            assert prin_ov.status_code == 200, prin_ov.text
            ov_body = prin_ov.json()
            assert [d["department_id"] for d in ov_body["departments"]] == [d_a]
            assert ov_body["submitted_sessions"] == 0

            prin_exp = live_client.get(
                f"/student-attendance/principal/export?report_type=daily_summary&target_date={today.isoformat()}&department_id={d_a2}",
                headers={"Authorization": f"Bearer {hod_a_tok}"},
            )
            assert prin_exp.status_code == 200, prin_exp.text
            assert "LIVE_A" in prin_exp.text
            assert "LIVE_A2" not in prin_exp.text

            # 10. Iter3-Bug-3: sysadmin -> ADMIN without dept gets 403; with dept=d_a is strictly scoped to d_a
            live_client.cookies.clear()
            sa_login = live_client.post(
                "/auth/login",
                json={"identifier": "live_sysadmin_a", "password": "StrongPass1"},
            )
            assert sa_login.status_code == 200, sa_login.text
            sa_tok = sa_login.json()["access_token"]

            sw_sa_unscoped = live_client.post(
                "/auth/switch-role",
                headers={"Authorization": f"Bearer {sa_tok}"},
                json={"target_role": "ADMIN"},
            )
            assert sw_sa_unscoped.status_code == 200, sw_sa_unscoped.text
            unscoped_adm_hdrs = {"Authorization": f"Bearer {sw_sa_unscoped.json()['access_token']}"}
            assert live_client.get("/departments/", headers=unscoped_adm_hdrs).status_code == 403
            assert live_client.get("/classes/", headers=unscoped_adm_hdrs).status_code == 403
            assert live_client.get("/subjects/", headers=unscoped_adm_hdrs).status_code == 403
            assert live_client.post("/admin/backups", headers=unscoped_adm_hdrs).status_code == 403
            assert live_client.get("/campus-duties/metrics", headers=unscoped_adm_hdrs).status_code == 403
            assert live_client.post(
                f"/classes/{c_a2}/roll-rule",
                headers=unscoped_adm_hdrs,
                json={"prefix": "26EC", "start_number": 1, "end_number": 10},
            ).status_code == 403
            assert live_client.post(
                "/data-import/inspect",
                headers=unscoped_adm_hdrs,
                data={"module_name": "departments"},
                files={"file": ("depts.csv", b"code,name\nCSE,Computer Science\n", "text/csv")},
            ).status_code == 403

            sw_sa_scoped = live_client.post(
                "/auth/switch-role",
                headers={"Authorization": f"Bearer {sa_tok}"},
                json={"target_role": "ADMIN", "department_id": d_a},
            )
            assert sw_sa_scoped.status_code == 200, sw_sa_scoped.text
            scoped_adm_hdrs = {"Authorization": f"Bearer {sw_sa_scoped.json()['access_token']}"}
            scoped_depts_resp = live_client.get("/departments/", headers=scoped_adm_hdrs)
            assert scoped_depts_resp.status_code == 200, scoped_depts_resp.text
            assert [d["id"] for d in scoped_depts_resp.json()] == [d_a]

            assert live_client.post(
                "/classes/",
                headers=scoped_adm_hdrs,
                json={"name": "LIVE-SCOPED-A1", "section": "A", "department_id": d_a, "semester": 1},
            ).status_code == 201
            assert live_client.post(
                "/classes/",
                headers=scoped_adm_hdrs,
                json={"name": "LIVE-SCOPED-A2", "section": "A", "department_id": d_a2, "semester": 1},
            ).status_code == 403

            assert live_client.post(
                "/subjects/",
                headers=scoped_adm_hdrs,
                json={"code": "LVSA101", "name": "Live Sub A1", "department_id": d_a, "semester": 1},
            ).status_code == 201
            assert live_client.post(
                "/subjects/",
                headers=scoped_adm_hdrs,
                json={"code": "LVSA201", "name": "Live Sub A2", "department_id": d_a2, "semester": 1},
            ).status_code == 403

            import json as _json

            assert live_client.get("/admin/backups", headers=scoped_adm_hdrs).status_code == 200
            valid_bkp = _json.dumps(
                {
                    "_meta": {
                        "backup_id": str(uuid.uuid4()),
                        "created_at": "2026-11-28T00:00:00Z",
                        "created_by": "live_sysadmin_a",
                        "faflow_version": "3.0.0",
                        "backup_format": "faflow_json_v1",
                        "tables": ["departments"],
                        "department_id": d_a,
                        "backup_scope": "department",
                    },
                    "data": {"departments": []},
                }
            )
            bkp_scoped = live_client.post(
                "/admin/backups/import",
                headers=scoped_adm_hdrs,
                files={"file": ("dept_a.json", valid_bkp, "application/json")},
            )
            assert bkp_scoped.status_code == 201, bkp_scoped.text
            assert bkp_scoped.json()["backup_scope"] == "department"
            assert bkp_scoped.json()["department_id"] == d_a

            other_bkp = _json.dumps(
                {
                    "_meta": {
                        "backup_id": str(uuid.uuid4()),
                        "created_at": "2026-11-28T00:00:00Z",
                        "created_by": "live_sysadmin_a",
                        "faflow_version": "3.0.0",
                        "backup_format": "faflow_json_v1",
                        "tables": ["departments"],
                        "department_id": d_a2,
                        "backup_scope": "department",
                    },
                    "data": {"departments": []},
                }
            )
            bkp_other = live_client.post(
                "/admin/backups/import",
                headers=scoped_adm_hdrs,
                files={"file": ("dept_a2.json", other_bkp, "application/json")},
            )
            assert bkp_other.status_code == 400, bkp_other.text

            assert live_client.get("/campus-duties/metrics", headers=scoped_adm_hdrs).status_code == 200
            assert live_client.post(
                f"/classes/{c_a1}/roll-rule",
                headers=scoped_adm_hdrs,
                json={"prefix": "26LVA", "start_number": 1, "end_number": 10},
            ).status_code == 200
            assert live_client.post(
                f"/classes/{c_a2}/roll-rule",
                headers=scoped_adm_hdrs,
                json={"prefix": "26LVA2", "start_number": 1, "end_number": 10},
            ).status_code == 403

            # 10b. Iter4-Bug-1: scoped ADMIN (sysadmin->ADMIN(d_a) & sa_d1) blocked from cross-dept student attendance submit;
            #      unscoped ADMIN blocked from submit; ADMIN(d_a)/HOD(d_a) blocked from GET /sessions/{d_a2_sess}
            cross_submit_payload = {
                "class_id": c_a2,
                "period_number": 3,
                "attendance_date": today.isoformat(),
                "absent_roll_suffixes": ["001"],
            }
            assert live_client.post(
                "/student-attendance/sessions/submit",
                headers=scoped_adm_hdrs,
                json=cross_submit_payload,
            ).status_code == 403
            assert live_client.post(
                "/student-attendance/sessions/submit",
                headers={"Authorization": f"Bearer {admin_tok}"},
                json=cross_submit_payload,
            ).status_code == 403
            assert live_client.post(
                "/student-attendance/sessions/submit",
                headers=unscoped_adm_hdrs,
                json={
                    "class_id": c_a1,
                    "period_number": 3,
                    "attendance_date": today.isoformat(),
                    "absent_roll_suffixes": ["001"],
                },
            ).status_code == 403
            assert live_client.get(
                f"/student-attendance/sessions/{sess_sub_a2}",
                headers=scoped_adm_hdrs,
            ).status_code == 403
            assert live_client.get(
                f"/student-attendance/sessions/{sess_sub_a2}",
                headers={"Authorization": f"Bearer {hod_a_tok}"},
            ).status_code == 403

            # 10c. Iter4-Bug-2: intelligence endpoints use active_department_id & block unscoped/cross-dept ADMIN
            assert live_client.get(f"/intelligence/live?date={today.isoformat()}", headers=unscoped_adm_hdrs).status_code == 403
            assert live_client.get(f"/intelligence/events?date={today.isoformat()}", headers=unscoped_adm_hdrs).status_code == 403
            assert live_client.get(f"/intelligence/live?date={today.isoformat()}&department_id={d_a2}", headers=scoped_adm_hdrs).status_code == 403
            assert live_client.get(f"/intelligence/events?date={today.isoformat()}&department_id={d_a2}", headers=scoped_adm_hdrs).status_code == 403

            intel_live_ok = live_client.get(
                f"/intelligence/live?date={today.isoformat()}&department_id={d_a}",
                headers=scoped_adm_hdrs,
            )
            assert intel_live_ok.status_code == 200, intel_live_ok.text
            assert [d["department_id"] for d in intel_live_ok.json()["departments"]] == [d_a]

            intel_live_omitted = live_client.get(
                f"/intelligence/live?date={today.isoformat()}",
                headers=scoped_adm_hdrs,
            )
            assert intel_live_omitted.status_code == 200, intel_live_omitted.text
            assert [d["department_id"] for d in intel_live_omitted.json()["departments"]] == [d_a]
            assert intel_live_omitted.json()["conducted_count"] == 0

            intel_ev_ok = live_client.get(
                f"/intelligence/events?date={today.isoformat()}&department_id={d_a}",
                headers=scoped_adm_hdrs,
            )
            assert intel_ev_ok.status_code == 200, intel_ev_ok.text
            assert all(e["department_id"] == d_a for e in intel_ev_ok.json())

            intel_ev_omitted = live_client.get(
                f"/intelligence/events?date={today.isoformat()}",
                headers=scoped_adm_hdrs,
            )
            assert intel_ev_omitted.status_code == 200, intel_ev_omitted.text
            ev_depts = {e["department_id"] for e in intel_ev_omitted.json()}
            assert d_a in ev_depts and d_a2 not in ev_depts

            # 10d. Iter4-Bug-3: scoped ADMIN (sysadmin->ADMIN(d_a) & sa_d1) cannot mutate backup schedule or run full backup
            assert live_client.get("/admin/backups/schedule", headers=scoped_adm_hdrs).status_code == 403
            assert live_client.put(
                "/admin/backups/schedule",
                headers=scoped_adm_hdrs,
                json={"enabled": True, "interval_days": 5},
            ).status_code == 403
            assert live_client.post("/admin/backups/schedule/run-now", headers=scoped_adm_hdrs).status_code == 403
            assert live_client.put(
                "/admin/backups/schedule",
                headers={"Authorization": f"Bearer {admin_tok}"},
                json={"enabled": True, "interval_days": 5},
            ).status_code == 403
            assert live_client.post(
                "/admin/backups/schedule/run-now",
                headers={"Authorization": f"Bearer {admin_tok}"},
            ).status_code == 403
            sys_sched = live_client.put(
                "/admin/backups/schedule",
                headers={"Authorization": f"Bearer {sa_tok}"},
                json={"enabled": True, "interval_days": 7},
            )
            assert sys_sched.status_code == 200, sys_sched.text
            sys_run = live_client.post(
                "/admin/backups/schedule/run-now",
                headers={"Authorization": f"Bearer {sa_tok}"},
            )
            assert sys_run.status_code == 200, sys_run.text
            assert sys_run.json()["backup_type"] == "auto"

            # 11. Iter3-Bug-4: principal -> DEAN (dept=d_a) preserves department_id=d_a on /auth/me & scopes /departments/ and /campus-duties/metrics
            live_client.cookies.clear()
            pr_login = live_client.post(
                "/auth/login",
                json={"identifier": "live_principal_a", "password": "StrongPass1"},
            )
            assert pr_login.status_code == 200, pr_login.text
            pr_tok = pr_login.json()["access_token"]
            sw_dean = live_client.post(
                "/auth/switch-role",
                headers={"Authorization": f"Bearer {pr_tok}"},
                json={"target_role": "DEAN", "department_id": d_a},
            )
            assert sw_dean.status_code == 200, sw_dean.text
            dean_hdrs = {"Authorization": f"Bearer {sw_dean.json()['access_token']}"}
            dean_me = live_client.get("/auth/me", headers=dean_hdrs)
            assert dean_me.status_code == 200, dean_me.text
            assert dean_me.json()["department_id"] == d_a
            dean_depts = live_client.get("/departments/", headers=dean_hdrs)
            assert dean_depts.status_code == 200, dean_depts.text
            assert [d["id"] for d in dean_depts.json()] == [d_a]
            assert live_client.get("/campus-duties/metrics", headers=dean_hdrs).status_code == 200

            # Verify resolve_auth_tenant function returns Tenant B UUID cleanly
            with AppSession() as s:
                resolved = s.execute(
                    text("SELECT public.resolve_auth_tenant(:ident)"),
                    {"ident": "live_teacher_b@test.com"},
                ).scalar_one()
                assert str(resolved) == tenant_b

            # Sanity check: Tenant B teacher JWT also works
            tb_tok = create_access_token(
                build_user_claims(
                    User(id=u_b_teacher, tenant_id=uuid.UUID(tenant_b), role=Role.teacher, email="live_teacher_b@test.com")
                )
            )
            assert live_client.get("/auth/me", headers={"Authorization": f"Bearer {tb_tok}"}).status_code == 200

        assert not exc_records, f"Unexpected unhandled exceptions logged: {[r.getMessage() for r in exc_records]}"
    finally:
        exc_logger.removeHandler(list_handler)
        app.dependency_overrides.clear()
        app.dependency_overrides.update(saved_overrides)
        with admin_eng.begin() as conn:
            conn.execute(text("DELETE FROM system_audit_logs WHERE institution_id IN (SELECT id FROM institutions WHERE short_code IN ('LPGT', 'LPGD'))"))
            conn.execute(text("DELETE FROM feature_entitlements WHERE institution_id IN (SELECT id FROM institutions WHERE short_code IN ('LPGT', 'LPGD'))"))
            conn.execute(text("DELETE FROM biometric_policies WHERE institution_id IN (SELECT id FROM institutions WHERE short_code IN ('LPGT', 'LPGD'))"))
            conn.execute(text("DELETE FROM institutions WHERE short_code IN ('LPGT', 'LPGD')"))
            conn.execute(text("DELETE FROM import_batch_rows WHERE batch_id IN (SELECT id FROM import_batches WHERE file_name = 'live_a2_other_dept.csv')"))
            conn.execute(text("DELETE FROM import_batches WHERE file_name = 'live_a2_other_dept.csv'"))
            conn.execute(text("DELETE FROM system_settings WHERE key IN ('auto_backup_enabled', 'auto_backup_interval_days', 'last_auto_backup_at')"))
            conn.execute(text("DELETE FROM academic_intelligence_events WHERE source_key IN ('live_intel_a1', 'live_intel_a2')"))
            conn.execute(text("DELETE FROM attendance_correction_audits WHERE attendance_session_id IN (SELECT id FROM attendance_sessions WHERE class_id IN (SELECT id FROM classes WHERE name IN ('LIVE-A1', 'LIVE-A2', 'LIVE-SCOPED-A1')))"))
            conn.execute(text("DELETE FROM student_attendance WHERE attendance_session_id IN (SELECT id FROM attendance_sessions WHERE class_id IN (SELECT id FROM classes WHERE name IN ('LIVE-A1', 'LIVE-A2', 'LIVE-SCOPED-A1')))"))
            conn.execute(text("DELETE FROM attendance_sessions WHERE class_id IN (SELECT id FROM classes WHERE name IN ('LIVE-A1', 'LIVE-A2', 'LIVE-SCOPED-A1'))"))
            conn.execute(text("DELETE FROM class_roll_rules WHERE class_id IN (SELECT id FROM classes WHERE name IN ('LIVE-A1', 'LIVE-A2', 'LIVE-SCOPED-A1'))"))
            conn.execute(text("DELETE FROM students WHERE roll_number IN ('LIVEA1001', 'LIVEA2001')"))
            conn.execute(text("DELETE FROM subjects WHERE code IN ('LVSA101', 'LVSA201')"))
            conn.execute(text("DELETE FROM classes WHERE name IN ('LIVE-A1', 'LIVE-A2', 'LIVE-SCOPED-A1')"))
            conn.execute(text("DELETE FROM teacher_credits WHERE teacher_id IN (SELECT id FROM users WHERE email = 'live_teacher_a2@test.com')"))
            conn.execute(text("DELETE FROM audit_logs WHERE actor_user_id IN (SELECT id FROM users WHERE username IN ('live_admin_a', 'live_sysadmin_a', 'live_principal_a', 'live_hod_b') OR email IN ('live_teacher_a@test.com', 'live_teacher_a2@test.com', 'live_teacher_b@test.com', 'live_hod_b@test.com'))"))
            conn.execute(text("DELETE FROM notifications WHERE user_id IN (SELECT id FROM users WHERE username IN ('live_admin_a', 'live_sysadmin_a', 'live_principal_a', 'live_hod_b') OR email IN ('live_teacher_a@test.com', 'live_teacher_a2@test.com', 'live_teacher_b@test.com', 'live_hod_b@test.com'))"))
            conn.execute(text("DELETE FROM users WHERE username IN ('live_admin_a', 'live_sysadmin_a', 'live_principal_a', 'live_hod_b') OR email IN ('live_teacher_a@test.com', 'live_teacher_a2@test.com', 'live_teacher_b@test.com', 'live_hod_b@test.com')"))
            conn.execute(text("DELETE FROM departments WHERE code IN ('LIVE_A', 'LIVE_A2', 'LIVE_B')"))
        admin_eng.dispose()
        app_eng.dispose()
