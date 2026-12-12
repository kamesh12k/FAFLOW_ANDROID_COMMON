"""Feature #13: Accreditation Evidence & OBE (P1) — Tier 1 & Tier 2 E2E Tests."""

from __future__ import annotations

import os

import pytest

from harness.clients import OpaqueHttpClient
from harness.crypto_helpers import RS256TestIssuer
from harness.domain_fixtures import make_obe_payload, make_tenant_uuid


def _auth_erp(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
    *,
    role: str = "TEACHER",
    sub: str = "e2e-obe-faculty-01",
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
                "tenant_id": tenant_id or make_tenant_uuid("f13-obe"),
                "email": f"{sub}@college.edu",
                "name": "E2E OBE Coordinator",
                "department_id": department_id,
                "roles": [role],
                "active_role": role,
                "permissions": ["obe:write", "naac:write", "naac:read"],
            }
        )
    return erp_client.with_tokens(bearer_token=token)


# ---------------------------------------------------------------------------
# Tier 1: Category-Partition Feature Coverage (5 tests)
# ---------------------------------------------------------------------------


@pytest.mark.tier1
@pytest.mark.f13
@pytest.mark.requires_live_erp
def test_t1_f13_01_define_course_outcomes_k1_k5_and_copo_matrix(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))
    client = _auth_erp(erp_client, rs256_issuer)
    subject_id = "CS401"

    co_payload = make_obe_payload(subject_code=subject_id, co_count=5)
    co_resp = client.post(f"/obe/courses/{subject_id}/outcomes", json=co_payload)
    assert co_resp.status_code in (200, 201), co_resp.text

    matrix_payload = {
        "matrix": {
            "CO1": {"PO1": 3, "PO2": 2, "PSO1": 3},
            "CO2": {"PO1": 2, "PO3": 3, "PSO1": 2},
            "CO3": {"PO2": 3, "PO4": 2, "PSO2": 3},
            "CO4": {"PO3": 2, "PO5": 3, "PSO2": 2},
            "CO5": {"PO1": 2, "PO12": 2, "PSO1": 3},
        }
    }
    mat_resp = client.put(f"/obe/courses/{subject_id}/co-po-matrix", json=matrix_payload)
    assert mat_resp.status_code == 200, mat_resp.text

    get_resp = client.get(f"/obe/courses/{subject_id}/outcomes")
    assert get_resp.status_code == 200, get_resp.text
    assert len(get_resp.json().get("outcomes", [])) == 5


@pytest.mark.tier1
@pytest.mark.f13
@pytest.mark.requires_live_erp
def test_t1_f13_02_compute_direct_cie_see_and_indirect_survey_attainment(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))
    client = _auth_erp(erp_client, rs256_issuer)
    subject_id = "CS401"

    compute_payload = {
        "direct_weight": 0.80,
        "indirect_weight": 0.20,
        "cie_weight": 0.40,
        "see_weight": 0.60,
        "question_co_map": {"CIE_Q1": "CO1", "CIE_Q2": "CO2", "SEE_Q1": "CO1", "SEE_Q2": "CO2"},
        "direct_scores": {
            "CO1": {"cie_pct": 78.0, "see_pct": 72.0},
            "CO2": {"cie_pct": 82.0, "see_pct": 74.0},
        },
        "indirect_surveys": {
            "program_exit": {"CO1": 85.0, "CO2": 80.0},
            "alumni": {"CO1": 80.0, "CO2": 75.0},
            "employer": {"CO1": 82.0, "CO2": 78.0},
        },
    }
    resp = client.post(f"/obe/courses/{subject_id}/attainment/compute", json=compute_payload)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert "co_attainment" in body
    assert "po_attainment" in body
    for co_code, pct in body["co_attainment"].items():
        val = float(pct["final_pct"] if isinstance(pct, dict) else pct)
        assert 0.0 <= val <= 100.0, f"Invalid attainment percentage for {co_code}: {val}"


@pytest.mark.tier1
@pytest.mark.f13
@pytest.mark.requires_live_erp
def test_t1_f13_03_naac_ssr_criterion3_upload_with_geotag(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))
    client = _auth_erp(
        erp_client,
        rs256_issuer,
        role="IQAC_COORDINATOR",
        sub="iqac-coord-01",
        env_override="E2E_ERP_IQAC_TOKEN",
    )

    evidence_payload = {
        "criterion": 3,
        "metric_code": "3.3.1",
        "title": "Research Innovation Ecosystem Proof",
        "academic_year": "2026-2027",
        "document_url": "https://storage.college.edu/naac/c3/3.3.1-proof.pdf",
        "geo_tag": {
            "lat": 13.0827,
            "lon": 80.2707,
            "captured_at": "2026-11-26T10:15:00Z",
        },
    }
    resp = client.post("/naac/ssr/evidence", json=evidence_payload)
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["criterion"] == 3
    assert str(body["version"]) in ("1", "v1")


@pytest.mark.tier1
@pytest.mark.f13
@pytest.mark.requires_live_erp
def test_t1_f13_04_naac_evidence_versioning_preserves_v1_on_v2_upload(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))
    client = _auth_erp(
        erp_client,
        rs256_issuer,
        role="IQAC_COORDINATOR",
        sub="iqac-coord-02",
        env_override="E2E_ERP_IQAC_TOKEN",
    )

    metric = "3.4.2"
    v1_resp = client.post(
        "/naac/ssr/evidence",
        json={
            "criterion": 3,
            "metric_code": metric,
            "title": "Patents Published v1",
            "academic_year": "2026-2027",
            "document_url": "https://storage.college.edu/naac/c3/3.4.2-v1.pdf",
            "geo_tag": {"lat": 13.0827, "lon": 80.2707, "captured_at": "2026-11-26T09:00:00Z"},
        },
    )
    assert v1_resp.status_code == 201, v1_resp.text

    v2_resp = client.post(
        "/naac/ssr/evidence",
        json={
            "criterion": 3,
            "metric_code": metric,
            "title": "Patents Published v2",
            "academic_year": "2026-2027",
            "document_url": "https://storage.college.edu/naac/c3/3.4.2-v2.pdf",
            "geo_tag": {"lat": 13.0827, "lon": 80.2707, "captured_at": "2026-11-26T11:00:00Z"},
        },
    )
    assert v2_resp.status_code == 201, v2_resp.text
    assert str(v2_resp.json()["version"]) in ("2", "v2")

    hist_resp = client.get(
        "/naac/ssr/evidence",
        params={"criterion": 3, "metric_code": metric, "include_history": True},
    )
    assert hist_resp.status_code == 200, hist_resp.text
    versions = {str(item["version"]) for item in hist_resp.json()}
    assert ({"1", "2"}.issubset(versions) or {"v1", "v2"}.issubset(versions)), versions


@pytest.mark.tier1
@pytest.mark.f13
@pytest.mark.requires_live_erp
def test_t1_f13_05_naac_evidence_criterion_filter_dvv_ready(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))
    client = _auth_erp(
        erp_client,
        rs256_issuer,
        role="IQAC_COORDINATOR",
        sub="iqac-coord-03",
        env_override="E2E_ERP_IQAC_TOKEN",
    )

    resp = client.get("/naac/ssr/evidence", params={"criterion": 3})
    assert resp.status_code == 200, resp.text
    items = resp.json()
    assert isinstance(items, list)
    for item in items:
        assert item["criterion"] == 3
        assert item.get("document_url")
        assert item.get("geo_tag") is not None


# ---------------------------------------------------------------------------
# Tier 2: Boundary Value Analysis & Negative/Security Probing (5 tests)
# ---------------------------------------------------------------------------


@pytest.mark.tier2
@pytest.mark.f13
@pytest.mark.requires_live_erp
def test_t2_f13_01_invalid_bloom_k7_and_correlation_level_4_rejected_422(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))
    client = _auth_erp(erp_client, rs256_issuer)
    subject_id = "CS401"

    bad_bloom = client.post(
        f"/obe/courses/{subject_id}/outcomes",
        json={
            "subject_code": subject_id,
            "outcomes": [{"code": "CO1", "bloom_level": "K7", "target_pct": 60.0}],
        },
    )
    assert bad_bloom.status_code == 422, f"Bloom K7 must be rejected 422: {bad_bloom.text}"

    bad_corr = client.put(
        f"/obe/courses/{subject_id}/co-po-matrix",
        json={"matrix": {"CO1": {"PO1": 4}}},
    )
    assert bad_corr.status_code == 422, f"Correlation 4 must be rejected 422: {bad_corr.text}"


@pytest.mark.tier2
@pytest.mark.f13
@pytest.mark.requires_live_erp
def test_t2_f13_02_direct_indirect_weightage_not_100_percent_rejected_422(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))
    client = _auth_erp(erp_client, rs256_issuer)

    resp = client.post(
        "/obe/courses/CS401/attainment/compute",
        json={
            "direct_weight": 0.80,
            "indirect_weight": 0.30,
            "direct_scores": {"CO1": {"cie_pct": 75.0, "see_pct": 75.0}},
            "indirect_surveys": {"program_exit": {"CO1": 80.0}},
        },
    )
    assert resp.status_code == 422, f"Weight sum 1.10 != 1.00 must be 422: {resp.text}"


@pytest.mark.tier2
@pytest.mark.f13
@pytest.mark.requires_live_erp
def test_t2_f13_03_naac_missing_geotag_on_physical_evidence_rejected_422(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))
    client = _auth_erp(
        erp_client,
        rs256_issuer,
        role="IQAC_COORDINATOR",
        sub="iqac-coord-neg",
        env_override="E2E_ERP_IQAC_TOKEN",
    )

    resp = client.post(
        "/naac/ssr/evidence",
        json={
            "criterion": 4,
            "metric_code": "4.1.1",
            "title": "Smart Classroom Infrastructure Photo",
            "academic_year": "2026-2027",
            "document_url": "https://storage.college.edu/naac/c4/classroom.jpg",
            "requires_geo_tag": True,
        },
    )
    assert resp.status_code == 422, f"Missing geo-tag on physical verification artifact must be 422: {resp.text}"


@pytest.mark.tier2
@pytest.mark.f13
@pytest.mark.requires_live_erp
def test_t2_f13_04_unmapped_exam_question_blocks_attainment_compute_422(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))
    client = _auth_erp(erp_client, rs256_issuer)

    resp = client.post(
        "/obe/courses/CS401/attainment/compute",
        json={
            "direct_weight": 0.80,
            "indirect_weight": 0.20,
            "question_co_map": {"SEE_Q1": "CO1", "SEE_Q5": None},
            "see_question_marks": {"SEE_Q1": 18.0, "SEE_Q5": 14.0},
        },
    )
    assert resp.status_code == 422, f"Unmapped exam question SEE_Q5 must return 422: {resp.text}"
    assert "SEE_Q5" in resp.text


@pytest.mark.tier2
@pytest.mark.f13
@pytest.mark.requires_live_erp
def test_t2_f13_05_cross_department_obe_mutation_blocked_403(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))
    faculty_dept_a = _auth_erp(
        erp_client,
        rs256_issuer,
        role="TEACHER",
        sub="faculty-dept-a",
        department_id=1,
        env_override="E2E_ERP_TEACHER_TOKEN",
    )

    resp = faculty_dept_a.put(
        "/obe/courses/MECH-301/co-po-matrix",
        json={"matrix": {"CO1": {"PO1": 3}}},
        headers={"X-Department-ID": "1"},
    )
    assert resp.status_code == 403, f"Cross-department OBE mutation must return 403: {resp.text}"
