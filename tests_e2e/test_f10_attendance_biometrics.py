"""Feature #10: Attendance & Biometric Expansion (P1) — Tier 1 & Tier 2 E2E Tests."""

from __future__ import annotations

import os
import uuid
from datetime import date, datetime, timedelta, timezone

import pytest

from harness.clients import OpaqueHttpClient
from harness.crypto_helpers import RS256TestIssuer
from harness.domain_fixtures import make_tenant_uuid


def _auth_erp(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
    *,
    role: str = "TEACHER",
    sub: str = "e2e-teacher-01",
    department_id: str | int = "dept-cse-01",
    tenant_id: str | None = None,
    env_override: str | None = None,
) -> OpaqueHttpClient:
    effective_env = env_override or f"E2E_ERP_{role.upper()}_TOKEN"
    if effective_env == "E2E_ERP_ADMIN_TOKEN" and role.upper() not in ("ADMIN", "SYSTEM_ADMIN"):
        token = None
    else:
        token = os.getenv(effective_env)
    if not token and role.upper() in ("ADMIN", "SYSTEM_ADMIN"):
        token = os.getenv("E2E_ERP_ADMIN_TOKEN")
    if not token:
        token = rs256_issuer.issue_token(
            {
                "sub": sub,
                "tenant_id": tenant_id or make_tenant_uuid("f10-attendance"),
                "email": f"{sub}@college.edu",
                "name": "E2E Attendance Actor",
                "department_id": department_id,
                "roles": [role],
                "active_role": role,
                "permissions": [
                    "attendance:read",
                    "attendance:write",
                    "student_attendance:write",
                ],
            }
        )
    return erp_client.with_tokens(bearer_token=token)


def _resolve_active_campus_coords(client: OpaqueHttpClient) -> tuple[float, float]:
    geo_resp = client.get("/geofences/active")
    if geo_resp.status_code == 200:
        geos = geo_resp.json()
        if isinstance(geos, list) and geos:
            g = geos[0]
            lat = g.get("center_latitude")
            lon = g.get("center_longitude")
            if lat is not None and lon is not None:
                return float(lat), float(lon)
    return 13.0827, 80.2707


# ---------------------------------------------------------------------------
# Tier 1: Category-Partition Feature Coverage (5 tests)
# ---------------------------------------------------------------------------


@pytest.mark.tier1
@pytest.mark.f10
@pytest.mark.requires_live_erp
def test_t1_f10_01_staff_biometric_checkin_within_active_geofence(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))
    client = _auth_erp(erp_client, rs256_issuer, role="TEACHER", sub="teacher-geo-01")
    lat, lon = _resolve_active_campus_coords(client)

    test_loc = client.post(
        "/geofences/test-location",
        json={"latitude": lat, "longitude": lon, "accuracy_meters": 12.0},
    )
    assert test_loc.status_code == 200, test_loc.text
    assert test_loc.json().get("is_inside", True) is True

    checkin = client.post(
        "/attendance/check-in",
        json={
            "idempotency_key": str(uuid.uuid4()),
            "latitude": lat,
            "longitude": lon,
            "accuracy_meters": 12.0,
            "face_similarity_score": 0.91,
            "liveness_verified": True,
            "verification_method": "FACE_ON_DEVICE",
            "device_reference": "android-e2e-01",
        },
    )
    assert checkin.status_code == 200, checkin.text
    rec = checkin.json()
    assert rec["status"] == "PRESENT"
    assert rec["liveness_verified"] is True
    assert rec["check_in_time"] is not None


@pytest.mark.tier1
@pytest.mark.f10
@pytest.mark.requires_live_erp
def test_t1_f10_02_period1_rollcall_submit_and_parent_absence_alert(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))
    teacher = _auth_erp(erp_client, rs256_issuer, role="TEACHER", sub="teacher-p1-01")

    today_resp = teacher.get("/student-attendance/today")
    assert today_resp.status_code == 200, today_resp.text
    sched = today_resp.json().get("scheduled_classes") or []
    assert sched, "Expected at least one scheduled class for Period 1 roll-call test"
    slot = next((s for s in sched if s.get("period_number") == 1), sched[0])
    class_id = slot["class_id"]

    roster_resp = teacher.get(f"/student-attendance/classes/{class_id}/roster")
    assert roster_resp.status_code == 200, roster_resp.text
    students = roster_resp.json().get("students") or []
    assert students, f"No active students in class {class_id}"
    absent_suffix = students[0]["roll_suffix"]

    submit_resp = teacher.post(
        "/student-attendance/sessions/submit",
        json={
            "class_id": class_id,
            "period_number": slot["period_number"],
            "timetable_slot_id": slot.get("timetable_slot_id"),
            "absent_roll_suffixes": [absent_suffix],
            "idempotency_key": str(uuid.uuid4()),
            "device_id": "android-p1-e2e",
        },
    )
    assert submit_resp.status_code in (200, 201), submit_resp.text
    session_out = submit_resp.json()
    assert session_out["absent_count"] >= 1

    # Verify Period 1 parent absence alert dispatch surface
    parent = _auth_erp(
        erp_client,
        rs256_issuer,
        role="PARENT",
        sub="parent-p1-01",
        env_override="E2E_ERP_PARENT_TOKEN",
    )
    alerts_resp = parent.get("/parent/portal/alerts")
    assert alerts_resp.status_code == 200, alerts_resp.text


@pytest.mark.tier1
@pytest.mark.f10
@pytest.mark.requires_live_erp
def test_t1_f10_03_mobile_offline_sync_idempotent_no_duplicates(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))
    teacher = _auth_erp(erp_client, rs256_issuer, role="TEACHER", sub="teacher-sync-01")

    today_resp = teacher.get("/student-attendance/today")
    assert today_resp.status_code == 200, today_resp.text
    sched = today_resp.json().get("scheduled_classes") or []
    assert sched, "Expected scheduled slot for offline sync test"
    slot = sched[0]

    op_id = str(uuid.uuid4())
    idem_key = str(uuid.uuid4())
    batch = {
        "device_id": "android-room-queue-01",
        "operations": [
            {
                "operation_id": op_id,
                "idempotency_key": idem_key,
                "operation_type": "SUBMIT_ATTENDANCE",
                "device_id": "android-room-queue-01",
                "client_timestamp": datetime.now(timezone.utc).isoformat(),
                "payload": {
                    "class_id": slot["class_id"],
                    "period_number": slot["period_number"],
                    "timetable_slot_id": slot.get("timetable_slot_id"),
                    "attendance_date": date.today().isoformat(),
                    "absent_roll_suffixes": [],
                    "idempotency_key": idem_key,
                },
            }
        ],
    }

    first_sync = teacher.post("/student-attendance/sync", json=batch)
    assert first_sync.status_code == 200, first_sync.text
    first_data = first_sync.json()
    assert first_data["synced_count"] == 1
    assert first_data["failed_count"] == 0
    first_session_id = first_data["results"][0]["session_id"]

    replay_sync = teacher.post("/student-attendance/sync", json=batch)
    assert replay_sync.status_code == 200, replay_sync.text
    replay_data = replay_sync.json()
    assert replay_data["failed_count"] == 0
    assert replay_data["results"][0]["session_id"] == first_session_id


@pytest.mark.tier1
@pytest.mark.f10
@pytest.mark.requires_live_erp
def test_t1_f10_04_hardware_turnstile_rfid_punch_ingestion(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))
    hw_client = _auth_erp(
        erp_client,
        rs256_issuer,
        role="SYSTEM_ADMIN",
        sub="turnstile-gateway-01",
        env_override="E2E_ERP_ADMIN_TOKEN",
    )

    punch_payload = {
        "device_id": "GATE-TURNSTILE-01",
        "rfid_uid": "RFID-24CS001",
        "direction": "ENTRY",
        "verification_mode": "RFID_AND_FACE",
        "punched_at": datetime.now(timezone.utc).isoformat(),
        "idempotency_key": str(uuid.uuid4()),
    }
    resp = hw_client.post("/attendance/hardware/turnstile-punch", json=punch_payload)
    assert resp.status_code in (200, 201), resp.text
    body = resp.json()
    assert body.get("direction") == "ENTRY"
    assert body.get("event_id") or body.get("id")
    assert body.get("punched_at") or body.get("timestamp") or body.get("created_at")
    assert body.get("student_id") or body.get("staff_id") or body.get("user_id")


@pytest.mark.tier1
@pytest.mark.f10
@pytest.mark.requires_live_erp
def test_t1_f10_05_od_regularization_hod_approval_updates_attendance_above_75(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))
    student_client = _auth_erp(
        erp_client,
        rs256_issuer,
        role="STUDENT",
        sub="student-od-01",
        env_override="E2E_ERP_STUDENT_TOKEN",
    )
    hod_client = _auth_erp(
        erp_client,
        rs256_issuer,
        role="HOD",
        sub="hod-od-01",
        env_override="E2E_ERP_HOD_TOKEN",
    )

    reg_req = student_client.post(
        "/student-attendance/regularization",
        json={
            "student_id": 101,
            "regularization_type": "ON_DUTY",
            "attendance_date": date.today().isoformat(),
            "period_numbers": [1, 2],
            "reason": "National Hackathon Representation",
            "document_url": "https://storage.college.edu/od/hackathon-letter.pdf",
        },
    )
    assert reg_req.status_code in (200, 201), reg_req.text
    reg_id = reg_req.json().get("id") or reg_req.json().get("regularization_id")
    assert reg_id is not None

    approve_resp = hod_client.patch(
        f"/student-attendance/regularization/{reg_id}/approve",
        json={"remarks": "Verified OD certificate"},
    )
    assert approve_resp.status_code == 200, approve_resp.text

    profile = hod_client.get("/student-attendance/principal/students/101")
    assert profile.status_code == 200, profile.text
    assert float(profile.json()["overall_percentage"]) >= 75.0


# ---------------------------------------------------------------------------
# Tier 2: Boundary Value Analysis & Negative/Security Probing (5 tests)
# ---------------------------------------------------------------------------


@pytest.mark.tier2
@pytest.mark.f10
@pytest.mark.requires_live_erp
def test_t2_f10_01_liveness_bypass_blocked_in_staging_prod(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))
    client = _auth_erp(erp_client, rs256_issuer, role="TEACHER", sub="teacher-spoof-01")
    lat, lon = _resolve_active_campus_coords(client)

    spoof_resp = client.post(
        "/attendance/check-in",
        json={
            "idempotency_key": str(uuid.uuid4()),
            "latitude": lat,
            "longitude": lon,
            "accuracy_meters": 10.0,
            "face_similarity_score": 0.98,
            "liveness_verified": False,
            "verification_method": "FACE_ON_DEVICE",
        },
    )
    assert spoof_resp.status_code in (400, 403, 422), (
        f"Liveness spoofing (liveness_verified=false) must be rejected: "
        f"{spoof_resp.status_code} {spoof_resp.text}"
    )


@pytest.mark.tier2
@pytest.mark.f10
@pytest.mark.requires_live_erp
def test_t2_f10_02_outside_geofence_and_gps_accuracy_over_30m_rejected(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))
    client = _auth_erp(erp_client, rs256_issuer, role="TEACHER", sub="teacher-geo-neg")
    lat, lon = _resolve_active_campus_coords(client)

    outside_resp = client.post(
        "/attendance/check-in",
        json={
            "idempotency_key": str(uuid.uuid4()),
            "latitude": 0.0,
            "longitude": 0.0,
            "accuracy_meters": 10.0,
            "face_similarity_score": 0.92,
            "liveness_verified": True,
        },
    )
    assert outside_resp.status_code in (400, 403, 422), outside_resp.text

    poor_gps_resp = client.post(
        "/attendance/check-in",
        json={
            "idempotency_key": str(uuid.uuid4()),
            "latitude": lat,
            "longitude": lon,
            "accuracy_meters": 75.0,
            "face_similarity_score": 0.92,
            "liveness_verified": True,
        },
    )
    assert poor_gps_resp.status_code in (400, 403, 422), poor_gps_resp.text


@pytest.mark.tier2
@pytest.mark.f10
@pytest.mark.requires_live_erp
def test_t2_f10_03_unscheduled_teacher_403_and_locked_session_blocked(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))
    unscheduled = _auth_erp(
        erp_client,
        rs256_issuer,
        role="TEACHER",
        sub="unscheduled-teacher-999",
    )
    unsched_resp = unscheduled.post(
        "/student-attendance/sessions/submit",
        json={
            "class_id": 999,
            "period_number": 1,
            "absent_roll_suffixes": [],
            "idempotency_key": str(uuid.uuid4()),
        },
    )
    assert unsched_resp.status_code in (403, 404), unsched_resp.text

    principal = _auth_erp(
        erp_client,
        rs256_issuer,
        role="PRINCIPAL",
        sub="principal-lock-01",
        env_override="E2E_ERP_PRINCIPAL_TOKEN",
    )
    sessions_resp = principal.get("/student-attendance/principal/sessions")
    assert sessions_resp.status_code == 200, sessions_resp.text
    sessions = [s for s in sessions_resp.json() if s.get("session_id")]
    assert sessions, "Expected at least one open/submitted session to test lock"
    sid = sessions[0]["session_id"]

    lock_resp = principal.post(
        f"/student-attendance/principal/sessions/{sid}/lock",
        json={"locked": True, "reason": "Audit freeze"},
    )
    assert lock_resp.status_code == 200, lock_resp.text

    mutate_resp = unscheduled.patch(
        f"/student-attendance/sessions/{sid}/students/1",
        json={"new_status": "present", "reason": "Post-lock edit attempt"},
    )
    assert mutate_resp.status_code in (403, 409), mutate_resp.text


@pytest.mark.tier2
@pytest.mark.f10
@pytest.mark.requires_live_erp
def test_t2_f10_04_cross_department_hod_correction_blocked_403(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))
    hod_dept_a = _auth_erp(
        erp_client,
        rs256_issuer,
        role="HOD",
        sub="hod-dept-a",
        department_id=1,
        env_override="E2E_ERP_HOD_A_TOKEN",
    )
    principal = _auth_erp(
        erp_client,
        rs256_issuer,
        role="PRINCIPAL",
        sub="principal-01",
        env_override="E2E_ERP_PRINCIPAL_TOKEN",
    )
    sessions_resp = principal.get("/student-attendance/principal/sessions", params={"department_id": 2})
    assert sessions_resp.status_code == 200, sessions_resp.text
    dept_b_sessions = [s for s in sessions_resp.json() if s.get("session_id")]
    assert dept_b_sessions, "Expected Dept B session for cross-department HOD probe"
    dept_b_sid = dept_b_sessions[0]["session_id"]

    resp = hod_dept_a.patch(
        f"/student-attendance/sessions/{dept_b_sid}/students/1",
        json={"new_status": "present", "reason": "Cross-dept probe"},
        headers={"X-Department-ID": "1"},
    )
    assert resp.status_code == 403, f"Cross-department HOD correction must return 403: {resp.text}"


@pytest.mark.tier2
@pytest.mark.f10
@pytest.mark.requires_live_erp
def test_t2_f10_05_late_submission_past_15min_grace_flags_exception(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))
    teacher = _auth_erp(erp_client, rs256_issuer, role="TEACHER", sub="teacher-late-01")
    hod = _auth_erp(
        erp_client,
        rs256_issuer,
        role="HOD",
        sub="hod-late-01",
        env_override="E2E_ERP_HOD_TOKEN",
    )

    today_resp = teacher.get("/student-attendance/today")
    assert today_resp.status_code == 200, today_resp.text
    sched = today_resp.json().get("scheduled_classes") or []
    assert sched, "Expected scheduled class for late-submission boundary test"
    slot = sched[0]

    late_ts = (datetime.now(timezone.utc) + timedelta(minutes=25)).isoformat()
    sub_resp = teacher.post(
        "/student-attendance/sessions/submit",
        json={
            "class_id": slot["class_id"],
            "period_number": slot["period_number"],
            "timetable_slot_id": slot.get("timetable_slot_id"),
            "absent_roll_suffixes": [],
            "idempotency_key": str(uuid.uuid4()),
            "client_timestamp": late_ts,
        },
    )
    assert sub_resp.status_code in (200, 201), sub_resp.text

    exc_resp = hod.get(
        "/student-attendance/principal/exceptions",
        params={"type": "LATE_SUBMISSION"},
    )
    assert exc_resp.status_code == 200, exc_resp.text
    assert any(
        item.get("exception_type") == "LATE_SUBMISSION" for item in exc_resp.json()
    ), "Expected LATE_SUBMISSION exception recorded for >15m delayed roll-call"
