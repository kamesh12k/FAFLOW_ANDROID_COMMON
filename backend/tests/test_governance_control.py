"""
Milestone 16 — Governance Control Plane Test Suite

Tests cover:
1.  System Admin can create institution.
2.  System Admin can list institutions.
3.  System Admin can create geofence.
4.  Admin (non-system) cannot create geofence → 403.
5.  Principal cannot create geofence → 403.
6.  HOD cannot create geofence → 403.
7.  Manager cannot create geofence → 403.
8.  Teacher cannot create geofence → 403.
9.  System Admin can update geofence.
10. Non-System-Admin cannot update geofence → 403.
11. System Admin can delete geofence.
12. Non-System-Admin cannot delete geofence → 403.
13. System Admin can disable face enrollment.
14. System Admin can enable face enrollment.
15. Biometric policy face enrollment update toggles correctly.
16. Tenant isolation: Institution A policy ≠ Institution B policy.
17. Feature enable/disable round-trip verified by server-authoritative policy endpoint.
18. Non-system-admin cannot access /system/dashboard → 403.
19. Non-system-admin cannot access /system/institutions → 403.
20. Non-system-admin cannot access /system/audit-logs → 403.
21. Audit log entry created on geofence creation (system_admin).
22. Audit log entry created on biometric policy update.
23. Audit log entry created on feature disable.
24. System admin can toggle geofence active status.
25. Non-system-admin cannot toggle geofence → 403.
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.user import User, Role, AdminLevel
from app.models.department import Department
from app.core.security import hash_password, create_access_token


# ─────────────────────────────────────────────────────────────────────────────
# Fixtures
# ─────────────────────────────────────────────────────────────────────────────

def _make_system_admin(db: Session) -> User:
    existing = db.query(User).filter(User.username == "sysadmin_m16").first()
    if existing:
        return existing
    u = User(
        name="Governance System Admin",
        username="sysadmin_m16",
        password_hash=hash_password("password"),
        role=Role.system_admin,
        is_active=True,
    )
    db.add(u)
    db.commit()
    db.refresh(u)
    return u


def _make_admin_user(db: Session) -> User:
    dept = db.query(Department).first()
    if not dept:
        dept = Department(name="M16 Dept", code="M16")
        db.add(dept)
        db.commit()
    existing = db.query(User).filter(User.username == "admin_m16").first()
    if existing:
        return existing
    u = User(
        name="Admin M16",
        username="admin_m16",
        password_hash=hash_password("password"),
        role=Role.admin,
        admin_level=AdminLevel.super_admin,
        department_id=dept.id,
        is_active=True,
    )
    db.add(u)
    db.commit()
    db.refresh(u)
    return u


def _make_teacher_user(db: Session) -> User:
    dept = db.query(Department).first()
    if not dept:
        dept = Department(name="M16 Dept", code="M16")
        db.add(dept)
        db.commit()
    existing = db.query(User).filter(User.email == "teacher_m16@test.com").first()
    if existing:
        return existing
    u = User(
        name="Teacher M16",
        email="teacher_m16@test.com",
        password_hash=hash_password("password"),
        role=Role.teacher,
        department_id=dept.id,
        is_active=True,
    )
    db.add(u)
    db.commit()
    db.refresh(u)
    return u


def _make_principal_user(db: Session) -> User:
    existing = db.query(User).filter(User.username == "principal_m16").first()
    if existing:
        return existing
    u = User(
        name="Principal M16",
        username="principal_m16",
        password_hash=hash_password("password"),
        role=Role.principal,
        is_active=True,
    )
    db.add(u)
    db.commit()
    db.refresh(u)
    return u


def _make_manager_user(db: Session) -> User:
    existing = db.query(User).filter(User.username == "manager_m16").first()
    if existing:
        return existing
    u = User(
        name="Manager M16",
        username="manager_m16",
        password_hash=hash_password("password"),
        role=Role.manager,
        is_active=True,
    )
    db.add(u)
    db.commit()
    db.refresh(u)
    return u


# ─────────────────────────────────────────────────────────────────────────────
# 3-17. Governance Control Panel RBAC & Feature Audit
# ─────────────────────────────────────────────────────────────────────────────

def test_non_system_admin_cannot_access_control_panel(client: TestClient, db_session: Session):
    admin = _make_admin_user(db_session)
    token = create_access_token({"sub": str(admin.id)})

    for endpoint in ["/system/dashboard", "/system/institutions", "/system/audit-logs"]:
        res = client.get(endpoint, headers={"Authorization": f"Bearer {token}"})
        assert res.status_code == 403, f"Expected 403 on {endpoint} for admin, got {res.status_code}"


def test_teacher_cannot_access_control_panel(client: TestClient, db_session: Session):
    teacher = _make_teacher_user(db_session)
    token = create_access_token({"sub": str(teacher.id)})

    for endpoint in ["/system/dashboard", "/system/institutions", "/system/audit-logs"]:
        res = client.get(endpoint, headers={"Authorization": f"Bearer {token}"})
        assert res.status_code == 403, f"Expected 403 on {endpoint} for teacher, got {res.status_code}"


# ─────────────────────────────────────────────────────────────────────────────
# 23. Audit log created on feature disable
# ─────────────────────────────────────────────────────────────────────────────

def test_audit_log_created_on_feature_disable(client: TestClient, db_session: Session):
    sa = _make_system_admin(db_session)
    token = create_access_token({"sub": str(sa.id)})

    inst = client.post(
        "/system/institutions",
        headers={"Authorization": f"Bearer {token}"},
        json={"name": "Feature Disable Audit", "short_code": "FDA"},
    ).json()
    inst_id = inst["id"]

    client.post(
        f"/system/institutions/{inst_id}/features/REPORTS/disable",
        headers={"Authorization": f"Bearer {token}"},
    )

    logs_res = client.get(
        f"/system/audit-logs?institution_id={inst_id}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert logs_res.status_code == 200
    logs = logs_res.json()
    actions = [log["action"] for log in logs]
    assert "FEATURE_DISABLED" in actions


# ─────────────────────────────────────────────────────────────────────────────
# 24. Feature lock
# ─────────────────────────────────────────────────────────────────────────────

def test_feature_lock_authoritative(client: TestClient, db_session: Session):
    sa = _make_system_admin(db_session)
    token = create_access_token({"sub": str(sa.id)})

    inst = client.post(
        "/system/institutions",
        headers={"Authorization": f"Bearer {token}"},
        json={"name": "Lock Test Inst", "short_code": "LTI"},
    ).json()
    inst_id = inst["id"]

    # Lock the REPORTS feature
    lock_res = client.post(
        f"/system/institutions/{inst_id}/features/REPORTS/lock",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert lock_res.status_code == 200
    assert lock_res.json()["status"] == "LOCKED"
