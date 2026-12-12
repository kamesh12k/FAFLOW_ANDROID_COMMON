"""Feature #12: Statutory Compliance Engine (P1) — Tier 1 & Tier 2 E2E Tests."""

from __future__ import annotations

import os

import pytest

from harness.clients import DatabaseProbe, E2EConfig, OpaqueHttpClient
from harness.crypto_helpers import RS256TestIssuer
from harness.domain_fixtures import make_audit_event_payload, make_tenant_uuid


def _auth_erp(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
    *,
    role: str = "PRINCIPAL",
    sub: str = "e2e-principal-stat-01",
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
                "tenant_id": tenant_id or make_tenant_uuid("f12-statutory"),
                "email": f"{sub}@college.edu",
                "name": "E2E Statutory Officer",
                "department_id": "dept-admin-01",
                "roles": [role],
                "active_role": role,
                "permissions": ["statutory:read", "statutory:export"],
            }
        )
    return erp_client.with_tokens(bearer_token=token)


# ---------------------------------------------------------------------------
# Tier 1: Category-Partition Feature Coverage (5 tests)
# ---------------------------------------------------------------------------


@pytest.mark.tier1
@pytest.mark.f12
@pytest.mark.requires_live_erp
def test_t1_f12_01_aicte_validate_fsr_1_15_and_cadre_1_2_6_compliant(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))
    client = _auth_erp(erp_client, rs256_issuer)

    resp = client.get(
        "/statutory/aicte/validate",
        params={"academic_year": "2026-2027"},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["compliant"] is True
    assert body["fsr"] in ("1:15", "1:20") or float(body.get("fsr_ratio", 15.0)) <= 20.0
    assert "cadre_ratio" in body


@pytest.mark.tier1
@pytest.mark.f12
@pytest.mark.requires_live_erp
def test_t1_f12_02_nirf_extract_compiles_all_five_pillars(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))
    client = _auth_erp(erp_client, rs256_issuer)

    resp = client.get(
        "/statutory/nirf/extract",
        params={"academic_year": "2026-2027"},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    pillars = body.get("pillars", body)
    for pillar in ("TLR", "RPC", "GO", "OI", "PR"):
        assert pillar in pillars, f"Missing NIRF pillar {pillar} in {list(pillars.keys())}"
    assert "faculty_count" in pillars["TLR"] or "phd_ratio" in pillars["TLR"]


@pytest.mark.tier1
@pytest.mark.f12
@pytest.mark.requires_live_erp
def test_t1_f12_03_aishe_dcf_export_enrollment_and_staff_counts(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))
    client = _auth_erp(erp_client, rs256_issuer)

    resp = client.get(
        "/statutory/aishe/dcf-export",
        params={"academic_year": "2026-2027", "format": "json"},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body.get("aishe_code")
    assert "program_enrollments" in body or "enrollment" in body
    assert "staff_counts" in body or "teaching_staff_count" in body


@pytest.mark.tier1
@pytest.mark.f12
@pytest.mark.requires_live_erp
def test_t1_f12_04_aicte_instructional_area_norms_validated(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))
    client = _auth_erp(erp_client, rs256_issuer)

    resp = client.get(
        "/statutory/aicte/validate",
        params={"academic_year": "2026-2027"},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["area_compliant"] is True
    assert float(body["actual_instructional_area_sqm"]) >= float(
        body["required_instructional_area_sqm"]
    )


@pytest.mark.tier1
@pytest.mark.f12
@pytest.mark.requires_live_erp
@pytest.mark.requires_live_os
def test_t1_f12_05_compliance_snapshot_export_recorded_in_audit_ledger(
    erp_client: OpaqueHttpClient,
    os_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
    e2e_config: E2EConfig,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))
    os_client.require_live_or_skip("GOVERNANCE OS", health_paths=("/v1/health", "/health"))

    tenant_id = make_tenant_uuid("f12-audit")
    erp = _auth_erp(erp_client, rs256_issuer, tenant_id=tenant_id)
    export_resp = erp.get(
        "/statutory/aishe/dcf-export",
        params={"academic_year": "2026-2027"},
    )
    assert export_resp.status_code == 200, export_resp.text

    audit_ev = make_audit_event_payload(
        tenant_id=tenant_id,
        action="AISHE_DCF_EXPORT",
        resource_type="STATUTORY_REPORT",
        actor_id="e2e-principal-stat-01",
        payload_before={},
        payload_after={"academic_year": "2026-2027", "status": "EXPORTED"},
    )
    audit_resp = os_client.post(
        "/api/v1/audit/events",
        json=audit_ev,
        headers={"X-Internal-Token": e2e_config.internal_token},
    )
    assert audit_resp.status_code == 201, audit_resp.text
    audit_body = audit_resp.json()
    assert audit_body["status"] == "RECORDED"
    assert len(audit_body["hash"]) == 64


# ---------------------------------------------------------------------------
# Tier 2: Boundary Value Analysis & Negative/Security Probing (5 tests)
# ---------------------------------------------------------------------------


@pytest.mark.tier2
@pytest.mark.f12
@pytest.mark.requires_live_erp
def test_t2_f12_01_aicte_fsr_and_cadre_deficit_detection(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))
    client = _auth_erp(erp_client, rs256_issuer)

    resp = client.get(
        "/statutory/aicte/validate",
        params={
            "academic_year": "2026-2027",
            "students_count": 320,
            "faculty_count": 15,
            "professors": 0,
            "associate_professors": 2,
            "assistant_professors": 12,
        },
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["compliant"] is False
    assert int(body.get("faculty_shortfall", 0)) > 0
    assert int(body.get("professor_shortfall", 0)) > 0


@pytest.mark.tier2
@pytest.mark.f12
@pytest.mark.requires_live_erp
def test_t2_f12_02_zero_denominator_guard_no_500_error(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))
    client = _auth_erp(erp_client, rs256_issuer)

    resp = client.get(
        "/statutory/aicte/validate",
        params={
            "academic_year": "2026-2027",
            "students_count": 0,
            "faculty_count": 0,
        },
    )
    assert resp.status_code != 500, f"Zero denominator caused 500 error: {resp.text}"
    assert resp.status_code in (200, 400, 422), resp.text


@pytest.mark.tier2
@pytest.mark.f12
@pytest.mark.requires_live_erp
def test_t2_f12_03_missing_mandatory_aishe_code_returns_422(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))
    fresh_tenant = make_tenant_uuid("f12-missing-aishe-code")
    client = _auth_erp(
        erp_client,
        rs256_issuer,
        tenant_id=fresh_tenant,
        sub="principal-no-aishe",
    )

    resp = client.get(
        "/statutory/aishe/dcf-export",
        params={"academic_year": "2026-2027"},
    )
    assert resp.status_code == 422, (
        f"Missing mandatory aishe_code must return 422: {resp.status_code} {resp.text}"
    )
    assert "aishe" in resp.text.lower()


@pytest.mark.tier2
@pytest.mark.f12
@pytest.mark.requires_live_erp
def test_t2_f12_04_unauthorized_student_or_teacher_aishe_export_blocked_403(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))

    for role, sub, env_key in (
        ("STUDENT", "student-stat-01", "E2E_ERP_STUDENT_TOKEN"),
        ("TEACHER", "teacher-stat-01", "E2E_ERP_TEACHER_TOKEN"),
    ):
        unpriv = _auth_erp(erp_client, rs256_issuer, role=role, sub=sub, env_override=env_key)
        resp = unpriv.get(
            "/statutory/aishe/dcf-export",
            params={"academic_year": "2026-2027"},
        )
        assert resp.status_code == 403, f"Role {role} must receive 403: {resp.status_code} {resp.text}"


@pytest.mark.tier2
@pytest.mark.f12
@pytest.mark.requires_live_erp
@pytest.mark.requires_live_db
def test_t2_f12_05_cross_tenant_rls_isolation_nirf_and_aishe(
    erp_client: OpaqueHttpClient,
    db_probe: DatabaseProbe,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))
    db_probe.require_db_or_skip()

    tenant_a = make_tenant_uuid("f12-tenant-a")
    tenant_b = make_tenant_uuid("f12-tenant-b")

    client_a = _auth_erp(erp_client, rs256_issuer, tenant_id=tenant_a, sub="prin-a")
    client_b = _auth_erp(erp_client, rs256_issuer, tenant_id=tenant_b, sub="prin-b")

    nirf_a = client_a.get("/statutory/nirf/extract", params={"academic_year": "2026-2027"})
    nirf_b = client_b.get("/statutory/nirf/extract", params={"academic_year": "2026-2027"})
    assert nirf_a.status_code == 200, nirf_a.text
    assert nirf_b.status_code == 200, nirf_b.text
    assert nirf_a.json().get("tenant_id") != tenant_b

    aishe_a = client_a.get("/statutory/aishe/dcf-export", params={"academic_year": "2026-2027"})
    assert aishe_a.status_code in (200, 422), aishe_a.text
    if aishe_a.status_code == 200:
        assert aishe_a.json().get("tenant_id") != tenant_b

    # Verify DB Forced RLS isolates tenant_b rows when session GUC is set to tenant_a
    conn = db_probe.connect()
    try:
        with conn.cursor() as cur:
            cur.execute("SET LOCAL ROLE faflow_app;")
            db_probe.set_tenant_guc(cur, tenant_a)
            cur.execute("SELECT count(*) FROM users WHERE tenant_id = %s::uuid;", (tenant_b,))
            assert cur.fetchone()[0] == 0
    finally:
        conn.rollback()
        conn.close()
