"""
Governance Control Plane — Database Models
Institutions, Feature Entitlements, Biometric Policy, Plans, System Audit Log
"""
from __future__ import annotations

import enum
import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean, Column, DateTime, Enum, ForeignKey, Integer, String, Text,
    func, UniqueConstraint, text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.database import Base, DEFAULT_TENANT_STR, get_current_tenant_uuid


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------

class PlanTier(str, enum.Enum):
    free = "free"
    basic = "basic"
    pro = "pro"
    enterprise = "enterprise"
    custom = "custom"


class FeatureKey(str, enum.Enum):
    ATTENDANCE = "ATTENDANCE"
    OFFLINE_SYNC = "OFFLINE_SYNC"
    SUPERVISOR_DASHBOARD = "SUPERVISOR_DASHBOARD"
    REPORTS = "REPORTS"
    ADVANCED_ANALYTICS = "ADVANCED_ANALYTICS"
    API_ACCESS = "API_ACCESS"
    MULTI_CAMPUS = "MULTI_CAMPUS"


class FeatureStatus(str, enum.Enum):
    ENABLED = "ENABLED"
    DISABLED = "DISABLED"
    LOCKED = "LOCKED"
    TRIAL = "TRIAL"
    EXPIRED = "EXPIRED"


class InstitutionStatus(str, enum.Enum):
    active = "active"
    suspended = "suspended"
    trial = "trial"
    deactivated = "deactivated"


class SystemAuditAction(str, enum.Enum):
    FEATURE_ENABLED = "FEATURE_ENABLED"
    FEATURE_DISABLED = "FEATURE_DISABLED"
    FEATURE_LOCKED = "FEATURE_LOCKED"
    FEATURE_UNLOCKED = "FEATURE_UNLOCKED"
    PLAN_ASSIGNED = "PLAN_ASSIGNED"
    PLAN_CHANGED = "PLAN_CHANGED"
    INSTITUTION_CREATED = "INSTITUTION_CREATED"
    INSTITUTION_UPDATED = "INSTITUTION_UPDATED"
    INSTITUTION_ACTIVATED = "INSTITUTION_ACTIVATED"
    INSTITUTION_SUSPENDED = "INSTITUTION_SUSPENDED"


# ---------------------------------------------------------------------------
# Institution / Tenant
# ---------------------------------------------------------------------------

class Institution(Base):
    """Top-level tenant entity. Every policy is scoped to an institution."""
    __tablename__ = "institutions"

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(UUID(as_uuid=True), nullable=False, unique=True, default=uuid.uuid4, index=True)
    name = Column(String(200), nullable=False, unique=True)
    short_code = Column(String(20), nullable=False, unique=True)
    contact_email = Column(String(150), nullable=True)
    contact_phone = Column(String(30), nullable=True)
    status = Column(
        Enum(InstitutionStatus, name="institution_status", create_type=False),
        default=InstitutionStatus.active,
        nullable=False,
    )
    plan = Column(
        Enum(PlanTier, name="plan_tier", create_type=False),
        default=PlanTier.basic,
        nullable=False,
    )
    plan_assigned_at = Column(DateTime(timezone=True), nullable=True)
    plan_expires_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)

    feature_entitlements = relationship("FeatureEntitlement", back_populates="institution", cascade="all, delete-orphan")
    system_audit_logs = relationship("SystemAuditLog", back_populates="institution", cascade="all, delete-orphan")


# ---------------------------------------------------------------------------
# Plan Definition
# ---------------------------------------------------------------------------

class PlanDefinition(Base):
    """Defines what features are included in each plan tier."""
    __tablename__ = "plan_definitions"

    id = Column(Integer, primary_key=True, index=True)
    plan_tier = Column(
        Enum(PlanTier, name="plan_tier", create_type=False),
        nullable=False,
        unique=True,
    )
    display_name = Column(String(100), nullable=False)
    description = Column(Text, nullable=True)
    included_features = Column(Text, nullable=True)  # JSON array of FeatureKey values
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


# ---------------------------------------------------------------------------
# Feature Entitlement (per Institution × Feature)
# ---------------------------------------------------------------------------

class FeatureEntitlement(Base):
    """Controls feature availability for a specific institution."""
    __tablename__ = "feature_entitlements"

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(
        UUID(as_uuid=True),
        nullable=False,
        default=get_current_tenant_uuid,
        server_default=text(f"'{DEFAULT_TENANT_STR}'"),
        index=True,
    )
    institution_id = Column(Integer, ForeignKey("institutions.id", ondelete="CASCADE"), nullable=False, index=True)
    feature_key = Column(
        Enum(FeatureKey, name="feature_key", create_type=False),
        nullable=False,
    )
    status = Column(
        Enum(FeatureStatus, name="feature_status", create_type=False),
        default=FeatureStatus.ENABLED,
        nullable=False,
    )
    display_name = Column(String(100), nullable=True)
    description = Column(Text, nullable=True)
    activation_date = Column(DateTime(timezone=True), nullable=True)
    expiry_date = Column(DateTime(timezone=True), nullable=True)
    locked_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    institution = relationship("Institution", back_populates="feature_entitlements")

    __table_args__ = (
        UniqueConstraint("institution_id", "feature_key", name="uq_institution_feature"),
    )


# ---------------------------------------------------------------------------
# Immutable System Audit Log
# ---------------------------------------------------------------------------

class SystemAuditLog(Base):
    """Append-only record of every Governance Control Plane configuration change."""
    __tablename__ = "system_audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(
        UUID(as_uuid=True),
        nullable=False,
        default=get_current_tenant_uuid,
        server_default=text(f"'{DEFAULT_TENANT_STR}'"),
        index=True,
    )
    event_id = Column(String(36), nullable=False, unique=True, index=True)  # UUID
    timestamp = Column(DateTime(timezone=True), server_default=func.now(), nullable=False, index=True)
    system_admin_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    institution_id = Column(Integer, ForeignKey("institutions.id", ondelete="SET NULL"), nullable=True, index=True)
    action = Column(
        Enum(SystemAuditAction, name="system_audit_action", create_type=False),
        nullable=False,
    )
    affected_resource = Column(String(200), nullable=True)
    old_value = Column(Text, nullable=True)
    new_value = Column(Text, nullable=True)
    request_id = Column(String(36), nullable=True)
    ip_address = Column(String(50), nullable=True)
    notes = Column(Text, nullable=True)

    system_admin = relationship("User", foreign_keys=[system_admin_id])
    institution = relationship("Institution", back_populates="system_audit_logs")
