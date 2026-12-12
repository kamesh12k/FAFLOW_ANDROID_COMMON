"""Feature #9: Payroll & Statutory Deductions (P1) — Tier 1 & Tier 2 E2E Tests."""

from __future__ import annotations

import os
import re
import uuid
from typing import Any

import pytest

from harness.clients import OpaqueHttpClient
from harness.crypto_helpers import RS256TestIssuer
from harness.domain_fixtures import make_payroll_payload, make_tenant_uuid


def _auth_erp(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
    *,
    role: str = "FINANCE_OFFICER",
    sub: str = "e2e-payroll-officer-01",
    tenant_id: str | None = None,
    env_override: str | None = None,
) -> OpaqueHttpClient:
    effective_env = env_override or (
        "E2E_ERP_PAYROLL_TOKEN"
        if role.upper() == "FINANCE_OFFICER"
        else f"E2E_ERP_{role.upper()}_TOKEN"
    )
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
                "tenant_id": tenant_id or make_tenant_uuid("f9-payroll"),
                "email": f"{sub}@college.edu",
                "name": "E2E Payroll Actor",
                "department_id": "dept-hr-01",
                "roles": [role],
                "active_role": role,
                "permissions": ["payroll:read", "payroll:write", "payroll:finalize"],
            }
        )
    return erp_client.with_tokens(bearer_token=token)


def _extract_run_id(payload: dict[str, Any]) -> str:
    run_id = payload.get("run_id") or payload.get("id")
    assert run_id is not None, f"Payroll response missing run_id/id: {payload}"
    return str(run_id)


def _extract_employee_slip(payload: dict[str, Any], employee_id: str) -> dict[str, Any]:
    if "items" in payload and isinstance(payload["items"], list):
        for item in payload["items"]:
            if str(item.get("employee_id")) == employee_id:
                return item
        if payload["items"]:
            return payload["items"][0]
    if "entries" in payload and isinstance(payload["entries"], list):
        for item in payload["entries"]:
            if str(item.get("employee_id")) == employee_id:
                return item
        if payload["entries"]:
            return payload["entries"][0]
    return payload


# ---------------------------------------------------------------------------
# Tier 1: Category-Partition Feature Coverage (5 tests)
# ---------------------------------------------------------------------------


@pytest.mark.tier1
@pytest.mark.f9
@pytest.mark.requires_live_erp
def test_t1_f09_01_7th_cpc_salary_structure_and_statutory_compute(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))
    client = _auth_erp(erp_client, rs256_issuer)

    emp_id = f"FAC-{uuid.uuid4().hex[:6].upper()}"
    structure_payload = {
        "employee_id": emp_id,
        "pay_commission": "7TH_CPC",
        "pay_band": "LEVEL-10",
        "basic_pay": 57700.0,
        "da_amount": 28850.0,
        "hra_amount": 13848.0,
        "ta_amount": 3600.0,
        "special_allowance": 0.0,
        "epf_ceiling": 15000.0,
    }
    struct_resp = client.post("/payroll/salary-structures", json=structure_payload)
    assert struct_resp.status_code in (200, 201), struct_resp.text

    compute_payload = make_payroll_payload(
        employee_id=emp_id,
        year=2026,
        month=10,
        basic_pay=57700.0,
        lop_days=0.0,
        tax_regime="NEW",
    )
    compute_resp = client.post("/payroll/runs/compute", json=compute_payload)
    assert compute_resp.status_code in (200, 201), compute_resp.text
    body = compute_resp.json()
    slip = _extract_employee_slip(body, emp_id)

    expected_gross = 57700.0 + 28850.0 + 13848.0 + 3600.0
    gross = float(slip["gross_pay"])
    epf_emp = float(slip["epf_employee"])
    epf_er = float(slip["epf_employer"])
    esi_emp = float(slip.get("esi_employee", 0.0))
    esi_er = float(slip.get("esi_employer", 0.0))
    pt = float(slip.get("professional_tax", 0.0))
    tds = float(slip.get("tds", 0.0))
    net = float(slip["net_pay"])

    assert gross == pytest.approx(expected_gross, abs=1.0)
    assert epf_emp == pytest.approx(1800.0, abs=1.0)
    assert epf_er == pytest.approx(1800.0, abs=1.0)
    assert esi_emp == 0.0
    assert esi_er == 0.0
    assert pt >= 0.0
    assert tds >= 0.0
    total_emp_deductions = epf_emp + esi_emp + pt + tds
    assert net == pytest.approx(gross - total_emp_deductions, abs=1.0)


@pytest.mark.tier1
@pytest.mark.f9
@pytest.mark.requires_live_erp
def test_t1_f09_02_biometric_lop_prorates_gross_and_deductions(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))
    client = _auth_erp(erp_client, rs256_issuer)

    emp_id = f"FAC-{uuid.uuid4().hex[:6].upper()}"
    client.post(
        "/payroll/salary-structures",
        json={
            "employee_id": emp_id,
            "pay_commission": "7TH_CPC",
            "basic_pay": 60000.0,
            "da_amount": 0.0,
            "hra_amount": 0.0,
            "ta_amount": 0.0,
        },
    )

    base_resp = client.post(
        "/payroll/runs/compute",
        json=make_payroll_payload(
            employee_id=emp_id, year=2026, month=8, basic_pay=60000.0, lop_days=0.0
        ),
    )
    assert base_resp.status_code in (200, 201), base_resp.text
    base_slip = _extract_employee_slip(base_resp.json(), emp_id)

    lop_resp = client.post(
        "/payroll/runs/compute",
        json=make_payroll_payload(
            employee_id=emp_id, year=2026, month=9, basic_pay=60000.0, lop_days=2.0
        ),
    )
    assert lop_resp.status_code in (200, 201), lop_resp.text
    lop_slip = _extract_employee_slip(lop_resp.json(), emp_id)

    working_days = float(lop_slip.get("working_days", 30.0))
    expected_prorated_gross = float(base_slip["gross_pay"]) * (working_days - 2.0) / working_days
    assert float(lop_slip["gross_pay"]) == pytest.approx(expected_prorated_gross, rel=0.02)
    assert float(lop_slip["net_pay"]) < float(base_slip["net_pay"])


@pytest.mark.tier1
@pytest.mark.f9
@pytest.mark.requires_live_erp
def test_t1_f09_03_tax_regime_old_vs_new_sec192_tds_updates_deterministically(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))
    client = _auth_erp(erp_client, rs256_issuer)

    emp_id = f"FAC-{uuid.uuid4().hex[:6].upper()}"
    client.post(
        "/payroll/salary-structures",
        json={
            "employee_id": emp_id,
            "pay_commission": "7TH_CPC",
            "basic_pay": 90000.0,
            "da_amount": 20000.0,
            "hra_amount": 25000.0,
            "ta_amount": 3600.0,
        },
    )

    decl_old = client.post(
        "/payroll/tax-declarations",
        json={
            "employee_id": emp_id,
            "financial_year": "2026-2027",
            "tax_regime": "OLD",
            "section_80c": 150000.0,
            "section_80d": 50000.0,
            "hra_exemption": 180000.0,
        },
    )
    assert decl_old.status_code in (200, 201), decl_old.text
    run_old = client.post(
        "/payroll/runs/compute",
        json=make_payroll_payload(
            employee_id=emp_id, year=2026, month=6, basic_pay=90000.0, tax_regime="OLD"
        ),
    )
    assert run_old.status_code in (200, 201), run_old.text
    tds_old = float(_extract_employee_slip(run_old.json(), emp_id)["tds"])

    decl_new = client.post(
        "/payroll/tax-declarations",
        json={
            "employee_id": emp_id,
            "financial_year": "2026-2027",
            "tax_regime": "NEW",
            "section_80c": 0.0,
            "section_80d": 0.0,
            "hra_exemption": 0.0,
        },
    )
    assert decl_new.status_code in (200, 201), decl_new.text
    run_new = client.post(
        "/payroll/runs/compute",
        json=make_payroll_payload(
            employee_id=emp_id, year=2026, month=7, basic_pay=90000.0, tax_regime="NEW"
        ),
    )
    assert run_new.status_code in (200, 201), run_new.text
    tds_new = float(_extract_employee_slip(run_new.json(), emp_id)["tds"])

    assert tds_old >= 0.0 and tds_new >= 0.0
    assert tds_old != tds_new


@pytest.mark.tier1
@pytest.mark.f9
@pytest.mark.requires_live_erp
def test_t1_f09_04_password_protected_payslip_pdf_download(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))
    client = _auth_erp(erp_client, rs256_issuer)

    emp_id = f"FAC-{uuid.uuid4().hex[:6].upper()}"
    comp = client.post(
        "/payroll/runs/compute",
        json=make_payroll_payload(employee_id=emp_id, year=2026, month=5),
    )
    assert comp.status_code in (200, 201), comp.text
    run_id = _extract_run_id(comp.json())
    fin = client.post(f"/payroll/runs/{run_id}/finalize", json={})
    assert fin.status_code in (200, 201), fin.text

    pdf_resp = client.get(f"/payroll/payslips/{emp_id}/2026/5/pdf")
    assert pdf_resp.status_code == 200, pdf_resp.text
    assert pdf_resp.headers.get("content-type", "").lower().startswith("application/pdf")
    assert pdf_resp.content.startswith(b"%PDF-")
    assert b"/Encrypt" in pdf_resp.content, "Payslip PDF must be password-encrypted (/Encrypt)"


@pytest.mark.tier1
@pytest.mark.f9
@pytest.mark.requires_live_erp
def test_t1_f09_05_finalized_payroll_neft_bank_export_matches_net_salaries(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))
    client = _auth_erp(erp_client, rs256_issuer)

    emp_id = f"FAC-{uuid.uuid4().hex[:6].upper()}"
    comp = client.post(
        "/payroll/runs/compute",
        json=make_payroll_payload(employee_id=emp_id, year=2026, month=4, basic_pay=57700.0),
    )
    assert comp.status_code in (200, 201), comp.text
    comp_body = comp.json()
    run_id = _extract_run_id(comp_body)
    expected_net = float(_extract_employee_slip(comp_body, emp_id)["net_pay"])

    fin = client.post(f"/payroll/runs/{run_id}/finalize", json={})
    assert fin.status_code in (200, 201), fin.text

    neft_resp = client.get(f"/payroll/runs/{run_id}/bank-export", params={"format": "neft"})
    assert neft_resp.status_code == 200, neft_resp.text
    assert len(neft_resp.content) > 0

    ctype = neft_resp.headers.get("content-type", "").lower()
    if "application/json" in ctype:
        data = neft_resp.json()
        total_amount = float(data.get("total_amount") or sum(float(r["amount"]) for r in data["rows"]))
        assert total_amount >= expected_net - 0.05
    else:
        text_body = neft_resp.text
        assert emp_id in text_body or str(int(expected_net)) in text_body
        amounts = [float(m) for m in re.findall(r"\b\d+\.\d{2}\b", text_body)]
        assert amounts, f"Expected monetary amounts in NEFT export: {text_body[:200]}"
        assert sum(amounts) >= expected_net - 0.05

    nach_resp = client.get(f"/payroll/runs/{run_id}/bank-export", params={"format": "nach"})
    assert nach_resp.status_code == 200, nach_resp.text
    assert len(nach_resp.content) > 0


# ---------------------------------------------------------------------------
# Tier 2: Boundary Value Analysis & Negative/Security Probing (5 tests)
# ---------------------------------------------------------------------------


@pytest.mark.tier2
@pytest.mark.f9
@pytest.mark.requires_live_erp
def test_t2_f09_01_lop_negative_zero_and_overflow_bounds(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))
    client = _auth_erp(erp_client, rs256_issuer)
    emp_id = f"FAC-{uuid.uuid4().hex[:6].upper()}"

    neg_resp = client.post(
        "/payroll/runs/compute",
        json=make_payroll_payload(employee_id=emp_id, year=2026, month=11, lop_days=-1.0),
    )
    assert neg_resp.status_code == 422, f"Negative LOP must be rejected with 422: {neg_resp.text}"

    zero_resp = client.post(
        "/payroll/runs/compute",
        json=make_payroll_payload(employee_id=emp_id, year=2026, month=11, lop_days=0.0),
    )
    assert zero_resp.status_code in (200, 201), zero_resp.text
    zero_slip = _extract_employee_slip(zero_resp.json(), emp_id)
    assert float(zero_slip.get("lop_deduction", 0.0)) == 0.0

    over_resp = client.post(
        "/payroll/runs/compute",
        json=make_payroll_payload(employee_id=emp_id, year=2026, month=11, lop_days=35.0),
    )
    assert over_resp.status_code == 422, f"Overflow LOP (> month days) must be 422: {over_resp.text}"


@pytest.mark.tier2
@pytest.mark.f9
@pytest.mark.requires_live_erp
def test_t2_f09_02_epf_ceiling_15000_and_esi_21000_threshold(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))
    client = _auth_erp(erp_client, rs256_issuer)

    high_emp = f"FAC-HIGH-{uuid.uuid4().hex[:5].upper()}"
    client.post(
        "/payroll/salary-structures",
        json={
            "employee_id": high_emp,
            "pay_commission": "7TH_CPC",
            "basic_pay": 45000.0,
            "da_amount": 0.0,
            "hra_amount": 0.0,
            "ta_amount": 0.0,
            "epf_ceiling": 15000.0,
        },
    )
    high_resp = client.post(
        "/payroll/runs/compute",
        json=make_payroll_payload(employee_id=high_emp, year=2026, month=11, basic_pay=45000.0),
    )
    assert high_resp.status_code in (200, 201), high_resp.text
    high_slip = _extract_employee_slip(high_resp.json(), high_emp)
    assert float(high_slip["epf_employee"]) <= 1800.01
    assert float(high_slip["epf_employer"]) <= 1800.01
    assert float(high_slip.get("esi_employee", 0.0)) == 0.0
    assert float(high_slip.get("esi_employer", 0.0)) == 0.0

    low_emp = f"FAC-LOW-{uuid.uuid4().hex[:5].upper()}"
    client.post(
        "/payroll/salary-structures",
        json={
            "employee_id": low_emp,
            "pay_commission": "7TH_CPC",
            "basic_pay": 14000.0,
            "da_amount": 2000.0,
            "hra_amount": 2000.0,
            "ta_amount": 0.0,
            "epf_ceiling": 15000.0,
        },
    )
    low_resp = client.post(
        "/payroll/runs/compute",
        json=make_payroll_payload(employee_id=low_emp, year=2026, month=11, basic_pay=14000.0),
    )
    assert low_resp.status_code in (200, 201), low_resp.text
    low_slip = _extract_employee_slip(low_resp.json(), low_emp)
    gross = float(low_slip["gross_pay"])
    assert gross <= 21000.0
    assert float(low_slip["esi_employee"]) == pytest.approx(gross * 0.0075, abs=1.0)
    assert float(low_slip["esi_employer"]) == pytest.approx(gross * 0.0325, abs=1.0)


@pytest.mark.tier2
@pytest.mark.f9
@pytest.mark.requires_live_erp
def test_t2_f09_03_duplicate_finalized_payroll_run_rejected_409(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))
    client = _auth_erp(erp_client, rs256_issuer)

    emp_id = f"FAC-{uuid.uuid4().hex[:6].upper()}"
    comp = client.post(
        "/payroll/runs/compute",
        json=make_payroll_payload(employee_id=emp_id, year=2026, month=3),
    )
    assert comp.status_code in (200, 201), comp.text
    run_id = _extract_run_id(comp.json())

    fin = client.post(f"/payroll/runs/{run_id}/finalize", json={})
    assert fin.status_code in (200, 201), fin.text

    dup_compute = client.post(
        "/payroll/runs/compute",
        json=make_payroll_payload(employee_id=emp_id, year=2026, month=3),
    )
    assert dup_compute.status_code == 409, dup_compute.text


@pytest.mark.tier2
@pytest.mark.f9
@pytest.mark.requires_live_erp
def test_t2_f09_04_payslip_idor_cross_employee_blocked_403(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))
    tenant_id = make_tenant_uuid("f9-idor")

    emp_a_client = _auth_erp(
        erp_client,
        rs256_issuer,
        role="TEACHER",
        sub="FAC-EMP-A",
        tenant_id=tenant_id,
        env_override="E2E_ERP_TEACHER_TOKEN",
    )
    resp = emp_a_client.get("/payroll/payslips/FAC-EMP-B/2026/11/pdf")
    assert resp.status_code == 403, f"Payslip IDOR must return 403: {resp.status_code} {resp.text}"


@pytest.mark.tier2
@pytest.mark.f9
@pytest.mark.requires_live_erp
def test_t2_f09_05_bank_export_refuses_draft_unfinalized_run(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))
    client = _auth_erp(erp_client, rs256_issuer)

    emp_id = f"FAC-{uuid.uuid4().hex[:6].upper()}"
    draft_comp = client.post(
        "/payroll/runs/compute",
        json=make_payroll_payload(employee_id=emp_id, year=2026, month=2),
    )
    assert draft_comp.status_code in (200, 201), draft_comp.text
    draft_run_id = _extract_run_id(draft_comp.json())

    export_resp = client.get(
        f"/payroll/runs/{draft_run_id}/bank-export",
        params={"format": "neft"},
    )
    assert export_resp.status_code in (409, 422), (
        f"Draft payroll run must not export NEFT file: {export_resp.status_code} {export_resp.text}"
    )
