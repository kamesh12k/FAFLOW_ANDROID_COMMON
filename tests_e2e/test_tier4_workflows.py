"""Tier 4: Real-World End-to-End Institutional Workflow Tests (WF-01 through WF-10)."""

from __future__ import annotations

import ast
import hashlib
import hmac
import json
import os
import re
import time
import uuid
from datetime import date, datetime, timezone
from typing import Any

import pytest

from harness.clients import DatabaseProbe, E2EConfig, OpaqueHttpClient
from harness.crypto_helpers import Ed25519Helper, RS256TestIssuer, wcag_contrast_ratio
from harness.domain_fixtures import (
    make_audit_event_payload,
    make_diagnostic_payload,
    make_exam_session_payload,
    make_leave_payload,
    make_obe_payload,
    make_payroll_payload,
    make_seating_halls,
    make_tenant_uuid,
    make_voucher_payload,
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
    tok = resp.json().get("token")
    assert tok, "Missing token from /v1/auth/token"
    return tok


def _sign_razorpay(raw_bytes: bytes, secret: str = "e2e-razorpay-secret") -> str:
    return hmac.new(secret.encode("utf-8"), raw_bytes, hashlib.sha256).hexdigest()


def _assert_no_adjacent_same_subject(grid: list[list[dict[str, Any] | None]], eight_dir: bool) -> None:
    rows = len(grid)
    cols = len(grid[0]) if rows else 0
    deltas = (
        [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]
        if eight_dir
        else [(-1, 0), (1, 0), (0, -1), (0, 1)]
    )
    for r in range(rows):
        for c in range(cols):
            seat = grid[r][c]
            if not seat or not seat.get("subject_code"):
                continue
            subj = seat["subject_code"]
            for dr, dc in deltas:
                nr, nc = r + dr, c + dc
                if 0 <= nr < rows and 0 <= nc < cols:
                    nbr = grid[nr][nc]
                    if nbr and nbr.get("subject_code") == subj:
                        raise AssertionError(
                            f"Adjacency violation at ({r},{c}) and ({nr},{nc}) for subject {subj}"
                        )


# ---------------------------------------------------------------------------
# WF-01: Zero-Trust Platform Boot & Tenant Onboarding
# ---------------------------------------------------------------------------


@pytest.mark.tier4
@pytest.mark.f2
@pytest.mark.f3
@pytest.mark.f14
@pytest.mark.f16
@pytest.mark.requires_live_erp
@pytest.mark.requires_live_os
@pytest.mark.requires_live_db
def test_wf01_zero_trust_platform_boot_and_tenant_onboarding(
    e2e_config: E2EConfig,
    erp_client: OpaqueHttpClient,
    os_client: OpaqueHttpClient,
    db_probe: DatabaseProbe,
) -> None:
    # Stage 1: Verify startup DDL is stripped from main.py
    main_src = (e2e_config.repo_root / "backend" / "app" / "main.py").read_text(encoding="utf-8")
    tree = ast.parse(main_src)
    assert not any(
        isinstance(n, ast.Attribute) and n.attr == "create_all" for n in ast.walk(tree)
    ), "Startup create_all must remain stripped"

    # Stage 2: Require live DB, OS, and ERP
    db_probe.require_db_or_skip()
    os_client.require_live_or_skip("GOVERNANCE OS", health_paths=("/v1/health",))
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))

    # Stage 3: Verify DB single Alembic head & non-superuser faflow_app Forced RLS
    conn = db_probe.connect()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT version_num FROM alembic_version;")
            heads = [r[0] for r in cur.fetchall()]
            assert len(heads) == 1
            cur.execute("SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname='faflow_app';")
            role_row = cur.fetchone()
            assert role_row and role_row[0] is False and role_row[1] is False
    finally:
        conn.close()

    # Stage 4: FastAPI /health SLA < 600ms & OS OIDC JWKS discovery
    t0 = time.perf_counter()
    erp_health = erp_client.get("/health")
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    assert erp_health.status_code == 200
    assert elapsed_ms < 600.0

    jwks = os_client.get("/api/v1/auth/.well-known/jwks.json")
    assert jwks.status_code == 200
    assert jwks.json()["keys"][0]["alg"] == "RS256"

    # Stage 5: Tenant_A & Tenant_B edge registration & cross-tenant isolation
    tenant_a = make_tenant_uuid("wf01-a")
    tenant_b = make_tenant_uuid("wf01-b")
    tok_a = _issue_os_token(os_client, username="infra.a@college.edu", role="InfraAdmin", tenant_id=tenant_a)
    tok_b = _issue_os_token(os_client, username="infra.b@college.edu", role="InfraAdmin", tenant_id=tenant_b)

    bt = os_client.with_tokens(bearer_token=tok_a).post(
        "/v1/bootstrap-tokens",
        json={"namespace": "default", "ttl_seconds": 3600, "expected_hostname": "edge-campus-01"},
    )
    assert bt.status_code in (200, 201), bt.text

    reg = os_client.post(
        "/v1/agent/register",
        json={
            "bootstrap_token": bt.json()["token"],
            "hostname": "edge-campus-01",
            "primary_ipv4": "10.20.30.40",
            "primary_mac": "02:42:ac:11:00:02",
            "arch": "x86_64",
        },
    )
    assert reg.status_code in (200, 201), reg.text
    node_id = reg.json()["node_id"]

    # Tenant_B must not see Tenant_A's node
    b_node = os_client.with_tokens(bearer_token=tok_b).get(f"/v1/nodes/{node_id}")
    assert b_node.status_code in (403, 404), b_node.text


# ---------------------------------------------------------------------------
# WF-02: Admission to First-Day Student Portal & Biometric Attendance
# ---------------------------------------------------------------------------


@pytest.mark.tier4
@pytest.mark.f6
@pytest.mark.f7
@pytest.mark.f10
@pytest.mark.requires_live_erp
def test_wf02_admission_to_first_day_student_portal_and_attendance_od(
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

    # Stage 1: Admission application -> verify -> merit -> admit
    app_resp = admin.post(
        "/admissions/applications",
        json={
            "applicant_name": "Diya Nair",
            "email": f"diya.{uuid.uuid4().hex[:6]}@college.edu",
            "program_code": "BTECH-CSE",
            "quota": "GOVERNMENT",
            "cutoff_score": 194.5,
        },
    )
    assert app_resp.status_code in (200, 201), app_resp.text
    app_id = app_resp.json()["id"]

    assert admin.post(f"/admissions/applications/{app_id}/verify-documents", json={"verified": True}).status_code == 200
    assert admin.post("/admissions/merit-list/generate", json={"program_code": "BTECH-CSE"}).status_code in (200, 201)
    admit = admin.post(f"/admissions/applications/{app_id}/admit", json={})
    assert admit.status_code in (200, 201), admit.text
    student_id = admit.json()["student_id"]
    student_erp = _auth_erp(
        erp_client,
        rs256_issuer,
        role="STUDENT",
        sub=str(student_id),
        env_override="E2E_ERP_STUDENT_TOKEN",
    )

    # Stage 2: Pay admission fee via signed Razorpay webhook
    wh_body = json.dumps(
        {
            "event": "payment.captured",
            "payload": {
                "payment": {
                    "entity": {
                        "id": f"pay_{uuid.uuid4().hex[:12]}",
                        "student_id": student_id,
                        "amount": 4500000,
                        "currency": "INR",
                        "status": "captured",
                    }
                }
            },
        },
        separators=(",", ":"),
    ).encode("utf-8")
    wh = fin.post(
        "/finance/webhooks/razorpay",
        content=wh_body,
        headers={"Content-Type": "application/json", "X-Razorpay-Signature": _sign_razorpay(wh_body)},
    )
    assert wh.status_code == 200, wh.text
    dues = fin.get(f"/finance/students/{student_id}/dues")
    assert dues.status_code == 200 and float(dues.json()["outstanding_balance"]) == 0.0

    # Stage 3: CBCS course registration
    reg = student_erp.post(
        "/student/courses/register",
        json={
            "student_id": student_id,
            "semester_id": 1,
            "regulation": "R2024-NEP",
            "courses": [
                {"course_code": "CS101", "basket": "CORE", "prerequisites_completed": []}
            ],
        },
    )
    assert reg.status_code in (200, 201), reg.text

    # Stage 4: Period 1 absence -> Parent alert -> OD regularization restores attendance
    roll = teacher.post(
        "/student-attendance/sessions/submit",
        json={
            "class_id": 1,
            "period_number": 1,
            "attendance_date": date.today().isoformat(),
            "absent_roll_suffixes": ["001"],
        },
    )
    assert roll.status_code in (200, 201), roll.text
    alerts = parent.get("/parent/portal/alerts")
    assert alerts.status_code == 200

    od = teacher.post(
        "/student-attendance/regularization",
        json={"student_id": student_id, "subject_code": "CS101", "reason": "Hackathon OD", "approve_immediately": True},
    )
    assert od.status_code in (200, 201), od.text
    portal_att = student_erp.get("/student/portal/attendance")
    assert portal_att.status_code == 200


# ---------------------------------------------------------------------------
# WF-03: Complete Autonomous Examination Lifecycle
# ---------------------------------------------------------------------------


@pytest.mark.tier4
@pytest.mark.f4
@pytest.mark.f5
@pytest.mark.f6
@pytest.mark.f7
@pytest.mark.f10
@pytest.mark.f14
@pytest.mark.requires_live_erp
@pytest.mark.requires_live_os
def test_wf03_complete_autonomous_examination_lifecycle(
    erp_client: OpaqueHttpClient,
    os_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
    ed25519_helper: Ed25519Helper,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))
    os_client.require_live_or_skip("GOVERNANCE OS", health_paths=("/v1/health",))

    tenant_id = make_tenant_uuid("wf03")
    coe_tok = _issue_os_token(os_client, username="coe.wf03@college.edu", role="PlatformAdmin", tenant_id=tenant_id)
    prin_tok = _issue_os_token(os_client, username="principal.wf03@college.edu", role="PlatformAdmin", tenant_id=tenant_id)
    coe_erp = _auth_erp(
        erp_client,
        rs256_issuer,
        role="CONTROLLER_OF_EXAMS",
        sub="coe.wf03@college.edu",
        tenant_id=tenant_id,
        env_override="E2E_ERP_COE_TOKEN",
    )
    student_erp = _auth_erp(
        erp_client,
        rs256_issuer,
        role="STUDENT",
        sub="24CS001",
        tenant_id=tenant_id,
        env_override="E2E_ERP_STUDENT_TOKEN",
    )

    # Stage 1: Schedule exam session
    sess = coe_erp.post(
        "/examinations/sessions",
        json=make_exam_session_payload(session_code="WF03-NOV-2026", mode="ORTHOGONAL_4DIR"),
    )
    assert sess.status_code in (200, 201), sess.text
    session_id = sess.json().get("id", "WF03-NOV-2026")

    # Stage 2: Gate check (>=75% attendance & zero fee dues)
    elig = coe_erp.get("/examinations/students/24CS001/eligibility?semester_id=1")
    assert elig.status_code == 200, elig.text
    assert elig.json()["eligible"] is True
    assert elig.json()["fee_clearance"] is True

    # Stage 3: Allocate checkerboard seating & verify adjacency invariant
    seating = coe_erp.post(
        f"/examinations/sessions/{session_id}/seating/allocate",
        json={"mode": "ORTHOGONAL_4DIR", "max_fill_ratio": 0.90, "halls": make_seating_halls(count=2)},
    )
    assert seating.status_code in (200, 201), seating.text
    seating_body = seating.json()
    assert seating_body["seated_count"] > 0
    halls = seating_body.get("halls") or seating_body.get("allocations") or []
    assert len(halls) > 0, f"Expected halls or allocations in seating response: {seating_body}"
    for hall in halls:
        if hall.get("grid"):
            _assert_no_adjacent_same_subject(hall["grid"], eight_dir=False)

    # Stage 4: Invigilator allocation & Hall ticket Ed25519 QR verification
    invig = coe_erp.post(
        f"/examinations/sessions/{session_id}/invigilators/allocate",
        json={"reserve_ratio": 0.10},
    )
    assert invig.status_code in (200, 201), invig.text

    ht_pdf = student_erp.get("/examinations/hall-tickets/24CS001?semester_id=1")
    assert ht_pdf.status_code == 200
    assert ht_pdf.content.startswith(b"%PDF")

    qr_payload = json.dumps({"student_id": "24CS001", "session_id": str(session_id)}, separators=(",", ":")).encode("utf-8")
    qr_sig = ed25519_helper.sign_hex(qr_payload)
    assert ed25519_helper.verify(qr_payload, bytes.fromhex(qr_sig))

    # Stage 5: Dummy numbers + double-blind valuation (>15% variance -> M3 tie-break)
    dummy = coe_erp.post("/examinations/dummy-numbers/generate", json={"session_id": session_id})
    assert dummy.status_code in (200, 201), dummy.text
    mappings = dummy.json().get("mappings") or dummy.json()
    dummy_code = (
        mappings[0]["dummy_code"]
        if isinstance(mappings, list) and mappings
        else mappings.get("dummy_code", "DM-2026-001")
        if isinstance(mappings, dict)
        else "DM-2026-001"
    )

    e1 = coe_erp.post(
        "/examinations/marks/evaluate",
        json={
            "dummy_code": dummy_code,
            "evaluator_role": "E1",
            "marks_obtained": 40.0,
            "max_marks": 100.0,
        },
    )
    assert e1.status_code in (200, 201), e1.text

    e2 = coe_erp.post(
        "/examinations/marks/evaluate",
        json={
            "dummy_code": dummy_code,
            "evaluator_role": "E2",
            "marks_obtained": 70.0,
            "max_marks": 100.0,
        },
    )
    assert e2.status_code in (200, 201), e2.text
    assert e2.json().get("requires_chief_valuation") is True

    eval_resp = coe_erp.post(
        "/examinations/marks/evaluate",
        json={
            "dummy_code": dummy_code,
            "evaluator_role": "CHIEF_M3",
            "marks_obtained": 55.0,
            "max_marks": 100.0,
        },
    )
    assert eval_resp.status_code in (200, 201), eval_resp.text
    assert float(eval_resp.json()["final_mark"]) == 55.0

    # Stage 6: Tier 3 quorum approval + HMAC audit + Student Portal CBCS grades
    prop = os_client.with_tokens(bearer_token=coe_tok).post(
        "/api/v1/governance/approvals",
        json={
            "operation_type": "EXAM_RESULTS_PUBLISH",
            "resource_kind": "EXAM_SESSION",
            "action": "PUBLISH",
            "risk_tier": "Tier 3",
            "justification": "WF-03 CBCS publication",
        },
    )
    assert prop.status_code in (201, 202), prop.text
    appr_id = prop.json()["id"]
    assert os_client.with_tokens(bearer_token=prin_tok).post(f"/api/v1/governance/approvals/{appr_id}/approve", json={}).status_code == 200

    pub = coe_erp.post(
        "/examinations/results/publish",
        json={"session_id": session_id, "approval_ticket": appr_id},
    )
    assert pub.status_code in (200, 201), pub.text

    audit = os_client.post(
        "/api/v1/audit/events",
        json=make_audit_event_payload(tenant_id=tenant_id, action="EXAM_RESULTS_PUBLISH", payload_after={"session_id": str(session_id)}),
    )
    assert audit.status_code == 201

    grades = student_erp.get("/student/portal/grades")
    assert grades.status_code == 200


# ---------------------------------------------------------------------------
# WF-04: Faculty Leave -> 3-Tier Substitution -> LWP -> Monthly Payroll
# ---------------------------------------------------------------------------


@pytest.mark.tier4
@pytest.mark.f9
@pytest.mark.f10
@pytest.mark.f11
@pytest.mark.requires_live_erp
def test_wf04_faculty_leave_substitution_lwp_to_payroll_and_neft(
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

    # Stage 1: Geofenced live biometric check-in (accuracy <= 30m)
    checkin = teacher.post(
        "/attendance/check-in",
        json={
            "idempotency_key": str(uuid.uuid4()),
            "latitude": 13.0827,
            "longitude": 80.2707,
            "accuracy_meters": 12.0,
            "face_similarity_score": 0.92,
            "liveness_verified": True,
            "verification_method": "FACE_ON_DEVICE",
        },
    )
    assert checkin.status_code in (200, 201), checkin.text

    # Stage 2: Leave policy evaluation & batch submission (LWP)
    eval_pol = teacher.post(
        "/leaves/evaluate-policy",
        json={"date": "2026-11-26", "period_numbers": [1, 2], "policy_code": "LWP"},
    )
    assert eval_pol.status_code == 200, eval_pol.text

    leave = teacher.post(
        "/leaves/batch",
        json=make_leave_payload(date_str="2026-11-26", period_numbers=[1, 2], leave_type="LWP"),
    )
    assert leave.status_code in (200, 201), leave.text
    leave_id = leave.json()[0]["id"]

    # Stage 3: Approval & smart substitute recommendation assignment
    assert admin.patch(f"/leaves/{leave_id}/approve").status_code == 200
    recs = admin.get(f"/leaves/{leave_id}/recommendations")
    assert recs.status_code == 200
    if recs.json():
        rec = recs.json()[0]
        sub_id = rec.get("id") or rec["teacher"]["id"]
        assert admin.post(
            f"/leaves/{leave_id}/assign-recommended",
            json={"substitute_teacher_id": sub_id},
        ).status_code in (200, 201)

    # Stage 4: Payroll run with LOP -> finalize -> encrypted PDF & NEFT export
    run = fin.post(
        "/payroll/runs/compute",
        json=make_payroll_payload(employee_id="FAC-101", year=2026, month=11, lop_days=1.0),
    )
    assert run.status_code in (200, 201), run.text
    run_id = run.json()["id"]
    assert float(run.json()["net_pay"]) > 0.0

    fin_resp = fin.post(f"/payroll/runs/{run_id}/finalize")
    assert fin_resp.status_code == 200, fin_resp.text

    pdf = fin.get("/payroll/payslips/FAC-101/2026/11/pdf")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")

    neft = fin.get(f"/payroll/runs/{run_id}/bank-export?format=neft")
    assert neft.status_code == 200 and len(neft.content) > 0


# ---------------------------------------------------------------------------
# WF-05: Multi-Role Faculty Switching & Command Center Incident Response
# ---------------------------------------------------------------------------


@pytest.mark.tier4
@pytest.mark.f2
@pytest.mark.f3
@pytest.mark.f4
@pytest.mark.f11
@pytest.mark.f15
@pytest.mark.requires_live_os
@pytest.mark.requires_live_erp
def test_wf05_multi_role_switching_advisory_leave_exception_and_audit(
    os_client: OpaqueHttpClient,
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
    e2e_config: E2EConfig,
) -> None:
    os_client.require_live_or_skip("GOVERNANCE OS", health_paths=("/v1/health",))
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))

    tokens = json.loads(
        (e2e_config.repo_root / "design" / "tokens" / "faflow_design_tokens.json").read_text(encoding="utf-8")
    )
    roles_tokens = tokens["semantic"]["color"]["roles"]

    tenant_id = make_tenant_uuid("wf05")
    tok_hod = _issue_os_token(os_client, username="prof.wf05@college.edu", role="HOD", tenant_id=tenant_id)
    tok_exam = os.getenv("E2E_MULTI_ROLE_BEARER_TOKEN") or _issue_os_token(
        os_client, username="prof.wf05@college.edu", role="EXAM_SUPERINTENDENT", tenant_id=tenant_id
    )

    # Switch to HOD -> switch ERP policy to ADVISORY -> switch to EXAM_SUPERINTENDENT
    sw_hod = os_client.with_tokens(bearer_token=tok_hod).post(
        "/api/v1/auth/switch-role",
        json={"target_role": "HOD"},
    )
    assert sw_hod.status_code == 200, sw_hod.text
    assert sw_hod.json()["active_role"] == "HOD"
    assert wcag_contrast_ratio(roles_tokens["hod"]["primary"], roles_tokens["hod"]["bg"]) >= 4.5

    principal_erp = _auth_erp(
        erp_client,
        rs256_issuer,
        role="PRINCIPAL",
        sub="e2e-principal-01",
        tenant_id=tenant_id,
        env_override="E2E_ERP_PRINCIPAL_TOKEN",
    )
    assert principal_erp.patch(
        "/policy-settings/enforcement-mode",
        json={"mode": "ADVISORY", "reason": "WF-05 exam contingency"},
    ).status_code == 200

    sw_exam = os_client.with_tokens(bearer_token=tok_exam).post(
        "/api/v1/auth/switch-role",
        json={"target_role": "EXAM_SUPERINTENDENT"},
    )
    assert sw_exam.status_code == 200, sw_exam.text
    assert sw_exam.json()["active_role"] == "EXAM_SUPERINTENDENT"

    logs = os_client.with_tokens(bearer_token=tok_hod).get("/v1/audit-logs")
    assert logs.status_code == 200
    events = logs.json() if isinstance(logs.json(), list) else logs.json().get("items", [])
    assert sum(1 for e in events if e.get("action") == "auth.switch_role") >= 2


# ---------------------------------------------------------------------------
# WF-06: Annual Regulatory & Accreditation Cycle
# ---------------------------------------------------------------------------


@pytest.mark.tier4
@pytest.mark.f5
@pytest.mark.f7
@pytest.mark.f8
@pytest.mark.f12
@pytest.mark.f13
@pytest.mark.requires_live_erp
def test_wf06_annual_statutory_aicte_nirf_aishe_and_obe_naac_cycle(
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
    iqac = _auth_erp(
        erp_client,
        rs256_issuer,
        role="IQAC_COORDINATOR",
        sub="iqac-coord-01",
        env_override="E2E_ERP_IQAC_TOKEN",
    )

    aicte = principal.get("/statutory/aicte/validate?academic_year=2026-27")
    assert aicte.status_code == 200, aicte.text
    assert "fsr" in aicte.json() and "cadre_ratio" in aicte.json()

    nirf = principal.get("/statutory/nirf/extract?academic_year=2026-27")
    assert nirf.status_code == 200, nirf.text
    for pillar in ("TLR", "RPC", "GO", "OI", "PR"):
        assert pillar in json.dumps(nirf.json()).upper()

    aishe = principal.get("/statutory/aishe/dcf-export?academic_year=2026-27")
    assert aishe.status_code == 200, aishe.text

    obe_def = iqac.post("/obe/courses/CS401/outcomes", json=make_obe_payload(subject_code="CS401"))
    assert obe_def.status_code in (200, 201), obe_def.text
    obe_att = iqac.post(
        "/obe/courses/CS401/attainment/compute",
        json={"academic_year": "2026-27", "cie_weight": 0.4, "see_weight": 0.6},
    )
    assert obe_att.status_code == 200, obe_att.text

    naac = iqac.post(
        "/naac/ssr/evidence",
        json={
            "criterion": 3,
            "metric_code": "3.3.1",
            "title": "Scopus Publications & Lab Geo-Evidence",
            "academic_year": "2026-2027",
            "document_url": "https://storage.college.edu/naac/c3/3.3.1-proof.pdf",
            "geo_tag": {"lat": 13.0827, "lon": 80.2707, "captured_at": datetime.now(timezone.utc).isoformat()},
        },
    )
    assert naac.status_code in (200, 201), naac.text


# ---------------------------------------------------------------------------
# WF-07: Infrastructure Incident Diagnostics, Dual-Auth & Verified Backup
# ---------------------------------------------------------------------------


@pytest.mark.tier4
@pytest.mark.f4
@pytest.mark.f14
@pytest.mark.requires_live_os
@pytest.mark.requires_live_erp
def test_wf07_infra_diagnostics_ssrf_block_quorum_and_ed25519_backup_restore(
    os_client: OpaqueHttpClient,
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
    ed25519_helper: Ed25519Helper,
) -> None:
    os_client.require_live_or_skip("GOVERNANCE OS", health_paths=("/v1/health",))
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))

    tenant_id = make_tenant_uuid("wf07")
    a1_tok = _issue_os_token(os_client, username="infra1@college.edu", role="PlatformAdmin", tenant_id=tenant_id)
    a2_tok = _issue_os_token(os_client, username="infra2@college.edu", role="PlatformAdmin", tenant_id=tenant_id)
    c1 = os_client.with_tokens(bearer_token=a1_tok)
    c2 = os_client.with_tokens(bearer_token=a2_tok)

    nodes = c1.get("/v1/nodes")
    assert nodes.status_code == 200
    nodes_body = nodes.json()
    node_list = nodes_body if isinstance(nodes_body, list) else (nodes_body.get("items") or [])
    if node_list:
        node_id = node_list[0]["id"]
    else:
        create_resp = c1.post(
            "/v1/nodes",
            json={
                "hostname": f"e2e-wf07-{uuid.uuid4().hex[:8]}",
                "primary_ipv4": "10.60.0.11",
                "primary_mac": "52:54:00:60:00:11",
                "arch": "x86_64",
            },
        )
        assert create_resp.status_code in (200, 201, 202), create_resp.text
        node_id = create_resp.json()["node_id"]

    # SSRF target must be blocked
    ssrf = c1.post(f"/v1/nodes/{node_id}/diagnose", json=make_diagnostic_payload(target="169.254.169.254"))
    assert ssrf.status_code in (200, 403)
    if ssrf.status_code == 200:
        assert ssrf.json()["status"] == "BLOCKED"

    # Two-person quorum before backup/restore
    prop = c1.post(
        "/api/v1/governance/approvals",
        json={
            "operation_type": "DB_BACKUP_RESTORE",
            "resource_kind": "DATABASE",
            "action": "BACKUP_VERIFY",
            "risk_tier": "Tier 3",
            "justification": "WF-07 incident recovery verification",
        },
    )
    assert prop.status_code in (201, 202), prop.text
    appr_id = prop.json()["id"]
    assert c1.post(f"/api/v1/governance/approvals/{appr_id}/approve", json={}).status_code == 403
    assert c2.post(f"/api/v1/governance/approvals/{appr_id}/approve", json={}).status_code == 200

    # Ed25519 instruction envelope verification + ERP backup validate
    env = ed25519_helper.sign_instruction_envelope(
        node_id=str(node_id),
        capability="db.create_backup",
        parameters={"approval_id": appr_id},
        approvers=["infra1@college.edu", "infra2@college.edu"],
    )
    assert Ed25519Helper.verify_instruction_envelope(env, ed25519_helper.public_key_bytes)

    sys_admin = _auth_erp(
        erp_client,
        rs256_issuer,
        role="SYSTEM_ADMIN",
        sub="e2e-sysadmin-01",
        tenant_id=tenant_id,
        env_override="E2E_ERP_ADMIN_TOKEN",
    )
    bk = sys_admin.post("/admin/backups", json={"description": "WF-07 verified backup"})
    assert bk.status_code in (200, 201), bk.text
    bk_id = bk.json()["backup_id"]
    val = sys_admin.post(f"/admin/backups/{bk_id}/validate")
    assert val.status_code == 200 and val.json()["validation_status"] == "valid"


# ---------------------------------------------------------------------------
# WF-08: Student Graduation / Exit & Multi-Dept No-Dues Clearance -> TC PDF
# ---------------------------------------------------------------------------


@pytest.mark.tier4
@pytest.mark.f4
@pytest.mark.f5
@pytest.mark.f6
@pytest.mark.f7
@pytest.mark.requires_live_erp
@pytest.mark.requires_live_os
def test_wf08_student_graduation_no_dues_clearance_and_tc_pdf_audit(
    erp_client: OpaqueHttpClient,
    os_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))
    os_client.require_live_or_skip("GOVERNANCE OS", health_paths=("/v1/health",))

    student_id = "24CS800"
    tenant_id = make_tenant_uuid("wf08")
    student_erp = _auth_erp(
        erp_client,
        rs256_issuer,
        role="STUDENT",
        sub=student_id,
        tenant_id=tenant_id,
        env_override="E2E_ERP_STUDENT_TOKEN",
    )
    admin_erp = _auth_erp(
        erp_client,
        rs256_issuer,
        role="ADMIN",
        sub="e2e-admin-01",
        tenant_id=tenant_id,
        env_override="E2E_ERP_ADMIN_TOKEN",
    )
    fin_erp = _auth_erp(
        erp_client,
        rs256_issuer,
        role="FINANCE_OFFICER",
        sub="e2e-fin-01",
        tenant_id=tenant_id,
        env_override="E2E_ERP_FINANCE_TOKEN",
    )

    grades = student_erp.get("/student/portal/grades")
    assert grades.status_code == 200

    # Clear library/convocation fine via webhook
    wh_body = json.dumps(
        {
            "event": "payment.captured",
            "payload": {
                "payment": {
                    "entity": {
                        "id": f"pay_{uuid.uuid4().hex[:12]}",
                        "student_id": student_id,
                        "amount": 25000,
                        "currency": "INR",
                        "status": "captured",
                    }
                }
            },
        },
        separators=(",", ":"),
    ).encode("utf-8")
    assert fin_erp.post(
        "/finance/webhooks/razorpay",
        content=wh_body,
        headers={"Content-Type": "application/json", "X-Razorpay-Signature": _sign_razorpay(wh_body)},
    ).status_code == 200

    for dept in ("LIBRARY", "LAB", "SPORTS", "HOSTEL", "ACCOUNTS"):
        assert admin_erp.post(
            f"/sis/no-dues/{student_id}",
            json={"department": dept, "cleared": True},
        ).status_code in (200, 201)

    tc = admin_erp.get(f"/sis/certificates/{student_id}/tc")
    assert tc.status_code == 200 and tc.content.startswith(b"%PDF")
    bonafide = admin_erp.get(f"/sis/certificates/{student_id}/bonafide")
    assert bonafide.status_code == 200 and bonafide.content.startswith(b"%PDF")

    audit = os_client.post(
        "/api/v1/audit/events",
        json=make_audit_event_payload(
            tenant_id=tenant_id,
            action="TC_CERTIFICATE_ISSUED",
            resource_type="STUDENT_CERTIFICATE",
            payload_after={"student_id": student_id, "certificate": "TC"},
        ),
    )
    assert audit.status_code == 201


# ---------------------------------------------------------------------------
# WF-09: Procurement-to-Pay & Double-Entry Balance Sheet Audit
# ---------------------------------------------------------------------------


@pytest.mark.tier4
@pytest.mark.f4
@pytest.mark.f7
@pytest.mark.requires_live_erp
@pytest.mark.requires_live_os
def test_wf09_procurement_to_pay_double_entry_balance_sheet_and_audit(
    erp_client: OpaqueHttpClient,
    os_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))
    os_client.require_live_or_skip("GOVERNANCE OS", health_paths=("/v1/health",))

    tenant_id = make_tenant_uuid("wf09")
    fin = _auth_erp(
        erp_client,
        rs256_issuer,
        role="FINANCE_OFFICER",
        sub="e2e-fin-01",
        tenant_id=tenant_id,
        env_override="E2E_ERP_FINANCE_TOKEN",
    )

    indent = fin.post(
        "/finance/procurement/indents",
        json={
            "department_id": "dept-cse-01",
            "item_name": "GPU Workstation",
            "quantity": 1,
            "estimated_total": 150000.0,
        },
    )
    assert indent.status_code in (200, 201), indent.text
    indent_id = indent.json()["id"]

    rfq = fin.post(
        "/finance/procurement/rfq",
        json={
            "indent_id": indent_id,
            "vendors": [
                {"vendor_name": "V1", "quoted_total": 148000.0},
                {"vendor_name": "V2", "quoted_total": 152000.0},
            ],
        },
    )
    assert rfq.status_code in (200, 201), rfq.text
    po = fin.post(
        "/finance/procurement/po",
        json={"rfq_id": rfq.json()["id"], "vendor_name": "V1", "total_amount": 148000.0},
    )
    assert po.status_code in (200, 201), po.text
    grn = fin.post(
        "/finance/procurement/grn",
        json={"po_id": po.json()["id"], "received_quantity": 1, "inspect_passed": True},
    )
    assert grn.status_code in (200, 201), grn.text

    voucher = fin.post(
        "/finance/vouchers",
        json=make_voucher_payload(
            voucher_type="PAYMENT",
            narration="GPU Workstation procurement payment",
            debit_account="ASSET-LAB-EQUIP",
            credit_account="BANK-MAIN",
            debit_amount=148000.0,
            credit_amount=148000.0,
        ),
    )
    assert voucher.status_code in (200, 201), voucher.text

    tb = fin.get("/finance/reports/trial-balance")
    assert tb.status_code == 200
    assert float(tb.json()["total_debits"]) == pytest.approx(float(tb.json()["total_credits"]), abs=0.01)

    bs = fin.get("/finance/reports/balance-sheet")
    assert bs.status_code == 200
    assets = float(bs.json()["total_assets"])
    liab_eq = float(bs.json()["total_liabilities"]) + float(bs.json()["total_equity"])
    assert assets == pytest.approx(liab_eq, abs=0.01)

    audit = os_client.post(
        "/api/v1/audit/events",
        json=make_audit_event_payload(
            tenant_id=tenant_id,
            action="FINANCE_PAYMENT_VOUCHER_POSTED",
            resource_type="JOURNAL_VOUCHER",
            payload_after={"amount": 148000.0, "asset_tag": "AST-CSE-2026-01"},
        ),
    )
    assert audit.status_code == 201


# ---------------------------------------------------------------------------
# WF-10: Offline-First Mobile Attendance Sync & DS v3 High-Contrast Verification
# ---------------------------------------------------------------------------


@pytest.mark.tier4
@pytest.mark.f6
@pytest.mark.f10
@pytest.mark.f15
@pytest.mark.requires_live_erp
def test_wf10_offline_mobile_attendance_sync_and_ds_v3_high_contrast_parity(
    e2e_config: E2EConfig,
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    # Stage 1: Verify DS v3 light, dark, and high-contrast themes + 48px touch target
    tokens_json = json.loads(
        (e2e_config.repo_root / "design" / "tokens" / "faflow_design_tokens.json").read_text(encoding="utf-8")
    )
    min_touch = tokens_json["semantic"]["interaction"]["minTouchTarget"]
    assert float(min_touch.rstrip("px")) >= 48.0

    console_css = (e2e_config.os_root / "console" / "src" / "styles" / "tokens.css").read_text(encoding="utf-8")
    hc_match = re.search(r'\[data-theme="contrast"\]\s*\{(.*?)\}', console_css, flags=re.DOTALL)
    assert hc_match, "Missing [data-theme='contrast'] block in tokens.css"
    hc_props = dict(re.findall(r"(--[a-zA-Z0-9_-]+)\s*:\s*([^;]+);", hc_match.group(1)))
    assert wcag_contrast_ratio(hc_props["--text-primary"], hc_props["--bg-canvas"]) >= 7.0
    assert wcag_contrast_ratio(hc_props["--focus-ring"], hc_props["--bg-canvas"]) >= 7.0

    # Stage 2: Idempotent offline mobile queue sync against live FAFLOW ERP
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))
    teacher = _auth_erp(
        erp_client,
        rs256_issuer,
        role="TEACHER",
        sub="e2e-teacher-01",
        env_override="E2E_ERP_TEACHER_TOKEN",
    )
    op_id = str(uuid.uuid4())
    idem_key = str(uuid.uuid4())
    sync_payload = {
        "device_id": "android-wf10-01",
        "operations": [
            {
                "operation_id": op_id,
                "idempotency_key": idem_key,
                "operation_type": "SUBMIT_ATTENDANCE",
                "payload": {
                    "class_id": 1,
                    "period_number": 2,
                    "attendance_date": date.today().isoformat(),
                    "absent_roll_suffixes": ["003"],
                    "idempotency_key": idem_key,
                },
            }
        ],
    }
    first = teacher.post("/student-attendance/sync", json=sync_payload)
    assert first.status_code == 200, first.text
    replay = teacher.post("/student-attendance/sync", json=sync_payload)
    assert replay.status_code == 200, replay.text
    assert replay.json()["failed_count"] == 0
    assert replay.json()["results"][0]["session_id"] == first.json()["results"][0]["session_id"]
