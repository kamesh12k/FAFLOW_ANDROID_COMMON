import enum
from sqlalchemy import Column, Integer, String, BigInteger, ForeignKey, DateTime, func, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import relationship
from app.database import Base, DEFAULT_TENANT_STR, get_current_tenant_uuid


class ImportMode(str, enum.Enum):
    INSERT_ONLY = "insert_only"
    UPDATE_EXISTING = "update_existing"
    UPSERT = "upsert"


class ImportBatchStatus(str, enum.Enum):
    PENDING = "pending"
    VALIDATING = "validating"
    PREVIEW_READY = "preview_ready"
    PROCESSING = "processing"
    COMPLETED = "completed"
    COMPLETED_WITH_WARNINGS = "completed_with_warnings"
    FAILED = "failed"
    ROLLED_BACK = "rolled_back"


class ImportRowStatus(str, enum.Enum):
    VALID = "valid"
    WARNING = "warning"
    ERROR = "error"
    CREATED = "created"
    UPDATED = "updated"
    SKIPPED = "skipped"


class ImportBatch(Base):
    """Tracks a single data import session/batch from upload through validation to execution and auditing."""
    __tablename__ = "import_batches"

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(
        UUID(as_uuid=True),
        nullable=False,
        default=get_current_tenant_uuid,
        server_default=text(f"'{DEFAULT_TENANT_STR}'"),
        index=True,
    )
    batch_uuid = Column(String(36), unique=True, nullable=False, index=True)
    module_name = Column(String(50), nullable=False, index=True)
    file_name = Column(String(255), nullable=False)
    file_format = Column(String(10), nullable=False)  # csv, tsv, xlsx, xls
    file_size_bytes = Column(BigInteger, nullable=True)
    import_mode = Column(String(20), nullable=False, default=ImportMode.INSERT_ONLY.value)
    status = Column(String(30), nullable=False, default=ImportBatchStatus.PENDING.value, index=True)

    total_rows = Column(Integer, default=0, nullable=False)
    valid_rows = Column(Integer, default=0, nullable=False)
    created_count = Column(Integer, default=0, nullable=False)
    updated_count = Column(Integer, default=0, nullable=False)
    skipped_count = Column(Integer, default=0, nullable=False)
    error_count = Column(Integer, default=0, nullable=False)
    warning_count = Column(Integer, default=0, nullable=False)

    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    department_id = Column(Integer, ForeignKey("departments.id", ondelete="SET NULL"), nullable=True, index=True)
    backup_file_path = Column(String(500), nullable=True)

    mapping_config = Column(JSONB, nullable=True)
    options = Column(JSONB, nullable=True)  # skip_invalid, dry_run, etc.
    summary_report = Column(JSONB, nullable=True)
    error_details = Column(JSONB, nullable=True)

    started_at = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    created_by = relationship("User", foreign_keys=[created_by_id])
    department = relationship("Department", foreign_keys=[department_id])
    rows = relationship("ImportBatchRow", back_populates="batch", cascade="all, delete-orphan")


class ImportBatchRow(Base):
    """Row-level validation and outcome tracking for an import batch."""
    __tablename__ = "import_batch_rows"

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(
        UUID(as_uuid=True),
        nullable=False,
        default=get_current_tenant_uuid,
        server_default=text(f"'{DEFAULT_TENANT_STR}'"),
        index=True,
    )
    batch_id = Column(Integer, ForeignKey("import_batches.id", ondelete="CASCADE"), nullable=False, index=True)
    row_number = Column(Integer, nullable=False)
    raw_data = Column(JSONB, nullable=False)
    status = Column(String(20), nullable=False, default=ImportRowStatus.VALID.value, index=True)
    action_taken = Column(String(20), nullable=True)  # created, updated, skipped, none
    target_entity_id = Column(Integer, nullable=True)
    target_entity_type = Column(String(50), nullable=True)
    errors = Column(JSONB, nullable=True)    # list of [{field, message, suggestion}]
    warnings = Column(JSONB, nullable=True)  # list of [{field, message}]
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    batch = relationship("ImportBatch", back_populates="rows")


class ImportSavedMapping(Base):
    """User-saved column mapping configurations for quick reuse across recurring imports."""
    __tablename__ = "import_saved_mappings"

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(
        UUID(as_uuid=True),
        nullable=False,
        default=get_current_tenant_uuid,
        server_default=text(f"'{DEFAULT_TENANT_STR}'"),
        index=True,
    )
    module_name = Column(String(50), nullable=False, index=True)
    name = Column(String(100), nullable=False)
    mapping_config = Column(JSONB, nullable=False)
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
