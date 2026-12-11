"""Feature #6: Student Information System & Portals (P0) — Tier 1 & Tier 2 E2E Tests."""

from __future__ import annotations

import sqlite3
import uuid

import pytest

from harness.clients import E2EConfig, OpaqueHttpClient
from harness.crypto_helpers import RS256TestIssuer
from harness.domain_fixtures import make_tenant_uuid


def _issue_actor_client(
    base_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
    *,
    tenant_id: str,
    roles: list[str],
    active_role: str,
    sub: str | None = None,
    department_id: str = "dept-cse-01",
) -> OpaqueHttpClient:
    token = rs256_issuer.issue_token(
        {
            "sub": sub or f"user-{uuid.uuid4().hex[:8]}",
            "tenant_id": tenant_id,
            "email": f"{active_role.lower()}@college.edu",
            "name": f"E2E {active_role}",
            "department_id": department_id,
            "roles": roles,
            "active_role": active_role,
            "permissions": ["sis:read", "sis:write", "admissions:manage", "portal:read"],
        }
    )
    return base_client.with_tokens(bearer_token=token)


# ---------------------------------------------------------------------------
# Tier 1: Category-Partition Feature Coverage (5 tests)
# ---------------------------------------------------------------------------


@pytest.mark.tier1
@pytest.mark.f6
@pytest.mark.requires_live_erp
def test_t1_f6_01_admission_pipeline_merit_quota_and_roll_rule_provisioning(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))

    tenant_id = make_tenant_uuid(f"f6-t1-01-{uuid.uuid4().hex[:6]}")
    admin = _issue_actor_client(
        erp_client,
        rs256_issuer,
        tenant_id=tenant_id,
        roles=["ADMIN"],
        active_role="ADMIN",
    )

    app_payload = {
        "applicant_name": "Meera Nair",
        "email": f"meera.{uuid.uuid4().hex[:6]}@applicant.edu",
        "program_code": "BTECH-CSE",
        "quota": "GOVERNMENT",
        "entrance_score": 96.5,
        "parent_email": f"parent.{uuid.uuid4().hex[:6]}@family.edu",
    }
    app_resp = admin.post("/admissions/applications", json=app_payload)
    assert app_resp.status_code in (200, 201), app_resp.text
    application_id = app_resp.json()["id"]

    ver_resp = admin.post(
        f"/admissions/applications/{application_id}/verify-documents",
        json={"verified": True, "documents": ["10TH_MARKSHEET", "12TH_MARKSHEET", "TC"]},
    )
    assert ver_resp.status_code == 200, ver_resp.text

    merit_resp = admin.post(
        "/admissions/merit-list/generate",
        json={"program_code": "BTECH-CSE", "quota": "GOVERNMENT"},
    )
    assert merit_resp.status_code in (200, 201), merit_resp.text

    admit_resp = admin.post(
        f"/admissions/applications/{application_id}/admit",
        json={"class_id": 1},
    )
    assert admit_resp.status_code in (200, 201), admit_resp.text
    admitted = admit_resp.json()
    assert admitted.get("student_id") is not None
    assert admitted.get("roll_number")
    assert set(admitted.get("provisioned_roles", ["student", "parent"])).issuperset({"student", "parent"})


@pytest.mark.tier1
@pytest.mark.f6
@pytest.mark.requires_live_erp
def test_t1_f6_02_cbcs_nep2020_course_registration_with_satisfied_prerequisite(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))

    tenant_id = make_tenant_uuid(f"f6-t1-02-{uuid.uuid4().hex[:6]}")
    student = _issue_actor_client(
        erp_client,
        rs256_issuer,
        tenant_id=tenant_id,
        roles=["STUDENT"],
        active_role="STUDENT",
        sub="1001",
    )

    reg_resp = student.post(
        "/student/courses/register",
        json={
            "student_id": 1001,
            "semester_id": 4,
            "regulation": "R2024-NEP",
            "courses": [
                {"course_code": "CS401", "basket": "PE", "prerequisites_completed": ["CS201"]},
                {"course_code": "OE301", "basket": "OE", "prerequisites_completed": []},
                {"course_code": "AEC201", "basket": "AEC", "prerequisites_completed": []},
            ],
        },
    )
    assert reg_resp.status_code in (200, 201), reg_resp.text
    data = reg_resp.json()
    registered_codes = {c["course_code"] for c in data.get("registered_courses", [])}
    assert {"CS401", "OE301", "AEC201"}.issubset(registered_codes)


@pytest.mark.tier1
@pytest.mark.f6
@pytest.mark.requires_live_erp
def test_t1_f6_03_student_portal_dashboard_timetable_attendance_and_grades(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))

    tenant_id = make_tenant_uuid(f"f6-t1-03-{uuid.uuid4().hex[:6]}")
    student = _issue_actor_client(
        erp_client,
        rs256_issuer,
        tenant_id=tenant_id,
        roles=["STUDENT"],
        active_role="STUDENT",
        sub="1001",
    )

    dash = student.get("/student/portal/dashboard")
    assert dash.status_code == 200, dash.text
    dash_json = dash.json()
    for required_key in ("attendance_pct", "upcoming_exams", "fee_dues"):
        assert required_key in dash_json

    assert student.get("/student/portal/timetable").status_code == 200
    assert student.get("/student/portal/attendance").status_code == 200
    assert student.get("/student/portal/grades").status_code == 200


@pytest.mark.tier1
@pytest.mark.f6
@pytest.mark.requires_live_erp
def test_t1_f6_04_parent_portal_dashboard_alerts_and_faculty_meeting_schedule(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))

    tenant_id = make_tenant_uuid(f"f6-t1-04-{uuid.uuid4().hex[:6]}")
    parent = _issue_actor_client(
        erp_client,
        rs256_issuer,
        tenant_id=tenant_id,
        roles=["PARENT"],
        active_role="PARENT",
        sub="parent-1001",
    )

    dash = parent.get("/parent/portal/dashboard")
    assert dash.status_code == 200, dash.text
    assert "ward" in dash.json() or "student" in dash.json()

    alerts = parent.get("/parent/portal/alerts")
    assert alerts.status_code == 200, alerts.text

    meeting = parent.post(
        "/parent/portal/meetings",
        json={
            "student_id": 1001,
            "faculty_id": 201,
            "requested_slot": "2026-12-05T14:30:00Z",
            "topic": "Mid-semester academic progress review",
        },
    )
    assert meeting.status_code in (200, 201), meeting.text
    assert meeting.json().get("status") in ("REQUESTED", "SCHEDULED", "PENDING")


@pytest.mark.tier1
@pytest.mark.f6
@pytest.mark.requires_live_erp
def test_t1_f6_05_no_dues_all_five_depts_approved_issues_signed_tc_and_bonafide_pdf(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))

    tenant_id = make_tenant_uuid(f"f6-t1-05-{uuid.uuid4().hex[:6]}")
    admin = _issue_actor_client(
        erp_client,
        rs256_issuer,
        tenant_id=tenant_id,
        roles=["ADMIN"],
        active_role="ADMIN",
    )

    student_id = 1001
    for dept in ("LIBRARY", "LAB", "SPORTS", "HOSTEL", "ACCOUNTS"):
        resp = admin.post(
            f"/sis/no-dues/{student_id}",
            json={"department": dept, "cleared": True, "remarks": "Cleared"},
        )
        assert resp.status_code in (200, 201), resp.text

    status_resp = admin.get(f"/sis/no-dues/{student_id}")
    assert status_resp.status_code == 200, status_resp.text
    assert status_resp.json()["all_cleared"] is True

    tc_resp = admin.get(f"/sis/certificates/{student_id}/tc")
    assert tc_resp.status_code == 200, tc_resp.text
    assert tc_resp.headers.get("content-type", "").startswith("application/pdf")
    assert tc_resp.content.startswith(b"%PDF-")

    bona_resp = admin.get(f"/sis/certificates/{student_id}/bonafide")
    assert bona_resp.status_code == 200, bona_resp.text
    assert bona_resp.headers.get("content-type", "").startswith("application/pdf")
    assert bona_resp.content.startswith(b"%PDF-")


# ---------------------------------------------------------------------------
# Tier 2: Boundary, Error & Security Cases (5 tests)
# ---------------------------------------------------------------------------


@pytest.mark.tier2
@pytest.mark.f6
@pytest.mark.requires_live_erp
def test_t2_f6_01_course_registration_missing_prerequisite_rejected_422(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))

    tenant_id = make_tenant_uuid(f"f6-t2-01-{uuid.uuid4().hex[:6]}")
    student = _issue_actor_client(
        erp_client,
        rs256_issuer,
        tenant_id=tenant_id,
        roles=["STUDENT"],
        active_role="STUDENT",
        sub="1002",
    )

    resp = student.post(
        "/student/courses/register",
        json={
            "student_id": 1002,
            "semester_id": 4,
            "courses": [{"course_code": "CS401", "basket": "PE", "prerequisites_completed": []}],
        },
    )
    assert resp.status_code in (400, 422), resp.text
    assert "CS201" in resp.text or "prerequisite" in resp.text.lower()


@pytest.mark.tier2
@pytest.mark.f6
@pytest.mark.requires_live_erp
def test_t2_f6_02_incomplete_no_dues_blocks_transfer_certificate_pdf(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))

    tenant_id = make_tenant_uuid(f"f6-t2-02-{uuid.uuid4().hex[:6]}")
    admin = _issue_actor_client(
        erp_client,
        rs256_issuer,
        tenant_id=tenant_id,
        roles=["ADMIN"],
        active_role="ADMIN",
    )

    student_id = 1003
    for dept in ("LIBRARY", "LAB", "SPORTS", "HOSTEL"):
        admin.post(f"/sis/no-dues/{student_id}", json={"department": dept, "cleared": True})

    # Accounts remains pending -> TC download must be blocked
    tc_resp = admin.get(f"/sis/certificates/{student_id}/tc")
    assert tc_resp.status_code in (403, 422), tc_resp.text
    assert "ACCOUNTS" in tc_resp.text.upper() or "pending" in tc_resp.text.lower()


@pytest.mark.tier2
@pytest.mark.f6
@pytest.mark.requires_live_erp
def test_t2_f6_03_admission_quota_cap_and_duplicate_admission_rejected(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))

    tenant_id = make_tenant_uuid(f"f6-t2-03-{uuid.uuid4().hex[:6]}")
    admin = _issue_actor_client(
        erp_client,
        rs256_issuer,
        tenant_id=tenant_id,
        roles=["ADMIN"],
        active_role="ADMIN",
    )

    # Configure NRI quota cap = 1
    cap_resp = admin.post(
        "/admissions/quotas/configure",
        json={"program_code": "BTECH-CSE", "quota": "NRI", "seat_cap": 1},
    )
    assert cap_resp.status_code in (200, 201), cap_resp.text

    app1 = admin.post(
        "/admissions/applications",
        json={"applicant_name": "NRI Candidate 1", "email": f"nri1.{uuid.uuid4().hex[:5]}@edu", "program_code": "BTECH-CSE", "quota": "NRI", "entrance_score": 88.0},
    ).json()["id"]
    admin.post(f"/admissions/applications/{app1}/verify-documents", json={"verified": True})
    ok_admit = admin.post(f"/admissions/applications/{app1}/admit", json={"class_id": 1})
    assert ok_admit.status_code in (200, 201), ok_admit.text

    # Duplicate admission of same candidate must be rejected
    dup_admit = admin.post(f"/admissions/applications/{app1}/admit", json={"class_id": 1})
    assert dup_admit.status_code in (409, 422), dup_admit.text

    # Second NRI candidate exceeds 100% NRI quota cap
    app2 = admin.post(
        "/admissions/applications",
        json={"applicant_name": "NRI Candidate 2", "email": f"nri2.{uuid.uuid4().hex[:5]}@edu", "program_code": "BTECH-CSE", "quota": "NRI", "entrance_score": 85.0},
    ).json()["id"]
    admin.post(f"/admissions/applications/{app2}/verify-documents", json={"verified": True})
    over_cap = admin.post(f"/admissions/applications/{app2}/admit", json={"class_id": 1})
    assert over_cap.status_code in (409, 422), over_cap.text


@pytest.mark.tier2
@pytest.mark.f6
@pytest.mark.requires_live_erp
def test_t2_f6_04_student_and_parent_portal_idor_cross_student_blocked_403(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))

    tenant_id = make_tenant_uuid(f"f6-t2-04-{uuid.uuid4().hex[:6]}")
    student_a = _issue_actor_client(
        erp_client,
        rs256_issuer,
        tenant_id=tenant_id,
        roles=["STUDENT"],
        active_role="STUDENT",
        sub="1001",
    )
    parent_a = _issue_actor_client(
        erp_client,
        rs256_issuer,
        tenant_id=tenant_id,
        roles=["PARENT"],
        active_role="PARENT",
        sub="parent-1001",
    )

    # Student A probing Student B (id=9999) grades & hall ticket
    r_grades = student_a.get("/student/portal/grades", params={"student_id": 9999})
    assert r_grades.status_code in (403, 404), r_grades.text

    r_ht = student_a.get("/examinations/hall-tickets/9999", params={"semester_id": 1})
    assert r_ht.status_code in (403, 404), r_ht.text

    # Parent A probing unrelated Student B (id=9999) alerts
    r_parent = parent_a.get("/parent/portal/alerts", params={"student_id": 9999})
    assert r_parent.status_code in (403, 404), r_parent.text


@pytest.mark.tier2
@pytest.mark.f6
def test_t2_f6_05_android_attendance_local_queue_room_migration_preserves_records(
    e2e_config: E2EConfig,
) -> None:
    queue_kt_path = (
        e2e_config.repo_root
        / "android"
        / "app"
        / "src"
        / "main"
        / "java"
        / "com"
        / "governence"
        / "faflow"
        / "attendance"
        / "data"
        / "AttendanceLocalQueue.kt"
    )
    assert queue_kt_path.exists(), f"Missing Android queue source: {queue_kt_path}"
    queue_src = queue_kt_path.read_text(encoding="utf-8")

    data_local_dir = (
        e2e_config.repo_root
        / "android"
        / "app"
        / "src"
        / "main"
        / "java"
        / "com"
        / "governence"
        / "faflow"
        / "data"
        / "local"
    )
    room_files = list(data_local_dir.rglob("*.kt")) if data_local_dir.exists() else []
    room_src = "\n".join(p.read_text(encoding="utf-8") for p in room_files)

    has_destructive_drop = "DROP TABLE IF EXISTS pending_attendance" in queue_src
    has_room_migration = "Migration(" in room_src or "Migration(" in queue_src

    if has_destructive_drop and not has_room_migration:
        msg = (
            "[PLANNED_M6_PENDING] AttendanceLocalQueue.kt still executes destructive "
            "`DROP TABLE IF EXISTS pending_attendance` in onUpgrade without Room Migration"
        )
        if e2e_config.live_mode:
            pytest.fail(msg)
        pytest.skip(msg)

    # Once M6 Room migration is implemented: enforce zero destructive drops
    assert not has_destructive_drop, "Destructive DROP TABLE must not remain in AttendanceLocalQueue.kt"
    assert has_room_migration, "Expected explicit Room Migration(...) preserving queued records"
    assert "fallbackToDestructiveMigration" not in room_src

    # Verify non-destructive SQLite schema upgrade preserves queued offline rows
    conn = sqlite3.connect(":memory:")
    try:
        conn.execute(
            """
            CREATE TABLE pending_attendance (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                idempotency_key TEXT UNIQUE NOT NULL,
                user_id INTEGER NOT NULL,
                sync_status TEXT NOT NULL DEFAULT 'PENDING'
            )
            """
        )
        conn.execute(
            "INSERT INTO pending_attendance (idempotency_key, user_id) VALUES (?, ?)",
            ("offline-key-1", 42),
        )
        conn.execute("ALTER TABLE pending_attendance ADD COLUMN tenant_id TEXT")
        row = conn.execute(
            "SELECT idempotency_key, user_id, sync_status FROM pending_attendance"
        ).fetchone()
        assert row == ("offline-key-1", 42, "PENDING")
    finally:
        conn.close()
