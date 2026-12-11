import io
import csv
import json
import uuid
from typing import List, Optional
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, Query, Response, status, Request
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from sqlalchemy import desc, func

from app.config import settings
from app.database import DEFAULT_TENANT_STR, get_db, set_rls_context
from app.core.dependencies import (
    require_system_admin_or_hod,
    is_system_admin,
    is_hod,
    bearer_scheme,
    _CROSS_DEPT_ROLES,
    _CROSS_TENANT_ROLES,
    _resolve_authenticated_user,
)
from app.core.security import decode_token, normalize_role
from app.models.user import User, AdminLevel
from app.models.data_import import (
    ImportBatch, ImportBatchRow, ImportSavedMapping, ImportBatchStatus, ImportRowStatus, ImportMode
)
from app.schemas.data_import import (
    ModuleDefinitionOut, ImportInspectOut, ImportValidateResponse,
    ImportRowValidationOut, ImportRowError, ImportRowWarning,
    ImportBatchOut, ImportBatchDetailOut, ImportBatchRowOut,
    RollbackEligibilityOut, SavedMappingOut, SavedMappingCreate,
    ImportDashboardStatsOut
)
from app.services.import_engine.module_registry import (
    get_all_modules, get_module, suggest_mapping, get_topological_import_order
)
from app.services.import_engine.file_parser import ImportFileParser
from app.services.import_engine.validator import ImportValidator
from app.services.import_engine.executor import ImportExecutor
from app.services.import_engine.template_generator import ImportTemplateGenerator
from app.services.import_engine.rollback_service import ImportRollbackService

router = APIRouter(prefix="/data-import", tags=["Data Import"])

# Institutional root infrastructure modules restricted exclusively to System Administrators
INSTITUTIONAL_ROOT_MODULES = {
    "departments",
    "academic_years",
    "semesters",
    "campus_blocks",
}


def get_import_download_user(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Authenticates download requests via Authorization Bearer header, HttpOnly access cookie,
    or legacy ?token= query parameter. Enforces strict System Admin or HOD RBAC permissions."""
    token = None
    if credentials and credentials.credentials:
        token = credentials.credentials
    elif request.cookies.get(settings.ACCESS_COOKIE_NAME):
        token = request.cookies.get(settings.ACCESS_COOKIE_NAME)
    elif "token" in request.query_params and request.query_params["token"]:
        token = request.query_params["token"]

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        payload = decode_token(token)
    except Exception:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")

    if not payload or not payload.get("sub"):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")

    user, claim_tid_str, _ = _resolve_authenticated_user(db, payload)
    if user.must_change_credentials:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="MUST_CHANGE_CREDENTIALS")

    raw_user_role = user.role.value if hasattr(user.role, "value") else str(user.role)
    active_role = normalize_role(payload.get("active_role") or payload.get("role") or raw_user_role)

    user_tid = getattr(user, "tenant_id", None)
    user_tid_str = str(user_tid) if isinstance(user_tid, (uuid.UUID, str)) and str(user_tid).strip() else DEFAULT_TENANT_STR
    if claim_tid_str:
        tenant_id = claim_tid_str
        if tenant_id != user_tid_str and active_role not in _CROSS_TENANT_ROLES:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Tenant mismatch")
    else:
        tenant_id = user_tid_str

    if active_role in _CROSS_TENANT_ROLES:
        hdr_tid = request.headers.get("X-Tenant-ID")
        if isinstance(hdr_tid, str) and hdr_tid.strip():
            try:
                tenant_id = str(uuid.UUID(hdr_tid.strip()))
            except ValueError:
                pass

    if not (is_system_admin(user, active_role) or is_hod(user, active_role)):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access restricted to System Administrators and Department Heads (HODs) only.",
        )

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
    )
    can_use_claim_dept = (
        is_cross_dept
        or (
            active_role in ("DEAN", "HOD", "ADMIN")
            and user_dept is None
            and user_base_role in (_CROSS_DEPT_ROLES | {"DEAN"})
        )
    )
    if can_use_claim_dept and claim_dept is not None:
        dept_id = claim_dept
    else:
        dept_id = user_dept

    request.state.tenant_id = tenant_id
    request.state.active_role = active_role
    request.state.active_department_id = dept_id

    set_rls_context(db, tenant_id, active_role=active_role, department_id=dept_id)
    return user


def _resolve_hod_dept_id(request: Request, current_user: User) -> int | None:
    req_dept = getattr(getattr(request, "state", None), "active_department_id", None) if request is not None else None
    return req_dept if isinstance(req_dept, int) and not isinstance(req_dept, bool) else current_user.department_id


# ── 1. Module Registry & Topological Dependency ──────────────────────────────

@router.get("/modules", response_model=List[ModuleDefinitionOut])
def list_import_modules(current_user: User = Depends(require_system_admin_or_hod)):
    """Returns all supported institutional import modules, schemas, prerequisites, and sample rows.
    Accessible strictly by System Administrators and Department Heads (HODs)."""
    modules = get_all_modules()
    return [m.model_dump() for m in modules]


@router.get("/dependency-order", response_model=List[str])
def get_dependency_sequence(current_user: User = Depends(require_system_admin_or_hod)):
    """Returns the recommended topological dependency sequence for clean multi-stage imports."""
    return get_topological_import_order()


# ── 2. Downloadable Templates ────────────────────────────────────────────────

@router.get("/modules/{module_id}/template")
def download_module_template(
    module_id: str,
    format: str = Query("xlsx", pattern="^(xlsx|csv)$"),
    current_user: User = Depends(get_import_download_user),
):
    """Generates official schema-synchronized sample spreadsheet templates (.xlsx or .csv)."""
    mod = get_module(module_id)
    if not mod:
        raise HTTPException(status_code=404, detail=f"Module '{module_id}' not found.")

    if format == "csv":
        csv_data = ImportTemplateGenerator.generate_csv(module_id)
        return Response(
            content=csv_data,
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="{module_id}_template.csv"'},
        )
    else:
        xlsx_bytes = ImportTemplateGenerator.generate_xlsx(module_id)
        return Response(
            content=xlsx_bytes,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="{module_id}_template.xlsx"'},
        )


# ── 3. Dashboard Analytics ───────────────────────────────────────────────────

@router.get("/dashboard", response_model=ImportDashboardStatsOut)
def get_import_dashboard(
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_system_admin_or_hod),
):
    """Returns live database-backed aggregate metrics for the Import Center dashboard.
    System Administrators see institution-wide metrics; HODs see department-scoped metrics."""
    active_role = getattr(getattr(request, "state", None), "active_role", None)
    query = db.query(ImportBatch)
    is_hod_caller = is_hod(current_user, active_role=active_role)
    hod_dept_id = _resolve_hod_dept_id(request, current_user) if is_hod_caller else None
    if is_hod_caller:
        query = query.filter(ImportBatch.department_id == (hod_dept_id if hod_dept_id is not None else -1))

    total_batches = query.count()
    completed_batches = query.filter(ImportBatch.status == ImportBatchStatus.COMPLETED.value).count()
    warning_batches = query.filter(ImportBatch.status == ImportBatchStatus.COMPLETED_WITH_WARNINGS.value).count()
    failed_batches = query.filter(ImportBatch.status == ImportBatchStatus.FAILED.value).count()

    sums_query = db.query(
        func.coalesce(func.sum(ImportBatch.created_count), 0),
        func.coalesce(func.sum(ImportBatch.updated_count), 0),
    )
    if is_hod_caller:
        sums_query = sums_query.filter(ImportBatch.department_id == (hod_dept_id if hod_dept_id is not None else -1))
    sums = sums_query.first()

    created_sum = int(sums[0]) if sums else 0
    updated_sum = int(sums[1]) if sums else 0

    recent = query.order_by(desc(ImportBatch.created_at)).limit(10).all()

    return {
        "total_batches": total_batches,
        "completed_batches": completed_batches,
        "warning_batches": warning_batches,
        "failed_batches": failed_batches,
        "records_imported_total": created_sum + updated_sum,
        "records_created_total": created_sum,
        "records_updated_total": updated_sum,
        "recent_batches": [ImportBatchOut.model_validate(b) for b in recent],
    }


# ── 4. File Inspection & Auto-Mapping ────────────────────────────────────────

@router.post("/inspect", response_model=ImportInspectOut)
async def inspect_import_file(
    request: Request,
    module_name: str = Form(...),
    file: UploadFile = File(...),
    current_user: User = Depends(require_system_admin_or_hod),
):
    """Parses an uploaded spreadsheet, extracts columns, returns sample rows and automatic field mappings."""
    active_role = getattr(getattr(request, "state", None), "active_role", None)
    mod = get_module(module_name)
    if not mod:
        raise HTTPException(status_code=404, detail=f"Module '{module_name}' is not recognized.")

    # Institutional infrastructure restriction for HODs
    if is_hod(current_user, active_role=active_role) and module_name in INSTITUTIONAL_ROOT_MODULES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Institutional infrastructure module '{module_name}' is restricted to System Administrators.",
        )

    file_bytes = await file.read()
    fmt, headers, rows = ImportFileParser.parse_file(file_bytes, file.filename or "upload.csv")

    suggested = suggest_mapping(module_name, headers)

    return {
        "file_format": fmt,
        "headers": headers,
        "total_rows_detected": len(rows),
        "sample_rows": rows[:10],
        "suggested_mapping": suggested,
    }


# ── 5. Data Validation & Dry Run ─────────────────────────────────────────────

@router.post("/validate", response_model=ImportValidateResponse)
async def validate_import_data(
    request: Request,
    module_name: str = Form(...),
    mapping_config: str = Form(...),  # JSON string e.g. {"code": "Dept_Code", "name": "Department_Name"}
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_system_admin_or_hod),
):
    """Executes full schema, type, foreign-key reference, and duplicate validations against live database.
    HODs are scoped to their department and prohibited from validating institutional root modules."""
    active_role = getattr(getattr(request, "state", None), "active_role", None)
    mod = get_module(module_name)
    if not mod:
        raise HTTPException(status_code=404, detail=f"Module '{module_name}' is not recognized.")

    # Institutional infrastructure restriction for HODs
    if is_hod(current_user, active_role=active_role) and module_name in INSTITUTIONAL_ROOT_MODULES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Institutional infrastructure module '{module_name}' is restricted to System Administrators.",
        )

    try:
        mapping = json.loads(mapping_config)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON in 'mapping_config'.")

    file_bytes = await file.read()
    fmt, headers, rows = ImportFileParser.parse_file(file_bytes, file.filename or "upload.csv")

    hod_dept_id = None
    if is_hod(current_user, active_role=active_role):
        hod_dept_id = _resolve_hod_dept_id(request, current_user)
        if hod_dept_id is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Department context is required for HOD import validation.",
            )
    validator = ImportValidator(db, module_name, mapping, hod_department_id=hod_dept_id)
    results = validator.validate_rows(rows)

    total_rows = len(results)
    valid_rows = sum(1 for r in results if r.status == "valid")
    warning_rows = sum(1 for r in results if r.status == "warning")
    error_rows = sum(1 for r in results if r.status == "error")
    duplicate_rows = sum(1 for r in results if any(e.get("field") == "duplicate_in_file" for e in r.errors))
    existing_records = sum(1 for r in results if r.is_existing)

    sample_out = []
    for r in results[:50]:  # Return preview sample of up to 50 rows
        sample_out.append(
            ImportRowValidationOut(
                row_number=r.row_number,
                status=r.status,
                is_existing=r.is_existing,
                existing_id=r.existing_id,
                errors=[ImportRowError(**e) for e in r.errors],
                warnings=[ImportRowWarning(**w) for w in r.warnings],
                raw_data=r.raw_data,
                mapped_data=r.mapped_data,
            )
        )

    return {
        "total_rows": total_rows,
        "valid_rows": valid_rows,
        "warning_rows": warning_rows,
        "error_rows": error_rows,
        "duplicate_rows": duplicate_rows,
        "existing_records_count": existing_records,
        "sample_results": sample_out,
    }


# ── 6. Import Execution ──────────────────────────────────────────────────────

@router.post("/execute")
async def execute_import(
    request: Request,
    module_name: str = Form(...),
    mapping_config: str = Form(...),
    import_mode: str = Form("insert_only"),
    skip_invalid: bool = Form(True),
    dry_run: bool = Form(False),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_system_admin_or_hod),
):
    """Executes the data import batch into PostgreSQL with rollback tracking and row-level auditing.
    System Administrators can import institution-wide; HODs are scoped to their department."""
    active_role = getattr(getattr(request, "state", None), "active_role", None)
    mod = get_module(module_name)
    if not mod:
        raise HTTPException(status_code=404, detail=f"Module '{module_name}' is not recognized.")

    # Institutional infrastructure restriction for HODs
    if is_hod(current_user, active_role=active_role) and module_name in INSTITUTIONAL_ROOT_MODULES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Institutional infrastructure module '{module_name}' is restricted to System Administrators.",
        )

    if import_mode not in (ImportMode.INSERT_ONLY.value, ImportMode.UPDATE_EXISTING.value, ImportMode.UPSERT.value):
        raise HTTPException(status_code=400, detail=f"Invalid import_mode '{import_mode}'.")

    try:
        mapping = json.loads(mapping_config)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON in 'mapping_config'.")

    file_bytes = await file.read()
    fmt, headers, rows = ImportFileParser.parse_file(file_bytes, file.filename or "upload.csv")

    hod_dept_id = None
    if is_hod(current_user, active_role=active_role):
        hod_dept_id = _resolve_hod_dept_id(request, current_user)
        if hod_dept_id is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Department context is required for HOD import validation.",
            )
    validator = ImportValidator(db, module_name, mapping, hod_department_id=hod_dept_id)
    results = validator.validate_rows(rows)

    if dry_run:
        dummy_batch = ImportBatch(
            batch_uuid=str(uuid.uuid4()),
            module_name=module_name,
            file_name=file.filename or "upload.csv",
            file_format=fmt,
            import_mode=import_mode,
            department_id=hod_dept_id,
        )
        executor = ImportExecutor(db, dummy_batch)
        summary = executor.execute(results, dry_run=True, skip_invalid=skip_invalid)
        return summary

    # Create persistent ImportBatch
    batch_uuid = str(uuid.uuid4())
    batch = ImportBatch(
        batch_uuid=batch_uuid,
        module_name=module_name,
        file_name=file.filename or "upload.csv",
        file_format=fmt,
        file_size_bytes=len(file_bytes),
        import_mode=import_mode,
        status=ImportBatchStatus.PENDING.value,
        mapping_config=mapping,
        options={"skip_invalid": skip_invalid, "dry_run": False},
        created_by_id=current_user.id,
        department_id=hod_dept_id,
    )
    db.add(batch)
    db.commit()
    db.refresh(batch)

    executor = ImportExecutor(db, batch)
    outcome = executor.execute(results, dry_run=False, skip_invalid=skip_invalid)
    return outcome


# ── 7. Batch History & Row Audits ────────────────────────────────────────────

@router.get("/batches", response_model=List[ImportBatchOut])
def list_import_batches(
    request: Request,
    module_name: Optional[str] = None,
    status: Optional[str] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_system_admin_or_hod),
):
    """Lists historical import batches with filtering, pagination, and sorting.
    HODs only see batches created within their department."""
    active_role = getattr(getattr(request, "state", None), "active_role", None)
    query = db.query(ImportBatch)
    if module_name:
        query = query.filter(ImportBatch.module_name == module_name)
    if status:
        query = query.filter(ImportBatch.status == status)
    if is_hod(current_user, active_role=active_role):
        hod_dept_id = _resolve_hod_dept_id(request, current_user)
        query = query.filter(ImportBatch.department_id == (hod_dept_id if hod_dept_id is not None else -1))

    batches = (
        query.order_by(desc(ImportBatch.created_at))
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return [ImportBatchOut.model_validate(b) for b in batches]


@router.get("/batches/{batch_uuid}", response_model=ImportBatchDetailOut)
def get_import_batch_details(
    batch_uuid: str,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_system_admin_or_hod),
):
    """Retrieves single batch details, including error logs, summary metrics, and rollback eligibility."""
    active_role = getattr(getattr(request, "state", None), "active_role", None)
    batch = db.query(ImportBatch).filter(ImportBatch.batch_uuid == batch_uuid).first()
    if not batch:
        raise HTTPException(status_code=404, detail="Import batch not found.")

    if is_hod(current_user, active_role=active_role):
        hod_dept_id = _resolve_hod_dept_id(request, current_user)
        if hod_dept_id is None:
            raise HTTPException(status_code=403, detail="Department context is required for HOD batch access.")
        if batch.department_id != hod_dept_id:
            raise HTTPException(status_code=403, detail="Access denied: batch belongs to another department.")

    eligibility = ImportRollbackService.check_rollback_eligibility(db, batch)

    detail = ImportBatchDetailOut.model_validate(batch)
    detail.rollback_eligibility = RollbackEligibilityOut(**eligibility)
    return detail


@router.get("/batches/{batch_uuid}/rows", response_model=List[ImportBatchRowOut])
def get_batch_rows(
    batch_uuid: str,
    request: Request,
    status: Optional[str] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_system_admin_or_hod),
):
    """Retrieves row-level audit outcomes and errors for a specific import batch."""
    active_role = getattr(getattr(request, "state", None), "active_role", None)
    batch = db.query(ImportBatch).filter(ImportBatch.batch_uuid == batch_uuid).first()
    if not batch:
        raise HTTPException(status_code=404, detail="Import batch not found.")

    if is_hod(current_user, active_role=active_role):
        hod_dept_id = _resolve_hod_dept_id(request, current_user)
        if hod_dept_id is None:
            raise HTTPException(status_code=403, detail="Department context is required for HOD batch access.")
        if batch.department_id != hod_dept_id:
            raise HTTPException(status_code=403, detail="Access denied: batch belongs to another department.")

    query = db.query(ImportBatchRow).filter(ImportBatchRow.batch_id == batch.id)
    if status:
        query = query.filter(ImportBatchRow.status == status)

    rows = (
        query.order_by(ImportBatchRow.row_number.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return [ImportBatchRowOut.model_validate(r) for r in rows]


@router.get("/batches/{batch_uuid}/report")
def download_batch_report(
    batch_uuid: str,
    request: Request,
    type: str = Query("all", pattern="^(all|errors|success|skipped)$"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_import_download_user),
):
    """Generates and downloads a CSV report of row-level execution results and actionable error descriptions."""
    active_role = getattr(getattr(request, "state", None), "active_role", None)
    batch = db.query(ImportBatch).filter(ImportBatch.batch_uuid == batch_uuid).first()
    if not batch:
        raise HTTPException(status_code=404, detail="Import batch not found.")

    if is_hod(current_user, active_role=active_role):
        hod_dept_id = _resolve_hod_dept_id(request, current_user)
        if hod_dept_id is None:
            raise HTTPException(status_code=403, detail="Department context is required for HOD batch access.")
        if batch.department_id != hod_dept_id:
            raise HTTPException(status_code=403, detail="Access denied: batch belongs to another department.")

    query = db.query(ImportBatchRow).filter(ImportBatchRow.batch_id == batch.id)
    if type == "errors":
        query = query.filter(ImportBatchRow.status == ImportRowStatus.ERROR.value)
    elif type == "success":
        query = query.filter(ImportBatchRow.status.in_([ImportRowStatus.CREATED.value, ImportRowStatus.UPDATED.value]))
    elif type == "skipped":
        query = query.filter(ImportBatchRow.status == ImportRowStatus.SKIPPED.value)

    rows = query.order_by(ImportBatchRow.row_number.asc()).all()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Row Number", "Status", "Action Taken", "Target Entity ID", "Errors", "Warnings", "Raw Data"])

    for r in rows:
        err_str = "; ".join(f"{e.get('field')}: {e.get('message')}" for e in (r.errors or []))
        warn_str = "; ".join(f"{w.get('field')}: {w.get('message')}" for w in (r.warnings or []))
        writer.writerow([
            r.row_number,
            r.status,
            r.action_taken or "none",
            r.target_entity_id or "",
            err_str,
            warn_str,
            json.dumps(r.raw_data),
        ])

    return Response(
        content=output.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="import_{batch.module_name}_{batch_uuid[:8]}_{type}_report.csv"'},
    )


# ── 8. Safe Rollback ─────────────────────────────────────────────────────────

@router.post("/batches/{batch_uuid}/rollback")
def rollback_import_batch(
    batch_uuid: str,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_system_admin_or_hod),
):
    """Safely reverts newly created records belonging to a batch if no downstream records reference them.
    HODs cannot rollback batches belonging to another department."""
    active_role = getattr(getattr(request, "state", None), "active_role", None)
    batch = db.query(ImportBatch).filter(ImportBatch.batch_uuid == batch_uuid).first()
    if not batch:
        raise HTTPException(status_code=404, detail="Import batch not found.")

    if is_hod(current_user, active_role=active_role):
        hod_dept_id = _resolve_hod_dept_id(request, current_user)
        if hod_dept_id is None:
            raise HTTPException(status_code=403, detail="Department context is required for HOD rollback.")
        if batch.department_id != hod_dept_id:
            raise HTTPException(status_code=403, detail="Access denied: cannot rollback batch belonging to another department.")

    result = ImportRollbackService.execute_rollback(db, batch, actor_user_id=current_user.id)
    return result


# ── 9. Saved Column Mappings ─────────────────────────────────────────────────

@router.get("/saved-mappings", response_model=List[SavedMappingOut])
def list_saved_mappings(
    request: Request,
    module_name: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_system_admin_or_hod),
):
    """Retrieves saved column mapping configurations."""
    active_role = getattr(getattr(request, "state", None), "active_role", None)
    query = db.query(ImportSavedMapping)
    if module_name:
        query = query.filter(ImportSavedMapping.module_name == module_name)
    if is_hod(current_user, active_role=active_role):
        query = query.filter((ImportSavedMapping.created_by_id == current_user.id) | (ImportSavedMapping.created_by_id.is_(None)))
    return query.order_by(desc(ImportSavedMapping.created_at)).all()


@router.post("/saved-mappings", response_model=SavedMappingOut)
def save_column_mapping(
    payload: SavedMappingCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_system_admin_or_hod),
):
    """Saves a named column mapping configuration for reuse."""
    mapping = ImportSavedMapping(
        module_name=payload.module_name,
        name=payload.name,
        mapping_config=payload.mapping_config,
        created_by_id=current_user.id,
    )
    db.add(mapping)
    db.commit()
    db.refresh(mapping)
    return mapping
