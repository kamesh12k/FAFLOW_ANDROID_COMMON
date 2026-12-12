from contextvars import ContextVar
from typing import Any, Optional
import uuid

from fastapi import Request
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import Session, declarative_base, sessionmaker

from sqlalchemy.ext.compiler import compiles
from sqlalchemy.dialects.postgresql import JSONB, UUID, ARRAY

@compiles(JSONB, "sqlite")
def _compile_jsonb_sqlite(type_, compiler, **kw):
    return "JSON"

@compiles(UUID, "sqlite")
def _compile_uuid_sqlite(type_, compiler, **kw):
    return "VARCHAR(36)"

@compiles(ARRAY, "sqlite")
def _compile_array_sqlite(type_, compiler, **kw):
    return "JSON"

from app.config import settings


DEFAULT_TENANT_UUID = uuid.UUID("00000000-0000-4000-8000-000000000001")
DEFAULT_TENANT_STR = str(DEFAULT_TENANT_UUID)

_current_tenant_id: ContextVar[uuid.UUID] = ContextVar(
    "governence_tenant_id", default=DEFAULT_TENANT_UUID
)
_current_active_role: ContextVar[str] = ContextVar(
    "governence_active_role", default=""
)
_current_active_dept_id: ContextVar[str] = ContextVar(
    "governence_active_department_id", default=""
)
_request_rls_state: ContextVar[Optional[dict[str, Any]]] = ContextVar(
    "governence_rls_state", default=None
)


def init_request_rls_state():
    """Initialize a request-scoped mutable RLS box in the async middleware Context."""
    return _request_rls_state.set(
        {
            "tenant_id": DEFAULT_TENANT_UUID,
            "active_role": "",
            "department_id": "",
        }
    )


def reset_request_rls_state(token) -> None:
    try:
        _request_rls_state.reset(token)
    except ValueError:
        _request_rls_state.set(None)


def _safe_reset(var: ContextVar, token, fallback: Any) -> None:
    try:
        var.reset(token)
    except ValueError:
        var.set(fallback)


def get_current_tenant_uuid() -> uuid.UUID:
    """Return the active request/context tenant UUID (defaults to DEFAULT_TENANT_UUID)."""
    box = _request_rls_state.get()
    if box is not None and isinstance(box.get("tenant_id"), uuid.UUID):
        return box["tenant_id"]
    return _current_tenant_id.get()


def get_current_active_role() -> str:
    """Return the active request's switched role (UPPERCASE) from _request_rls_state, or '' outside HTTP requests."""
    box = _request_rls_state.get()
    if box is not None:
        raw = box.get("active_role")
        if isinstance(raw, str) and raw.strip():
            return raw.strip().upper()
    return ""


def get_current_active_department_id() -> Optional[int]:
    """Return the active request's scoped department_id from _request_rls_state, or None if unset."""
    box = _request_rls_state.get()
    if box is not None:
        raw = box.get("department_id")
        if isinstance(raw, int) and not isinstance(raw, bool):
            return raw
        if isinstance(raw, str) and raw.strip():
            try:
                return int(raw.strip())
            except ValueError:
                return None
    return None


def _coerce_tenant_uuid(tenant_id: Any) -> tuple[uuid.UUID, str]:
    if tenant_id is None:
        return DEFAULT_TENANT_UUID, DEFAULT_TENANT_STR
    if isinstance(tenant_id, uuid.UUID):
        return tenant_id, str(tenant_id)
    raw = str(tenant_id).strip()
    if not raw or raw.lower() == "default":
        return DEFAULT_TENANT_UUID, DEFAULT_TENANT_STR
    parsed = uuid.UUID(raw)
    return parsed, str(parsed)


if settings.DATABASE_URL.startswith("sqlite"):
    engine = create_engine(
        settings.DATABASE_URL,
        connect_args={"check_same_thread": False},
    )
else:
    engine = create_engine(
        settings.DATABASE_URL,
        pool_size=settings.DB_POOL_SIZE,
        max_overflow=settings.DB_MAX_OVERFLOW,
        pool_pre_ping=True,    # verify connections are alive before use
        pool_recycle=settings.DB_POOL_RECYCLE,      # recycle connections after 5 minutes (before PG idle timeout)
        pool_timeout=settings.DB_POOL_TIMEOUT,       # fail fast after 30s instead of hanging indefinitely
    )


SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


@event.listens_for(SessionLocal, "after_begin")
def _apply_rls_gucs_on_begin(session: Session, transaction, connection) -> None:
    """Re-inject transaction-local PostgreSQL RLS GUCs on every transaction start.

    Because `set_config(..., true)` is transaction-local (`is_local=true`),
    mid-request `db.commit()` followed by `db.refresh()` or additional queries
    starts a fresh transaction; this listener keeps GUCs intact without leaking
    across pooled connections.
    """
    if connection.dialect.name != "postgresql":
        return
    box = _request_rls_state.get()
    tid = session.info.get("rls_tenant_id") or str(get_current_tenant_uuid())
    role = session.info.get("rls_active_role")
    if role is None:
        role = box["active_role"] if box is not None else _current_active_role.get()
    dept_id = session.info.get("rls_active_department_id")
    if dept_id is None:
        dept_id = box["department_id"] if box is not None else _current_active_dept_id.get()

    connection.execute(
        text(
            "SELECT "
            "set_config('governence.tenant_id', :tid, true), "
            "set_config('governence.active_role', :role, true), "
            "set_config('governence.active_department_id', :dept_id, true)"
        ),
        {
            "tid": str(tid),
            "role": str(role or "").strip().upper(),
            "dept_id": "" if dept_id is None else str(dept_id).strip(),
        },
    )


def set_rls_context(
    db: Session,
    tenant_id: uuid.UUID | str | None = None,
    active_role: Optional[str] = None,
    department_id: Optional[int | str] = None,
) -> None:
    """Set ContextVars, session.info, and PostgreSQL transaction-local RLS GUCs."""
    tid_uuid, tid_str = _coerce_tenant_uuid(tenant_id)
    role_str = (active_role or "").strip().upper()
    dept_str = "" if department_id is None else str(department_id).strip()

    _current_tenant_id.set(tid_uuid)
    _current_active_role.set(role_str)
    _current_active_dept_id.set(dept_str)

    box = _request_rls_state.get()
    if box is not None:
        box["tenant_id"] = tid_uuid
        box["active_role"] = role_str
        box["department_id"] = dept_str

    db.info["rls_tenant_id"] = tid_str
    db.info["rls_active_role"] = role_str
    db.info["rls_active_department_id"] = dept_str

    bind = db.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        db.execute(
            text(
                "SELECT "
                "set_config('governence.tenant_id', :tid, true), "
                "set_config('governence.active_role', :role, true), "
                "set_config('governence.active_department_id', :dept_id, true)"
            ),
            {"tid": tid_str, "role": role_str, "dept_id": dept_str},
        )


def _extract_rls_context_from_request(
    request: Optional[Request],
) -> tuple[uuid.UUID, str, str]:
    tid_uuid = DEFAULT_TENANT_UUID
    role_str = ""
    dept_str = ""

    if request is None:
        return tid_uuid, role_str, dept_str

    state = getattr(request, "state", None)
    raw_tid = getattr(state, "tenant_id", None) if state is not None else None
    if raw_tid is not None:
        try:
            tid_uuid, _ = _coerce_tenant_uuid(raw_tid)
        except ValueError:
            tid_uuid = DEFAULT_TENANT_UUID

    if state is not None:
        raw_role = getattr(state, "active_role", None)
        if raw_role:
            role_str = str(raw_role).strip().upper()
        raw_dept = getattr(state, "active_department_id", None)
        if raw_dept is None:
            raw_dept = getattr(state, "department_id", None)
        if raw_dept is not None:
            dept_str = str(raw_dept).strip()

    return tid_uuid, role_str, dept_str


def get_db(request: Request = None):
    tid_uuid, role_str, dept_str = _extract_rls_context_from_request(request)
    t_tok = _current_tenant_id.set(tid_uuid)
    r_tok = _current_active_role.set(role_str)
    d_tok = _current_active_dept_id.set(dept_str)

    db = SessionLocal()
    try:
        set_rls_context(db, tid_uuid, active_role=role_str, department_id=dept_str)
        yield db
    finally:
        try:
            db.close()
        finally:
            _safe_reset(_current_tenant_id, t_tok, DEFAULT_TENANT_UUID)
            _safe_reset(_current_active_role, r_tok, "")
            _safe_reset(_current_active_dept_id, d_tok, "")
