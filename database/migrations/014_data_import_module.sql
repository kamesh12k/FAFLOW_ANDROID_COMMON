-- Migration 014: Advanced Data Import Module
-- Dialect: PostgreSQL 14+
-- Safe for idempotent application on existing databases

-- =============================================================================
-- 1. Student Master Extension (University Register Number)
-- =============================================================================

ALTER TABLE students ADD COLUMN IF NOT EXISTS register_number VARCHAR(50);
CREATE UNIQUE INDEX IF NOT EXISTS uq_students_register_number 
    ON students (register_number) 
    WHERE register_number IS NOT NULL;

-- =============================================================================
-- 2. Import Batches Table
-- =============================================================================

CREATE TABLE IF NOT EXISTS import_batches (
    id SERIAL PRIMARY KEY,
    batch_uuid VARCHAR(36) NOT NULL UNIQUE,
    module_name VARCHAR(50) NOT NULL,
    file_name VARCHAR(255) NOT NULL,
    file_format VARCHAR(10) NOT NULL,
    file_size_bytes BIGINT,
    import_mode VARCHAR(20) NOT NULL DEFAULT 'insert_only',
    status VARCHAR(30) NOT NULL DEFAULT 'pending',
    total_rows INT NOT NULL DEFAULT 0,
    valid_rows INT NOT NULL DEFAULT 0,
    created_count INT NOT NULL DEFAULT 0,
    updated_count INT NOT NULL DEFAULT 0,
    skipped_count INT NOT NULL DEFAULT 0,
    error_count INT NOT NULL DEFAULT 0,
    warning_count INT NOT NULL DEFAULT 0,
    created_by_id INT REFERENCES users(id) ON DELETE SET NULL,
    department_id INT REFERENCES departments(id) ON DELETE SET NULL,
    backup_file_path VARCHAR(500),
    mapping_config JSONB,
    options JSONB,
    summary_report JSONB,
    error_details JSONB,
    started_at TIMESTAMPTZ,
    completed_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- =============================================================================
-- 3. Import Batch Rows Table (Audit & Row-Level Outcome Tracking)
-- =============================================================================

CREATE TABLE IF NOT EXISTS import_batch_rows (
    id SERIAL PRIMARY KEY,
    batch_id INT NOT NULL REFERENCES import_batches(id) ON DELETE CASCADE,
    row_number INT NOT NULL,
    raw_data JSONB NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'valid',
    action_taken VARCHAR(20),
    target_entity_id INT,
    target_entity_type VARCHAR(50),
    errors JSONB,
    warnings JSONB,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- =============================================================================
-- 4. Saved Column Mappings (Reusable Templates)
-- =============================================================================

CREATE TABLE IF NOT EXISTS import_saved_mappings (
    id SERIAL PRIMARY KEY,
    module_name VARCHAR(50) NOT NULL,
    name VARCHAR(100) NOT NULL,
    mapping_config JSONB NOT NULL,
    created_by_id INT REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- =============================================================================
-- 5. Performance & Query Indexes
-- =============================================================================

CREATE INDEX IF NOT EXISTS idx_import_batches_module_status 
    ON import_batches(module_name, status);

CREATE INDEX IF NOT EXISTS idx_import_batches_created_by 
    ON import_batches(created_by_id);

CREATE INDEX IF NOT EXISTS idx_import_batches_dept 
    ON import_batches(department_id);

CREATE INDEX IF NOT EXISTS idx_import_batches_created_at 
    ON import_batches(created_at DESC);

CREATE INDEX IF NOT EXISTS idx_import_batch_rows_batch_id 
    ON import_batch_rows(batch_id);

CREATE INDEX IF NOT EXISTS idx_import_batch_rows_status 
    ON import_batch_rows(batch_id, status);

CREATE INDEX IF NOT EXISTS idx_import_saved_mappings_module 
    ON import_saved_mappings(module_name);
