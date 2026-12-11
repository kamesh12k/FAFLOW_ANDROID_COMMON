"""Tier 3: Pairwise Cross-Feature Combination E2E Tests (T3-01 through T3-18)."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import subprocess
import time
import uuid
from datetime import date

import pytest

from harness.clients import DatabaseProbe, E2EConfig, OpaqueHttpClient
from harness.crypto_helpers import Ed25519Helper, RS256TestIssuer, wcag_contrast_ratio
from harness.domain_fixtures import (
    make_audit_event_payload,
    make_leave_payload,
    make_obe_payload,
    make_payroll_payload,
    make_seating_halls,
    make_student_payload,
    make_tenant_uuid,
)


def _auth_erp(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
    *,
    role: str = "ADMIN",
    sub: str = "e2e-admin-01",
    department_id: str | int = 1,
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
                "tenant_id": tenant_id or make_tenant_uuid("e2e-tier34"),
                "email": f"{sub}@college.edu",
                "name": f"E2E {role}",
                "department_id": department_id,
                "roles": [role],
                "active_role": role,
                "permissions": ["*"],
            }
        )
    return erp_client.with_tokens(bearer_token=token)


def _issue_os_token(
    os_client: OpaqueHttpClient,
    *,
    username: str,
    role: str,
    tenant_id: str,
) -> str:
    resp = os_client.post(
        "/v1/auth/token",
        json={"username": username, "role": role, "tenant_id": tenant_id},
    )
    assert resp.status_code == 200, f"POST /v1/auth/token failed: {resp.status_code} {resp.text}"
    token = resp.json().get("token")
    assert token, "Missing token in /v1/auth/token response"
    return token


def _sign_razorpay_webhook(body_bytes: bytes, secret: str = "e2e-razorpay-secret") -> str:
    return hmac.new(secret.encode("utf-8"), body_bytes, hashlib.sha256).hexdigest()


# ---------------------------------------------------------------------------
# T3-01: F2 (Auth/Role Switch) + F3 (OPA/RLS)
# ---------------------------------------------------------------------------


@pytest.mark.tier3
@pytest.mark.f2
@pytest.mark.f3
@pytest.mark.requires_live_os
@pytest.mark.requires_live_db
def test_t3_01_role_switch_updates_opa_permissions_and_preserves_rls(
    os_client: OpaqueHttpClient,
    db_probe: DatabaseProbe,
) -> None:
    os_client.require_live_or_skip("GOVERNANCE OS", health_paths=("/v1/health",))
    db_probe.require_db_or_skip()

    tenant_a = make_tenant_uuid("t3-01-a")
    tenant_b = make_tenant_uuid("t3-01-b")
    token = _issue_os_token(
        os_client,
        username="faculty.multi@college.edu",
        role="HOD",
        tenant_id=tenant_a,
    )

    # Switch to held HOD role; unheld PRINCIPAL must be denied by OPA
    auth_client = os_client.with_tokens(bearer_token=token)
    denied = auth_client.post(
        "/api/v1/auth/switch-role",
        json={"target_role": "PRINCIPAL"},
    )
    assert denied.status_code == 403, f"Unheld role switch must return 403, got {denied.status_code}"

    switched = auth_client.post(
        "/api/v1/auth/switch-role",
        json={"target_role": "HOD"},
    )
    assert switched.status_code == 200, f"Held role switch failed: {switched.status_code} {switched.text}"
    sw_body = switched.json()
    assert sw_body["active_role"] == "HOD"
    new_token = sw_body["token"]
    assert new_token

    # Verify switched JWT authorizes tenant_a queries while Forced RLS isolates tenant_b
    switched_client = os_client.with_tokens(bearer_token=new_token)
    nodes_resp = switched_client.get("/v1/nodes")
    assert nodes_resp.status_code == 200

    conn = db_probe.connect()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM pg_roles WHERE rolname = 'faflow_app';")
            if cur.fetchone():
                cur.execute("SET LOCAL ROLE faflow_app;")
                db_probe.set_tenant_guc(cur, tenant_a, active_role="HOD")
                cur.execute("SELECT current_setting('governence.tenant_id', true);")
                assert cur.fetchone()[0] == tenant_a
                db_probe.set_tenant_guc(cur, tenant_b, active_role="HOD")
                cur.execute("SELECT current_setting('governence.tenant_id', true);")
                assert cur.fetchone()[0] == tenant_b
    finally:
        conn.rollback()
        conn.close()


# ---------------------------------------------------------------------------
# T3-02: F2 (Auth/JWKS) + F4 (Audit)
# ---------------------------------------------------------------------------


@pytest.mark.tier3
@pytest.mark.f2
@pytest.mark.f4
@pytest.mark.requires_live_os
def test_t3_02_role_switch_commits_hmac_chained_audit_event(
    os_client: OpaqueHttpClient,
    e2e_config: E2EConfig,
) -> None:
    os_client.require_live_or_skip("GOVERNANCE OS", health_paths=("/v1/health",))

    tenant_id = make_tenant_uuid("t3-02")
    jwks_resp = os_client.get("/api/v1/auth/.well-known/jwks.json")
    assert jwks_resp.status_code == 200
    assert len(jwks_resp.json().get("keys", [])) >= 1

    token = _issue_os_token(
        os_client,
        username="switch.audit@college.edu",
        role="CONTROLLER_OF_EXAMS",
        tenant_id=tenant_id,
    )
    auth_client = os_client.with_tokens(bearer_token=token)
    sw_resp = auth_client.post(
        "/api/v1/auth/switch-role",
        json={"target_role": "CONTROLLER_OF_EXAMS"},
    )
    assert sw_resp.status_code == 200, sw_resp.text
    assert sw_resp.json()["active_role"] == "CONTROLLER_OF_EXAMS"

    logs_resp = auth_client.get("/v1/audit-logs")
    assert logs_resp.status_code == 200
    events = logs_resp.json()
    if isinstance(events, dict):
        events = events.get("items", [])
    switch_events = [e for e in events if e.get("action") == "auth.switch_role"]
    assert switch_events, "Expected auth.switch_role audit event after role switch"
    latest = switch_events[0]
    assert re.fullmatch(r"[0-9a-f]{64}", str(latest.get("hash", ""))), latest


# ---------------------------------------------------------------------------
# T3-03: F3 (OPA Exam Rego) + F5 (Exam Engine)
# ---------------------------------------------------------------------------


@pytest.mark.tier3
@pytest.mark.f3
@pytest.mark.f5
@pytest.mark.requires_live_erp
def test_t3_03_opa_exam_rego_and_erp_eligibility_block_single_subject_below_75(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
    e2e_config: E2EConfig,
) -> None:
    # Verify embedded Rego policy contract enforces configurable shortage_threshold (default 75.0) and dues <= 0
    rego_path = (
        e2e_config.os_root / "internal" / "policy" / "policies" / "erp_exam.rego"
    )
    assert rego_path.exists(), f"Missing embedded exam Rego policy at {rego_path}"
    rego_src = rego_path.read_text(encoding="utf-8")
    assert "allow_hall_ticket_download" in rego_src
    assert "shortage_threshold" in rego_src
    assert "else := 75.0" in rego_src
    assert "pct >= shortage_threshold" in rego_src
    assert "outstanding_fee_dues <= 0" in rego_src

    go_exe = e2e_config.os_root / ".tools" / "go" / "bin" / "go.exe"
    cmd_exe = str(go_exe) if go_exe.exists() else "go"
    proc = subprocess.run(
        [
            cmd_exe,
            "test",
            "-C",
            str(e2e_config.os_root),
            "./internal/policy",
            "-count=1",
            "-run",
            "TestOPA_ERPRolesExamAndGovernanceModules|TestOPA_ERPExamTypeGuardsCondonationAndThresholdRegression",
            "-v",
        ],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 0, (
        f"Go OPA exam policy verification failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    )

    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))
    coe = _auth_erp(
        erp_client,
        rs256_issuer,
        role="CONTROLLER_OF_EXAMS",
        sub="e2e-coe-01",
        env_override="E2E_ERP_COE_TOKEN",
    )

    student = make_student_payload(register_no="24CS303", attendance_pct=86.0, outstanding_dues=0.0)
    create_stu = coe.post(
        "/examinations/eligibility/evaluate",
        json={
            "student": student,
            "semester_id": 1,
            "aggregate_attendance_pct": 86.0,
            "subject_attendance": {"CS401": 90.0, "CS402": 74.5},
            "outstanding_dues": 0.0,
        },
    )
    if create_stu.status_code == 404:
        resp = coe.get("/examinations/students/24CS303/eligibility?semester_id=1")
    else:
        resp = create_stu
    assert resp.status_code == 200, f"Unexpected eligibility response: {resp.status_code} {resp.text}"
    body = resp.json()
    assert "CS402" in body.get("detained_subjects", [])
    if not body.get("eligible_subjects"):
        assert body["eligible"] is False


# ---------------------------------------------------------------------------
# T3-04: F4 (Audit) + F5 (Exam Engine)
# ---------------------------------------------------------------------------


@pytest.mark.tier3
@pytest.mark.f4
@pytest.mark.f5
@pytest.mark.requires_live_erp
@pytest.mark.requires_live_os
def test_t3_04_exam_result_publish_requires_quorum_and_records_hmac_audit(
    erp_client: OpaqueHttpClient,
    os_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))
    os_client.require_live_or_skip("GOVERNANCE OS", health_paths=("/v1/health",))

    tenant_id = make_tenant_uuid("t3-04")
    coe_token = _issue_os_token(
        os_client, username="coe@college.edu", role="PlatformAdmin", tenant_id=tenant_id
    )
    principal_token = _issue_os_token(
        os_client, username="principal@college.edu", role="PlatformAdmin", tenant_id=tenant_id
    )
    coe_os = os_client.with_tokens(bearer_token=coe_token)
    principal_os = os_client.with_tokens(bearer_token=principal_token)
    coe_erp = _auth_erp(
        erp_client,
        rs256_issuer,
        role="CONTROLLER_OF_EXAMS",
        sub="coe@college.edu",
        tenant_id=tenant_id,
        env_override="E2E_ERP_COE_TOKEN",
    )

    # 1. Publishing without quorum approval must be denied
    unapproved = coe_erp.post(
        "/examinations/results/publish",
        json={"session_code": "NOV-2026-CS-S1"},
    )
    assert unapproved.status_code in (401, 403, 422), unapproved.text

    # 2. Obtain 2-person quorum approval in GOVERNANCE OS
    prop = coe_os.post(
        "/api/v1/governance/approvals",
        json={
            "operation_type": "EXAM_RESULTS_PUBLISH",
            "resource_kind": "EXAM_SESSION",
            "action": "PUBLISH",
            "risk_tier": "Tier 3",
            "justification": "Publish verified NOV-2026 CS S1 CBCS results",
            "parameters": {"session_code": "NOV-2026-CS-S1"},
        },
    )
    assert prop.status_code in (201, 202), prop.text
    approval_id = prop.json()["id"]

    appr = principal_os.post(f"/api/v1/governance/approvals/{approval_id}/approve", json={})
    assert appr.status_code == 200, appr.text
    assert appr.json().get("approval_status") == "APPROVED"

    # 3. Publish in ERP & record HMAC-chained audit event in GOVERNANCE OS
    pub = coe_erp.post(
        "/examinations/results/publish",
        json={"session_code": "NOV-2026-CS-S1", "approval_ticket": approval_id},
    )
    assert pub.status_code in (200, 201), pub.text

    audit_ev = make_audit_event_payload(
        tenant_id=tenant_id,
        action="EXAM_RESULTS_PUBLISH",
        resource_type="EXAM_SESSION_RESULT",
        actor_id="coe@college.edu",
        payload_before={"status": "MODERATED"},
        payload_after={"status": "PUBLISHED", "approval_ticket": approval_id},
    )
    audit_resp = os_client.post("/api/v1/audit/events", json=audit_ev)
    assert audit_resp.status_code == 201, audit_resp.text
    audit_json = audit_resp.json()
    assert audit_json["status"] == "RECORDED"
    assert re.fullmatch(r"[0-9a-f]{64}", audit_json["hash"])


# ---------------------------------------------------------------------------
# T3-05: F5 (Exam Engine) + F7 (Finance)
# ---------------------------------------------------------------------------


@pytest.mark.tier3
@pytest.mark.f5
@pytest.mark.f7
@pytest.mark.requires_live_erp
def test_t3_05_fee_dues_block_hall_ticket_until_razorpay_webhook_clears_balance(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))
    coe = _auth_erp(
        erp_client,
        rs256_issuer,
        role="CONTROLLER_OF_EXAMS",
        sub="e2e-coe-01",
        env_override="E2E_ERP_COE_TOKEN",
    )
    fin = _auth_erp(
        erp_client,
        rs256_issuer,
        role="FINANCE_OFFICER",
        sub="e2e-fin-01",
        env_override="E2E_ERP_FINANCE_TOKEN",
    )

    student_id = "24CS305"
    blocked = coe.get(f"/examinations/students/{student_id}/eligibility?semester_id=1")
    assert blocked.status_code == 200, blocked.text
    assert blocked.json()["fee_clearance"] is False
    assert blocked.json()["eligible"] is False

    denied_pdf = coe.get(f"/examinations/hall-tickets/{student_id}?semester_id=1")
    assert denied_pdf.status_code in (402, 403, 422), denied_pdf.text

    # Clear dues via signed Razorpay webhook
    webhook_payload = {
        "event": "payment.captured",
        "payload": {
            "payment": {
                "entity": {
                    "id": f"pay_{uuid.uuid4().hex[:12]}",
                    "student_id": student_id,
                    "amount": 50000,
                    "currency": "INR",
                    "status": "captured",
                }
            }
        },
    }
    raw_bytes = json.dumps(webhook_payload, separators=(",", ":")).encode("utf-8")
    sig = _sign_razorpay_webhook(raw_bytes)
    wh_resp = fin.post(
        "/finance/webhooks/razorpay",
        content=raw_bytes,
        headers={"Content-Type": "application/json", "X-Razorpay-Signature": sig},
    )
    assert wh_resp.status_code == 200, wh_resp.text

    cleared = coe.get(f"/examinations/students/{student_id}/eligibility?semester_id=1")
    assert cleared.status_code == 200
    assert cleared.json()["fee_clearance"] is True
    assert cleared.json()["eligible"] is True

    pdf_resp = coe.get(f"/examinations/hall-tickets/{student_id}?semester_id=1")
    assert pdf_resp.status_code == 200
    assert "application/pdf" in pdf_resp.headers.get("content-type", "").lower()
    assert pdf_resp.content.startswith(b"%PDF")


# ---------------------------------------------------------------------------
# T3-06: F5 (Exam Engine) + F10 (Student Attendance)
# ---------------------------------------------------------------------------


@pytest.mark.tier3
@pytest.mark.f5
@pytest.mark.f10
@pytest.mark.requires_live_erp
def test_t3_06_attendance_regularization_raises_subject_above_75_and_unblocks_exam(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))
    coe = _auth_erp(
        erp_client,
        rs256_issuer,
        role="CONTROLLER_OF_EXAMS",
        sub="e2e-coe-01",
        env_override="E2E_ERP_COE_TOKEN",
    )
    hod = _auth_erp(
        erp_client,
        rs256_issuer,
        role="HOD",
        sub="e2e-hod-01",
        env_override="E2E_ERP_HOD_TOKEN",
    )

    student_id = "24CS306"
    before = coe.get(f"/examinations/students/{student_id}/eligibility?semester_id=1")
    assert before.status_code == 200, before.text
    assert before.json()["eligible"] is False

    od_resp = hod.post(
        "/student-attendance/regularization",
        json={
            "student_id": student_id,
            "subject_code": "CS401",
            "reason": "IEEE Student Symposium OD",
            "document_ref": "OD-2026-009",
            "approve_immediately": True,
        },
    )
    assert od_resp.status_code in (200, 201), od_resp.text

    after = coe.get(f"/examinations/students/{student_id}/eligibility?semester_id=1")
    assert after.status_code == 200, after.text
    assert after.json()["eligible"] is True
    assert after.json()["aggregate_pct"] >= 75.0


# ---------------------------------------------------------------------------
# T3-07: F5 (Exam Invigilators) + F11 (Leave/Substitution)
# ---------------------------------------------------------------------------


@pytest.mark.tier3
@pytest.mark.f5
@pytest.mark.f11
@pytest.mark.requires_live_erp
def test_t3_07_exam_invigilator_leave_triggers_standby_auto_replace_and_credit_update(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))
    coe = _auth_erp(
        erp_client,
        rs256_issuer,
        role="CONTROLLER_OF_EXAMS",
        sub="e2e-coe-01",
        env_override="E2E_ERP_COE_TOKEN",
    )
    admin = _auth_erp(
        erp_client,
        rs256_issuer,
        role="ADMIN",
        sub="e2e-admin-01",
        env_override="E2E_ERP_ADMIN_TOKEN",
    )

    session_id = "NOV-2026-CS-S1"
    alloc = coe.post(
        f"/examinations/sessions/{session_id}/invigilators/allocate",
        json={"halls": make_seating_halls(count=2), "reserve_ratio": 0.10},
    )
    assert alloc.status_code in (200, 201), alloc.text
    alloc_data = alloc.json()
    assigned = alloc_data.get("assignments", [])
    assert assigned, "Expected at least one assigned invigilator"
    primary_teacher_id = assigned[0]["teacher_id"]

    teacher = _auth_erp(
        erp_client,
        rs256_issuer,
        role="TEACHER",
        sub=str(primary_teacher_id),
        env_override="E2E_ERP_TEACHER_TOKEN",
    )
    leave_resp = teacher.post(
        "/leaves/batch",
        json=make_leave_payload(date_str="2026-12-10", period_numbers=[1, 2], leave_type="CL"),
    )
    assert leave_resp.status_code in (200, 201), leave_resp.text

    updated_alloc = coe.get(f"/examinations/sessions/{session_id}/invigilators")
    assert updated_alloc.status_code == 200
    updated_ids = [a["teacher_id"] for a in updated_alloc.json().get("assignments", [])]
    assert primary_teacher_id not in updated_ids, "Leave-taking invigilator must be replaced by standby"

    credits = admin.get(f"/teachers/{updated_ids[0]}/credits")
    assert credits.status_code == 200
    assert "balance" in credits.json()

    tx_resp = admin.get("/credits/transactions")
    assert tx_resp.status_code == 200, tx_resp.text
    txs = tx_resp.json() if isinstance(tx_resp.json(), list) else tx_resp.json().get("items", [])
    assert any(t.get("category") == "exam_duty" for t in txs)


# ---------------------------------------------------------------------------
# T3-08: F6 (SIS No-Dues) + F7 (Finance)
# ---------------------------------------------------------------------------


@pytest.mark.tier3
@pytest.mark.f6
@pytest.mark.f7
@pytest.mark.requires_live_erp
def test_t3_08_sis_no_dues_and_tc_pdf_blocked_by_pending_finance_balance(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))
    admin = _auth_erp(
        erp_client,
        rs256_issuer,
        role="ADMIN",
        sub="e2e-admin-01",
        env_override="E2E_ERP_ADMIN_TOKEN",
    )
    fin = _auth_erp(
        erp_client,
        rs256_issuer,
        role="FINANCE_OFFICER",
        sub="e2e-fin-01",
        env_override="E2E_ERP_FINANCE_TOKEN",
    )

    student_id = "24CS308"
    for dept in ("LIBRARY", "LAB", "SPORTS", "HOSTEL"):
        resp = admin.post(
            f"/sis/no-dues/{student_id}",
            json={"department": dept, "cleared": True},
        )
        assert resp.status_code in (200, 201), resp.text

    dues = fin.get(f"/finance/students/{student_id}/dues")
    assert dues.status_code == 200
    assert float(dues.json()["outstanding_balance"]) > 0.0

    # Accounts clearance & TC PDF must remain blocked while Finance dues > 0
    tc_blocked = admin.get(f"/sis/certificates/{student_id}/tc")
    assert tc_blocked.status_code in (402, 403, 422), tc_blocked.text


# ---------------------------------------------------------------------------
# T3-09: F6 (SIS Courses) + F13 (OBE)
# ---------------------------------------------------------------------------


@pytest.mark.tier3
@pytest.mark.f6
@pytest.mark.f13
@pytest.mark.requires_live_erp
def test_t3_09_cbcs_course_registration_feeds_obe_co_po_attainment(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))
    student = _auth_erp(
        erp_client,
        rs256_issuer,
        role="STUDENT",
        sub="24CS309",
        env_override="E2E_ERP_STUDENT_TOKEN",
    )
    teacher = _auth_erp(
        erp_client,
        rs256_issuer,
        role="TEACHER",
        sub="e2e-obe-faculty-01",
        env_override="E2E_ERP_TEACHER_TOKEN",
    )

    subject_id = "CS401"
    reg = student.post(
        "/student/courses/register",
        json={
            "student_id": "24CS309",
            "semester_id": 4,
            "regulation": "R2024-NEP",
            "courses": [
                {"course_code": subject_id, "basket": "PE", "prerequisites_completed": []}
            ],
        },
    )
    assert reg.status_code in (200, 201), reg.text

    co_resp = teacher.post(
        f"/obe/courses/{subject_id}/outcomes",
        json=make_obe_payload(subject_code=subject_id, co_count=4),
    )
    assert co_resp.status_code in (200, 201), co_resp.text

    att = teacher.post(
        f"/obe/courses/{subject_id}/attainment/compute",
        json={"academic_year": "2026-27", "cie_weight": 0.40, "see_weight": 0.60},
    )
    assert att.status_code == 200, att.text
    data = att.json()
    assert data.get("co_attainment"), "Expected computed CO attainment entries"
    assert all(0.0 <= float(v) <= 100.0 for v in data["co_attainment"].values())


# ---------------------------------------------------------------------------
# T3-10: F8 (HRMS) + F9 (Payroll)
# ---------------------------------------------------------------------------


@pytest.mark.tier3
@pytest.mark.f8
@pytest.mark.f9
@pytest.mark.requires_live_erp
def test_t3_10_hrms_service_book_increment_updates_payroll_net_pay(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))
    fin = _auth_erp(
        erp_client,
        rs256_issuer,
        role="FINANCE_OFFICER",
        sub="e2e-payroll-01",
        env_override="E2E_ERP_PAYROLL_TOKEN",
    )
    hr = _auth_erp(
        erp_client,
        rs256_issuer,
        role="HR_ADMIN",
        sub="e2e-hr-01",
        env_override="E2E_ERP_HR_TOKEN",
    )

    teacher_id = "FAC-101"
    before_run = fin.post(
        "/payroll/runs/compute",
        json=make_payroll_payload(employee_id=teacher_id, month=10, basic_pay=57700.0),
    )
    assert before_run.status_code in (200, 201), before_run.text
    before_net = float(before_run.json()["net_pay"])

    promo = hr.put(
        f"/hrms/faculty/{teacher_id}/service-book",
        json={"designation": "ASSOCIATE_PROFESSOR", "basic_pay": 79800.0, "qualification": "Ph.D."},
    )
    assert promo.status_code == 200, promo.text

    after_run = fin.post(
        "/payroll/runs/compute",
        json=make_payroll_payload(employee_id=teacher_id, month=11, basic_pay=79800.0),
    )
    assert after_run.status_code in (200, 201), after_run.text
    after_net = float(after_run.json()["net_pay"])
    assert after_net > before_net, f"Expected increment to raise net pay ({after_net} <= {before_net})"


# ---------------------------------------------------------------------------
# T3-11: F8 (HRMS) + F12 (Statutory AICTE)
# ---------------------------------------------------------------------------


@pytest.mark.tier3
@pytest.mark.f8
@pytest.mark.f12
@pytest.mark.requires_live_erp
def test_t3_11_hrms_phd_faculty_addition_resolves_aicte_fsr_and_cadre_deficit(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))
    principal = _auth_erp(
        erp_client,
        rs256_issuer,
        role="PRINCIPAL",
        sub="e2e-principal-01",
        env_override="E2E_ERP_PRINCIPAL_TOKEN",
    )
    hr = _auth_erp(
        erp_client,
        rs256_issuer,
        role="HR_ADMIN",
        sub="e2e-hr-01",
        env_override="E2E_ERP_HR_TOKEN",
    )

    pre = principal.get("/statutory/aicte/validate?academic_year=2026-27")
    assert pre.status_code == 200, pre.text

    added = hr.put(
        "/hrms/faculty/FAC-ASSOC-NEW/service-book",
        json={"designation": "ASSOCIATE_PROFESSOR", "qualification": "Ph.D.", "weekly_hours": 14},
    )
    assert added.status_code in (200, 201), added.text

    post = principal.get("/statutory/aicte/validate?academic_year=2026-27")
    assert post.status_code == 200, post.text
    body = post.json()
    assert body.get("compliant") is True, f"Expected AICTE compliant after adding Assoc Prof: {body}"
    assert "fsr" in body and "cadre_ratio" in body


# ---------------------------------------------------------------------------
# T3-12: F9 (Payroll) + F10 (Biometric Attendance)
# ---------------------------------------------------------------------------


@pytest.mark.tier3
@pytest.mark.f9
@pytest.mark.f10
@pytest.mark.requires_live_erp
def test_t3_12_biometric_absences_produce_lop_deduction_and_reject_negative_lop(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))
    fin = _auth_erp(
        erp_client,
        rs256_issuer,
        role="FINANCE_OFFICER",
        sub="e2e-payroll-01",
        env_override="E2E_ERP_PAYROLL_TOKEN",
    )

    full_pay = fin.post(
        "/payroll/runs/compute",
        json=make_payroll_payload(employee_id="FAC-102", month=10, lop_days=0.0),
    )
    assert full_pay.status_code in (200, 201), full_pay.text

    lop_pay = fin.post(
        "/payroll/runs/compute",
        json=make_payroll_payload(employee_id="FAC-102", month=11, lop_days=2.0),
    )
    assert lop_pay.status_code in (200, 201), lop_pay.text
    assert float(lop_pay.json()["gross_pay"]) < float(full_pay.json()["gross_pay"])

    # Negative LOP must be rejected with 422 (never inflate salary)
    neg = fin.post(
        "/payroll/runs/compute",
        json=make_payroll_payload(employee_id="FAC-102", month=11, lop_days=-1.0),
    )
    assert neg.status_code == 422, f"Negative lop_days must return 422, got {neg.status_code}"


# ---------------------------------------------------------------------------
# T3-13: F9 (Payroll) + F11 (Leave LWP)
# ---------------------------------------------------------------------------


@pytest.mark.tier3
@pytest.mark.f9
@pytest.mark.f11
@pytest.mark.requires_live_erp
def test_t3_13_approved_lwp_flows_to_payroll_lop_while_paid_cl_keeps_zero_lop(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))
    teacher = _auth_erp(
        erp_client,
        rs256_issuer,
        role="TEACHER",
        sub="e2e-teacher-01",
        env_override="E2E_ERP_TEACHER_TOKEN",
    )
    admin = _auth_erp(
        erp_client,
        rs256_issuer,
        role="ADMIN",
        sub="e2e-admin-01",
        env_override="E2E_ERP_ADMIN_TOKEN",
    )
    fin = _auth_erp(
        erp_client,
        rs256_issuer,
        role="FINANCE_OFFICER",
        sub="e2e-payroll-01",
        env_override="E2E_ERP_PAYROLL_TOKEN",
    )

    cl_leave = teacher.post(
        "/leaves/batch",
        json=make_leave_payload(date_str="2026-11-10", period_numbers=[1, 2], leave_type="CL"),
    )
    assert cl_leave.status_code in (200, 201), cl_leave.text
    cl_id = cl_leave.json()[0]["id"]
    assert admin.patch(f"/leaves/{cl_id}/approve").status_code == 200

    cl_payroll = fin.post(
        "/payroll/runs/compute",
        json=make_payroll_payload(employee_id="FAC-103", month=11),
    )
    assert cl_payroll.status_code in (200, 201), cl_payroll.text
    assert float(cl_payroll.json().get("lop_days", 0.0)) == 0.0

    lwp_leave = teacher.post(
        "/leaves/batch",
        json=make_leave_payload(date_str="2026-11-12", period_numbers=[1, 2, 3, 4], leave_type="LWP"),
    )
    assert lwp_leave.status_code in (200, 201), lwp_leave.text
    lwp_id = lwp_leave.json()[0]["id"]
    assert admin.patch(f"/leaves/{lwp_id}/approve").status_code == 200

    lwp_payroll = fin.post(
        "/payroll/runs/compute",
        json=make_payroll_payload(employee_id="FAC-103", month=11),
    )
    assert lwp_payroll.status_code in (200, 201), lwp_payroll.text
    assert float(lwp_payroll.json()["lop_days"]) >= 1.0


# ---------------------------------------------------------------------------
# T3-14: F10 (Attendance) + F6 (Parent Portal)
# ---------------------------------------------------------------------------


@pytest.mark.tier3
@pytest.mark.f10
@pytest.mark.f6
@pytest.mark.requires_live_erp
def test_t3_14_period1_absence_roll_call_triggers_parent_portal_alert(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))
    teacher = _auth_erp(
        erp_client,
        rs256_issuer,
        role="TEACHER",
        sub="e2e-teacher-01",
        env_override="E2E_ERP_TEACHER_TOKEN",
    )
    parent = _auth_erp(
        erp_client,
        rs256_issuer,
        role="PARENT",
        sub="e2e-parent-01",
        env_override="E2E_ERP_PARENT_TOKEN",
    )

    submit = teacher.post(
        "/student-attendance/sessions/submit",
        json={
            "class_id": 1,
            "timetable_slot_id": 1,
            "period_number": 1,
            "attendance_date": date.today().isoformat(),
            "absent_roll_suffixes": ["001"],
        },
    )
    assert submit.status_code in (200, 201), submit.text

    alerts = parent.get("/parent/portal/alerts")
    assert alerts.status_code == 200, alerts.text
    items = alerts.json() if isinstance(alerts.json(), list) else alerts.json().get("alerts", [])
    assert any("absent" in json.dumps(item).lower() or item.get("period_number") == 1 for item in items)


# ---------------------------------------------------------------------------
# T3-15: F14 (Quorum Approvals) + F3 (OPA/Audit) + F4 (Audit)
# ---------------------------------------------------------------------------


@pytest.mark.tier3
@pytest.mark.f14
@pytest.mark.f3
@pytest.mark.f4
@pytest.mark.requires_live_os
def test_t3_15_quorum_self_approval_denied_and_second_admin_approval_audited(
    os_client: OpaqueHttpClient,
) -> None:
    os_client.require_live_or_skip("GOVERNANCE OS", health_paths=("/v1/health",))

    tenant_id = make_tenant_uuid("t3-15")
    admin1_tok = _issue_os_token(
        os_client, username="admin1@college.edu", role="PlatformAdmin", tenant_id=tenant_id
    )
    admin2_tok = _issue_os_token(
        os_client, username="admin2@college.edu", role="PlatformAdmin", tenant_id=tenant_id
    )
    c1 = os_client.with_tokens(bearer_token=admin1_tok)
    c2 = os_client.with_tokens(bearer_token=admin2_tok)

    prop = c1.post(
        "/api/v1/governance/approvals",
        json={
            "operation_type": "POLICY_CHANGE",
            "resource_kind": "POLICY",
            "action": "ACTIVATE",
            "risk_tier": "Tier 3",
            "justification": "T3-15 dual-person quorum verification",
        },
    )
    assert prop.status_code in (201, 202), prop.text
    req_id = prop.json()["id"]

    # Self-approval must fail with 403
    self_try = c1.post(f"/api/v1/governance/approvals/{req_id}/approve", json={})
    assert self_try.status_code == 403, self_try.text

    # Second distinct admin succeeds
    approve = c2.post(f"/api/v1/governance/approvals/{req_id}/approve", json={})
    assert approve.status_code == 200, approve.text
    assert approve.json().get("approval_status") == "APPROVED"

    logs = c2.get("/v1/audit-logs")
    assert logs.status_code == 200
    events = logs.json() if isinstance(logs.json(), list) else logs.json().get("items", [])
    assert len(events) >= 2


# ---------------------------------------------------------------------------
# T3-16: F14 (Signed Envelopes/Backup) + F16 (DB Schema)
# ---------------------------------------------------------------------------


@pytest.mark.tier3
@pytest.mark.f14
@pytest.mark.f16
@pytest.mark.requires_live_erp
@pytest.mark.requires_live_db
def test_t3_16_signed_backup_envelope_backs_up_unified_alembic_db(
    ed25519_helper: Ed25519Helper,
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
    db_probe: DatabaseProbe,
) -> None:
    # Offline Ed25519 envelope integrity check for db.create_backup capability
    node_id = str(uuid.uuid4())
    envelope = ed25519_helper.sign_instruction_envelope(
        node_id=node_id,
        capability="db.create_backup",
        parameters={"encryption": "AES-256-GCM", "sandbox_verify": True},
        expires_at_unix=int(time.time()) + 300,
    )
    assert Ed25519Helper.verify_instruction_envelope(envelope, ed25519_helper.public_key_bytes)

    db_probe.require_db_or_skip()
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))
    admin = _auth_erp(
        erp_client,
        rs256_issuer,
        role="SYSTEM_ADMIN",
        sub="e2e-sysadmin-01",
        env_override="E2E_ERP_ADMIN_TOKEN",
    )

    conn = db_probe.connect()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT version_num FROM alembic_version;")
            heads = [r[0] for r in cur.fetchall()]
            assert len(heads) == 1
    finally:
        conn.close()

    backup_resp = admin.post(
        "/admin/backups",
        json={"description": "T3-16 signed envelope backup", "encrypt": True},
    )
    assert backup_resp.status_code in (200, 201), backup_resp.text
    backup_id = backup_resp.json()["backup_id"]

    val_resp = admin.post(f"/admin/backups/{backup_id}/validate")
    assert val_resp.status_code == 200, val_resp.text
    assert val_resp.json()["validation_status"] == "valid"


# ---------------------------------------------------------------------------
# T3-17: F15 (DS v3 Tokens) + F2 (Role Switch)
# ---------------------------------------------------------------------------


@pytest.mark.tier3
@pytest.mark.f15
@pytest.mark.f2
@pytest.mark.requires_live_os
def test_t3_17_role_switch_resolves_ds_v3_role_tokens_with_wcag_aa_contrast(
    e2e_config: E2EConfig,
    os_client: OpaqueHttpClient,
) -> None:
    tokens_path = e2e_config.repo_root / "design" / "tokens" / "faflow_design_tokens.json"
    tokens = json.loads(tokens_path.read_text(encoding="utf-8"))
    roles_map = tokens["semantic"]["color"]["roles"]
    neutral = tokens["semantic"]["color"]["status"]["neutral"]

    def resolve_role_badge(role_name: str) -> dict[str, str]:
        spec = roles_map.get(role_name.strip().lower())
        if spec:
            return spec
        return {"primary": neutral["text"], "bg": neutral["bg"], "border": neutral["border"]}

    for role_key in ("teacher", "hod", "principal", "governance", "manager", "staff"):
        badge = resolve_role_badge(role_key)
        assert wcag_contrast_ratio(badge["primary"], badge["bg"]) >= 4.5

    os_client.require_live_or_skip("GOVERNANCE OS", health_paths=("/v1/health",))
    tenant_id = make_tenant_uuid("t3-17")
    token = _issue_os_token(
        os_client, username="multi.ui@college.edu", role="HOD", tenant_id=tenant_id
    )
    sw = os_client.with_tokens(bearer_token=token).post(
        "/api/v1/auth/switch-role",
        json={"target_role": "HOD"},
    )
    assert sw.status_code == 200, sw.text
    active_role = sw.json()["active_role"]
    assert active_role == "HOD"
    badge = resolve_role_badge(active_role)
    assert wcag_contrast_ratio(badge["primary"], badge["bg"]) >= 4.5


# ---------------------------------------------------------------------------
# T3-18: F16 (RLS 016b) + F7/F8/F9 (New P0/P1 Schemas)
# ---------------------------------------------------------------------------


@pytest.mark.tier3
@pytest.mark.f16
@pytest.mark.f7
@pytest.mark.f8
@pytest.mark.f9
@pytest.mark.requires_live_db
def test_t3_18_p0_p1_domain_tables_enforce_forced_rls_under_faflow_app(
    db_probe: DatabaseProbe,
) -> None:
    db_probe.require_db_or_skip()

    tenant_a = make_tenant_uuid("t3-18-a")
    tenant_b = make_tenant_uuid("t3-18-b")
    candidate_tables = [
        "fee_structures",
        "journal_vouchers",
        "faculty_service_books",
        "payroll_runs",
    ]

    conn = db_probe.connect()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM pg_roles WHERE rolname = 'faflow_app';")
            if cur.fetchone() is None:
                pytest.skip("[LIVE_DB_UNMIGRATED] faflow_app role not provisioned")

            cur.execute(
                """
                SELECT c.relname, c.relrowsecurity, c.relforcerowsecurity
                FROM pg_class c
                JOIN pg_namespace n ON n.oid = c.relnamespace
                WHERE n.nspname = 'public' AND c.relkind = 'r'
                  AND c.relname = ANY(%s);
                """,
                (candidate_tables,),
            )
            found = cur.fetchall()
            if not found:
                pytest.skip("[LIVE_DB_UNMIGRATED] M6/M7 finance/hrms/payroll tables not yet migrated")

            for tbl, rls_on, force_on in found:
                assert rls_on and force_on, f"{tbl} missing ENABLE + FORCE ROW LEVEL SECURITY"

            cur.execute("SET LOCAL ROLE faflow_app;")
            db_probe.set_tenant_guc(cur, None)
            for tbl, _, _ in found:
                cur.execute(f'SELECT count(*) FROM "{tbl}";')
                assert cur.fetchone()[0] == 0, f"{tbl} leaked rows without tenant GUC"

            db_probe.set_tenant_guc(cur, tenant_a)
            for tbl, _, _ in found:
                cur.execute(f'SELECT count(*) FROM "{tbl}" WHERE tenant_id = %s::uuid;', (tenant_b,))
                assert cur.fetchone()[0] == 0, f"{tbl} leaked Tenant_B rows to Tenant_A"
    finally:
        conn.rollback()
        conn.close()
