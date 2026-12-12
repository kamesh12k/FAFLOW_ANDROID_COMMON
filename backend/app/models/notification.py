from sqlalchemy import Column, Integer, String, Boolean, ForeignKey, DateTime, Text, func, text
from sqlalchemy.dialects.postgresql import UUID

from app.database import Base, DEFAULT_TENANT_STR, get_current_tenant_uuid


class Notification(Base):
    __tablename__ = "notifications"

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(
        UUID(as_uuid=True),
        nullable=False,
        default=get_current_tenant_uuid,
        server_default=text(f"'{DEFAULT_TENANT_STR}'"),
        index=True,
    )
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    title = Column(String(150), nullable=False)
    body = Column(String(500), nullable=False)
    event_type = Column(String(50), nullable=False)
    related_leave_id = Column(Integer, ForeignKey("leave_requests.id", ondelete="SET NULL"), nullable=True)
    is_read = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class PushSubscription(Base):
    __tablename__ = "push_subscriptions"

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(
        UUID(as_uuid=True),
        nullable=False,
        default=get_current_tenant_uuid,
        server_default=text(f"'{DEFAULT_TENANT_STR}'"),
        index=True,
    )
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    endpoint = Column(Text, nullable=False, unique=True)
    p256dh_key = Column(String(255), nullable=False)
    auth_key = Column(String(255), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
