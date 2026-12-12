from sqlalchemy import Column, String, Text, DateTime, func, Integer, ForeignKey, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import UUID

from app.database import Base, DEFAULT_TENANT_STR, get_current_tenant_uuid

# Single source of truth for valid campus_operations_mode values — both
# app/services/substitution_service.py and app/schemas/substitution.py
# import this rather than each declaring their own copy, so the two can
# never drift out of sync.
CAMPUS_OPERATIONS_MODES = {"manual", "assisted", "autonomous", "flexible"}


class SystemSetting(Base):
    """Small key/value store for settings that Factory Reset restores to
    defaults. Most configuration lives in .env (untouched by reset);
    this table is only for runtime-editable defaults."""
    __tablename__ = "system_settings"

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(
        UUID(as_uuid=True),
        nullable=False,
        default=get_current_tenant_uuid,
        server_default=text(f"'{DEFAULT_TENANT_STR}'"),
        index=True,
    )
    key = Column(String(100), nullable=False)
    value = Column(Text, nullable=False)
    department_id = Column(Integer, ForeignKey("departments.id", ondelete="CASCADE"), nullable=True)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    __table_args__ = (
        UniqueConstraint("key", "department_id", name="uq_system_settings_key_dept"),
    )



DEFAULT_SYSTEM_SETTINGS = {
    "app_name": "FAFLOW",
    "push_notifications_enabled": "true",
    "max_secondary_admins": "3",
    "periods_per_day": "5",
    "day_order_max": "6",
    # Campus Operations Mode: "manual" | "assisted" | "autonomous" — see
    # substitution_service.py for what each mode actually does. Defaults
    # to "assisted" rather than "autonomous": a fresh install should not
    # start auto-executing substitute assignments before an admin has
    # deliberately turned that on.
    "campus_operations_mode": "assisted",
    "campus_operations_mode_override": "none",
    "emergency_window_hours": "2",
    "teacher_self_management_enabled": "false",
    "cross_department_substitutions_enabled": "false",
    "teacher_timetable_entry_mode": "approval",
    "auto_backup_enabled": "true",
    "auto_backup_interval_days": "7",
    "last_auto_backup_at": "",
    "retention_auto_cleanup_enabled": "true",
    "retention_cleanup_frequency_days": "7",
    "last_auto_cleanup_at": "",
    "retention_audit_logs_days": "90",
    "retention_notifications_days": "30",
    "retention_backups_days": "60",
    "retention_backups_max_count": "10",
    "retention_traffic_days": "30",
    "retention_leaves_days": "365",
    "retention_credits_days": "365",
    "retention_timetable_submissions_days": "180",
    "intelligence_high_absenteeism_threshold": "25",
    "intelligence_critical_absenteeism_threshold": "40",
    "intelligence_attendance_drop_threshold": "15",
    "intelligence_min_sample_sessions": "3",
    "intelligence_student_shortage_threshold": "75",
    "intelligence_late_submission_minutes": "15",
    # Leave Policy Enforcement Mode: "STRICT" = violations block submission;
    # "ADVISORY" = violations produce warnings and HOD review, never a block.
    # Controlled only by Principal / System Admin via /policy-settings/enforcement-mode.
    "policy_enforcement_mode": "STRICT",
}

