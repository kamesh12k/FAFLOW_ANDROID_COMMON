"""
OPA Rego Policy Bridge Service
==============================
Bridges FAFLOW's institutional governance tables (`Institution`, `FeatureEntitlement`,
`PeriodConfig`, `BusinessRule`) into the exact OPA Rego input schema
consumed by GOVERNANCE OS (`B:\\GOVERNANCE_FAFLOW_OS\\internal\\policy\\policies\\erp_{roles,exam,governance}.rego`).

Supports:
1. Remote OPA REST evaluation (`POST {OPA_URL}/v1/data/{package}/{rule}`) when `OPA_URL` is configured.
2. Deterministic in-process Rego-parity evaluator fallback when running standalone/in tests.
"""
from __future__ import annotations

import logging
import math
import os
import uuid
from typing import Any, Optional

import httpx
from sqlalchemy.orm import Session

from app.config import settings
from app.core.security import ROLE_PERMISSIONS, get_user_assigned_roles, normalize_role
from app.database import DEFAULT_TENANT_STR, get_current_tenant_uuid
from app.models.governance_control import FeatureEntitlement, FeatureStatus, Institution
from app.models.governance_rule import BusinessRule, PeriodConfig
from app.models.user import User
from app.services.governance_rule_service import BASELINE_RULES, SECURITY_GATES

logger = logging.getLogger(__name__)

TIER3_OPERATIONS = {
    "EXAM_GRADE_MODERATION_OVERRIDE",
    "EXAM_RESULTS_PUBLISH",
    "FEE_STRUCTURE_APPROVE",
    "POLICY_CHANGE",
    "INFRA.NODE.DECOMMISSION",
    "NODE:REVOKE",
}

APPROVAL_DECISION_ROLES = {
    "PLATFORMADMIN",
    "PLATFORM_ADMIN",
    "SECURITYOFFICER",
    "CONTROLLER_OF_EXAMS",
    "EXAM_SUPERINTENDENT",
    "PRINCIPAL",
    "DEAN",
    "HOD",
    "FINANCE_OFFICER",
}


def _coerce_rule_value(raw_val: str, data_type: str) -> Any:
    dt = (data_type or "string").strip().lower()
    if dt == "integer":
        try:
            return int(float(raw_val))
        except (TypeError, ValueError):
            return raw_val
    if dt in ("float", "percentage"):
        try:
            return float(raw_val)
        except (TypeError, ValueError):
            return raw_val
    if dt == "boolean":
        return str(raw_val).strip().lower() in ("true", "1", "yes")
    return raw_val


def _normalize_package(package: str) -> str:
    pkg = (package or "").strip().lower()
    if pkg.startswith("erp."):
        return f"governence.{pkg}"
    return pkg


def build_opa_policy_input(
    db: Session,
    user: User,
    institution_id: Optional[int] = None,
    *,
    active_role: Optional[str] = None,
    roles: Optional[list[str]] = None,
    action: Optional[dict[str, Any]] = None,
    resource: Optional[dict[str, Any]] = None,
    student: Optional[dict[str, Any]] = None,
    moderation: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """Assemble OPA policy input JSON bridging FeatureEntitlement,
    PeriodConfig, and BusinessRule for the user's tenant/institution."""
    raw_tid = getattr(user, "tenant_id", None)
    if isinstance(raw_tid, uuid.UUID):
        tenant_uuid = raw_tid
    elif isinstance(raw_tid, str) and raw_tid.strip():
        try:
            tenant_uuid = uuid.UUID(raw_tid.strip())
        except ValueError:
            tenant_uuid = get_current_tenant_uuid()
    else:
        tenant_uuid = get_current_tenant_uuid()
    tenant_str = str(tenant_uuid)

    inst: Optional[Institution] = None
    if institution_id is not None:
        inst = db.query(Institution).filter(Institution.id == institution_id).first()
    if inst is None:
        inst = db.query(Institution).filter(Institution.tenant_id == tenant_uuid).first()
    if inst is None:
        inst = db.query(Institution).order_by(Institution.id.asc()).first()

    feature_entitlements: dict[str, str] = {}
    inst_meta: Optional[dict[str, Any]] = None

    if inst is not None:
        inst_meta = {
            "id": inst.id,
            "tenant_id": str(inst.tenant_id) if inst.tenant_id else tenant_str,
            "name": inst.name,
            "short_code": inst.short_code,
            "status": inst.status.value if hasattr(inst.status, "value") else str(inst.status),
            "plan": inst.plan.value if hasattr(inst.plan, "value") else str(inst.plan),
        }
        ent_rows = (
            db.query(FeatureEntitlement)
            .filter(FeatureEntitlement.institution_id == inst.id)
            .all()
        )
        for ent in ent_rows:
            fkey = ent.feature_key.value if hasattr(ent.feature_key, "value") else str(ent.feature_key)
            fstatus = ent.status.value if hasattr(ent.status, "value") else str(ent.status)
            feature_entitlements[fkey] = fstatus

    period_rows = (
        db.query(PeriodConfig)
        .filter(PeriodConfig.tenant_id == tenant_uuid)
        .order_by(PeriodConfig.sort_order.asc())
        .all()
    )
    period_configs = [
        {
            "period_number": p.period_number,
            "name": p.name,
            "start_time": p.start_time,
            "end_time": p.end_time,
            "is_break": bool(p.is_break),
            "is_enabled": bool(p.is_enabled),
        }
        for p in period_rows
    ]

    business_rules: dict[str, Any] = dict(BASELINE_RULES)
    rule_rows = db.query(BusinessRule).filter(BusinessRule.tenant_id == tenant_uuid).all()
    for r in rule_rows:
        if r.is_enabled:
            business_rules[r.key] = _coerce_rule_value(r.value, r.data_type)

    raw_user_role = user.role.value if hasattr(user.role, "value") else str(user.role)
    eff_active_role = normalize_role(active_role or raw_user_role)
    eff_roles = [normalize_role(r) for r in roles if normalize_role(r)] if roles else get_user_assigned_roles(user)
    if eff_active_role and eff_active_role not in eff_roles:
        eff_roles.insert(0, eff_active_role)

    dept_val = getattr(user, "department_id", None)
    dept_str = str(dept_val) if isinstance(dept_val, (int, str)) and not isinstance(dept_val, bool) else ""

    res_payload: dict[str, Any] = {
        "tenant_id": tenant_str,
        "institution_id": inst.id if inst else None,
        "department_id": dept_str,
    }
    if resource:
        res_payload.update(resource)

    act_payload: dict[str, Any] = dict(action or {})

    policy_input: dict[str, Any] = {
        "principal": {
            "user_id": str(getattr(user, "id", "")),
            "tenant_id": tenant_str,
            "roles": eff_roles,
            "assigned_roles": eff_roles,
            "active_role": eff_active_role,
            "department_id": dept_str,
        },
        "active_role": eff_active_role,
        "action": act_payload,
        "resource": res_payload,
        "governance": {
            "institution": inst_meta,
            "feature_entitlements": feature_entitlements,
            "period_configs": period_configs,
            "business_rules": business_rules,
            "security_gates": {k: {"min": v[0], "max": v[1]} for k, v in SECURITY_GATES.items()},
        },
    }

    if student is not None:
        policy_input["student"] = student
    if moderation is not None:
        policy_input["moderation"] = moderation

    return policy_input


def _tenant_matches(policy_input: dict[str, Any]) -> bool:
    principal_tid = str((policy_input.get("principal") or {}).get("tenant_id") or "").strip()
    resource_tid = str((policy_input.get("resource") or {}).get("tenant_id") or "").strip()
    return bool(principal_tid) and principal_tid == resource_tid


def _evaluate_in_process(pkg: str, rule: str, policy_input: dict[str, Any]) -> dict[str, Any]:
    principal = policy_input.get("principal") or {}
    action = policy_input.get("action") or {}
    resource = policy_input.get("resource") or {}
    governance = policy_input.get("governance") or {}
    feature_entitlements = governance.get("feature_entitlements") or {}
    business_rules = governance.get("business_rules") or {}

    active_role = normalize_role(principal.get("active_role") or policy_input.get("active_role") or "")
    assigned_raw = list(principal.get("roles") or []) + list(principal.get("assigned_roles") or [])
    assigned_upper = {normalize_role(r) for r in assigned_raw if normalize_role(r)}

    if pkg == "governence.erp.roles":
        if rule in ("role_permissions", "permissions"):
            if rule == "role_permissions":
                target = normalize_role(action.get("target_role") or active_role)
                perms = list(ROLE_PERMISSIONS.get(target, [])) if target else dict(ROLE_PERMISSIONS)
                return {"allow": bool(perms), "result": perms if target else ROLE_PERMISSIONS, "engine": "in_process_rego_parity", "package": pkg, "rule": rule}
            perms = list(ROLE_PERMISSIONS.get(active_role, []))
            return {"allow": bool(perms), "result": perms, "engine": "in_process_rego_parity", "package": pkg, "rule": rule}

        if rule == "allow_switch_role":
            target_role = normalize_role(action.get("target_role") or "")
            required_feature = str(action.get("required_feature") or "").strip().upper()
            feature_ok = True
            if required_feature and required_feature in feature_entitlements:
                feature_ok = feature_entitlements[required_feature] in (FeatureStatus.ENABLED.value, FeatureStatus.TRIAL.value)

            allowed = (
                _tenant_matches(policy_input)
                and bool(target_role)
                and target_role in ROLE_PERMISSIONS
                and target_role in assigned_upper
                and feature_ok
            )
            return {
                "allow": allowed,
                "result": allowed,
                "permissions": list(ROLE_PERMISSIONS.get(target_role, [])) if allowed else [],
                "engine": "in_process_rego_parity",
                "package": pkg,
                "rule": rule,
            }

    elif pkg == "governence.erp.exam":
        def _as_number(val: Any) -> Optional[float]:
            if isinstance(val, bool) or not isinstance(val, (int, float)):
                return None
            f = float(val)
            if not math.isfinite(f):
                return None
            return f

        parsed_threshold = _as_number(business_rules.get("intelligence_student_shortage_threshold"))
        shortage_threshold = parsed_threshold if parsed_threshold is not None else 75.0

        if rule == "allow_hall_ticket_download":
            student = policy_input.get("student")
            if not isinstance(student, dict):
                return {"allow": False, "result": False, "engine": "in_process_rego_parity", "package": pkg, "rule": rule}
            agg = _as_number(student.get("aggregate_attendance"))
            dues = _as_number(student.get("outstanding_fee_dues"))
            condonation = (
                student.get("condonation_approved") is True
                or student.get("has_approved_condonation") is True
            )
            subjects = student.get("subject_attendance")

            def _subj_ok(item: Any) -> bool:
                if isinstance(item, dict):
                    pct = _as_number(item.get("percentage"))
                    if pct is None:
                        return False
                    if "has_approved_condonation" in item:
                        subj_cond = item.get("has_approved_condonation") is True
                    elif "condonation_approved" in item:
                        subj_cond = item.get("condonation_approved") is True
                    else:
                        subj_cond = condonation
                else:
                    pct = _as_number(item)
                    if pct is None:
                        return False
                    subj_cond = condonation
                if pct >= shortage_threshold:
                    return True
                return subj_cond and pct >= 65.0

            subjects_ok = isinstance(subjects, list) and len(subjects) > 0 and all(_subj_ok(s) for s in subjects)
            agg_ok = agg is not None and (agg >= shortage_threshold or (condonation and agg >= 65.0))
            allowed = (
                _tenant_matches(policy_input)
                and active_role in {"STUDENT", "EXAM_SUPERINTENDENT", "CONTROLLER_OF_EXAMS", "PLATFORMADMIN"}
                and agg_ok
                and dues is not None
                and dues <= 0
                and subjects_ok
            )
            return {"allow": allowed, "result": allowed, "engine": "in_process_rego_parity", "package": pkg, "rule": rule}

        if rule == "allow_grade_publish":
            ticket = str(action.get("approval_ticket") or "").strip()
            allowed = (
                _tenant_matches(policy_input)
                and active_role in {"CONTROLLER_OF_EXAMS", "EXAM_SUPERINTENDENT", "PRINCIPAL", "PLATFORMADMIN"}
                and bool(ticket)
            )
            return {"allow": allowed, "result": allowed, "engine": "in_process_rego_parity", "package": pkg, "rule": rule}

        if rule == "allow_grade_moderation":
            moderation = policy_input.get("moderation") or {}
            override = bool(moderation.get("override", False))
            ticket = str(action.get("approval_ticket") or "").strip()
            allowed = (
                _tenant_matches(policy_input)
                and active_role in {"CONTROLLER_OF_EXAMS", "EXAM_SUPERINTENDENT", "PLATFORMADMIN"}
                and ((not override) or bool(ticket))
            )
            return {"allow": allowed, "result": allowed, "engine": "in_process_rego_parity", "package": pkg, "rule": rule}

    elif pkg == "governence.erp.governance":
        if rule == "requires_quorum":
            op = normalize_role(action.get("operation") or "")
            req_q = op in TIER3_OPERATIONS
            return {"allow": req_q, "result": req_q, "engine": "in_process_rego_parity", "package": pkg, "rule": rule}

        if rule == "allow_approval_decision":
            user_id = str(principal.get("user_id") or "").strip()
            proposer_id = str(resource.get("proposer_id") or "").strip()
            allowed = (
                _tenant_matches(policy_input)
                and bool(user_id)
                and user_id != proposer_id
                and active_role in APPROVAL_DECISION_ROLES
            )
            return {"allow": allowed, "result": allowed, "engine": "in_process_rego_parity", "package": pkg, "rule": rule}

    return {
        "allow": False,
        "result": False,
        "engine": "in_process_rego_parity",
        "package": pkg,
        "rule": rule,
        "reason": f"Unknown package/rule: {pkg}.{rule}",
    }


def evaluate_policy(
    package: str,
    rule: str,
    policy_input: dict[str, Any],
    *,
    opa_url: Optional[str] = None,
    http_client: Optional[httpx.Client] = None,
) -> dict[str, Any]:
    """Evaluate a Rego policy against remote OPA REST API when `OPA_URL` is configured,
    or via deterministic in-process Rego-parity evaluator otherwise."""
    pkg = _normalize_package(package)
    effective_url = (opa_url if opa_url is not None else (os.getenv("OPA_URL") or settings.OPA_URL or "")).strip()

    if effective_url:
        pkg_path = pkg.replace(".", "/")
        target_url = f"{effective_url.rstrip('/')}/v1/data/{pkg_path}/{rule}"
        try:
            if http_client is not None:
                resp = http_client.post(target_url, json={"input": policy_input}, timeout=5.0)
            else:
                with httpx.Client(timeout=5.0) as client:
                    resp = client.post(target_url, json={"input": policy_input})
            resp.raise_for_status()
            body = resp.json()
            res_val = body.get("result")
            return {
                "allow": bool(res_val),
                "result": res_val,
                "engine": "opa_remote",
                "package": pkg,
                "rule": rule,
            }
        except Exception as exc:
            logger.error("Remote OPA evaluation failed (%s): %s", target_url, exc)
            return {
                "allow": False,
                "result": None,
                "engine": "opa_remote_error",
                "package": pkg,
                "rule": rule,
                "error": str(exc),
            }

    return _evaluate_in_process(pkg, rule, policy_input)
