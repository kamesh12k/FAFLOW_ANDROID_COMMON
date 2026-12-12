from datetime import date
from typing import Optional, List, Dict, Any
from fastapi import APIRouter, Depends, Query, status, HTTPException, Request
from sqlalchemy.orm import Session

from app.database import get_db
from app.core.dependencies import get_current_user, _effective_role
from app.models.user import User, Role, AdminLevel
from app.models.academic_intelligence import AcademicIntelligenceEvent, IntelligenceEventState
from app.services.academic_intelligence_service import AcademicIntelligenceService

router = APIRouter(prefix="/intelligence", tags=["Academic Intelligence"])


def require_hod_or_principal(
    current_user: User = Depends(get_current_user),
    request: Request = None,
) -> User:
    """Ensures caller has HOD, Manager, Principal, or Governance privileges."""
    if _effective_role(request, current_user) in ("PRINCIPAL", "SYSTEM_ADMIN", "GOVERNANCE", "ADMIN", "HOD", "MANAGER"):
        return current_user
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Academic intelligence access is restricted to Principal, Governance, and HODs."
    )


def resolve_department_scope(
    current_user: User,
    requested_dept_id: Optional[int],
    request: Request = None,
) -> Optional[int]:
    """Resolves department filter; restricts HODs/Admins/scoped Managers to their active/own department while allowing Principal, System Admin, Governance, and unscoped Manager campus-wide access."""
    eff = _effective_role(request, current_user)
    req_dept = getattr(getattr(request, "state", None), "active_department_id", None) if request is not None else None
    actor_dept = req_dept if isinstance(req_dept, int) and not isinstance(req_dept, bool) else current_user.department_id

    if eff in ("SYSTEM_ADMIN", "PRINCIPAL", "GOVERNANCE"):
        return requested_dept_id

    if eff == "MANAGER" and actor_dept is None and getattr(current_user, "role", None) == Role.manager:
        return requested_dept_id

    if eff in ("ADMIN", "HOD", "MANAGER", "DEAN"):
        if (
            eff == "ADMIN"
            and getattr(current_user, "role", None) == Role.admin
            and getattr(current_user, "admin_level", None) == AdminLevel.super_admin
            and actor_dept is None
        ):
            return requested_dept_id
        if actor_dept is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Department context is required for scoped administrative intelligence access.",
            )
        if requested_dept_id is not None and requested_dept_id != actor_dept:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Department administrators are restricted to their own department's intelligence.",
            )
        return actor_dept

    return requested_dept_id


@router.get("/live", status_code=status.HTTP_200_OK)
def get_live_campus_intelligence(
    request: Request,
    target_date: Optional[date] = Query(None, alias="date"),
    department_id: Optional[int] = Query(None),
    current_user: User = Depends(require_hod_or_principal),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Provides high-frequency live intelligence metrics (scheduled/conducted/captured/alerts)

    for Principal campus monitor and HOD department monitor.
    """
    t_date = target_date or date.today()
    dept_scope = resolve_department_scope(current_user, department_id, request)
    return AcademicIntelligenceService.get_live_summary(db, target_date=t_date, department_id=dept_scope)


@router.get("/events", status_code=status.HTTP_200_OK)
def get_intelligence_events(
    request: Request,
    target_date: Optional[date] = Query(None, alias="date"),
    department_id: Optional[int] = Query(None),
    event_type: Optional[str] = Query(None),
    severity: Optional[str] = Query(None),
    state: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(require_hod_or_principal),
    db: Session = Depends(get_db),
) -> List[Dict[str, Any]]:
    """Lists persistent active or historical academic intelligence events."""
    dept_scope = resolve_department_scope(current_user, department_id, request)
    return AcademicIntelligenceService.get_events(
        db=db,
        target_date=target_date,
        department_id=dept_scope,
        event_type=event_type,
        severity=severity,
        state=state,
        limit=limit,
        offset=offset,
    )


@router.get("/events/{id}", status_code=status.HTTP_200_OK)
def get_event_detail(
    id: int,
    request: Request,
    current_user: User = Depends(require_hod_or_principal),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Returns single intelligence event with contextual session metadata."""
    ev = db.query(AcademicIntelligenceEvent).filter(AcademicIntelligenceEvent.id == id).first()
    if not ev:
        raise HTTPException(status_code=404, detail="Intelligence event not found")

    resolve_department_scope(current_user, ev.department_id, request)

    dept_name = ev.department.name if ev.department else "General"
    cls_name = f"{ev.class_.name} {ev.class_.section or ''}".strip() if ev.class_ else ""
    teacher_name = ev.attendance_session.actual_teacher.name if (ev.attendance_session and ev.attendance_session.actual_teacher) else None

    return {
        "id": ev.id,
        "department_id": ev.department_id,
        "department_name": dept_name,
        "class_id": ev.class_id,
        "class_name": cls_name,
        "attendance_session_id": ev.attendance_session_id,
        "period_number": ev.period_number,
        "event_type": ev.event_type.value if hasattr(ev.event_type, "value") else str(ev.event_type),
        "severity": ev.severity.value if hasattr(ev.severity, "value") else str(ev.severity),
        "state": ev.state.value if hasattr(ev.state, "value") else str(ev.state),
        "title": ev.title,
        "detail": ev.detail,
        "attendance_percentage": ev.attendance_percentage,
        "absent_count": ev.absent_count,
        "total_count": ev.total_count,
        "relevant_date": ev.relevant_date.isoformat(),
        "teacher_name": teacher_name,
        "detected_at": ev.detected_at.isoformat() if ev.detected_at else None,
        "acknowledged_at": ev.acknowledged_at.isoformat() if ev.acknowledged_at else None,
        "resolved_at": ev.resolved_at.isoformat() if ev.resolved_at else None,
    }


@router.patch("/events/{id}/acknowledge", status_code=status.HTTP_200_OK)
def acknowledge_intelligence_event(
    id: int,
    current_user: User = Depends(require_hod_or_principal),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Allows Principal or HOD to mark an active alert as acknowledged."""
    ev = AcademicIntelligenceService.acknowledge_event(db, id, current_user)
    if not ev:
        raise HTTPException(status_code=404, detail="Intelligence event not found or access denied")

    return {
        "id": ev.id,
        "state": ev.state.value if hasattr(ev.state, "value") else str(ev.state),
        "acknowledged_at": ev.acknowledged_at.isoformat() if ev.acknowledged_at else None,
        "message": "Event acknowledged successfully"
    }
