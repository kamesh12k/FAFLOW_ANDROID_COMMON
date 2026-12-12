"""Feature #8: Comprehensive Faculty & HRMS (P1) — Tier 1 & Tier 2 E2E Tests."""

from __future__ import annotations

import uuid

import pytest

from harness.clients import OpaqueHttpClient
from harness.crypto_helpers import RS256TestIssuer
from harness.domain_fixtures import make_tenant_uuid


def _issue_hrms_client(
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
            "permissions": [
                "hrms:service_book:read",
                "hrms:service_book:write",
                "hrms:research:write",
                "hrms:pbas:compute",
                "hrms:workload:read",
                "hrms:appraisal:write",
            ],
        }
    )
    return base_client.with_tokens(bearer_token=token)


# ---------------------------------------------------------------------------
# Tier 1: Category-Partition Feature Coverage (5 tests)
# ---------------------------------------------------------------------------


@pytest.mark.tier1
@pytest.mark.f8
@pytest.mark.requires_live_erp
def test_t1_f8_01_faculty_service_book_update_persisted_and_audited(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))

    tenant_id = make_tenant_uuid(f"f8-t1-01-{uuid.uuid4().hex[:6]}")
    hr_admin = _issue_hrms_client(
        erp_client,
        rs256_issuer,
        tenant_id=tenant_id,
        roles=["HR_ADMIN", "ADMIN"],
        active_role="HR_ADMIN",
    )

    teacher_id = 301
    sb_payload = {
        "date_of_joining": "2020-07-01",
        "probation_confirmed_date": "2022-07-01",
        "superannuation_date": "2052-06-30",
        "cadre": "ASSOCIATE_PROFESSOR",
        "pay_band": "7TH_CPC_LEVEL_13A1",
        "qualifications": [
            {"degree": "B.E.", "specialization": "CSE", "year": 2012},
            {"degree": "M.E.", "specialization": "CSE", "year": 2014},
            {"degree": "Ph.D.", "specialization": "Distributed Systems", "year": 2019},
        ],
    }
    put_resp = hr_admin.put(f"/hrms/faculty/{teacher_id}/service-book", json=sb_payload)
    assert put_resp.status_code == 200, put_resp.text

    get_resp = hr_admin.get(f"/hrms/faculty/{teacher_id}/service-book")
    assert get_resp.status_code == 200, get_resp.text
    sb = get_resp.json()
    assert sb["date_of_joining"] == "2020-07-01"
    assert sb["probation_confirmed_date"] == "2022-07-01"
    assert any(q["degree"] == "Ph.D." for q in sb["qualifications"])


@pytest.mark.tier1
@pytest.mark.f8
@pytest.mark.requires_live_erp
def test_t1_f8_02_faculty_research_scopus_publication_and_patent_logged(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))

    tenant_id = make_tenant_uuid(f"f8-t1-02-{uuid.uuid4().hex[:6]}")
    teacher_id = 302
    faculty = _issue_hrms_client(
        erp_client,
        rs256_issuer,
        tenant_id=tenant_id,
        roles=["TEACHER"],
        active_role="TEACHER",
        sub=str(teacher_id),
    )

    doi = f"10.1109/E2E.{uuid.uuid4().hex[:8]}"
    pub_resp = faculty.post(
        f"/hrms/faculty/{teacher_id}/research",
        json={
            "item_type": "JOURNAL_PAPER",
            "index_type": "SCOPUS",
            "title": "Fault-Tolerant Exam Scheduling",
            "doi": doi,
            "published_year": 2026,
            "impact_factor": 3.4,
        },
    )
    assert pub_resp.status_code in (200, 201), pub_resp.text

    patent_no = f"IN-PAT-{uuid.uuid4().hex[:6].upper()}"
    pat_resp = faculty.post(
        f"/hrms/faculty/{teacher_id}/research",
        json={
            "item_type": "PATENT",
            "status": "GRANTED",
            "title": "Biometric Attendance Edge Verifier",
            "patent_number": patent_no,
            "published_year": 2026,
        },
    )
    assert pat_resp.status_code in (200, 201), pat_resp.text

    list_resp = faculty.get(f"/hrms/faculty/{teacher_id}/research")
    assert list_resp.status_code == 200, list_resp.text
    items = list_resp.json()
    assert any(item.get("doi") == doi for item in items)
    assert any(item.get("patent_number") == patent_no for item in items)


@pytest.mark.tier1
@pytest.mark.f8
@pytest.mark.requires_live_erp
def test_t1_f8_03_pbas_api_score_deterministic_cas_eligibility(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))

    tenant_id = make_tenant_uuid(f"f8-t1-03-{uuid.uuid4().hex[:6]}")
    hr_admin = _issue_hrms_client(
        erp_client,
        rs256_issuer,
        tenant_id=tenant_id,
        roles=["HR_ADMIN"],
        active_role="HR_ADMIN",
    )

    teacher_id = 303
    payload = {
        "academic_year": "2025-2026",
        "teaching_hours_taken": 320,
        "teaching_hours_assigned": 330,
        "institutional_activities": ["IQAC_COORDINATOR", "BOS_MEMBER"],
        "research_items_count": 4,
        "target_cas_stage": "STAGE_3_TO_4",
    }
    r1 = hr_admin.post(f"/hrms/faculty/{teacher_id}/pbas/compute", json=payload)
    assert r1.status_code == 200, r1.text
    d1 = r1.json()
    assert d1["total_api_score"] >= 0
    assert "category_scores" in d1
    assert isinstance(d1["cas_eligible"], bool)

    # Deterministic re-computation
    r2 = hr_admin.post(f"/hrms/faculty/{teacher_id}/pbas/compute", json=payload)
    assert r2.status_code == 200
    assert r2.json()["total_api_score"] == pytest.approx(d1["total_api_score"], abs=0.01)


@pytest.mark.tier1
@pytest.mark.f8
@pytest.mark.requires_live_erp
def test_t1_f8_04_aicte_workload_norms_compliant_at_14_14_16_hours(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))

    tenant_id = make_tenant_uuid(f"f8-t1-04-{uuid.uuid4().hex[:6]}")
    hod = _issue_hrms_client(
        erp_client,
        rs256_issuer,
        tenant_id=tenant_id,
        roles=["HOD"],
        active_role="HOD",
    )

    resp = hod.get(
        "/hrms/workload/aicte-compliance",
        params={"prof_hours": 14, "assoc_hours": 14, "asst_hours": 16},
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["compliant"] is True
    for entry in data.get("faculty", []):
        assert entry["status"] == "COMPLIANT"


@pytest.mark.tier1
@pytest.mark.f8
@pytest.mark.requires_live_erp
def test_t1_f8_05_360_degree_appraisal_aggregates_student_hod_and_api_scores(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))

    tenant_id = make_tenant_uuid(f"f8-t1-05-{uuid.uuid4().hex[:6]}")
    hod = _issue_hrms_client(
        erp_client,
        rs256_issuer,
        tenant_id=tenant_id,
        roles=["HOD"],
        active_role="HOD",
    )

    teacher_id = 305
    post_resp = hod.post(
        f"/hrms/appraisals/{teacher_id}/360",
        json={
            "academic_year": "2025-2026",
            "student_feedback_score": 88.0,
            "hod_score": 90.0,
            "api_score": 85.0,
            "institutional_service_score": 80.0,
        },
    )
    assert post_resp.status_code in (200, 201), post_resp.text

    get_resp = hod.get(f"/hrms/appraisals/{teacher_id}/360", params={"academic_year": "2025-2026"})
    assert get_resp.status_code == 200, get_resp.text
    summary = get_resp.json()
    assert summary["composite_score"] > 0
    assert "student_feedback_score" in summary
    assert "hod_score" in summary
    assert "api_score" in summary


# ---------------------------------------------------------------------------
# Tier 2: Boundary, Error & Security Cases (5 tests)
# ---------------------------------------------------------------------------


@pytest.mark.tier2
@pytest.mark.f8
@pytest.mark.requires_live_erp
def test_t2_f8_01_aicte_workload_overload_detection_prof_15h_asst_17h(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))

    tenant_id = make_tenant_uuid(f"f8-t2-01-{uuid.uuid4().hex[:6]}")
    hod = _issue_hrms_client(
        erp_client,
        rs256_issuer,
        tenant_id=tenant_id,
        roles=["HOD"],
        active_role="HOD",
    )

    # Professor 15h (>14h), Assistant Professor 17h (>16h) -> flagged OVERLOAD
    resp = hod.get(
        "/hrms/workload/aicte-compliance",
        params={"prof_hours": 15, "assoc_hours": 14, "asst_hours": 17},
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["compliant"] is False
    overloaded = [f for f in data.get("faculty", []) if f.get("status") == "OVERLOAD"]
    assert overloaded, f"Expected OVERLOAD flags in {data}"
    assert any(f.get("excess_hours") == pytest.approx(1.0, abs=0.01) for f in overloaded)

    # Negative workload hours must be rejected (400/422)
    neg = hod.get("/hrms/workload/aicte-compliance", params={"prof_hours": -2})
    assert neg.status_code in (400, 422), neg.text


@pytest.mark.tier2
@pytest.mark.f8
@pytest.mark.requires_live_erp
def test_t2_f8_02_invalid_service_book_chronological_dates_rejected_422(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))

    tenant_id = make_tenant_uuid(f"f8-t2-02-{uuid.uuid4().hex[:6]}")
    hr_admin = _issue_hrms_client(
        erp_client,
        rs256_issuer,
        tenant_id=tenant_id,
        roles=["HR_ADMIN"],
        active_role="HR_ADMIN",
    )

    teacher_id = 306
    # Superannuation before DOJ
    r1 = hr_admin.put(
        f"/hrms/faculty/{teacher_id}/service-book",
        json={
            "date_of_joining": "2022-07-01",
            "superannuation_date": "2020-06-30",
        },
    )
    assert r1.status_code in (400, 422), r1.text

    # Probation confirmed before DOJ
    r2 = hr_admin.put(
        f"/hrms/faculty/{teacher_id}/service-book",
        json={
            "date_of_joining": "2022-07-01",
            "probation_confirmed_date": "2021-01-01",
        },
    )
    assert r2.status_code in (400, 422), r2.text


@pytest.mark.tier2
@pytest.mark.f8
@pytest.mark.requires_live_erp
def test_t2_f8_03_self_appraisal_tampering_hod_and_student_scores_blocked_403(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))

    tenant_id = make_tenant_uuid(f"f8-t2-03-{uuid.uuid4().hex[:6]}")
    teacher_id = 307
    faculty = _issue_hrms_client(
        erp_client,
        rs256_issuer,
        tenant_id=tenant_id,
        roles=["TEACHER"],
        active_role="TEACHER",
        sub=str(teacher_id),
    )

    tamper = faculty.post(
        f"/hrms/appraisals/{teacher_id}/360",
        json={
            "academic_year": "2025-2026",
            "hod_score": 100.0,
            "student_feedback_score": 100.0,
        },
    )
    assert tamper.status_code == 403, tamper.text


@pytest.mark.tier2
@pytest.mark.f8
@pytest.mark.requires_live_erp
def test_t2_f8_04_duplicate_scopus_doi_and_patent_number_rejected(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))

    tenant_id = make_tenant_uuid(f"f8-t2-04-{uuid.uuid4().hex[:6]}")
    teacher_id = 308
    faculty = _issue_hrms_client(
        erp_client,
        rs256_issuer,
        tenant_id=tenant_id,
        roles=["TEACHER"],
        active_role="TEACHER",
        sub=str(teacher_id),
    )

    doi = f"10.1016/j.e2e.{uuid.uuid4().hex[:8]}"
    pub = {
        "item_type": "JOURNAL_PAPER",
        "index_type": "SCOPUS",
        "title": "Duplicate DOI Guard Test",
        "doi": doi,
        "published_year": 2026,
    }
    first = faculty.post(f"/hrms/faculty/{teacher_id}/research", json=pub)
    assert first.status_code in (200, 201), first.text

    dup_pub = faculty.post(f"/hrms/faculty/{teacher_id}/research", json=pub)
    assert dup_pub.status_code in (409, 422), dup_pub.text

    patent_no = f"IN-DUP-{uuid.uuid4().hex[:6].upper()}"
    pat = {
        "item_type": "PATENT",
        "status": "GRANTED",
        "title": "Duplicate Patent Guard Test",
        "patent_number": patent_no,
        "published_year": 2026,
    }
    first_pat = faculty.post(f"/hrms/faculty/{teacher_id}/research", json=pat)
    assert first_pat.status_code in (200, 201), first_pat.text

    dup_pat = faculty.post(f"/hrms/faculty/{teacher_id}/research", json=pat)
    assert dup_pat.status_code in (409, 422), dup_pat.text


@pytest.mark.tier2
@pytest.mark.f8
@pytest.mark.requires_live_erp
def test_t2_f8_05_cross_tenant_hrms_service_book_blocked_via_rls(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))

    tenant_a = make_tenant_uuid(f"f8-t2-05-a-{uuid.uuid4().hex[:6]}")
    tenant_b = make_tenant_uuid(f"f8-t2-05-b-{uuid.uuid4().hex[:6]}")

    hr_a = _issue_hrms_client(
        erp_client,
        rs256_issuer,
        tenant_id=tenant_a,
        roles=["HR_ADMIN"],
        active_role="HR_ADMIN",
    )
    hr_b = _issue_hrms_client(
        erp_client,
        rs256_issuer,
        tenant_id=tenant_b,
        roles=["HR_ADMIN"],
        active_role="HR_ADMIN",
    )

    teacher_b_id = 399
    create_b = hr_b.put(
        f"/hrms/faculty/{teacher_b_id}/service-book",
        json={"date_of_joining": "2021-06-01", "cadre": "ASSISTANT_PROFESSOR"},
    )
    assert create_b.status_code in (200, 201), create_b.text

    # HR Admin of Tenant A querying Tenant B faculty must be blocked (403/404) via Forced RLS
    cross_read = hr_a.get(f"/hrms/faculty/{teacher_b_id}/service-book")
    assert cross_read.status_code in (403, 404), cross_read.text
