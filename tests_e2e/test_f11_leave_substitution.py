"""Feature #11: Leave & Substitution Optimization (P2) — Tier 1 & Tier 2 E2E Tests."""

from __future__ import annotations

import os
from datetime import date, timedelta

import pytest

from harness.clients import OpaqueHttpClient
from harness.crypto_helpers import RS256TestIssuer
from harness.domain_fixtures import make_leave_payload, make_payroll_payload, make_tenant_uuid


def _auth_erp(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
    *,
    role: str = "TEACHER",
    sub: str = "e2e-leave-teacher-01",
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
                "tenant_id": tenant_id or make_tenant_uuid("f11-leave"),
                "email": f"{sub}@college.edu",
                "name": "E2E Leave Actor",
                "department_id": department_id,
                "roles": [role],
                "active_role": role,
                "permissions": ["leave:apply", "leave:approve", "substitution:assign"],
            }
        )
    return erp_client.with_tokens(bearer_token=token)


def _next_weekday(offset_days: int = 2) -> str:
    d = date.today() + timedelta(days=offset_days)
    while d.weekday() >= 5:
        d += timedelta(days=1)
    return d.isoformat()


def _next_sunday() -> str:
    d = date.today() + timedelta(days=1)
    while d.weekday() != 6:
        d += timedelta(days=1)
    return d.isoformat()


# ---------------------------------------------------------------------------
# Tier 1: Category-Partition Feature Coverage (5 tests)
# ---------------------------------------------------------------------------


@pytest.mark.tier1
@pytest.mark.f11
@pytest.mark.requires_live_erp
def test_t1_f11_01_validate_evaluate_policy_and_batch_submit(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))
    teacher = _auth_erp(erp_client, rs256_issuer, role="TEACHER", sub="teacher-f11-01")
    target_date = _next_weekday(2)

    val_resp = teacher.post(
        "/leaves/validate",
        json={
            "date": target_date,
            "policy_code": "CL",
            "whole_day": False,
            "period_numbers": [1, 2],
        },
    )
    assert val_resp.status_code == 200, val_resp.text
    assert val_resp.json()["allowed"] is True

    eval_resp = teacher.post(
        "/leaves/evaluate-policy",
        json={
            "date": target_date,
            "policy_code": "CL",
            "whole_day": False,
            "period_numbers": [1, 2],
        },
    )
    assert eval_resp.status_code == 200, eval_resp.text
    eval_body = eval_resp.json()
    assert eval_body["can_submit"] is True
    assert eval_body["compliant"] is True

    batch_resp = teacher.post(
        "/leaves/batch",
        json={
            **make_leave_payload(date_str=target_date, period_numbers=[1, 2], leave_type="CL"),
            "whole_day": False,
        },
    )
    assert batch_resp.status_code == 201, batch_resp.text
    leaves = batch_resp.json()
    assert isinstance(leaves, list) and len(leaves) == 2


@pytest.mark.tier1
@pytest.mark.f11
@pytest.mark.requires_live_erp
def test_t1_f11_02_hod_approve_recommendations_assign_and_credit_balance(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))
    teacher = _auth_erp(erp_client, rs256_issuer, role="TEACHER", sub="teacher-f11-02")
    hod = _auth_erp(
        erp_client,
        rs256_issuer,
        role="HOD",
        sub="hod-f11-02",
        env_override="E2E_ERP_HOD_TOKEN",
    )

    target_date = _next_weekday(3)
    created = teacher.post(
        "/leaves/batch",
        json=make_leave_payload(date_str=target_date, period_numbers=[1], leave_type="CL"),
    )
    assert created.status_code == 201, created.text
    leave_id = created.json()[0]["id"]

    approve_resp = hod.patch(f"/leaves/{leave_id}/approve")
    assert approve_resp.status_code == 200, approve_resp.text
    app_data = approve_resp.json()
    assert app_data["leave"]["status"] == "approved"
    assert isinstance(app_data["free_teachers"], list)

    rec_resp = hod.get(f"/leaves/{leave_id}/recommendations")
    assert rec_resp.status_code == 200, rec_resp.text
    recs = rec_resp.json()
    assert isinstance(recs, list) and len(recs) >= 1
    top_sub_id = recs[0]["teacher"]["id"]

    assign_resp = hod.post(
        f"/leaves/{leave_id}/assign-recommended",
        json={"substitute_teacher_id": top_sub_id},
    )
    assert assign_resp.status_code == 201, assign_resp.text
    assign_body = assign_resp.json()
    assert assign_body["assignment_type"] == "faculty_recommended"

    credits_resp = hod.get(f"/teachers/{top_sub_id}/credits")
    assert credits_resp.status_code == 200, credits_resp.text


@pytest.mark.tier1
@pytest.mark.f11
@pytest.mark.requires_live_erp
def test_t1_f11_03_three_tier_approval_workflow_and_ledger_consume(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))
    teacher = _auth_erp(erp_client, rs256_issuer, role="TEACHER", sub="teacher-f11-03")
    sub_peer = _auth_erp(erp_client, rs256_issuer, role="TEACHER", sub="sub-peer-f11-03")
    hod = _auth_erp(
        erp_client,
        rs256_issuer,
        role="HOD",
        sub="hod-f11-03",
        env_override="E2E_ERP_HOD_TOKEN",
    )
    principal = _auth_erp(
        erp_client,
        rs256_issuer,
        role="PRINCIPAL",
        sub="principal-f11-03",
        env_override="E2E_ERP_PRINCIPAL_TOKEN",
    )

    bal_before = teacher.get("/leave-balances/me")
    assert bal_before.status_code == 200, bal_before.text
    rem_before = float(bal_before.json()["total_remaining"])

    target_date = _next_weekday(4)
    created = teacher.post(
        "/leaves/batch",
        json=make_leave_payload(date_str=target_date, period_numbers=[1], leave_type="CL"),
    )
    assert created.status_code == 201, created.text
    leave_id = created.json()[0]["id"]

    # Tier 1: Peer Substitute acceptance
    t1 = sub_peer.post(f"/leaves/{leave_id}/substitute-accept", json={"accepted": True})
    assert t1.status_code == 200, t1.text

    # Tier 2: HOD approval
    t2 = hod.patch(f"/leaves/{leave_id}/approve")
    assert t2.status_code == 200, t2.text

    # Tier 3: Principal finalization
    t3 = principal.patch(f"/leaves/{leave_id}/principal-approve", json={"approved": True})
    assert t3.status_code == 200, t3.text

    consume = hod.post(f"/leaves/{leave_id}/consume")
    assert consume.status_code == 200, consume.text
    assert consume.json()["status"] == "consumed"

    bal_after = teacher.get("/leave-balances/me")
    assert bal_after.status_code == 200, bal_after.text
    assert float(bal_after.json()["total_remaining"]) < rem_before


@pytest.mark.tier1
@pytest.mark.f11
@pytest.mark.requires_live_erp
def test_t1_f11_04_advisory_mode_hod_approve_with_exception(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))
    principal = _auth_erp(
        erp_client,
        rs256_issuer,
        role="PRINCIPAL",
        sub="principal-adv-01",
        env_override="E2E_ERP_PRINCIPAL_TOKEN",
    )
    teacher = _auth_erp(erp_client, rs256_issuer, role="TEACHER", sub="teacher-adv-01")
    hod = _auth_erp(
        erp_client,
        rs256_issuer,
        role="HOD",
        sub="hod-adv-01",
        env_override="E2E_ERP_HOD_TOKEN",
    )

    mode_resp = principal.patch(
        "/policy-settings/enforcement-mode",
        json={"mode": "ADVISORY", "reason": "E2E advisory exception verification"},
    )
    assert mode_resp.status_code == 200, mode_resp.text

    target_date = _next_weekday(5)
    submit = teacher.post(
        "/leaves/batch",
        json={
            **make_leave_payload(date_str=target_date, period_numbers=[1], leave_type="CL"),
            "policy_warning_acknowledged": True,
        },
    )
    assert submit.status_code == 201, submit.text
    leave_id = submit.json()[0]["id"]

    exc_resp = hod.patch(
        f"/leaves/{leave_id}/approve-with-exception",
        json={
            "hod_acknowledged": True,
            "exception_reason": "Approved for external university board duty",
        },
    )
    assert exc_resp.status_code == 200, exc_resp.text
    assert exc_resp.json()["leave"]["status"] == "approved_with_exception"


@pytest.mark.tier1
@pytest.mark.f11
@pytest.mark.requires_live_erp
def test_t1_f11_05_approved_lwp_automatically_feeds_payroll_lop_days(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))
    teacher = _auth_erp(erp_client, rs256_issuer, role="TEACHER", sub="FAC-LWP-01")
    hod = _auth_erp(
        erp_client,
        rs256_issuer,
        role="HOD",
        sub="hod-lwp-01",
        env_override="E2E_ERP_HOD_TOKEN",
    )

    lwp_date = _next_weekday(6)
    created = teacher.post(
        "/leaves/batch",
        json={
            "date": lwp_date,
            "whole_day": True,
            "leave_type": "LWP",
            "reason": "Unpaid personal leave",
        },
    )
    assert created.status_code == 201, created.text
    for item in created.json():
        app_resp = hod.patch(f"/leaves/{item['id']}/approve")
        assert app_resp.status_code == 200, app_resp.text

    parsed_date = date.fromisoformat(lwp_date)
    payroll_resp = hod.post(
        "/payroll/runs/compute",
        json={
            **make_payroll_payload(
                employee_id="FAC-LWP-01",
                year=parsed_date.year,
                month=parsed_date.month,
            ),
            "derive_lop_from_leaves": True,
        },
    )
    assert payroll_resp.status_code in (200, 201), payroll_resp.text
    data = payroll_resp.json()
    assert float(data.get("lop_days", 0.0)) >= 1.0
    assert float(data.get("lop_deduction", 0.0)) > 0.0


# ---------------------------------------------------------------------------
# Tier 2: Boundary Value Analysis & Negative/Security Probing (5 tests)
# ---------------------------------------------------------------------------


@pytest.mark.tier2
@pytest.mark.f11
@pytest.mark.requires_live_erp
def test_t2_f11_01_strict_mode_policy_violation_and_empty_exception_blocked(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))
    principal = _auth_erp(
        erp_client,
        rs256_issuer,
        role="PRINCIPAL",
        sub="principal-strict-01",
        env_override="E2E_ERP_PRINCIPAL_TOKEN",
    )
    teacher = _auth_erp(erp_client, rs256_issuer, role="TEACHER", sub="teacher-strict-01")
    hod = _auth_erp(
        erp_client,
        rs256_issuer,
        role="HOD",
        sub="hod-strict-01",
        env_override="E2E_ERP_HOD_TOKEN",
    )

    mode_resp = principal.patch(
        "/policy-settings/enforcement-mode",
        json={"mode": "STRICT", "reason": "E2E strict enforcement test"},
    )
    assert mode_resp.status_code == 200, mode_resp.text

    # Request leave exceeding monthly limit / balance in STRICT mode
    target_date = _next_weekday(7)
    eval_resp = teacher.post(
        "/leaves/evaluate-policy",
        json={
            "date": target_date,
            "policy_code": "CL",
            "whole_day": True,
        },
    )
    assert eval_resp.status_code == 200, eval_resp.text
    if not eval_resp.json()["can_submit"]:
        blocked = teacher.post(
            "/leaves/batch",
            json={
                "date": target_date,
                "whole_day": True,
                "leave_type": "CL",
                "reason": "Exceeding limit in STRICT mode",
            },
        )
        assert blocked.status_code in (400, 422), blocked.text

    # Empty exception_reason or hod_acknowledged=False must be rejected
    bad_exc = hod.patch(
        "/leaves/1/approve-with-exception",
        json={"hod_acknowledged": False, "exception_reason": ""},
    )
    assert bad_exc.status_code in (400, 404, 422), bad_exc.text


@pytest.mark.tier2
@pytest.mark.f11
@pytest.mark.requires_live_erp
def test_t2_f11_02_non_working_day_or_no_periods_returns_400_not_500(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))
    teacher = _auth_erp(erp_client, rs256_issuer, role="TEACHER", sub="teacher-holiday-01")

    sunday = _next_sunday()
    resp = teacher.post(
        "/leaves/batch",
        json={
            "date": sunday,
            "whole_day": True,
            "leave_type": "CL",
            "reason": "Holiday/Sunday leave probe",
        },
    )
    assert resp.status_code == 400, (
        f"Non-working day must return 400 (never 500): {resp.status_code} {resp.text}"
    )


@pytest.mark.tier2
@pytest.mark.f11
@pytest.mark.requires_live_erp
def test_t2_f11_03_locked_assignment_undo_or_reassign_blocked(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))
    teacher = _auth_erp(erp_client, rs256_issuer, role="TEACHER", sub="teacher-lock-01")
    hod = _auth_erp(
        erp_client,
        rs256_issuer,
        role="HOD",
        sub="hod-lock-01",
        env_override="E2E_ERP_HOD_TOKEN",
    )

    target_date = _next_weekday(8)
    created = teacher.post(
        "/leaves/batch",
        json=make_leave_payload(date_str=target_date, period_numbers=[1], leave_type="CL"),
    )
    assert created.status_code == 201, created.text
    leave_id = created.json()[0]["id"]
    hod.patch(f"/leaves/{leave_id}/approve")

    recs = hod.get(f"/leaves/{leave_id}/recommendations").json()
    assert recs, "Expected substitute recommendation to lock"
    sub_id = recs[0]["teacher"]["id"]
    hod.post(f"/leaves/{leave_id}/assign", json={"substitute_teacher_id": sub_id})

    lock_resp = hod.post(f"/leaves/{leave_id}/lock", json={"locked": True})
    assert lock_resp.status_code == 200, lock_resp.text
    assert lock_resp.json()["is_locked"] is True

    undo_resp = teacher.post(f"/teacher/substitution/leave/{leave_id}/undo-assignment")
    assert undo_resp.status_code in (400, 403, 409), (
        f"Locked assignment undo must be blocked: {undo_resp.status_code} {undo_resp.text}"
    )


@pytest.mark.tier2
@pytest.mark.f11
@pytest.mark.requires_live_erp
def test_t2_f11_04_double_booked_or_busy_substitute_rejected(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))
    teacher = _auth_erp(erp_client, rs256_issuer, role="TEACHER", sub="teacher-busy-01")
    hod = _auth_erp(
        erp_client,
        rs256_issuer,
        role="HOD",
        sub="hod-busy-01",
        env_override="E2E_ERP_HOD_TOKEN",
    )

    target_date = _next_weekday(9)
    created = teacher.post(
        "/leaves/batch",
        json=make_leave_payload(date_str=target_date, period_numbers=[1], leave_type="CL"),
    )
    assert created.status_code == 201, created.text
    leave_id = created.json()[0]["id"]
    hod.patch(f"/leaves/{leave_id}/approve")

    # Self-substitution / teacher already on leave in that slot must fail
    self_id = created.json()[0]["teacher_id"]
    conflict_resp = hod.post(
        f"/leaves/{leave_id}/assign",
        json={"substitute_teacher_id": self_id},
    )
    assert conflict_resp.status_code in (400, 409, 422), conflict_resp.text


@pytest.mark.tier2
@pytest.mark.f11
@pytest.mark.requires_live_erp
def test_t2_f11_05_cross_department_hod_leave_approval_blocked(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))
    teacher_dept_b = _auth_erp(
        erp_client,
        rs256_issuer,
        role="TEACHER",
        sub="teacher-dept-b",
        department_id=2,
        env_override="E2E_ERP_TEACHER_B_TOKEN",
    )
    hod_dept_a = _auth_erp(
        erp_client,
        rs256_issuer,
        role="HOD",
        sub="hod-dept-a",
        department_id=1,
        env_override="E2E_ERP_HOD_A_TOKEN",
    )

    target_date = _next_weekday(10)
    created = teacher_dept_b.post(
        "/leaves/batch",
        json=make_leave_payload(date_str=target_date, period_numbers=[1], leave_type="CL"),
    )
    assert created.status_code == 201, created.text
    leave_id = created.json()[0]["id"]

    cross_resp = hod_dept_a.patch(
        f"/leaves/{leave_id}/approve",
        headers={"X-Department-ID": "1"},
    )
    assert cross_resp.status_code in (403, 404), (
        f"Cross-department HOD approval must be blocked: {cross_resp.status_code} {cross_resp.text}"
    )
