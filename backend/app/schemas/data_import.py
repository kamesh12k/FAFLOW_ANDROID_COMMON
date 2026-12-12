from datetime import datetime
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field


class ModuleFieldOut(BaseModel):
    name: str
    label: str
    type: str
    required: bool
    is_unique: bool
    description: str
    aliases: List[str]
    enum_values: Optional[List[str]] = None


class ModuleDefinitionOut(BaseModel):
    id: str
    label: str
    category: str
    category_label: str
    description: str
    prerequisites: List[str]
    unique_keys: List[str]
    fields: List[ModuleFieldOut]
    sample_data: Dict[str, Any]
    allow_update: bool
    supports_rollback: bool


class ImportInspectOut(BaseModel):
    file_format: str
    headers: List[str]
    total_rows_detected: int
    sample_rows: List[Dict[str, Any]]
    suggested_mapping: Dict[str, Optional[str]]


class ImportValidateRequest(BaseModel):
    module_name: str
    mapping_config: Dict[str, Optional[str]]
    options: Optional[Dict[str, Any]] = Field(default_factory=dict)


class ImportRowError(BaseModel):
    field: str
    message: str
    suggestion: Optional[str] = ""


class ImportRowWarning(BaseModel):
    field: str
    message: str


class ImportRowValidationOut(BaseModel):
    row_number: int
    status: str
    is_existing: bool
    existing_id: Optional[int] = None
    errors: List[ImportRowError] = Field(default_factory=list)
    warnings: List[ImportRowWarning] = Field(default_factory=list)
    raw_data: Dict[str, Any] = Field(default_factory=dict)
    mapped_data: Dict[str, Any] = Field(default_factory=dict)


class ImportValidateResponse(BaseModel):
    total_rows: int
    valid_rows: int
    warning_rows: int
    error_rows: int
    duplicate_rows: int
    existing_records_count: int
    sample_results: List[ImportRowValidationOut]


class ImportExecuteRequest(BaseModel):
    module_name: str
    import_mode: str = "insert_only"  # 'insert_only', 'update_existing', 'upsert'
    mapping_config: Dict[str, Optional[str]]
    skip_invalid: bool = True
    dry_run: bool = False


class ImportBatchOut(BaseModel):
    id: int
    batch_uuid: str
    module_name: str
    file_name: str
    file_format: str
    file_size_bytes: Optional[int] = None
    import_mode: str
    status: str
    total_rows: int
    valid_rows: int
    created_count: int
    updated_count: int
    skipped_count: int
    error_count: int
    warning_count: int
    created_at: datetime
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    created_by_id: Optional[int] = None

    class Config:
        from_attributes = True


class RollbackEligibilityOut(BaseModel):
    eligible: bool
    reason: str
    created_count: int
    safe_to_revert_count: int
    blocked_count: int
    blocking_reasons: List[str]


class ImportBatchDetailOut(ImportBatchOut):
    options: Optional[Dict[str, Any]] = None
    mapping_config: Optional[Dict[str, Any]] = None
    summary_report: Optional[Dict[str, Any]] = None
    error_details: Optional[Dict[str, Any]] = None
    rollback_eligibility: Optional[RollbackEligibilityOut] = None


class ImportBatchRowOut(BaseModel):
    id: int
    batch_id: int
    row_number: int
    status: str
    action_taken: Optional[str] = None
    target_entity_id: Optional[int] = None
    target_entity_type: Optional[str] = None
    errors: Optional[List[Dict[str, Any]]] = None
    warnings: Optional[List[Dict[str, Any]]] = None
    raw_data: Dict[str, Any]

    class Config:
        from_attributes = True


class SavedMappingCreate(BaseModel):
    module_name: str
    name: str
    mapping_config: Dict[str, Optional[str]]


class SavedMappingOut(BaseModel):
    id: int
    module_name: str
    name: str
    mapping_config: Dict[str, Optional[str]]
    created_at: datetime

    class Config:
        from_attributes = True


class ImportDashboardStatsOut(BaseModel):
    total_batches: int
    completed_batches: int
    warning_batches: int
    failed_batches: int
    records_imported_total: int
    records_created_total: int
    records_updated_total: int
    recent_batches: List[ImportBatchOut]
