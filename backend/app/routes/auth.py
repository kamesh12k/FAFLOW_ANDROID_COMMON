from typing import Optional
from fastapi import APIRouter, Body, Depends, Request, Response
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from slowapi import Limiter
from slowapi.util import get_remote_address

from app.config import settings
from app.core.dependencies import bearer_scheme, get_current_user, require_credentials_set
from app.core.security import get_permissions_for_role, get_user_assigned_roles, normalize_role
from app.database import DEFAULT_TENANT_STR, get_db
from app.models.user import User
from app.schemas.user import (
    AuthMeOut,
    RefreshTokenRequest,
    SwitchRoleRequest,
    Token,
    UserLogin,
    UserRegister,
)
from app.services import auth_service

limiter = Limiter(key_func=get_remote_address)
router = APIRouter(prefix="/auth", tags=["Auth"])


def _cookie_security_flags(request: Request) -> tuple[bool, str]:
    is_secure = bool(
        settings.COOKIE_SECURE
        or settings.is_non_dev_env
        or (request.url.scheme == "https")
    )
    samesite = (settings.COOKIE_SAMESITE or "strict").strip().lower()
    if samesite not in ("strict", "lax", "none"):
        samesite = "strict"
    return is_secure, samesite


def _set_auth_cookies(
    response: Response,
    request: Request,
    access_token: str,
    refresh_token: Optional[str] = None,
) -> None:
    is_secure, samesite = _cookie_security_flags(request)
    access_max_age = min(settings.ACCESS_TOKEN_EXPIRE_MINUTES, 15) * 60
    refresh_max_age = settings.REFRESH_TOKEN_EXPIRE_MINUTES * 60

    response.set_cookie(
        key=settings.ACCESS_COOKIE_NAME,
        value=access_token,
        httponly=True,
        secure=is_secure,
        samesite=samesite,
        max_age=access_max_age,
        path="/",
    )
    if refresh_token:
        response.set_cookie(
            key=settings.REFRESH_COOKIE_NAME,
            value=refresh_token,
            httponly=True,
            secure=is_secure,
            samesite=samesite,
            max_age=refresh_max_age,
            path="/",
        )


def _clear_auth_cookies(response: Response, request: Request) -> None:
    is_secure, samesite = _cookie_security_flags(request)
    response.delete_cookie(
        key=settings.ACCESS_COOKIE_NAME,
        path="/",
        httponly=True,
        secure=is_secure,
        samesite=samesite,
    )
    response.delete_cookie(
        key=settings.REFRESH_COOKIE_NAME,
        path="/",
        httponly=True,
        secure=is_secure,
        samesite=samesite,
    )


@router.post("/register", response_model=Token, status_code=201)
@limiter.limit("5/minute")
def register(request: Request, response: Response, data: UserRegister, db: Session = Depends(get_db)):
    user = auth_service.register_teacher(data, db)
    token_data = auth_service.login(user.email, data.password, db)
    _set_auth_cookies(response, request, token_data["access_token"], token_data.get("refresh_token"))
    return token_data


@router.post("/login", response_model=Token)
@limiter.limit("10/minute")
def login(request: Request, response: Response, data: UserLogin, db: Session = Depends(get_db)):
    token_data = auth_service.login(data.identifier, data.password, db)
    _set_auth_cookies(response, request, token_data["access_token"], token_data.get("refresh_token"))
    return token_data


@router.post("/refresh", response_model=Token)
def refresh(
    request: Request,
    response: Response,
    body: Optional[RefreshTokenRequest] = Body(default=None),
    db: Session = Depends(get_db),
):
    refresh_tok = request.cookies.get(settings.REFRESH_COOKIE_NAME) or (body.refresh_token if body else None) or ""
    token_data = auth_service.refresh_session(refresh_tok, db)
    _set_auth_cookies(response, request, token_data["access_token"], token_data.get("refresh_token"))
    return token_data


@router.post("/logout")
def logout(request: Request, response: Response):
    _clear_auth_cookies(response, request)
    return {"ok": True, "detail": "Logged out"}


@router.get("/me", response_model=AuthMeOut)
def get_me(
    request: Request,
    current_user: User = Depends(get_current_user),
):
    raw_role = current_user.role.value if hasattr(current_user.role, "value") else str(current_user.role)
    active_role = getattr(request.state, "active_role", None) or normalize_role(raw_role)
    roles = getattr(request.state, "roles", None) or get_user_assigned_roles(current_user)
    permissions = getattr(request.state, "permissions", None) or get_permissions_for_role(active_role)
    user_tid = getattr(current_user, "tenant_id", None)
    tenant_id = getattr(request.state, "tenant_id", None) or (str(user_tid) if user_tid else DEFAULT_TENANT_STR)
    dept_id = getattr(request.state, "active_department_id", getattr(current_user, "department_id", None))
    return {
        "user": current_user,
        "active_role": active_role,
        "roles": roles,
        "permissions": permissions,
        "tenant_id": tenant_id,
        "department_id": dept_id,
    }


@router.post("/switch-role", response_model=Token)
def switch_role(
    payload: SwitchRoleRequest,
    request: Request,
    response: Response,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    current_user: User = Depends(require_credentials_set),
    db: Session = Depends(get_db),
):
    current_token = (
        credentials.credentials
        if (credentials and credentials.credentials)
        else request.cookies.get(settings.ACCESS_COOKIE_NAME)
    )
    token_data = auth_service.switch_role(
        current_user,
        payload,
        db,
        current_token=current_token,
        current_active_role=getattr(request.state, "active_role", None),
        current_roles=getattr(request.state, "roles", None),
        tenant_id=getattr(request.state, "tenant_id", None),
    )
    _set_auth_cookies(response, request, token_data["access_token"], token_data.get("refresh_token"))
    return token_data

