import logging
import os
import uuid
from datetime import date as date_cls

import httpx
from sqlalchemy import or_, func, text
from sqlalchemy.orm import Session
from fastapi import HTTPException, status

from app.config import settings
from app.database import DEFAULT_TENANT_STR, set_rls_context
from app.models.user import User, Role
from app.models.credit import TeacherCredit
from app.core.dependencies import (
    _CROSS_DEPT_ROLES,
    _CROSS_TENANT_ROLES,
    _resolve_user_from_claims,
)
from app.core.security import (
    build_user_claims,
    create_access_token,
    create_refresh_token,
    decode_refresh_token,
    get_permissions_for_role,
    get_user_assigned_roles,
    hash_password,
    normalize_role,
    validate_password_strength,
    verify_password,
)
from app.schemas.user import UserRegister, UserCreate, SwitchRoleRequest
from app.services import notification_service, opa_policy_service

logger = logging.getLogger(__name__)


def _resolve_tenant_for_identifier_pg(db: Session, identifier: str) -> uuid.UUID | None:
    ident = (identifier or "").strip()
    if not ident:
        return None
    bind = db.get_bind()
    if bind is not None and getattr(bind.dialect, "name", None) == "postgresql":
        raw_tid = db.execute(
            text("SELECT public.resolve_auth_tenant(:ident)"),
            {"ident": ident},
        ).scalar()
        if raw_tid is not None:
            return raw_tid if isinstance(raw_tid, uuid.UUID) else uuid.UUID(str(raw_tid))
    return None


def _hash_password_or_400(password: str, *, forbid_default: bool = False) -> str:
    try:
        validate_password_strength(password, forbid_default=forbid_default)
        return hash_password(password)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


def register_teacher(data: UserRegister, db: Session) -> User:
    if _resolve_tenant_for_identifier_pg(db, data.email) is not None:
        raise HTTPException(status_code=400, detail="Email already registered")
    if db.query(User).filter(User.email == data.email).first():
        raise HTTPException(status_code=400, detail="Email already registered")

    if not data.department_id:
        raise HTTPException(status_code=400, detail="department_id is required for teacher registration")

    from app.models.department import Department
    dept = db.query(Department).filter(Department.id == data.department_id).first()
    if not dept:
        raise HTTPException(status_code=400, detail="Department not found")

    user = User(
        name=data.name,
        email=data.email,
        password_hash=_hash_password_or_400(data.password),
        role=Role.teacher,
        department=data.department or dept.name,
        department_id=data.department_id,
    )
    db.add(user)
    db.flush()  # get user.id before commit

    # Initialise credit balance at 0
    db.add(TeacherCredit(teacher_id=user.id, balance=0))
    db.commit()
    db.refresh(user)
    return user


def create_user_by_admin(data: UserCreate, db: Session, tenant_department_id: int | None = None) -> User:
    """Teacher accounts only — admin accounts go through the Secondary
    Admin endpoint (app.services.admin_service.create_secondary_admin),
    which enforces the max-3 / Super-Admin-only rules."""
    if db.query(User).filter(User.email == data.email).first():
        raise HTTPException(status_code=400, detail="Email already registered")

    dept_id = tenant_department_id if tenant_department_id is not None else data.department_id

    user = User(
        name=data.name,
        email=data.email,
        password_hash=_hash_password_or_400(data.password),
        role=Role.teacher,
        department=data.department,
        department_id=dept_id,
        must_change_credentials=True,  # teacher must set own credentials on first login
    )
    db.add(user)
    db.flush()
    db.add(TeacherCredit(teacher_id=user.id, balance=0))

    db.commit()
    db.refresh(user)
    return user


def bulk_create_teachers(data, db: Session, tenant_department_id: int | None = None) -> dict:
    created = []
    skipped = 0
    errors = []

    for item in data.teachers:
        email = item.email.strip().lower()
        if db.query(User).filter(func.lower(User.email) == email).first():
            skipped += 1
            errors.append(f"Email already registered: {email}")
            continue

        dept_id = tenant_department_id if tenant_department_id is not None else (item.department_id or data.department_id)
        if not dept_id:
            skipped += 1
            errors.append(f"Missing department_id for teacher: {item.name} ({email})")
            continue

        pwd = item.default_password or "Password123!"
        pwd_hash = _hash_password_or_400(pwd)

        user = User(
            name=item.name.strip(),
            email=email,
            password_hash=pwd_hash,
            role=Role.teacher,
            department_id=dept_id,
            must_change_credentials=True,
        )
        db.add(user)
        db.flush()
        db.add(TeacherCredit(teacher_id=user.id, balance=0))
        created.append(user)

    db.commit()
    for u in created:
        db.refresh(u)

    return {
        "created_count": len(created),
        "skipped_count": skipped,
        "errors": errors,
        "teachers": created,
    }




def build_token_bundle(
    user: User,
    *,
    active_role: str | None = None,
    roles: list[str] | None = None,
    permissions: list[str] | None = None,
    tenant_id: str | None = None,
    department_id: int | str | None = None,
    override_access_token: str | None = None,
) -> dict:
    claims = build_user_claims(
        user,
        active_role=active_role,
        roles=roles,
        permissions=permissions,
        tenant_id=tenant_id,
        department_id=department_id,
    )
    access_token = override_access_token or create_access_token(claims)
    refresh_token = create_refresh_token(claims)
    return {
        "access_token": access_token,
        "refresh_token": refresh_token,
        "token_type": "bearer",
        "user": user,
        "active_role": claims["active_role"],
        "roles": claims["roles"],
        "permissions": claims["permissions"],
        "tenant_id": claims["tenant_id"],
        "department_id": claims["department_id"],
        "expires_in": min(settings.ACCESS_TOKEN_EXPIRE_MINUTES, 15) * 60,
    }


def login(identifier: str, password: str, db: Session) -> dict:
    cleaned_identifier = (identifier or "").strip()
    resolved_tid = _resolve_tenant_for_identifier_pg(db, cleaned_identifier)
    if resolved_tid is not None:
        set_rls_context(db, resolved_tid)

    user = db.query(User).filter(
        or_(
            func.lower(User.username) == cleaned_identifier.lower(),
            func.lower(User.email) == cleaned_identifier.lower(),
        )
    ).first()
    if not user or not verify_password(password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username/email or password",
        )

    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="This account has been disabled")

    # Best-effort: generate "upcoming holiday" reminders for this user.
    # Never let a problem here block login itself — notifications are a
    # convenience layer, not part of the auth contract.
    try:
        notification_service.generate_holiday_reminders(db, user.id, date_cls.today())
    except Exception:
        db.rollback()

    return build_token_bundle(user)


def refresh_session(refresh_token: str, db: Session) -> dict:
    if not refresh_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing refresh token")
    payload = decode_refresh_token(refresh_token)
    if not payload or not payload.get("sub"):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired refresh token")

    claim_tid = payload.get("tenant_id")
    claim_tid_str: str | None = None
    if isinstance(claim_tid, (uuid.UUID, str)) and str(claim_tid).strip():
        try:
            claim_tid_str = str(uuid.UUID(str(claim_tid).strip()))
        except ValueError:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token tenant_id")

    claim_role = normalize_role(payload.get("active_role") or payload.get("role") or "")
    if claim_tid_str:
        set_rls_context(db, claim_tid_str, active_role=claim_role)

    user = _resolve_user_from_claims(db, payload)
    if (
        not user
        and claim_tid_str
        and claim_tid_str != DEFAULT_TENANT_STR
        and claim_role in _CROSS_TENANT_ROLES
    ):
        set_rls_context(db, DEFAULT_TENANT_STR, active_role=claim_role)
        user = _resolve_user_from_claims(db, payload)

    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="This account has been disabled")

    assigned_roles = get_user_assigned_roles(user)
    token_roles = payload.get("roles")
    if isinstance(token_roles, list) and token_roles:
        # Intersect/preserve OIDC roles if valid, ensuring DB roles are always honored
        merged_roles = list(dict.fromkeys([normalize_role(r) for r in token_roles if normalize_role(r)] + assigned_roles))
    else:
        merged_roles = assigned_roles

    requested_active = normalize_role(payload.get("active_role") or payload.get("role") or "")
    if requested_active not in merged_roles:
        requested_active = assigned_roles[0] if assigned_roles else normalize_role(user.role)

    user_tid = getattr(user, "tenant_id", None)
    user_tid_str = str(user_tid) if isinstance(user_tid, (uuid.UUID, str)) and str(user_tid).strip() else DEFAULT_TENANT_STR
    if (
        claim_tid_str
        and claim_tid_str != user_tid_str
        and requested_active not in _CROSS_TENANT_ROLES
    ):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Tenant mismatch")

    perms = payload.get("permissions")
    if not isinstance(perms, list) or not perms:
        perms = get_permissions_for_role(requested_active)

    return build_token_bundle(
        user,
        active_role=requested_active,
        roles=merged_roles,
        permissions=perms,
        tenant_id=claim_tid_str or user_tid_str,
        department_id=payload.get("department_id"),
    )


def switch_role(
    user: User,
    req: SwitchRoleRequest,
    db: Session,
    *,
    current_token: str | None = None,
    current_active_role: str | None = None,
    current_roles: list[str] | None = None,
    tenant_id: str | None = None,
) -> dict:
    target_role = normalize_role(req.target_role)
    if not target_role:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="target_role is required")

    target_dept = req.department_id if req.department_id is not None else req.context_department_id
    assigned_roles = list(
        dict.fromkeys(
            [normalize_role(r) for r in (current_roles or []) if normalize_role(r)]
            + get_user_assigned_roles(user)
        )
    )
    eff_current_role = normalize_role(current_active_role or user.role)

    gov_base_url = (os.getenv("GOVERNANCE_OS_BASE_URL") or settings.GOVERNANCE_OS_BASE_URL or "").strip()
    if gov_base_url and current_token:
        target_url = f"{gov_base_url.rstrip('/')}/api/v1/auth/switch-role"
        gov_payload = {
            "target_role": target_role,
            "department_id": str(target_dept) if target_dept is not None else "",
        }
        try:
            with httpx.Client(timeout=5.0) as client:
                resp = client.post(
                    target_url,
                    json=gov_payload,
                    headers={"Authorization": f"Bearer {current_token}"},
                )
            if resp.status_code == 200:
                body = resp.json()
                issued_token = body.get("token")
                issued_role = normalize_role(body.get("active_role") or target_role)
                issued_perms = body.get("permissions") or get_permissions_for_role(issued_role)
                user_base_role = normalize_role(getattr(user, "role", None))
                user_dept = getattr(user, "department_id", None)
                can_scope_target_dept = (
                    issued_role in _CROSS_DEPT_ROLES
                    or (
                        issued_role in ("DEAN", "HOD", "ADMIN")
                        and user_dept is None
                        and user_base_role in (_CROSS_DEPT_ROLES | {"DEAN"})
                    )
                )
                resolved_dept = target_dept if (target_dept is not None and can_scope_target_dept) else user_dept
                from app.services.admin_service import log_audit_event
                log_audit_event(
                    db,
                    user.id,
                    "auth.switch_role",
                    "user",
                    user.id,
                    {"previous_role": eff_current_role, "active_role": issued_role, "upstream": "governance_os"},
                )
                db.commit()
                return build_token_bundle(
                    user,
                    active_role=issued_role,
                    roles=assigned_roles,
                    permissions=issued_perms,
                    tenant_id=tenant_id,
                    department_id=resolved_dept,
                    override_access_token=issued_token,
                )
            detail = "Not authorized to switch role"
            try:
                err_json = resp.json()
                detail = err_json.get("detail") or err_json.get("title") or detail
            except Exception:
                pass
            raise HTTPException(
                status_code=resp.status_code if resp.status_code in (400, 401, 403) else status.HTTP_403_FORBIDDEN,
                detail=detail,
            )
        except HTTPException:
            raise
        except Exception as exc:
            logger.error("GOVERNANCE OS switch-role proxy failed (%s): %s", target_url, exc)
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Role switch authorization service unavailable",
            )

    # Standalone / Local OPA Rego-parity evaluation
    opa_input = opa_policy_service.build_opa_policy_input(
        db,
        user,
        active_role=eff_current_role,
        roles=assigned_roles,
        action={
            "target_role": target_role,
            "department_id": str(target_dept) if target_dept is not None else "",
        },
        resource={"tenant_id": tenant_id} if tenant_id else None,
    )
    decision = opa_policy_service.evaluate_policy("governence.erp.roles", "allow_switch_role", opa_input)
    if not decision.get("allow"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"User is not authorized to switch to role: {target_role}",
        )

    perm_eval = opa_policy_service.evaluate_policy(
        "governence.erp.roles",
        "role_permissions",
        {**opa_input, "action": {"target_role": target_role}},
    )
    raw_perms = perm_eval.get("result")
    permissions = list(raw_perms) if isinstance(raw_perms, list) else get_permissions_for_role(target_role)

    user_base_role = normalize_role(getattr(user, "role", None))
    user_dept = getattr(user, "department_id", None)
    can_scope_target_dept = (
        target_role in _CROSS_DEPT_ROLES
        or (
            target_role in ("DEAN", "HOD", "ADMIN")
            and user_dept is None
            and user_base_role in (_CROSS_DEPT_ROLES | {"DEAN"})
        )
    )
    resolved_dept = target_dept if (target_dept is not None and can_scope_target_dept) else user_dept

    from app.services.admin_service import log_audit_event
    log_audit_event(
        db,
        user.id,
        "auth.switch_role",
        "user",
        user.id,
        {"previous_role": eff_current_role, "active_role": target_role, "department_id": resolved_dept},
    )
    db.commit()

    return build_token_bundle(
        user,
        active_role=target_role,
        roles=assigned_roles,
        permissions=permissions,
        tenant_id=tenant_id,
        department_id=resolved_dept,
    )
