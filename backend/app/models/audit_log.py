from sqlalchemy import Column, Integer, String, ForeignKey, DateTime, func, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import relationship

from app.database import Base, DEFAULT_TENANT_STR, get_current_tenant_uuid


class AuditLog(Base):
    """Records admin-management actions: secondary admin create/disable/
    enable, first-login credential changes, factory resets, and (new)
    academic-calendar mutations (holiday marking, day-order overrides).
    Intentionally wiped by factory reset itself (spec requires "delete all
    logs/history")."""
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(
        UUID(as_uuid=True),
        nullable=False,
        default=get_current_tenant_uuid,
        server_default=text(f"'{DEFAULT_TENANT_STR}'"),
        index=True,
    )
    actor_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    department_id = Column(Integer, ForeignKey("departments.id", ondelete="SET NULL"), nullable=True)
    action = Column(String(100), nullable=False)
    target_type = Column(String(50), nullable=True)
    target_id = Column(Integer, nullable=True)
    details = Column(JSONB, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    actor = relationship("User", foreign_keys=[actor_user_id], back_populates="audit_logs")


