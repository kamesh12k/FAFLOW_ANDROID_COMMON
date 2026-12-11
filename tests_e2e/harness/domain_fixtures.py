"""Requirement-derived domain payload builders for opaque-box E2E tests."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Optional

GENESIS_HASH = "0" * 64


def make_tenant_uuid(seed: Optional[str] = None) -> str:
    if seed:
        return str(uuid.uuid5(uuid.NAMESPACE_DNS, f"faflow.tenant.{seed}"))
    return str(uuid.uuid4())


def make_exam_session_payload(
    *,
    session_code: str = "NOV-2026-CS-S1",
    exam_date: str = "2026-12-10",
    slot: str = "FN",
    subject_codes: Optional[list[str]] = None,
    mode: str = "ORTHOGONAL_4DIR",
) -> dict[str, Any]:
    return {
        "session_code": session_code,
        "exam_date": exam_date,
        "slot": slot,
        "start_time": "09:30",
        "end_time": "12:30",
        "subject_codes": subject_codes or ["CS401", "CS402"],
        "seating_mode": mode,
        "max_fill_ratio": 0.90,
    }


def make_seating_halls(
    *,
    count: int = 2,
    rows: int = 10,
    cols: int = 10,
    exam_capacity: Optional[int] = None,
) -> list[dict[str, Any]]:
    cap = exam_capacity if exam_capacity is not None else int(rows * cols * 0.90)
    return [
        {
            "hall_code": f"EXAM-HALL-{idx + 1:02d}",
            "floor_number": idx,
            "is_exam_eligible": True,
            "rows": rows,
            "cols": cols,
            "exam_capacity": cap,
            "required_invigilators": 2 if cap > 50 else 1,
        }
        for idx in range(count)
    ]


def make_student_payload(
    *,
    register_no: str = "24CS001",
    name: str = "Aarav Menon",
    department_code: str = "CSE",
    quota: str = "GOVERNMENT",
    attendance_pct: float = 84.0,
    outstanding_dues: float = 0.0,
) -> dict[str, Any]:
    return {
        "register_no": register_no,
        "name": name,
        "email": f"{register_no.lower()}@college.edu",
        "department_code": department_code,
        "quota": quota,
        "aggregate_attendance_pct": attendance_pct,
        "outstanding_dues": outstanding_dues,
    }


def make_voucher_payload(
    *,
    voucher_type: str = "JOURNAL",
    narration: str = "Tuition fee receipt adjustment",
    debit_account: str = "BANK-MAIN",
    credit_account: str = "TUITION-INCOME",
    debit_amount: float = 10000.0,
    credit_amount: float = 10000.0,
) -> dict[str, Any]:
    return {
        "voucher_type": voucher_type,
        "voucher_date": "2026-11-26",
        "narration": narration,
        "lines": [
            {"account_code": debit_account, "debit": debit_amount, "credit": 0.0},
            {"account_code": credit_account, "debit": 0.0, "credit": credit_amount},
        ],
    }


def make_payroll_payload(
    *,
    employee_id: str = "FAC-101",
    year: int = 2026,
    month: int = 11,
    basic_pay: float = 57700.0,
    lop_days: float = 0.0,
    tax_regime: str = "NEW",
) -> dict[str, Any]:
    return {
        "employee_id": employee_id,
        "year": year,
        "month": month,
        "pay_commission": "7TH_CPC",
        "basic_pay": basic_pay,
        "lop_days": lop_days,
        "tax_regime": tax_regime,
    }


def make_audit_event_payload(
    *,
    tenant_id: Optional[str] = None,
    action: str = "EXAM_RESULTS_PUBLISH",
    resource_type: str = "EXAM_SESSION_RESULT",
    actor_id: str = "coe-user-01",
    actor_type: str = "USER",
    actor_ip: str = "192.168.10.25",
    decision: str = "ALLOW",
    payload_before: Optional[dict[str, Any]] = None,
    payload_after: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    return {
        "id": str(uuid.uuid4()),
        "tenant_id": tenant_id or make_tenant_uuid("default"),
        "occurred_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "actor_id": actor_id,
        "actor_type": actor_type,
        "actor_ip": actor_ip,
        "action": action,
        "resource_type": resource_type,
        "resource_id": str(uuid.uuid4()),
        "resource_namespace": "erp.exam",
        "decision": decision,
        "trace_id": str(uuid.uuid4()),
        "payload_before": payload_before if payload_before is not None else {"status": "DRAFT"},
        "payload_after": payload_after if payload_after is not None else {"status": "PUBLISHED"},
    }


def make_diagnostic_payload(
    *,
    tool: str = "ping",
    target: str = "8.8.8.8",
    parameters: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    return {
        "tool": tool,
        "target": target,
        "parameters": parameters or {"count": 1},
    }


def make_leave_payload(
    *,
    date_str: str = "2026-12-01",
    period_numbers: Optional[list[int]] = None,
    leave_type: str = "CL",
    reason: str = "Academic conference presentation",
) -> dict[str, Any]:
    return {
        "date": date_str,
        "period_numbers": period_numbers or [1, 2],
        "leave_type": leave_type,
        "reason": reason,
    }


def make_obe_payload(
    *,
    subject_code: str = "CS401",
    co_count: int = 4,
    direct_weight: float = 0.80,
    indirect_weight: float = 0.20,
) -> dict[str, Any]:
    blooms = ["K1", "K2", "K3", "K4", "K5", "K6"]
    return {
        "subject_code": subject_code,
        "direct_weight": direct_weight,
        "indirect_weight": indirect_weight,
        "outcomes": [
            {
                "code": f"CO{i + 1}",
                "bloom_level": blooms[i % len(blooms)],
                "target_pct": 60.0,
            }
            for i in range(co_count)
        ],
    }
