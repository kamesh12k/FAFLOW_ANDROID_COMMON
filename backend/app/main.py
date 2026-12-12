import logging
import os
import time
from contextlib import asynccontextmanager
from fastapi import FastAPI, Depends, Request, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
try:
    from slowapi import Limiter, _rate_limit_exceeded_handler
    from slowapi.errors import RateLimitExceeded
    from slowapi.util import get_remote_address
except ImportError:
    class RateLimitExceeded(Exception):
        pass
    def _rate_limit_exceeded_handler(request, exc):
        return JSONResponse(status_code=429, content={"detail": "Rate limit exceeded"})
    def get_remote_address(request):
        return "127.0.0.1"
    class Limiter:
        def __init__(self, key_func=None):
            pass
        def limit(self, limit_value):
            def decorator(func):
                return func
            return decorator
from app.core.traffic import traffic_manager

from app.config import settings
from app.database import (
    engine,
    SessionLocal,
    get_db,
    set_rls_context,
    init_request_rls_state,
    reset_request_rls_state,
    DEFAULT_TENANT_STR,
)
import app.models  # ensure all models are registered with SQLAlchemy ORM

from app.routes import (
    auth, teachers, timetable, leaves, credits, notifications,
    departments, subjects, classes, rooms, day_order, admin, academic_calendar,
    campus_operations, teacher_substitution, substitutions, principal, manager, staff,
    backup, governance, data_retention, system_control,
    student_attendance, intelligence, class_roll_rules, announcements, policy,
    campus_duties, campus_structure, governance_rules, leave_balances, policy_enforcement,
    data_import,
)
from app.services.admin_service import bootstrap_default_super_admin
from app.services.governance_service import bootstrap_governance_user
from sqlalchemy import inspect as sa_inspect, text

logging.basicConfig(level=logging.INFO)


def _db_is_ready() -> bool:
    """Quick connection probe — returns True if database accepts a connection and executes SELECT 1."""
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


def wait_for_db_and_bootstrap(max_wait_seconds: int = 300) -> None:
    """Wait for database readiness, verify schema exists, and bootstrap default admin accounts.

    Schema DDL (enums, tables, constraints, indexes, RLS) is managed exclusively
    by Alembic (`alembic upgrade head`), never mutated at application startup.
    """
    logger = logging.getLogger(__name__)
    poll_interval = 2
    elapsed = 0

    logger.info("Stage 1: Waiting for database to become ready (timeout %ds)…", max_wait_seconds)
    while not _db_is_ready():
        if elapsed >= max_wait_seconds:
            logger.error(
                "Database did not become ready within %ds. "
                "Startup initialization aborted — check DB connectivity.",
                max_wait_seconds,
            )
            return
        logger.warning(
            "Database not ready yet. Retrying in %ds… [%ds elapsed / %ds max]",
            poll_interval, elapsed, max_wait_seconds,
        )
        time.sleep(poll_interval)
        elapsed += poll_interval
        poll_interval = min(poll_interval * 2, 10)

    logger.info("Database is ready after %ds. Checking schema & bootstrapping users.", elapsed)

    if not sa_inspect(engine).has_table("users"):
        logger.error(
            "Schema not initialized (missing 'users' table). "
            "Run 'alembic upgrade head' before starting the server."
        )
        return

    logger.info("Stage 2: Bootstrapping default system admin and governance users…")
    try:
        with SessionLocal() as _bootstrap_db:
            set_rls_context(_bootstrap_db, DEFAULT_TENANT_STR, active_role="SYSTEM_ADMIN")
            bootstrap_default_super_admin(_bootstrap_db)
            bootstrap_governance_user(_bootstrap_db)
    except Exception as e:
        logger.error("User bootstrap failed: %s", e)
        raise

    logger.info("FAFLOW startup database bootstrap completed successfully.")


# ── Duty Auto-Replace Absent Teacher Scheduler ───────────────────────────────

def _run_duty_auto_replace():
    """Background job: sweep all today's duties and auto-replace absent teachers."""
    _logger = logging.getLogger("app.scheduler.duty_auto_replace")
    try:
        from app.services.campus_duty_service import CampusDutyService
        with SessionLocal() as db:
            set_rls_context(db, DEFAULT_TENANT_STR, active_role="SYSTEM_ADMIN")
            result = CampusDutyService.auto_replace_absent_teachers(db)
            replaced = result.get("replacements_made", 0)
            unfilled = result.get("unfilled_after", 0)
            _logger.info(
                "Duty auto-replace sweep: %d replaced, %d unfilled.", replaced, unfilled
            )
    except Exception as e:
        _logger.error("Duty auto-replace job failed: %s", e)


@asynccontextmanager
async def lifespan(app: FastAPI):
    if not os.environ.get("SKIP_DB_INIT"):
        wait_for_db_and_bootstrap()

    scheduler = None
    try:
        from apscheduler.schedulers.background import BackgroundScheduler
        from apscheduler.triggers.cron import CronTrigger

        scheduler = BackgroundScheduler(daemon=True)

        # Run at 9:00 AM every weekday (Mon-Sat)
        scheduler.add_job(
            _run_duty_auto_replace,
            CronTrigger(day_of_week="mon-sat", hour=9, minute=0),
            id="duty_auto_replace_9am",
            replace_existing=True,
            misfire_grace_time=300,
        )

        # Run every 10 minutes during working hours to handle pre-break cutoffs
        scheduler.add_job(
            _run_duty_auto_replace,
            CronTrigger(day_of_week="mon-sat", hour="9-16", minute="*/10"),
            id="duty_auto_replace_periodic",
            replace_existing=True,
            misfire_grace_time=120,
        )

        scheduler.start()
        logging.getLogger(__name__).info(
            "APScheduler started: duty auto-replace at 09:00 and every 10 min (09:00-16:00)."
        )
    except ImportError:
        logging.getLogger(__name__).warning(
            "apscheduler not installed — duty auto-replace scheduler disabled. "
            "Install with: pip install apscheduler"
        )
    except Exception as _sched_err:
        logging.getLogger(__name__).error("Failed to start APScheduler: %s", _sched_err)

    try:
        yield
    finally:
        if scheduler is not None:
            try:
                scheduler.shutdown(wait=False)
            except Exception:
                pass



def get_allowed_origins():
    import socket
    origins = list(settings.FRONTEND_ORIGIN)
    local_ips = ["127.0.0.1", "localhost"]
    try:
        hostname = socket.gethostname()
        local_ips.append(socket.gethostbyname(hostname))
    except Exception:
        pass
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        local_ips.append(s.getsockname()[0])
        s.close()
    except Exception:
        pass
    for ip in set(local_ips):
        if ip:
            origins.append(f"http://{ip}:5173")
            origins.append(f"https://{ip}:5173")
            origins.append(f"http://{ip}:8000")
            origins.append(f"https://{ip}:8000")
    if "https://faflow-android-common.vercel.app" not in origins:
        origins.append("https://faflow-android-common.vercel.app")
    return list(set(origins))

limiter = Limiter(key_func=get_remote_address)
app = FastAPI(
    title=settings.APP_NAME,
    version="3.0.0",
    description="Manage teacher leave requests, substitute assignments, credit workload balancing, timetables, and the academic calendar (Day Order rotation + holiday management).",
    lifespan=lifespan,
)
from app.core.exceptions import DomainException, domain_exception_handler

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.add_exception_handler(DomainException, domain_exception_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_allowed_origins(),
    allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1|10\.0\.2\.2|192\.168\.\d+\.\d+|172\.\d+\.\d+\.\d+|10\.\d+\.\d+\.\d+|.*\.vercel\.app)(:\d+)?$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

import uuid

APP_START_TIME = time.time()

@app.exception_handler(Exception)
async def global_unhandled_exception_handler(request: Request, exc: Exception):
    request_id = getattr(request.state, "request_id", str(uuid.uuid4()))
    logging.getLogger("app.exceptions").exception("Unhandled server exception [request_id=%s]: %s", request_id, exc)
    return JSONResponse(
        status_code=500,
        content={"detail": "An internal server error occurred. Please contact the administrator with the reference request ID.", "request_id": request_id},
        headers={"X-Request-ID": request_id}
    )

@app.middleware("http")
async def traffic_logger_middleware(request: Request, call_next):
    start_time = time.time()
    request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
    request.state.request_id = request_id
    rls_tok = init_request_rls_state()
    status_code = 500
    try:
        response = await call_next(request)
        status_code = response.status_code
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        return response
    except Exception as e:
        status_code = 500
        raise e
    finally:
        reset_request_rls_state(rls_tok)
        process_time_ms = (time.time() - start_time) * 1000
        client_ip = request.client.host if request.client else "unknown"
        path = request.url.path
        if not path.startswith("/admin/system-metrics") and path != "/health":
            traffic_manager.add_log(
                method=request.method,
                path=path,
                status_code=status_code,
                process_time_ms=process_time_ms,
                client_ip=client_ip
            )

ROUTERS = [
    auth.router,
    admin.router,
    teachers.router,
    timetable.router,
    leaves.router,
    credits.router,
    notifications.router,
    departments.router,
    subjects.router,
    classes.router,
    rooms.router,
    day_order.router,
    academic_calendar.router,
    campus_operations.router,
    teacher_substitution.router,
    substitutions.router,
    principal.router,
    manager.router,
    staff.router,
    backup.router,
    governance.router,
    data_retention.router,
    system_control.router,  # Milestone 16: Governance Control Plane
    governance_rules.router,  # Milestone 17: Business Rules & Period Config
    student_attendance.router,
    intelligence.router,
    class_roll_rules.router,
    announcements.router,
    policy.router,
    campus_duties.router,
    campus_structure.router,
    leave_balances.router,
    policy_enforcement.router,
    data_import.router,
]

for r in ROUTERS:
    app.include_router(r)
    app.include_router(r, prefix="/api")


@app.get("/health", tags=["Health"])
@app.get("/api/health", tags=["Health"])
@app.get("/api/v1/health", tags=["Health"])
def health():
    """Liveness, readiness, and latency probe."""
    t0 = time.time()
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        db_latency_ms = round((time.time() - t0) * 1000, 2)
        return {
            "status": "ok",
            "service": "FAFLOW API",
            "database": "connected",
            "db_latency_ms": db_latency_ms,
            "uptime_seconds": int(time.time() - APP_START_TIME),
            "version": "3.1.0-ENTERPRISE",
        }
    except Exception as e:
        logging.getLogger(__name__).warning("Health check DB probe failed: %s", e)
        raise HTTPException(
            status_code=503,
            detail={
                "status": "degraded",
                "service": "FAFLOW API",
                "database": "unreachable",
            },
        )


@app.get("/metrics", tags=["Metrics"])
@app.get("/api/metrics", tags=["Metrics"])
def get_prometheus_metrics():
    """Prometheus-compatible plain text RED metrics endpoint."""
    from fastapi.responses import PlainTextResponse
    stats = traffic_manager.get_stats()
    checked_in = 0
    checked_out = 0
    pool_size = 0
    if hasattr(engine, "pool"):
        try:
            checked_in = engine.pool.checkedin()
            checked_out = engine.pool.checkedout()
            pool_size = engine.pool.size()
        except Exception:
            pass

    status_counts = stats.get("status_counts", {})
    error_count = status_counts.get("4xx", 0) + status_counts.get("5xx", 0)

    lines = [
        "# HELP faflow_uptime_seconds Process uptime in seconds",
        "# TYPE faflow_uptime_seconds gauge",
        f"faflow_uptime_seconds {int(time.time() - APP_START_TIME)}",
        "# HELP faflow_http_requests_total Total HTTP requests recorded",
        "# TYPE faflow_http_requests_total counter",
        f"faflow_http_requests_total {stats.get('total_requests', 0)}",
        "# HELP faflow_http_error_requests_total Total 4xx and 5xx HTTP requests",
        "# TYPE faflow_http_error_requests_total counter",
        f"faflow_http_error_requests_total {error_count}",
        "# HELP faflow_avg_response_time_ms Rolling average response time in ms",
        "# TYPE faflow_avg_response_time_ms gauge",
        f"faflow_avg_response_time_ms {stats.get('avg_latency_ms', 0.0)}",
        "# HELP faflow_db_pool_size Total database pool connections",
        "# TYPE faflow_db_pool_size gauge",
        f"faflow_db_pool_size {pool_size}",
        "# HELP faflow_db_pool_checked_out Checked out active database connections",
        "# TYPE faflow_db_pool_checked_out gauge",
        f"faflow_db_pool_checked_out {checked_out}",
        "# HELP faflow_db_pool_checked_in Idle database connections in pool",
        "# TYPE faflow_db_pool_checked_in gauge",
        f"faflow_db_pool_checked_in {checked_in}",
    ]
    return PlainTextResponse("\n".join(lines) + "\n", media_type="text/plain; version=0.0.4")


@app.get("/settings/public", tags=["Settings"])
@app.get("/api/settings/public", tags=["Settings"])
def public_settings(db = Depends(get_db)):
    """Branding values the frontend reads on load — no auth required since
    this only exposes display customization (app name, accent color),
    nothing sensitive. Lets an institution rebrand the app via .env alone,
    without touching frontend code or rebuilding."""
    from app.services.department_service import list_departments
    depts = list_departments(db)
    return {
        "app_name": settings.APP_NAME,
        "primary_color": settings.PRIMARY_COLOR,
        "periods_per_day": settings.PERIODS_PER_DAY,
        "day_order_max": settings.DAY_ORDER_MAX,
        "departments": [{"id": d.id, "name": d.name, "code": d.code} for d in depts]
    }


# ── Client Contract Compatibility Aliases ─────────────────────────────────────

@app.get("/enforcement-mode", include_in_schema=False)
@app.get("/api/enforcement-mode", include_in_schema=False)
@app.get("/api/v1/enforcement-mode", include_in_schema=False)
def enforcement_mode_root_alias(
    db = Depends(get_db),
    current_user = Depends(policy_enforcement.require_credentials_set)
):
    return policy_enforcement.get_enforcement_mode(db, current_user)
