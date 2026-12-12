from datetime import date
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status, Request
from sqlalchemy.orm import Session

from app.database import get_db
from app.core.dependencies import (
    get_current_user, require_teacher, require_admin,
    require_admin_or_principal, require_super_admin, get_tenant_department_id,
    _effective_role,
)
from app.models.user import User, Role, AdminLevel
from app.services.campus_duty_service import CampusDutyService
from app.schemas.campus_duty import (
    CampusAreaCreate, CampusAreaOut,
    DutyBreakPeriodCreate, DutyBreakPeriodUpdate, DutyBreakPeriodOut,
    CampusDutyCreate, CampusDutyUpdate, CampusDutyOut,
    DutyGenerateRequest, WingDutyGenerateRequest, ExamDutyGenerateRequest,
    DutyAutoAssignRequest, DutyManualAssignRequest,
    DutyOverrideRequest, DutyLockRequest, DutyReplaceRequest,
    DutyCandidateOut, DutyCandidatesResponse, DutyDashboardMetricsOut,
    DutyRulesOut, DutyRulesUpdate, DutyRulesImpactPreview,
    AutonomousDutyActivateRequest, AutonomousDutyActivateResponse,
    Next6DayOrdersResponse, AutonomousDutyToggleRequest,
    AutoReplaceRequest, AutoReplaceResponse,
    DutyBulkDeleteRequest, DutyBulkResetRequest
)
from app.services.system_setting_service import get_setting, set_setting

router = APIRouter(prefix="/campus-duties", tags=["Campus Duties"])


def _resolve_scoped_dept_id(
    request: Request | None,
    current_user: User,
    tenant_dept_id: Optional[int],
    requested_dept_id: Optional[int] = None,
    *,
    allow_global_for_cross_dept: bool = False,
) -> Optional[int]:
    eff = _effective_role(request, current_user)
    if eff in ("SYSTEM_ADMIN", "PRINCIPAL", "GOVERNANCE"):
        if allow_global_for_cross_dept:
            return None
        return requested_dept_id if requested_dept_id is not None else tenant_dept_id
    if (
        eff == "ADMIN"
        and getattr(current_user, "role", None) == Role.admin
        and getattr(current_user, "admin_level", None) == AdminLevel.super_admin
        and tenant_dept_id is None
    ):
        return requested_dept_id if requested_dept_id is not None else current_user.department_id
    if tenant_dept_id is not None:
        if requested_dept_id is not None and requested_dept_id != tenant_dept_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied: You cannot target another department.",
            )
        return tenant_dept_id
    if eff == "MANAGER" and getattr(current_user, "role", None) == Role.manager and current_user.department_id is None:
        return requested_dept_id
    if current_user.department_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Department context is required for this operation.",
        )
    if requested_dept_id is not None and requested_dept_id != current_user.department_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: You cannot target another department.",
        )
    return current_user.department_id


# ── Teacher Personal Endpoints ───────────────────────────────────────────────

@router.get("/my", response_model=List[CampusDutyOut])
def get_my_duties(
    target_date: Optional[date] = Query(None),
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db)
):
    """Returns duties assigned to the authenticated faculty member."""
    duties = CampusDutyService.list_duties(db, target_date=target_date, teacher_id=current_user.id)
    return [CampusDutyService.to_duty_out(d) for d in duties]


# ── Configuration & Metadata ─────────────────────────────────────────────────

@router.get("/areas", response_model=List[CampusAreaOut])
def list_areas(
    is_active_only: bool = Query(True),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    return CampusDutyService.list_areas(db, is_active_only=is_active_only)


@router.post("/areas", response_model=CampusAreaOut, status_code=status.HTTP_201_CREATED)
def create_area(
    data: CampusAreaCreate,
    current_user: User = Depends(require_admin_or_principal),
    db: Session = Depends(get_db)
):
    return CampusDutyService.create_area(db, data, user_id=current_user.id)


@router.get("/break-periods", response_model=List[DutyBreakPeriodOut])
def list_break_periods(
    is_active_only: bool = Query(True),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    return CampusDutyService.list_break_periods(db, is_active_only=is_active_only)


@router.post("/break-periods", response_model=DutyBreakPeriodOut, status_code=status.HTTP_201_CREATED)
def create_break_period(
    data: DutyBreakPeriodCreate,
    current_user: User = Depends(require_admin_or_principal),
    db: Session = Depends(get_db)
):
    return CampusDutyService.create_break_period(db, data, user_id=current_user.id)


@router.put("/break-periods/{bp_id}", response_model=DutyBreakPeriodOut)
def update_break_period(
    bp_id: int,
    data: DutyBreakPeriodUpdate,
    current_user: User = Depends(require_admin_or_principal),
    db: Session = Depends(get_db)
):
    """Update a break period configuration (time, required teachers, day orders, etc.)."""
    return CampusDutyService.update_break_period(db, bp_id, data, user_id=current_user.id)


@router.delete("/break-periods/{bp_id}", response_model=DutyBreakPeriodOut)
def delete_break_period(
    bp_id: int,
    current_user: User = Depends(require_admin_or_principal),
    db: Session = Depends(get_db)
):
    """Soft-delete a break period (sets is_active=False)."""
    return CampusDutyService.delete_break_period(db, bp_id, user_id=current_user.id)


@router.post("/reset-break-periods", response_model=List[DutyBreakPeriodOut])
def reset_break_periods(
    current_user: User = Depends(require_admin_or_principal),
    db: Session = Depends(get_db)
):
    """Reset all break periods to factory defaults (Morning Interval, Lunch, Afternoon, Dispersal)."""
    return CampusDutyService.reset_break_periods(db, user_id=current_user.id)


@router.post("/auto-replace-absent", response_model=AutoReplaceResponse)
def auto_replace_absent(
    data: AutoReplaceRequest,
    current_user: User = Depends(require_admin_or_principal),
    db: Session = Depends(get_db)
):
    """
    Manually trigger the absent-teacher sweep for a given date.
    Checks each assigned teacher's attendance; if not checked-in by 9 AM
    or 10 minutes before the break, auto-replaces them with the next eligible candidate.
    Also called internally by the APScheduler.
    """
    result = CampusDutyService.auto_replace_absent_teachers(
        db,
        target_date=data.target_date,
        user_id=current_user.id
    )
    return result


@router.get("/rules", response_model=DutyRulesOut)
def get_duty_rules(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    tenant_dept_id: Optional[int] = Depends(get_tenant_department_id)
):
    dept_id = tenant_dept_id if tenant_dept_id is not None else current_user.department_id
    return CampusDutyService.get_rules(db, department_id=dept_id)


@router.put("/rules")
def update_duty_rules(
    data: DutyRulesUpdate,
    current_user: User = Depends(require_admin_or_principal),
    db: Session = Depends(get_db),
    tenant_dept_id: Optional[int] = Depends(get_tenant_department_id)
):
    dept_id = tenant_dept_id if tenant_dept_id is not None else current_user.department_id
    rules, previews = CampusDutyService.update_rules(db, data, user_id=current_user.id, department_id=dept_id)
    return {
        "rules": rules,
        "impact_preview": previews
    }


# ── Dashboard & Duty Queries ─────────────────────────────────────────────────

@router.get("/metrics", response_model=DutyDashboardMetricsOut)
def get_dashboard_metrics(
    request: Request,
    target_date: Optional[date] = Query(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    tenant_dept_id: Optional[int] = Depends(get_tenant_department_id)
):
    t_date = target_date or date.today()
    dept_id = _resolve_scoped_dept_id(
        request, current_user, tenant_dept_id, allow_global_for_cross_dept=True
    )
    return CampusDutyService.get_dashboard_metrics(db, target_date=t_date, department_id=dept_id)


@router.get("", response_model=List[CampusDutyOut])
def list_duties(
    request: Request,
    target_date: Optional[date] = Query(None),
    date_from: Optional[date] = Query(None),
    date_to: Optional[date] = Query(None),
    day_order: Optional[int] = Query(None),
    duty_type: Optional[str] = Query(None),
    block_id: Optional[int] = Query(None),
    limit: Optional[int] = Query(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    tenant_dept_id: Optional[int] = Depends(get_tenant_department_id)
):
    dept_id = _resolve_scoped_dept_id(
        request, current_user, tenant_dept_id, allow_global_for_cross_dept=True
    )
    duties = CampusDutyService.list_duties(
        db,
        target_date=target_date,
        date_from=date_from,
        date_to=date_to,
        day_order=day_order,
        duty_type=duty_type,
        department_id=dept_id,
        block_id=block_id
    )
    if limit:
        duties = duties[:limit]
    return [CampusDutyService.to_duty_out(d) for d in duties]


@router.post("", response_model=CampusDutyOut, status_code=status.HTTP_201_CREATED)
def create_duty(
    data: CampusDutyCreate,
    request: Request,
    current_user: User = Depends(require_admin_or_principal),
    db: Session = Depends(get_db),
    tenant_dept_id: Optional[int] = Depends(get_tenant_department_id)
):
    data.department_id = _resolve_scoped_dept_id(
        request, current_user, tenant_dept_id, data.department_id
    )

    duty = CampusDutyService.create_duty(db, data, user_id=current_user.id)
    return CampusDutyService.to_duty_out(duty)


@router.post("/generate-discipline", response_model=List[CampusDutyOut])
def generate_discipline_duties(
    data: DutyGenerateRequest,
    request: Request,
    current_user: User = Depends(require_admin_or_principal),
    db: Session = Depends(get_db),
    tenant_dept_id: Optional[int] = Depends(get_tenant_department_id)
):
    dept_id = _resolve_scoped_dept_id(
        request, current_user, tenant_dept_id, data.department_id
    )
    duties = CampusDutyService.generate_discipline_duties(
        db,
        target_date=data.target_date,
        department_id=dept_id,
        user_id=current_user.id,
        block_id=data.block_id,
        required_teachers=data.required_teachers,
        auto_assign=getattr(data, "auto_assign", False)
    )
    return [CampusDutyService.to_duty_out(d) for d in duties]


@router.post("/generate-wing-duties", response_model=List[CampusDutyOut])
def generate_wing_duties(
    data: WingDutyGenerateRequest,
    request: Request,
    current_user: User = Depends(require_admin_or_principal),
    db: Session = Depends(get_db),
    tenant_dept_id: Optional[int] = Depends(get_tenant_department_id)
):
    """Automatically generates Wing Duties for floors across campus blocks."""
    dept_id = _resolve_scoped_dept_id(
        request, current_user, tenant_dept_id, data.department_id
    )
    duties = CampusDutyService.generate_wing_duties(
        db,
        target_date=data.target_date,
        start_time=data.start_time,
        end_time=data.end_time,
        block_ids=data.block_ids,
        department_id=dept_id,
        required_teachers_per_wing=data.required_teachers_per_wing,
        user_id=current_user.id
    )
    return [CampusDutyService.to_duty_out(d) for d in duties]


@router.post("/generate-exam-duties", response_model=List[CampusDutyOut])
def generate_exam_duties(
    data: ExamDutyGenerateRequest,
    request: Request,
    current_user: User = Depends(require_admin_or_principal),
    db: Session = Depends(get_db),
    tenant_dept_id: Optional[int] = Depends(get_tenant_department_id)
):
    """Automatically generates Exam Duties for exam-eligible classrooms doubling as exam halls."""
    dept_id = _resolve_scoped_dept_id(
        request, current_user, tenant_dept_id, data.department_id
    )
    duties = CampusDutyService.generate_exam_duties(
        db,
        target_date=data.target_date,
        start_time=data.start_time,
        end_time=data.end_time,
        title=data.title,
        block_ids=data.block_ids,
        floor_ids=data.floor_ids,
        department_id=dept_id,
        user_id=current_user.id
    )
    return [CampusDutyService.to_duty_out(d) for d in duties]


# ── Autonomous Scheduling & Horizon Endpoints ───────────────────────────────

@router.get("/next-6-day-orders", response_model=Next6DayOrdersResponse)
def get_next_6_day_orders(
    start_date: Optional[date] = Query(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Returns the next 6 working day orders with coverage stats and current autonomous toggle status.
    """
    enabled_val = get_setting(db, "autonomous_duty_schedule_enabled", default="false")
    is_enabled = (enabled_val or "").strip().lower() in ("true", "1", "yes")
    base_date = start_date or date.today()
    day_orders = CampusDutyService.get_next_6_day_orders(db, start_date=base_date, num_day_orders=6)
    return {
        "autonomous_enabled": is_enabled,
        "start_date": str(base_date),
        "day_orders": day_orders
    }


@router.post("/autonomous-activate", response_model=AutonomousDutyActivateResponse)
def autonomous_activate_duties(
    data: AutonomousDutyActivateRequest,
    current_user: User = Depends(require_admin_or_principal),
    db: Session = Depends(get_db)
):
    """
    Autonomous one-click activation:
    Principal/Admin clicks 'Turn ON Discipline/Wing Duty' -> system automatically
    generates a complete duty schedule for the next 6 day-orders and auto-assigns
    available faculty without timetable conflicts or manual input.
    """
    # Support both start_date and legacy target_date
    start = data.start_date or data.target_date
    return CampusDutyService.autonomous_activate_duties(
        db,
        target_date=start,
        activate_discipline=data.activate_discipline,
        activate_wing=data.activate_wing,
        num_day_orders=data.num_day_orders,
        user_id=current_user.id
    )


@router.post("/autonomous-toggle")
def toggle_autonomous_duty_schedule(
    data: AutonomousDutyToggleRequest,
    current_user: User = Depends(require_admin_or_principal),
    db: Session = Depends(get_db)
):
    """
    Toggles the autonomous 6-day duty schedule mode for the institution.
    When enabled, automatically generates duties and assigns staff for the next 6 day orders.
    """
    if data.enabled:
        set_setting(db, "autonomous_duty_schedule_enabled", "true")
        start = data.start_date or date.today()
        activation_result = CampusDutyService.autonomous_activate_duties(
            db,
            target_date=start,
            activate_discipline=data.activate_discipline,
            activate_wing=data.activate_wing,
            num_day_orders=data.num_day_orders,
            user_id=current_user.id
        )
        day_orders = CampusDutyService.get_next_6_day_orders(db, start_date=start, num_day_orders=data.num_day_orders)
        db.commit()
        return {
            "success": True,
            "enabled": True,
            "message": activation_result.get("message", "Autonomous 6-day duty schedule generated and activated successfully."),
            "activation": activation_result,
            "day_orders": day_orders
        }
    else:
        set_setting(db, "autonomous_duty_schedule_enabled", "false")
        db.commit()
        return {
            "success": True,
            "enabled": False,
            "message": "Autonomous 6-day duty schedule has been turned off."
        }


@router.post("/auto-assign-all")
def auto_assign_all_for_date(
    data: DutyAutoAssignRequest,
    request: Request,
    current_user: User = Depends(require_admin_or_principal),
    db: Session = Depends(get_db),
    tenant_dept_id: Optional[int] = Depends(get_tenant_department_id)
):
    target_date = data.target_date or date.today()
    dept_id = _resolve_scoped_dept_id(
        request, current_user, tenant_dept_id, data.department_id
    )
    return CampusDutyService.auto_assign_all_for_date(db, target_date=target_date, department_id=dept_id, user_id=current_user.id)


@router.get("/{duty_id}", response_model=CampusDutyOut)
def get_duty_detail(
    duty_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    duty = CampusDutyService.get_duty(db, duty_id)
    return CampusDutyService.to_duty_out(duty)


# ── Assignment & Operational Actions ─────────────────────────────────────────

@router.get("/{duty_id}/candidates", response_model=DutyCandidatesResponse)
def get_candidates(
    duty_id: int,
    require_checked_in: bool = Query(False, description="Whether candidate must have checked in today"),
    current_user: User = Depends(require_admin_or_principal),
    db: Session = Depends(get_db)
):
    """Returns ranked eligible faculty candidates with explainable score justifications."""
    return CampusDutyService.evaluate_candidates(db, duty_id, require_checked_in=require_checked_in)


@router.post("/{duty_id}/auto-assign", response_model=CampusDutyOut)
def auto_assign_duty(
    duty_id: int,
    current_user: User = Depends(require_admin_or_principal),
    db: Session = Depends(get_db)
):
    duty = CampusDutyService.auto_assign_duty(db, duty_id, user_id=current_user.id)
    return CampusDutyService.to_duty_out(duty)


@router.post("/{duty_id}/assign")
def manual_assign_teacher(
    duty_id: int,
    data: DutyManualAssignRequest,
    current_user: User = Depends(require_admin_or_principal),
    db: Session = Depends(get_db)
):
    assignment = CampusDutyService.manual_assign(db, duty_id, teacher_id=data.teacher_id, user_id=current_user.id, role=data.role)
    duty = CampusDutyService.get_duty(db, duty_id)
    return CampusDutyService.to_duty_out(duty)


@router.post("/assignments/{assignment_id}/override")
def override_duty_assignment(
    assignment_id: int,
    data: DutyOverrideRequest,
    current_user: User = Depends(require_admin_or_principal),
    db: Session = Depends(get_db)
):
    assignment = CampusDutyService.override_assignment(db, assignment_id, new_teacher_id=data.new_teacher_id, user_id=current_user.id, reason=data.reason)
    duty = CampusDutyService.get_duty(db, assignment.duty_id)
    return CampusDutyService.to_duty_out(duty)


@router.post("/{duty_id}/lock", response_model=CampusDutyOut)
def set_duty_lock(
    duty_id: int,
    data: DutyLockRequest,
    current_user: User = Depends(require_admin_or_principal),
    db: Session = Depends(get_db)
):
    duty = CampusDutyService.set_lock_duty(db, duty_id, lock=data.lock, user_id=current_user.id, reason=data.reason)
    return CampusDutyService.to_duty_out(duty)


@router.post("/assignments/{assignment_id}/replace")
def replace_duty_teacher(
    assignment_id: int,
    data: DutyReplaceRequest,
    current_user: User = Depends(require_admin_or_principal),
    db: Session = Depends(get_db)
):
    replacement = CampusDutyService.replace_unavailable_teacher(db, assignment_id, user_id=current_user.id, reason=data.reason)
    duty = CampusDutyService.get_duty(db, replacement.duty_id)
    return CampusDutyService.to_duty_out(duty)


@router.post("/{duty_id}/reset", response_model=CampusDutyOut)
def reset_duty(
    duty_id: int,
    current_user: User = Depends(require_admin_or_principal),
    db: Session = Depends(get_db)
):
    """Resets duty assignments back to 0 and unlocks the duty."""
    duty = CampusDutyService.reset_duty(db, duty_id, user_id=current_user.id)
    return CampusDutyService.to_duty_out(duty)


@router.post("/{duty_id}/toggle-active", response_model=CampusDutyOut)
def toggle_duty_active(
    duty_id: int,
    current_user: User = Depends(require_admin_or_principal),
    db: Session = Depends(get_db)
):
    """Toggles duty status between PUBLISHED (active) and CANCELLED (deactivated)."""
    duty = CampusDutyService.toggle_duty_active(db, duty_id, user_id=current_user.id)
    return CampusDutyService.to_duty_out(duty)


@router.delete("/{duty_id}")
def delete_duty(
    duty_id: int,
    current_user: User = Depends(require_admin_or_principal),
    db: Session = Depends(get_db)
):
    """Permanently deletes a campus duty and its assignments."""
    return CampusDutyService.delete_duty(db, duty_id, user_id=current_user.id)


@router.post("/bulk-delete")
def bulk_delete_duties(
    data: DutyBulkDeleteRequest,
    request: Request,
    current_user: User = Depends(require_admin_or_principal),
    db: Session = Depends(get_db),
    tenant_dept_id: Optional[int] = Depends(get_tenant_department_id)
):
    """Bulk deletes duties by list of IDs or by target_date/filter."""
    dept_id = _resolve_scoped_dept_id(
        request, current_user, tenant_dept_id, data.department_id, allow_global_for_cross_dept=True
    )
    return CampusDutyService.bulk_delete_duties(
        db,
        target_date=data.target_date,
        duty_ids=data.duty_ids,
        duty_type=data.duty_type,
        department_id=dept_id,
        user_id=current_user.id
    )


@router.post("/bulk-reset")
def bulk_reset_duties(
    data: DutyBulkResetRequest,
    request: Request,
    current_user: User = Depends(require_admin_or_principal),
    db: Session = Depends(get_db),
    tenant_dept_id: Optional[int] = Depends(get_tenant_department_id)
):
    """Bulk resets assignments for duties by list of IDs or by target_date/filter."""
    dept_id = _resolve_scoped_dept_id(
        request, current_user, tenant_dept_id, data.department_id, allow_global_for_cross_dept=True
    )
    return CampusDutyService.bulk_reset_duties(
        db,
        target_date=data.target_date,
        duty_ids=data.duty_ids,
        duty_type=data.duty_type,
        department_id=dept_id,
        user_id=current_user.id
    )


# ── Client Contract Compatibility Aliases ─────────────────────────────────────

@router.post("/{duty_id}/assignments/{assignment_id}/lock", response_model=CampusDutyOut,
             summary="Lock a duty assignment",
             description="Locks a specific assignment within a duty. Requires admin or principal role.")
def lock_duty_assignment_alias(
    duty_id: int,
    assignment_id: int,
    data: Optional[DutyLockRequest] = None,
    current_user: User = Depends(require_admin_or_principal),
    db: Session = Depends(get_db)
):
    reason = data.reason if data else None
    duty = CampusDutyService.set_lock_duty(db, duty_id, lock=True, user_id=current_user.id, reason=reason)
    return CampusDutyService.to_duty_out(duty)


@router.post("/{duty_id}/assignments/{assignment_id}/unlock", response_model=CampusDutyOut,
             summary="Unlock a duty assignment",
             description="Unlocks a specific assignment within a duty. Requires admin or principal role.")
def unlock_duty_assignment_alias(
    duty_id: int,
    assignment_id: int,
    data: Optional[DutyLockRequest] = None,
    current_user: User = Depends(require_admin_or_principal),
    db: Session = Depends(get_db)
):
    reason = data.reason if data else None
    duty = CampusDutyService.set_lock_duty(db, duty_id, lock=False, user_id=current_user.id, reason=reason)
    return CampusDutyService.to_duty_out(duty)


@router.post("/{duty_id}/assignments/{assignment_id}/override", response_model=CampusDutyOut,
             summary="Override a duty assignment",
             description="Replaces the assigned teacher for a specific assignment. Requires admin or principal role.")
def override_duty_assignment_alias(
    duty_id: int,
    assignment_id: int,
    data: DutyOverrideRequest,
    current_user: User = Depends(require_admin_or_principal),
    db: Session = Depends(get_db)
):
    assignment = CampusDutyService.override_assignment(db, assignment_id, new_teacher_id=data.new_teacher_id, user_id=current_user.id, reason=data.reason)
    duty = CampusDutyService.get_duty(db, assignment.duty_id)
    return CampusDutyService.to_duty_out(duty)


@router.post("/{duty_id}/assignments/{assignment_id}/replace", response_model=CampusDutyOut,
             summary="Replace unavailable teacher in assignment",
             description="Replaces a teacher who is unavailable. Requires admin or principal role.")
def replace_duty_assignment_alias(
    duty_id: int,
    assignment_id: int,
    data: DutyReplaceRequest,
    current_user: User = Depends(require_admin_or_principal),
    db: Session = Depends(get_db)
):
    replacement = CampusDutyService.replace_unavailable_teacher(db, assignment_id, user_id=current_user.id, reason=data.reason)
    duty = CampusDutyService.get_duty(db, replacement.duty_id)
    return CampusDutyService.to_duty_out(duty)


@router.post("/{duty_id}/assignments", response_model=CampusDutyOut,
             summary="Manually assign teacher to duty",
             description="Manually assigns a specific teacher to a duty slot. Requires admin or principal role.")
def manual_assign_teacher_alias(
    duty_id: int,
    data: DutyManualAssignRequest,
    current_user: User = Depends(require_admin_or_principal),
    db: Session = Depends(get_db)
):
    assignment = CampusDutyService.manual_assign(db, duty_id, teacher_id=data.teacher_id, user_id=current_user.id, role=data.role)
    duty = CampusDutyService.get_duty(db, duty_id)
    return CampusDutyService.to_duty_out(duty)


@router.post("/generate-today-discipline", response_model=List[CampusDutyOut], include_in_schema=False)
def generate_today_discipline_alias(
    request: Request,
    data: Optional[DutyGenerateRequest] = None,
    target_date: Optional[date] = Query(None),
    department_id: Optional[int] = Query(None),
    current_user: User = Depends(require_admin_or_principal),
    db: Session = Depends(get_db),
    tenant_dept_id: Optional[int] = Depends(get_tenant_department_id)
):
    t_date = (data.target_date if data and data.target_date else target_date) or date.today()
    req_dept = data.department_id if data and data.department_id else department_id
    dept_id = _resolve_scoped_dept_id(
        request, current_user, tenant_dept_id, req_dept
    )
    duties = CampusDutyService.generate_discipline_duties(
        db, target_date=t_date, department_id=dept_id, user_id=current_user.id
    )
    return [CampusDutyService.to_duty_out(d) for d in duties]


@router.get("/metrics/summary", response_model=DutyDashboardMetricsOut, include_in_schema=False)
def get_dashboard_metrics_summary_alias(
    request: Request,
    target_date: Optional[date] = Query(None),
    date_param: Optional[date] = Query(None, alias="date"),
    department_id: Optional[int] = Query(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    tenant_dept_id: Optional[int] = Depends(get_tenant_department_id)
):
    t_date = target_date or date_param or date.today()
    dept_id = _resolve_scoped_dept_id(
        request, current_user, tenant_dept_id, department_id, allow_global_for_cross_dept=True
    )
    return CampusDutyService.get_dashboard_metrics(db, target_date=t_date, department_id=dept_id)
