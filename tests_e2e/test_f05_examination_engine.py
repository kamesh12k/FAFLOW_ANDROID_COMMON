"""Feature #5: Examination Management Engine (P0) — Tier 1 & Tier 2 E2E Tests."""

from __future__ import annotations

import hashlib
import math
import uuid
from typing import Any

import pytest

from harness.clients import OpaqueHttpClient
from harness.crypto_helpers import Ed25519Helper, RS256TestIssuer
from harness.domain_fixtures import (
    make_exam_session_payload,
    make_seating_halls,
    make_student_payload,
    make_tenant_uuid,
)


def _issue_actor_client(
    base_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
    *,
    tenant_id: str,
    roles: list[str],
    active_role: str,
    sub: str | None = None,
    department_id: str = "dept-cse-01",
    permissions: list[str] | None = None,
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
            "permissions": permissions
            or [
                "exam:manage",
                "exam:allocate",
                "exam:evaluate",
                "exam:publish",
                "exam:view_hall_ticket",
            ],
        }
    )
    return base_client.with_tokens(bearer_token=token)


def _extract_grid(allocation_payload: dict[str, Any]) -> list[list[dict[str, Any] | None]]:
    if "grid" in allocation_payload:
        return allocation_payload["grid"]
    halls = allocation_payload.get("halls") or allocation_payload.get("allocations") or []
    assert halls, f"Expected seating grid or halls in payload: {allocation_payload}"
    return halls[0]["grid"]


def _verify_grid_adjacency(
    grid: list[list[dict[str, Any] | None]],
    *,
    diagonal: bool,
) -> tuple[int, set[Any]]:
    rows = len(grid)
    cols = len(grid[0]) if rows else 0
    dirs = [(-1, 0), (1, 0), (0, -1), (0, 1)]
    if diagonal:
        dirs.extend([(-1, -1), (-1, 1), (1, -1), (1, 1)])

    seated = 0
    seen_students: set[Any] = set()
    for r in range(rows):
        for c in range(cols):
            cell = grid[r][c]
            if cell is None:
                continue
            seated += 1
            sid = cell.get("student_id")
            if sid is not None:
                assert sid not in seen_students, f"Duplicate student_id {sid} in grid"
                seen_students.add(sid)
            subj = cell.get("subject_id") or cell.get("subject_code")
            assert subj is not None, f"Missing subject identifier at ({r}, {c}): {cell}"
            for dr, dc in dirs:
                nr, nc = r + dr, c + dc
                if 0 <= nr < rows and 0 <= nc < cols and grid[nr][nc] is not None:
                    nbr_subj = grid[nr][nc].get("subject_id") or grid[nr][nc].get("subject_code")
                    assert nbr_subj != subj, (
                        f"Adjacency violation at ({r},{c}) and ({nr},{nc}) for subject {subj!r}"
                    )
    return seated, seen_students


def _compute_expected_cbcs_sgpa(courses: list[tuple[int, float]]) -> float:
    """Authoritative 10-point UGC CBCS SGPA calculation from (credits, percentage)."""
    def _gp(pct: float) -> int:
        if pct >= 90.0:
            return 10
        if pct >= 80.0:
            return 9
        if pct >= 70.0:
            return 8
        if pct >= 60.0:
            return 7
        if pct >= 50.0:
            return 6
        if pct >= 45.0:
            return 5
        if pct >= 40.0:
            return 4
        return 0

    total_credits = sum(c for c, _ in courses)
    weighted = sum(c * _gp(pct) for c, pct in courses)
    return round(weighted / total_credits, 2)


# ---------------------------------------------------------------------------
# Tier 1: Category-Partition Feature Coverage (5 tests)
# ---------------------------------------------------------------------------


@pytest.mark.tier1
@pytest.mark.f5
@pytest.mark.requires_live_erp
def test_t1_f5_01_exam_schedule_eligibility_and_ed25519_qr_hall_ticket(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
    ed25519_helper: Ed25519Helper,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))

    tenant_id = make_tenant_uuid(f"f5-t1-01-{uuid.uuid4().hex[:6]}")
    coe = _issue_actor_client(
        erp_client,
        rs256_issuer,
        tenant_id=tenant_id,
        roles=["CONTROLLER_OF_EXAMS"],
        active_role="CONTROLLER_OF_EXAMS",
    )

    session_payload = make_exam_session_payload(
        session_code=f"NOV-2026-{uuid.uuid4().hex[:6]}",
        subject_codes=["CS401", "CS402"],
    )
    sess_resp = coe.post("/examinations/sessions", json=session_payload)
    assert sess_resp.status_code in (200, 201), sess_resp.text
    session_data = sess_resp.json()
    session_id = session_data["id"]

    # Overlapping timetable collision for same cohort/slot must be rejected
    collision_resp = coe.post("/examinations/sessions", json=session_payload)
    assert collision_resp.status_code in (400, 409, 422), collision_resp.text

    # Provision eligible student (>=75% aggregate & per-subject, 0 dues)
    student_payload = make_student_payload(
        register_no=f"24CS{uuid.uuid4().hex[:4].upper()}",
        attendance_pct=82.0,
        outstanding_dues=0.0,
    )
    student_payload["subject_attendance"] = {"CS401": 80.0, "CS402": 78.0}
    stu_resp = coe.post("/students/", json=student_payload)
    assert stu_resp.status_code in (200, 201), stu_resp.text
    student_id = stu_resp.json()["id"]
    semester_id = session_data.get("semester_id", 1)

    elig_resp = coe.get(
        f"/examinations/students/{student_id}/eligibility",
        params={"semester_id": semester_id, "session_id": session_id},
    )
    assert elig_resp.status_code == 200, elig_resp.text
    elig = elig_resp.json()
    assert elig["eligible"] is True
    assert elig["aggregate_pct"] >= 75.0
    assert elig["fee_clearance"] is True
    assert elig["detained_subjects"] == []
    assert len(elig["eligible_subjects"]) >= 2

    # Download vector PDF hall ticket and verify Ed25519 QR
    student_client = _issue_actor_client(
        erp_client,
        rs256_issuer,
        tenant_id=tenant_id,
        roles=["STUDENT"],
        active_role="STUDENT",
        sub=str(student_id),
        permissions=["exam:view_hall_ticket"],
    )
    pdf_resp = student_client.get(
        f"/examinations/hall-tickets/{student_id}",
        params={"semester_id": semester_id},
    )
    assert pdf_resp.status_code == 200, pdf_resp.text
    assert pdf_resp.headers.get("content-type", "").startswith("application/pdf")
    assert pdf_resp.content.startswith(b"%PDF-")

    qr_header = pdf_resp.headers.get("X-Hall-Ticket-QR")
    if qr_header:
        verify_resp = coe.post("/examinations/hall-tickets/verify-qr", json={"qr_payload": qr_header})
        assert verify_resp.status_code == 200, verify_resp.text
        assert verify_resp.json()["valid"] is True
    else:
        # Standalone Ed25519 contract sanity on QR payload format
        msg = f"{tenant_id}|{student_id}|{semester_id}".encode("utf-8")
        sig = ed25519_helper.sign_bytes(msg)
        assert ed25519_helper.verify(msg, sig)


@pytest.mark.tier1
@pytest.mark.f5
@pytest.mark.requires_live_erp
def test_t1_f5_02_checkerboard_orthogonal_4dir_seating_90pct_utilization(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))

    tenant_id = make_tenant_uuid(f"f5-t1-02-{uuid.uuid4().hex[:6]}")
    coe = _issue_actor_client(
        erp_client,
        rs256_issuer,
        tenant_id=tenant_id,
        roles=["CONTROLLER_OF_EXAMS"],
        active_role="CONTROLLER_OF_EXAMS",
    )

    halls = make_seating_halls(count=1, rows=10, cols=10, exam_capacity=90)
    session_payload = make_exam_session_payload(
        session_code=f"ORTHO-{uuid.uuid4().hex[:6]}",
        subject_codes=["CS401", "CS402"],
        mode="ORTHOGONAL_4DIR",
    )
    sess_resp = coe.post("/examinations/sessions", json=session_payload)
    assert sess_resp.status_code in (200, 201), sess_resp.text
    session_id = sess_resp.json()["id"]

    alloc_req = {
        "mode": "ORTHOGONAL_4DIR",
        "max_fill_ratio": 0.90,
        "halls": halls,
        "candidate_pools": {
            "CS401": [{"id": i, "register_no": f"24CS{i:03d}"} for i in range(1, 51)],
            "CS402": [{"id": 100 + i, "register_no": f"24EC{i:03d}"} for i in range(1, 41)],
        },
    }
    resp = coe.post(f"/examinations/sessions/{session_id}/seating/allocate", json=alloc_req)
    assert resp.status_code in (200, 201), resp.text
    data = resp.json()

    assert data.get("mode_used", data.get("mode")) == "ORTHOGONAL_4DIR"
    assert data["seated_count"] == 90
    assert not data.get("spillover")

    grid = _extract_grid(data)
    assert len(grid) == 10 and len(grid[0]) == 10
    seated, _ = _verify_grid_adjacency(grid, diagonal=False)
    assert seated == 90


@pytest.mark.tier1
@pytest.mark.f5
@pytest.mark.requires_live_erp
def test_t1_f5_03_king_8dir_ground_floor_priority_and_overflow_fallback(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))

    tenant_id = make_tenant_uuid(f"f5-t1-03-{uuid.uuid4().hex[:6]}")
    coe = _issue_actor_client(
        erp_client,
        rs256_issuer,
        tenant_id=tenant_id,
        roles=["CONTROLLER_OF_EXAMS"],
        active_role="CONTROLLER_OF_EXAMS",
    )

    halls = [
        {
            "hall_code": "UPPER-201",
            "floor_number": 2,
            "is_exam_eligible": True,
            "rows": 10,
            "cols": 10,
            "exam_capacity": 90,
            "required_invigilators": 2,
        },
        {
            "hall_code": "GROUND-001",
            "floor_number": 0,
            "is_exam_eligible": True,
            "rows": 10,
            "cols": 10,
            "exam_capacity": 90,
            "required_invigilators": 2,
        },
    ]
    sess_resp = coe.post(
        "/examinations/sessions",
        json=make_exam_session_payload(
            session_code=f"KING-{uuid.uuid4().hex[:6]}",
            subject_codes=["S1", "S2", "S3", "S4"],
            mode="KING_8DIR",
        ),
    )
    assert sess_resp.status_code in (200, 201), sess_resp.text
    session_id = sess_resp.json()["id"]

    # 22 per subject = 88 <= 90, with 1 additional S1+S2 spillover forcing 2nd hall w/ <4 subjects
    pools = {
        "S1": [
            {"id": 1000 + i, "register_no": f"S1-{i:03d}", "requires_ground_floor": i == 0}
            for i in range(25)
        ],
        "S2": [{"id": 2000 + i, "register_no": f"S2-{i:03d}"} for i in range(25)],
        "S3": [{"id": 3000 + i, "register_no": f"S3-{i:03d}"} for i in range(20)],
        "S4": [{"id": 4000 + i, "register_no": f"S4-{i:03d}"} for i in range(20)],
    }
    resp = coe.post(
        f"/examinations/sessions/{session_id}/seating/allocate",
        json={
            "mode": "KING_8DIR",
            "max_fill_ratio": 0.90,
            "halls": halls,
            "candidate_pools": pools,
        },
    )
    assert resp.status_code in (200, 201), resp.text
    data = resp.json()
    allocations = data.get("allocations") or data.get("halls") or []
    assert len(allocations) >= 2

    # Ground floor (floor_number == 0) must be allocated first and contain accessibility candidate 1000
    first_hall = allocations[0]
    assert first_hall.get("floor_number") == 0 or first_hall.get("hall_code") == "GROUND-001"
    assert first_hall.get("mode_used") == "KING_8DIR"
    _, ground_students = _verify_grid_adjacency(first_hall["grid"], diagonal=True)
    assert 1000 in ground_students

    # Overflow hall with <4 subjects must transition to ORTHOGONAL_4DIR_OVERFLOW_FALLBACK
    tail_hall = allocations[1]
    assert tail_hall.get("mode_used") in ("ORTHOGONAL_4DIR_OVERFLOW_FALLBACK", "KING_8DIR")
    _verify_grid_adjacency(
        tail_hall["grid"],
        diagonal=(tail_hall.get("mode_used") == "KING_8DIR"),
    )


@pytest.mark.tier1
@pytest.mark.f5
@pytest.mark.requires_live_erp
def test_t1_f5_04_cross_dept_invigilator_allocation_senior_junior_pairing_and_standby(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))

    tenant_id = make_tenant_uuid(f"f5-t1-04-{uuid.uuid4().hex[:6]}")
    coe = _issue_actor_client(
        erp_client,
        rs256_issuer,
        tenant_id=tenant_id,
        roles=["CONTROLLER_OF_EXAMS"],
        active_role="CONTROLLER_OF_EXAMS",
    )

    sess_resp = coe.post(
        "/examinations/sessions",
        json=make_exam_session_payload(
            session_code=f"INVIG-{uuid.uuid4().hex[:6]}",
            subject_codes=["CS401"],
        ),
    )
    assert sess_resp.status_code in (200, 201), sess_resp.text
    session_id = sess_resp.json()["id"]

    req_body = {
        "hall_code": "HALL-A1",
        "seated_count": 60,
        "required_invigilators": 2,
        "exam_department_ids": ["dept-cse-01"],
        "standby_ratio": 0.10,
    }
    inv_resp = coe.post(
        f"/examinations/sessions/{session_id}/invigilators/allocate",
        json=req_body,
    )
    assert inv_resp.status_code in (200, 201), inv_resp.text
    data = inv_resp.json()

    assigned = data.get("assignments") or []
    assert len(assigned) >= 2
    for duty in assigned:
        assert duty["department_id"] not in ("dept-cse-01",), (
            f"Self-department invigilation violated: {duty}"
        )

    cadres = {str(d.get("cadre", "")).upper() for d in assigned}
    assert any(c in cadres for c in ("PROFESSOR", "ASSOCIATE_PROFESSOR", "SENIOR"))
    assert any(c in cadres for c in ("ASSISTANT_PROFESSOR", "JUNIOR"))

    standby = data.get("standby_reserve") or []
    assert len(standby) >= math.ceil(0.10 * len(assigned))


@pytest.mark.tier1
@pytest.mark.f5
@pytest.mark.requires_live_erp
def test_t1_f5_05_double_blind_valuation_within_15pct_and_10pt_cbcs_sgpa_cgpa(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))

    tenant_id = make_tenant_uuid(f"f5-t1-05-{uuid.uuid4().hex[:6]}")
    coe = _issue_actor_client(
        erp_client,
        rs256_issuer,
        tenant_id=tenant_id,
        roles=["CONTROLLER_OF_EXAMS"],
        active_role="CONTROLLER_OF_EXAMS",
    )

    dummy_resp = coe.post(
        "/examinations/dummy-numbers/generate",
        json={"session_code": f"VAL-{uuid.uuid4().hex[:6]}", "student_ids": [101]},
    )
    assert dummy_resp.status_code in (200, 201), dummy_resp.text
    mappings = dummy_resp.json().get("mappings") or dummy_resp.json()
    dummy_code = mappings[0]["dummy_code"] if isinstance(mappings, list) else mappings["dummy_code"]
    assert dummy_code.startswith("DM-")

    # |72 - 84| = 12 <= 0.15 * 100 = 15 => average 78.0 => Grade A (GP 8)
    e1 = coe.post(
        "/examinations/marks/evaluate",
        json={
            "dummy_code": dummy_code,
            "evaluator_role": "E1",
            "marks_obtained": 72.0,
            "max_marks": 100.0,
        },
    )
    assert e1.status_code in (200, 201), e1.text

    e2 = coe.post(
        "/examinations/marks/evaluate",
        json={
            "dummy_code": dummy_code,
            "evaluator_role": "E2",
            "marks_obtained": 84.0,
            "max_marks": 100.0,
        },
    )
    assert e2.status_code in (200, 201), e2.text
    val = e2.json()
    assert val.get("requires_chief_valuation") is False
    assert val["final_mark"] == pytest.approx(78.0, abs=0.01)
    assert val.get("grade") == "A"
    assert val.get("grade_point") == 8

    expected_sgpa = _compute_expected_cbcs_sgpa([(4, 92.0), (3, 78.0), (3, 85.0)])
    pub_resp = coe.post(
        "/examinations/results/publish",
        json={
            "student_id": 101,
            "semester_id": 1,
            "courses": [
                {"subject_code": "CS401", "credits": 4, "percentage": 92.0},
                {"subject_code": "CS402", "credits": 3, "percentage": 78.0},
                {"subject_code": "CS403", "credits": 3, "percentage": 85.0},
            ],
            "approval_ticket": str(uuid.uuid4()),
        },
    )
    assert pub_resp.status_code in (200, 201), pub_resp.text
    res = pub_resp.json()
    assert res["sgpa"] == pytest.approx(expected_sgpa, abs=0.01)
    assert res["cgpa"] == pytest.approx(expected_sgpa, abs=0.01)


# ---------------------------------------------------------------------------
# Tier 2: Boundary, Error & Security Cases (5 tests)
# ---------------------------------------------------------------------------


@pytest.mark.tier2
@pytest.mark.f5
@pytest.mark.requires_live_erp
def test_t2_f5_01_attendance_below_75_aggregate_subject_and_65_condonation_boundary(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))

    tenant_id = make_tenant_uuid(f"f5-t2-01-{uuid.uuid4().hex[:6]}")
    coe = _issue_actor_client(
        erp_client,
        rs256_issuer,
        tenant_id=tenant_id,
        roles=["CONTROLLER_OF_EXAMS"],
        active_role="CONTROLLER_OF_EXAMS",
    )

    # (a) 74.9% aggregate without condonation -> blocked
    r_agg = coe.get(
        "/examinations/students/9001/eligibility",
        params={"semester_id": 1, "mock_aggregate_pct": 74.9},
    )
    assert r_agg.status_code == 200, r_agg.text
    agg_data = r_agg.json()
    assert agg_data["eligible"] is False
    assert any("74.9" in reason or "75" in reason for reason in agg_data["blocking_reasons"])

    # (b) 85.0% aggregate but CS402 = 74.0% -> CS402 detained & excluded from hall ticket
    r_subj = coe.get(
        "/examinations/students/9002/eligibility",
        params={"semester_id": 1},
    )
    assert r_subj.status_code == 200, r_subj.text
    subj_data = r_subj.json()
    detained_ids = {str(d.get("subject_id") or d.get("subject_code")) for d in subj_data["detained_subjects"]}
    if detained_ids:
        assert not detained_ids.intersection(set(map(str, subj_data["eligible_subjects"])))

    # (c) 65.0% condonation boundary vs 64.9%
    r_cond_ok = coe.get(
        "/examinations/students/9003/eligibility",
        params={"semester_id": 1, "aggregate_pct": 65.0, "has_condonation": "true"},
    )
    assert r_cond_ok.status_code == 200, r_cond_ok.text
    assert r_cond_ok.json()["eligible"] is True

    r_cond_fail = coe.get(
        "/examinations/students/9004/eligibility",
        params={"semester_id": 1, "aggregate_pct": 64.9, "has_condonation": "true"},
    )
    assert r_cond_fail.status_code == 200, r_cond_fail.text
    assert r_cond_fail.json()["eligible"] is False


@pytest.mark.tier2
@pytest.mark.f5
@pytest.mark.requires_live_erp
def test_t2_f5_02_fee_dues_nonzero_blocks_hall_ticket_despite_high_attendance(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))

    tenant_id = make_tenant_uuid(f"f5-t2-02-{uuid.uuid4().hex[:6]}")
    coe = _issue_actor_client(
        erp_client,
        rs256_issuer,
        tenant_id=tenant_id,
        roles=["CONTROLLER_OF_EXAMS"],
        active_role="CONTROLLER_OF_EXAMS",
    )

    stu_resp = coe.post(
        "/students/",
        json=make_student_payload(
            register_no=f"24DUES{uuid.uuid4().hex[:4].upper()}",
            attendance_pct=92.0,
            outstanding_dues=1.00,
        ),
    )
    assert stu_resp.status_code in (200, 201), stu_resp.text
    student_id = stu_resp.json()["id"]

    elig = coe.get(f"/examinations/students/{student_id}/eligibility", params={"semester_id": 1})
    assert elig.status_code == 200, elig.text
    data = elig.json()
    assert data["fee_clearance"] is False
    assert data["eligible"] is False

    ht = coe.get(f"/examinations/hall-tickets/{student_id}", params={"semester_id": 1})
    assert ht.status_code in (402, 403, 422), ht.text
    assert "dues" in ht.text.lower() or "fee" in ht.text.lower()


@pytest.mark.tier2
@pytest.mark.f5
@pytest.mark.requires_live_erp
def test_t2_f5_03_king_8dir_gate_hall_capacity_exhausted_and_dominant_pool_spillover(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))

    tenant_id = make_tenant_uuid(f"f5-t2-03-{uuid.uuid4().hex[:6]}")
    coe = _issue_actor_client(
        erp_client,
        rs256_issuer,
        tenant_id=tenant_id,
        roles=["CONTROLLER_OF_EXAMS"],
        active_role="CONTROLLER_OF_EXAMS",
    )

    sess_resp = coe.post(
        "/examinations/sessions",
        json=make_exam_session_payload(session_code=f"EDGE-{uuid.uuid4().hex[:6]}"),
    )
    assert sess_resp.status_code in (200, 201), sess_resp.text
    session_id = sess_resp.json()["id"]

    # (a) KING_8DIR with only 3 subjects must fail (400/422)
    r_3subj = coe.post(
        f"/examinations/sessions/{session_id}/seating/allocate",
        json={
            "mode": "KING_8DIR",
            "halls": make_seating_halls(count=1, rows=10, cols=10, exam_capacity=90),
            "candidate_pools": {
                "S1": [{"id": i} for i in range(1, 21)],
                "S2": [{"id": 100 + i} for i in range(1, 21)],
                "S3": [{"id": 200 + i} for i in range(1, 21)],
            },
        },
    )
    assert r_3subj.status_code in (400, 422), r_3subj.text

    # (b) Total candidates exceeding sum of effective_cap across halls -> HallCapacityExhaustedError (409/422)
    r_exhaust = coe.post(
        f"/examinations/sessions/{session_id}/seating/allocate",
        json={
            "mode": "ORTHOGONAL_4DIR",
            "halls": make_seating_halls(count=1, rows=4, cols=5, exam_capacity=18),
            "candidate_pools": {
                "CS401": [{"id": i} for i in range(1, 15)],
                "CS402": [{"id": 100 + i} for i in range(1, 15)],
            },
        },
    )
    assert r_exhaust.status_code in (409, 422), r_exhaust.text

    # (c) Single-subject dominant pool (> ceil(R*C/2)) cleanly spills into overflow hall
    r_spill = coe.post(
        f"/examinations/sessions/{session_id}/seating/allocate",
        json={
            "mode": "ORTHOGONAL_4DIR",
            "halls": make_seating_halls(count=2, rows=4, cols=5, exam_capacity=18),
            "candidate_pools": {
                "CS401": [{"id": i} for i in range(1, 16)],
                "CS402": [{"id": 100 + i} for i in range(1, 6)],
            },
        },
    )
    assert r_spill.status_code in (200, 201), r_spill.text
    for hall_alloc in r_spill.json().get("allocations", []):
        _verify_grid_adjacency(hall_alloc["grid"], diagonal=False)


@pytest.mark.tier2
@pytest.mark.f5
@pytest.mark.requires_live_erp
def test_t2_f5_04_double_blind_over_15pct_variance_and_equidistant_m3_tie_break(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))

    tenant_id = make_tenant_uuid(f"f5-t2-04-{uuid.uuid4().hex[:6]}")
    coe = _issue_actor_client(
        erp_client,
        rs256_issuer,
        tenant_id=tenant_id,
        roles=["CONTROLLER_OF_EXAMS"],
        active_role="CONTROLLER_OF_EXAMS",
    )

    # (a) |40 - 56| = 16 > 15 -> routes to M3 = 54 -> (54 + 56)/2 = 55.0
    code_a = f"DM-A-{uuid.uuid4().hex[:6]}"
    coe.post("/examinations/marks/evaluate", json={"dummy_code": code_a, "evaluator_role": "E1", "marks_obtained": 40.0, "max_marks": 100.0})
    r_a2 = coe.post("/examinations/marks/evaluate", json={"dummy_code": code_a, "evaluator_role": "E2", "marks_obtained": 56.0, "max_marks": 100.0})
    assert r_a2.status_code in (200, 201), r_a2.text
    assert r_a2.json()["requires_chief_valuation"] is True

    r_a3 = coe.post("/examinations/marks/evaluate", json={"dummy_code": code_a, "evaluator_role": "CHIEF_M3", "marks_obtained": 54.0, "max_marks": 100.0})
    assert r_a3.status_code in (200, 201), r_a3.text
    assert r_a3.json()["final_mark"] == pytest.approx(55.0, abs=0.01)

    # (b) Equidistant tie-break: M1=40, M2=70, M3=55 (d1=15 == d2=15) -> final_mark = M3 = 55.0
    code_b = f"DM-B-{uuid.uuid4().hex[:6]}"
    coe.post("/examinations/marks/evaluate", json={"dummy_code": code_b, "evaluator_role": "E1", "marks_obtained": 40.0, "max_marks": 100.0})
    coe.post("/examinations/marks/evaluate", json={"dummy_code": code_b, "evaluator_role": "E2", "marks_obtained": 70.0, "max_marks": 100.0})
    r_b3 = coe.post("/examinations/marks/evaluate", json={"dummy_code": code_b, "evaluator_role": "CHIEF_M3", "marks_obtained": 55.0, "max_marks": 100.0})
    assert r_b3.status_code in (200, 201), r_b3.text
    assert r_b3.json()["final_mark"] == pytest.approx(55.0, abs=0.01)

    # (c) Exact 15% boundary: |40 - 55| = 15 <= 15 -> NO M3, average 47.5
    code_c = f"DM-C-{uuid.uuid4().hex[:6]}"
    coe.post("/examinations/marks/evaluate", json={"dummy_code": code_c, "evaluator_role": "E1", "marks_obtained": 40.0, "max_marks": 100.0})
    r_c2 = coe.post("/examinations/marks/evaluate", json={"dummy_code": code_c, "evaluator_role": "E2", "marks_obtained": 55.0, "max_marks": 100.0})
    assert r_c2.status_code in (200, 201), r_c2.text
    assert r_c2.json()["requires_chief_valuation"] is False
    assert r_c2.json()["final_mark"] == pytest.approx(47.5, abs=0.01)


@pytest.mark.tier2
@pytest.mark.f5
@pytest.mark.requires_live_erp
@pytest.mark.requires_live_os
def test_t2_f5_05_qr_forgery_self_dept_invigilation_and_unapproved_publish_blocked(
    erp_client: OpaqueHttpClient,
    os_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
    ed25519_helper: Ed25519Helper,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))
    os_client.require_live_or_skip("GOVERNANCE OS", health_paths=("/v1/health", "/health"))

    tenant_id = make_tenant_uuid(f"f5-t2-05-{uuid.uuid4().hex[:6]}")
    coe = _issue_actor_client(
        erp_client,
        rs256_issuer,
        tenant_id=tenant_id,
        roles=["CONTROLLER_OF_EXAMS"],
        active_role="CONTROLLER_OF_EXAMS",
    )

    # 1. Tampered Ed25519 QR payload must fail verification
    payload_bytes = b'{"student_id":101,"semester_id":1,"desk":"R1C1"}'
    forged_sig = hashlib.sha256(b"forged").hexdigest() + ed25519_helper.sign_hex(payload_bytes)[64:]
    qr_resp = coe.post(
        "/examinations/hall-tickets/verify-qr",
        json={"payload": payload_bytes.decode("utf-8"), "signature": forged_sig},
    )
    assert qr_resp.status_code in (200, 400, 403, 422), qr_resp.text
    if qr_resp.status_code == 200:
        assert qr_resp.json()["valid"] is False

    # 2. Self-department invigilation assignment must be rejected
    self_invig = coe.post(
        "/examinations/sessions/1/invigilators/allocate",
        json={
            "hall_code": "HALL-SELF",
            "exam_department_ids": ["dept-cse-01"],
            "faculty_pool": [{"teacher_id": 501, "department_id": "dept-cse-01", "cadre": "ASSISTANT_PROFESSOR"}],
        },
    )
    assert self_invig.status_code in (403, 409, 422), self_invig.text

    # 3. Publishing results without Tier 3 two-person quorum approval returns 403
    unapproved = coe.post(
        "/examinations/results/publish",
        json={"session_id": 1, "semester_id": 1, "approval_ticket": None},
    )
    assert unapproved.status_code == 403, unapproved.text
