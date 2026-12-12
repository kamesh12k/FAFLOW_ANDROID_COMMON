import uuid
from fastapi import Depends, HTTPException, status, Header, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.config import settings
from app.database import DEFAULT_TENANT_STR, get_db, set_rls_context
from app.core.security import decode_token, get_permissions_for_role, get_user_assigned_roles, normalize_role
from app.models.user import User, Role, AdminLevel

bearer_scheme = HTTPBearer(auto_error=False)

_CROSS_TENANT_ROLES = {"SYSTEM_ADMIN", "PLATFORMADMIN", "PLATFORM_ADMIN"}
_CROSS_DEPT_ROLES = {"SYSTEM_ADMIN", "PRINCIPAL", "GOVERNANCE", "PLATFORMADMIN", "PLATFORM_ADMIN"}


def _resolve_user_from_claims(db: Session, payload: dict) -> User | None:
    sub = payload.get("sub")
    if not sub:
        return None
    sub_str = str(sub).strip()
    if sub_str.isdigit():
        return db.query(User).filter(User.id == int(sub_str)).first()

    # UUID / OIDC subject fallback: match email or username
    email = payload.get("email")
    if isinstance(email, str) and email.strip():
        user = db.query(User).filter(func.lower(User.email) == email.strip().lower()).first()
        if user:
            return user

    return db.query(User).filter(func.lower(User.username) == sub_str.lower()).first()


def _resolve_authenticated_user(db: Session, payload: dict) -> tuple[User, str | None, str]:
    claim_tid = payload.get("tenant_id")
    claim_tid_str: str | None = None
    if isinstance(claim_tid, (uuid.UUID, str)) and str(claim_tid).strip():
        try:
            claim_tid_str = str(uuid.UUID(str(claim_tid).strip()))
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token tenant_id",
            )

    claim_role = normalize_role(payload.get("active_role") or payload.get("role") or "")
    if claim_tid_str:
        set_rls_context(db, claim_tid_str, active_role=claim_role)

    user = _resolve_user_from_claims(db, payload)
    if not user and claim_tid_str and claim_tid_str != DEFAULT_TENANT_STR:
        set_rls_context(db, DEFAULT_TENANT_STR, active_role=claim_role)
        fallback_user = _resolve_user_from_claims(db, payload)
        if fallback_user is not None:
            if claim_role in _CROSS_TENANT_ROLES:
                user = fallback_user
            else:
                if not fallback_user.is_active:
                    raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Account disabled")
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Tenant mismatch")

    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Account disabled")

    return user, claim_tid_str, claim_role


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
    request: Request = None,
) -> User:
    token: str | None = None
    if credentials and credentials.credentials:
        token = credentials.credentials
    elif request is not None:
        token = request.cookies.get(settings.ACCESS_COOKIE_NAME)

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )

    payload = decode_token(token)
    if not payload or not payload.get("sub"):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")

    user, claim_tid_str, _ = _resolve_authenticated_user(db, payload)

    # Normalize active_role to UPPERCASE
    raw_user_role = user.role.value if hasattr(user.role, "value") else str(user.role)
    active_role = normalize_role(payload.get("active_role") or payload.get("role") or raw_user_role)

    raw_roles = payload.get("roles")
    if isinstance(raw_roles, list) and raw_roles:
        roles = [normalize_role(r) for r in raw_roles if normalize_role(r)]
    else:
        roles = get_user_assigned_roles(user)
    if active_role and active_role not in roles:
        roles.insert(0, active_role)

    raw_perms = payload.get("permissions")
    permissions = list(raw_perms) if isinstance(raw_perms, list) else get_permissions_for_role(active_role)

    # Resolve tenant_id (enforce cross-tenant mismatch for all non-cross-tenant roles including DEFAULT_TENANT_STR)
    user_tid = getattr(user, "tenant_id", None)
    user_tid_str = str(user_tid) if isinstance(user_tid, (uuid.UUID, str)) and str(user_tid).strip() else DEFAULT_TENANT_STR
    if claim_tid_str:
        tenant_id = claim_tid_str
        if tenant_id != user_tid_str and active_role not in _CROSS_TENANT_ROLES:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Tenant mismatch")
    else:
        tenant_id = user_tid_str

    if request is not None and active_role in _CROSS_TENANT_ROLES:
        hdr_tid = request.headers.get("X-Tenant-ID")
        if isinstance(hdr_tid, str) and hdr_tid.strip():
            try:
                tenant_id = str(uuid.UUID(hdr_tid.strip()))
            except ValueError:
                pass

    # Resolve department_id (block X-Department-ID spoofing for non-cross-dept roles)
    raw_user_dept = getattr(user, "department_id", None)
    user_dept = raw_user_dept if isinstance(raw_user_dept, (int, str)) and not isinstance(raw_user_dept, bool) else None
    raw_claim_dept = payload.get("department_id")
    claim_dept: int | None = None
    if isinstance(raw_claim_dept, int) and not isinstance(raw_claim_dept, bool):
        claim_dept = raw_claim_dept
    elif isinstance(raw_claim_dept, str) and raw_claim_dept.strip().isdigit():
        claim_dept = int(raw_claim_dept.strip())

    user_base_role = normalize_role(getattr(user, "role", None))
    is_cross_dept = (
        active_role in _CROSS_DEPT_ROLES
        or (active_role == "ADMIN" and getattr(user, "admin_level", None) == AdminLevel.super_admin)
        or (active_role == "MANAGER" and user_dept is None)
    )
    can_use_claim_dept = (
        is_cross_dept
        or (
            active_role in ("DEAN", "HOD", "ADMIN")
            and user_dept is None
            and user_base_role in (_CROSS_DEPT_ROLES | {"DEAN"})
        )
    )
    if is_cross_dept:
        dept_id = claim_dept if claim_dept is not None else user_dept
        if request is not None:
            hdr_dept = request.headers.get("X-Department-ID")
            if isinstance(hdr_dept, str) and hdr_dept.strip():
                try:
                    dept_id = int(hdr_dept.strip())
                except ValueError:
                    pass
    elif can_use_claim_dept:
        dept_id = claim_dept if claim_dept is not None else user_dept
    else:
        dept_id = user_dept

    if request is not None:
        request.state.tenant_id = tenant_id
        request.state.active_role = active_role
        request.state.active_department_id = dept_id
        request.state.roles = roles
        request.state.permissions = permissions

    set_rls_context(db, tenant_id, active_role=active_role, department_id=dept_id)
    return user


def require_credentials_set(current_user: User = Depends(get_current_user)) -> User:
    """Blocks access to every protected route except the first-login-setup
    endpoint (which depends on get_current_user directly) until an admin
    bootstrapped on default credentials has set a real username/password."""
    if current_user.must_change_credentials:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="MUST_CHANGE_CREDENTIALS",
        )
    return current_user


def _effective_role(request: Request | None, current_user: User) -> str:
    req_role = getattr(getattr(request, "state", None), "active_role", None) if request is not None else None
    if isinstance(req_role, str) and req_role.strip():
        return normalize_role(req_role)
    raw_role = getattr(current_user, "role", None)
    return normalize_role(raw_role)


def require_admin(
    current_user: User = Depends(require_credentials_set),
    request: Request = None
) -> User:
    eff = _effective_role(request, current_user)
    if eff in ("PRINCIPAL", "GOVERNANCE"):
        if request is not None and request.method != "GET":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"{eff.capitalize()} accounts have read-only access to standard administrative records"
            )
        return current_user
    if eff not in ("ADMIN", "SYSTEM_ADMIN"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin access required")
    return current_user


def require_admin_or_principal(
    current_user: User = Depends(require_credentials_set),
    request: Request = None,
) -> User:
    eff = _effective_role(request, current_user)
    if eff not in ("ADMIN", "SYSTEM_ADMIN", "PRINCIPAL"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin or Principal access required")
    return current_user


def require_principal_or_system_admin(
    current_user: User = Depends(require_credentials_set),
    request: Request = None,
) -> User:
    """Restricts access strictly to the Principal and System Admin."""
    eff = _effective_role(request, current_user)
    is_princ = eff == "PRINCIPAL"
    is_sys_admin = (
        eff == "SYSTEM_ADMIN"
        or (
            eff == "ADMIN"
            and getattr(current_user, "role", None) == Role.admin
            and getattr(current_user, "admin_level", None) in (AdminLevel.super_admin, None)
        )
    )
    if not (is_princ or is_sys_admin):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Principal or System Admin access required"
        )
    return current_user


def require_super_admin(
    current_user: User = Depends(require_credentials_set),
    request: Request = None,
) -> User:
    eff = _effective_role(request, current_user)
    if eff == "SYSTEM_ADMIN":
        return current_user
    if eff != "ADMIN" or getattr(current_user, "admin_level", None) != AdminLevel.super_admin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Super Admin access required")
    return current_user


def is_system_admin(user: User, active_role: str | None = None) -> bool:
    """Returns True if the user is a System Administrator or Super Administrator."""
    eff = normalize_role(active_role) if active_role else normalize_role(getattr(user, "role", None))
    return (
        eff == "SYSTEM_ADMIN"
        or (
            eff == "ADMIN"
            and getattr(user, "role", None) == Role.admin
            and getattr(user, "admin_level", None) in (AdminLevel.super_admin, None)
        )
    )


def is_hod(user: User, active_role: str | None = None) -> bool:
    """Returns True if the user is a Head of Department (Role.hod or Secondary Admin assigned to a department)."""
    eff = normalize_role(active_role) if active_role else normalize_role(getattr(user, "role", None))
    return (
        eff == "HOD"
        or (eff == "ADMIN" and getattr(user, "admin_level", None) == AdminLevel.secondary_admin)
    )


def require_system_admin_or_hod(
    current_user: User = Depends(require_credentials_set),
    request: Request = None,
) -> User:
    """Strictly restricts access to System Administrators and Department Heads (HODs).
    Blocks Principals, Governance, Managers, Staff, and regular Teachers (HTTP 403)."""
    req_role = getattr(getattr(request, "state", None), "active_role", None) if request is not None else None
    active_role = req_role if isinstance(req_role, str) and req_role.strip() else None
    if not (is_system_admin(current_user, active_role) or is_hod(current_user, active_role)):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access restricted to System Administrators and Department Heads (HODs) only.",
        )
    return current_user


def require_system_admin(
    current_user: User = Depends(require_credentials_set),
    request: Request = None,
) -> User:
    eff = _effective_role(request, current_user)
    if eff != "SYSTEM_ADMIN":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="System Admin access required")
    return current_user


def require_principal(
    current_user: User = Depends(require_credentials_set),
    request: Request = None,
) -> User:
    eff = _effective_role(request, current_user)
    if eff != "PRINCIPAL":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Principal access required")
    return current_user


def require_teacher(
    current_user: User = Depends(require_credentials_set),
    request: Request = None,
) -> User:
    eff = _effective_role(request, current_user)
    if eff not in ("TEACHER", "ADMIN", "SYSTEM_ADMIN"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Teacher access required")
    return current_user


def require_manager(
    current_user: User = Depends(require_credentials_set),
    request: Request = None,
) -> User:
    eff = _effective_role(request, current_user)
    if eff not in ("MANAGER", "SYSTEM_ADMIN"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Manager access required")
    return current_user


def require_manager_or_admin(
    current_user: User = Depends(require_credentials_set),
    request: Request = None,
) -> User:
    eff = _effective_role(request, current_user)
    if eff == "PRINCIPAL":
        if request is not None and request.method != "GET":
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Principal accounts are read-only")
        return current_user
    if eff not in ("MANAGER", "ADMIN", "SYSTEM_ADMIN"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Manager or Admin access required")
    return current_user


def require_governance(
    current_user: User = Depends(require_credentials_set),
    request: Request = None,
) -> User:
    eff = _effective_role(request, current_user)
    if eff not in ("GOVERNANCE", "SYSTEM_ADMIN"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Governance access required")
    return current_user


def get_tenant_department_id(
    current_user: User = Depends(require_credentials_set),
    x_department_id: str | None = Header(None, alias="X-Department-ID"),
    request: Request = None,
) -> int | None:
    """Returns the department_id that queries must be filtered by.
    None for system_admin / super_admin / principal / governance / institution-wide manager, allowing them to scope via header or view all."""
    eff = _effective_role(request, current_user)
    is_cross_dept_admin = (
        eff in ("SYSTEM_ADMIN", "PRINCIPAL", "GOVERNANCE", "PLATFORMADMIN", "PLATFORM_ADMIN")
        or (eff == "ADMIN" and getattr(current_user, "admin_level", None) == AdminLevel.super_admin)
        or (eff == "MANAGER" and current_user.department_id is None)
    )
    if is_cross_dept_admin:
        if isinstance(x_department_id, (str, int)):
            try:
                return int(x_department_id)
            except (ValueError, TypeError):
                pass
        return None
    req_dept = getattr(getattr(request, "state", None), "active_department_id", None) if request is not None else None
    resolved = req_dept if isinstance(req_dept, int) and not isinstance(req_dept, bool) else current_user.department_id
    if resolved is None and eff in ("ADMIN", "HOD"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Department context is required for scoped ADMIN/HOD access.",
        )
    return resolved
