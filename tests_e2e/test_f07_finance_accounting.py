"""Feature #7: Finance, Fees & Double-Entry Accounting (P0) — Tier 1 & Tier 2 E2E Tests."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import uuid
from typing import Any

import pytest

from harness.clients import OpaqueHttpClient
from harness.crypto_helpers import RS256TestIssuer
from harness.domain_fixtures import (
    make_student_payload,
    make_tenant_uuid,
    make_voucher_payload,
)


def _issue_finance_client(
    base_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
    *,
    tenant_id: str,
    roles: list[str],
    active_role: str,
    sub: str | None = None,
) -> OpaqueHttpClient:
    token = rs256_issuer.issue_token(
        {
            "sub": sub or f"user-{uuid.uuid4().hex[:8]}",
            "tenant_id": tenant_id,
            "email": f"{active_role.lower()}@college.edu",
            "name": f"E2E {active_role}",
            "department_id": "dept-fin-01",
            "roles": roles,
            "active_role": active_role,
            "permissions": [
                "finance:coa:write",
                "finance:fee:write",
                "finance:voucher:write",
                "finance:reports:read",
                "finance:procurement:write",
                "finance:payment:initiate",
            ],
        }
    )
    return base_client.with_tokens(bearer_token=token)


def _sign_razorpay_webhook(body_bytes: bytes, secret: str | None = None) -> str:
    key = (secret or os.getenv("RAZORPAY_WEBHOOK_SECRET", "e2e-razorpay-webhook-secret")).encode("utf-8")
    return hmac.new(key, body_bytes, hashlib.sha256).hexdigest()


# ---------------------------------------------------------------------------
# Tier 1: Category-Partition Feature Coverage (5 tests)
# ---------------------------------------------------------------------------


@pytest.mark.tier1
@pytest.mark.f7
@pytest.mark.requires_live_erp
def test_t1_f7_01_coa_hierarchy_fee_structure_and_student_dues_debit(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))

    tenant_id = make_tenant_uuid(f"f7-t1-01-{uuid.uuid4().hex[:6]}")
    fin = _issue_finance_client(
        erp_client,
        rs256_issuer,
        tenant_id=tenant_id,
        roles=["FINANCE_OFFICER"],
        active_role="FINANCE_OFFICER",
    )

    bank_resp = fin.post(
        "/finance/coa",
        json={
            "account_code": f"BANK-{uuid.uuid4().hex[:4].upper()}",
            "name": "Main Institutional Bank",
            "account_type": "ASSET",
            "cost_center": "MAIN-CAMPUS",
        },
    )
    assert bank_resp.status_code in (200, 201), bank_resp.text

    income_resp = fin.post(
        "/finance/coa",
        json={
            "account_code": f"TUI-{uuid.uuid4().hex[:4].upper()}",
            "name": "Tuition Fee Income",
            "account_type": "INCOME",
            "cost_center": "MAIN-CAMPUS",
        },
    )
    assert income_resp.status_code in (200, 201), income_resp.text

    fee_resp = fin.post(
        "/finance/fee-structures",
        json={
            "name": f"BTech Sem 4 Tuition {uuid.uuid4().hex[:4]}",
            "program_code": "BTECH-CSE",
            "semester": 4,
            "quota": "GOVERNMENT",
            "amount": 45000.00,
            "components": [{"head": "TUITION", "amount": 45000.00}],
        },
    )
    assert fee_resp.status_code in (200, 201), fee_resp.text
    fee_structure_id = fee_resp.json()["id"]

    stu_resp = fin.post(
        "/students/",
        json=make_student_payload(
            register_no=f"24FIN{uuid.uuid4().hex[:4].upper()}",
            outstanding_dues=0.0,
        ),
    )
    assert stu_resp.status_code in (200, 201), stu_resp.text
    student_id = stu_resp.json()["id"]

    assign_resp = fin.post(
        f"/finance/fee-structures/{fee_structure_id}/assign",
        json={"student_ids": [student_id]},
    )
    assert assign_resp.status_code in (200, 201), assign_resp.text

    dues_resp = fin.get(f"/finance/students/{student_id}/dues")
    assert dues_resp.status_code == 200, dues_resp.text
    dues = dues_resp.json()
    assert dues["outstanding_balance"] == pytest.approx(45000.00, abs=0.01)


@pytest.mark.tier1
@pytest.mark.f7
@pytest.mark.requires_live_erp
def test_t1_f7_02_razorpay_payment_initiate_signed_webhook_clears_dues_and_posts_gl(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))

    tenant_id = make_tenant_uuid(f"f7-t1-02-{uuid.uuid4().hex[:6]}")
    fin = _issue_finance_client(
        erp_client,
        rs256_issuer,
        tenant_id=tenant_id,
        roles=["FINANCE_OFFICER"],
        active_role="FINANCE_OFFICER",
    )

    student_id = 7001
    init_resp = fin.post(
        "/finance/payments/initiate",
        json={
            "student_id": student_id,
            "amount": 45000.00,
            "currency": "INR",
            "gateway": "RAZORPAY",
        },
    )
    assert init_resp.status_code in (200, 201), init_resp.text
    order = init_resp.json()
    order_id = order["order_id"]

    payment_id = f"pay_{uuid.uuid4().hex[:12]}"
    webhook_payload = {
        "event": "payment.captured",
        "payload": {
            "payment": {
                "entity": {
                    "id": payment_id,
                    "order_id": order_id,
                    "student_id": student_id,
                    "amount": 4500000,  # paise
                    "currency": "INR",
                    "status": "captured",
                }
            }
        },
    }
    raw_body = json.dumps(webhook_payload, separators=(",", ":")).encode("utf-8")
    sig = _sign_razorpay_webhook(raw_body)

    wh_resp = erp_client.post(
        "/finance/webhooks/razorpay",
        content=raw_body,
        headers={"Content-Type": "application/json", "X-Razorpay-Signature": sig},
    )
    assert wh_resp.status_code == 200, wh_resp.text
    wh_json = wh_resp.json()
    assert wh_json.get("receipt_number") or wh_json.get("receipt_id")

    dues_resp = fin.get(f"/finance/students/{student_id}/dues")
    assert dues_resp.status_code == 200, dues_resp.text
    assert dues_resp.json()["outstanding_balance"] == pytest.approx(0.0, abs=0.01)

    gl_resp = fin.get("/finance/reports/general-ledger")
    assert gl_resp.status_code == 200, gl_resp.text


@pytest.mark.tier1
@pytest.mark.f7
@pytest.mark.requires_live_erp
def test_t1_f7_03_balanced_journal_voucher_updates_trial_balance_parity(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))

    tenant_id = make_tenant_uuid(f"f7-t1-03-{uuid.uuid4().hex[:6]}")
    fin = _issue_finance_client(
        erp_client,
        rs256_issuer,
        tenant_id=tenant_id,
        roles=["FINANCE_OFFICER"],
        active_role="FINANCE_OFFICER",
    )

    voucher = make_voucher_payload(
        voucher_type="JOURNAL",
        debit_account="BANK-MAIN",
        credit_account="TUITION-INCOME",
        debit_amount=10000.0,
        credit_amount=10000.0,
    )
    v_resp = fin.post("/finance/vouchers", json=voucher)
    assert v_resp.status_code in (200, 201), v_resp.text

    tb_resp = fin.get("/finance/reports/trial-balance")
    assert tb_resp.status_code == 200, tb_resp.text
    tb = tb_resp.json()
    assert tb["total_debits"] == pytest.approx(tb["total_credits"], abs=0.01)
    assert tb["total_debits"] >= 10000.0


@pytest.mark.tier1
@pytest.mark.f7
@pytest.mark.requires_live_erp
def test_t1_f7_04_balance_sheet_accounting_equation_assets_eq_liabilities_plus_equity(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))

    tenant_id = make_tenant_uuid(f"f7-t1-04-{uuid.uuid4().hex[:6]}")
    fin = _issue_finance_client(
        erp_client,
        rs256_issuer,
        tenant_id=tenant_id,
        roles=["FINANCE_OFFICER"],
        active_role="FINANCE_OFFICER",
    )

    v_resp = fin.post(
        "/finance/vouchers",
        json=make_voucher_payload(
            voucher_type="RECEIPT",
            debit_account="BANK-MAIN",
            credit_account="CAPITAL-EQUITY",
            debit_amount=50000.0,
            credit_amount=50000.0,
        ),
    )
    assert v_resp.status_code in (200, 201), v_resp.text

    bs_resp = fin.get("/finance/reports/balance-sheet")
    assert bs_resp.status_code == 200, bs_resp.text
    bs = bs_resp.json()
    total_assets = float(bs["total_assets"])
    total_liabilities = float(bs["total_liabilities"])
    total_equity = float(bs["total_equity"])
    assert total_assets == pytest.approx(total_liabilities + total_equity, abs=0.01)

    pnl_resp = fin.get("/finance/reports/pnl")
    assert pnl_resp.status_code == 200, pnl_resp.text


@pytest.mark.tier1
@pytest.mark.f7
@pytest.mark.requires_live_erp
def test_t1_f7_05_procurement_indent_rfq_po_grn_and_asset_tag_voucher(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))

    tenant_id = make_tenant_uuid(f"f7-t1-05-{uuid.uuid4().hex[:6]}")
    fin = _issue_finance_client(
        erp_client,
        rs256_issuer,
        tenant_id=tenant_id,
        roles=["FINANCE_OFFICER"],
        active_role="FINANCE_OFFICER",
    )

    indent_resp = fin.post(
        "/finance/procurement/indents",
        json={
            "department_id": "dept-cse-01",
            "item_name": "Oscilloscope Rigol DS1054Z",
            "quantity": 2,
            "estimated_total": 72000.00,
        },
    )
    assert indent_resp.status_code in (200, 201), indent_resp.text
    indent_id = indent_resp.json()["id"]

    rfq_resp = fin.post(
        "/finance/procurement/rfq",
        json={
            "indent_id": indent_id,
            "vendors": [{"vendor_name": "ElectroLab Supplies", "quoted_total": 70000.00}],
        },
    )
    assert rfq_resp.status_code in (200, 201), rfq_resp.text
    rfq_id = rfq_resp.json()["id"]

    po_resp = fin.post(
        "/finance/procurement/po",
        json={"rfq_id": rfq_id, "vendor_name": "ElectroLab Supplies", "total_amount": 70000.00},
    )
    assert po_resp.status_code in (200, 201), po_resp.text
    po_id = po_resp.json()["id"]

    grn_resp = fin.post(
        "/finance/procurement/grn",
        json={"po_id": po_id, "received_quantity": 2, "inspect_passed": True},
    )
    assert grn_resp.status_code in (200, 201), grn_resp.text
    grn = grn_resp.json()
    assert grn.get("asset_tags") or grn.get("asset_tag")
    assert grn.get("voucher_id") is not None


# ---------------------------------------------------------------------------
# Tier 2: Boundary, Error & Security Cases (5 tests)
# ---------------------------------------------------------------------------


@pytest.mark.tier2
@pytest.mark.f7
@pytest.mark.requires_live_erp
def test_t2_f7_01_unbalanced_journal_voucher_rejected_422_atomic_rollback(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))

    tenant_id = make_tenant_uuid(f"f7-t2-01-{uuid.uuid4().hex[:6]}")
    fin = _issue_finance_client(
        erp_client,
        rs256_issuer,
        tenant_id=tenant_id,
        roles=["FINANCE_OFFICER"],
        active_role="FINANCE_OFFICER",
    )

    tb_before = fin.get("/finance/reports/trial-balance")
    assert tb_before.status_code == 200, tb_before.text
    before_debits = tb_before.json()["total_debits"]

    unbalanced = make_voucher_payload(debit_amount=10000.0, credit_amount=9999.0)
    resp = fin.post("/finance/vouchers", json=unbalanced)
    assert resp.status_code in (400, 422), resp.text

    tb_after = fin.get("/finance/reports/trial-balance")
    assert tb_after.status_code == 200
    assert tb_after.json()["total_debits"] == pytest.approx(before_debits, abs=0.01)


@pytest.mark.tier2
@pytest.mark.f7
@pytest.mark.requires_live_erp
def test_t2_f7_02_forged_razorpay_hmac_rejected_and_duplicate_webhook_idempotent(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))

    tenant_id = make_tenant_uuid(f"f7-t2-02-{uuid.uuid4().hex[:6]}")
    fin = _issue_finance_client(
        erp_client,
        rs256_issuer,
        tenant_id=tenant_id,
        roles=["FINANCE_OFFICER"],
        active_role="FINANCE_OFFICER",
    )

    student_id = 7002
    dues_initial = fin.get(f"/finance/students/{student_id}/dues").json()["outstanding_balance"]

    payment_id = f"pay_dup_{uuid.uuid4().hex[:10]}"
    payload = {
        "event": "payment.captured",
        "payload": {
            "payment": {
                "entity": {
                    "id": payment_id,
                    "order_id": f"order_{uuid.uuid4().hex[:10]}",
                    "student_id": student_id,
                    "amount": 100000,
                    "currency": "INR",
                    "status": "captured",
                }
            }
        },
    }
    raw_body = json.dumps(payload, separators=(",", ":")).encode("utf-8")

    # 1. Forged signature must fail (401/403)
    forged = erp_client.post(
        "/finance/webhooks/razorpay",
        content=raw_body,
        headers={"Content-Type": "application/json", "X-Razorpay-Signature": "deadbeef" * 8},
    )
    assert forged.status_code in (401, 403), forged.text

    # 2. Valid signature delivered twice -> idempotent, credited at most once
    valid_sig = _sign_razorpay_webhook(raw_body)
    first = erp_client.post(
        "/finance/webhooks/razorpay",
        content=raw_body,
        headers={"Content-Type": "application/json", "X-Razorpay-Signature": valid_sig},
    )
    assert first.status_code == 200, first.text
    dues_after_first = fin.get(f"/finance/students/{student_id}/dues").json()["outstanding_balance"]

    second = erp_client.post(
        "/finance/webhooks/razorpay",
        content=raw_body,
        headers={"Content-Type": "application/json", "X-Razorpay-Signature": valid_sig},
    )
    assert second.status_code == 200, second.text
    dues_after_second = fin.get(f"/finance/students/{student_id}/dues").json()["outstanding_balance"]
    assert dues_after_second == pytest.approx(dues_after_first, abs=0.01)
    assert dues_after_second <= dues_initial


@pytest.mark.tier2
@pytest.mark.f7
@pytest.mark.requires_live_erp
def test_t2_f7_03_negative_or_zero_fee_and_voucher_amount_rejected_422(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))

    tenant_id = make_tenant_uuid(f"f7-t2-03-{uuid.uuid4().hex[:6]}")
    fin = _issue_finance_client(
        erp_client,
        rs256_issuer,
        tenant_id=tenant_id,
        roles=["FINANCE_OFFICER"],
        active_role="FINANCE_OFFICER",
    )

    for bad_amount in (0.0, -500.0):
        pay_resp = fin.post(
            "/finance/payments/initiate",
            json={"student_id": 7003, "amount": bad_amount, "currency": "INR", "gateway": "RAZORPAY"},
        )
        assert pay_resp.status_code in (400, 422), pay_resp.text

        v_resp = fin.post(
            "/finance/vouchers",
            json=make_voucher_payload(debit_amount=bad_amount, credit_amount=bad_amount),
        )
        assert v_resp.status_code in (400, 422), v_resp.text


@pytest.mark.tier2
@pytest.mark.f7
@pytest.mark.requires_live_erp
def test_t2_f7_04_partial_payment_leaving_1_inr_dues_still_blocks_exam_eligibility(
    erp_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))

    tenant_id = make_tenant_uuid(f"f7-t2-04-{uuid.uuid4().hex[:6]}")
    fin = _issue_finance_client(
        erp_client,
        rs256_issuer,
        tenant_id=tenant_id,
        roles=["FINANCE_OFFICER"],
        active_role="FINANCE_OFFICER",
    )

    stu_resp = fin.post(
        "/students/",
        json=make_student_payload(
            register_no=f"24PART{uuid.uuid4().hex[:4].upper()}",
            attendance_pct=90.0,
            outstanding_dues=45000.0,
        ),
    )
    assert stu_resp.status_code in (200, 201), stu_resp.text
    student_id = stu_resp.json()["id"]

    # Partial payment of 44,999 leaves INR 1.00 outstanding
    wh_payload = {
        "event": "payment.captured",
        "payload": {
            "payment": {
                "entity": {
                    "id": f"pay_part_{uuid.uuid4().hex[:8]}",
                    "order_id": f"order_part_{uuid.uuid4().hex[:8]}",
                    "student_id": student_id,
                    "amount": 4499900,
                    "currency": "INR",
                    "status": "captured",
                }
            }
        },
    }
    raw_body = json.dumps(wh_payload, separators=(",", ":")).encode("utf-8")
    wh_resp = erp_client.post(
        "/finance/webhooks/razorpay",
        content=raw_body,
        headers={"Content-Type": "application/json", "X-Razorpay-Signature": _sign_razorpay_webhook(raw_body)},
    )
    assert wh_resp.status_code == 200, wh_resp.text

    dues = fin.get(f"/finance/students/{student_id}/dues").json()
    assert dues["outstanding_balance"] == pytest.approx(1.00, abs=0.01)

    elig = fin.get(f"/examinations/students/{student_id}/eligibility", params={"semester_id": 1}).json()
    assert elig["fee_clearance"] is False
    assert elig["eligible"] is False


@pytest.mark.tier2
@pytest.mark.f7
@pytest.mark.requires_live_erp
@pytest.mark.requires_live_os
def test_t2_f7_05_unauthorized_role_fee_mutation_403_and_high_value_quorum_gate(
    erp_client: OpaqueHttpClient,
    os_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))
    os_client.require_live_or_skip("GOVERNANCE OS", health_paths=("/v1/health", "/health"))

    tenant_id = make_tenant_uuid(f"f7-t2-05-{uuid.uuid4().hex[:6]}")
    teacher = _issue_finance_client(
        erp_client,
        rs256_issuer,
        tenant_id=tenant_id,
        roles=["TEACHER"],
        active_role="TEACHER",
    )
    student = _issue_finance_client(
        erp_client,
        rs256_issuer,
        tenant_id=tenant_id,
        roles=["STUDENT"],
        active_role="STUDENT",
    )

    for actor in (teacher, student):
        r_fee = actor.post(
            "/finance/fee-structures",
            json={"name": "Unauthorized Fee", "program_code": "BTECH-CSE", "semester": 1, "amount": 50000.0},
        )
        assert r_fee.status_code == 403, r_fee.text

        r_voucher = actor.post("/finance/vouchers", json=make_voucher_payload())
        assert r_voucher.status_code == 403, r_voucher.text

    # High-value fee structure change without Tier 3 quorum approval must be gated
    fin = _issue_finance_client(
        erp_client,
        rs256_issuer,
        tenant_id=tenant_id,
        roles=["FINANCE_OFFICER"],
        active_role="FINANCE_OFFICER",
    )
    high_val = fin.post(
        "/finance/fee-structures",
        json={
            "name": "High Value Revision",
            "program_code": "BTECH-CSE",
            "semester": 1,
            "amount": 250000.0,
            "requires_quorum": True,
            "approval_id": None,
        },
    )
    assert high_val.status_code in (202, 403), high_val.text
