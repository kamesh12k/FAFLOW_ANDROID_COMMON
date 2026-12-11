# FAFLOW Academy Management System — Advanced Data Import Module

**Status:** Production-Ready & Verified  
**Milestone:** 18  
**Migration:** `database/migrations/014_data_import_module.sql`  
**OpenAPI Paths Added:** 13 endpoints (`/data-import/*`)

---

## 1. Executive Summary

The **Advanced Data Import Module** provides an institutional-grade, dependency-aware, transaction-safe data migration and ingestion suite integrated into the FAFLOW Academy Management System. It allows authorized administrators to safely import, validate, preview, execute, monitor, audit, and roll back institutional datasets across 14 master modules without risking referential integrity or corrupting relational structures.

### Key Capabilities

1. **Centralized Import Center**: Administrative dashboard displaying live database statistics (`total_batches`, `completed_batches`, `warning_batches`, `failed_batches`, `records_imported_total`) without hardcoded figures.
2. **8-Stage Import Wizard**:
   - **Step 1 — Module Selection:** Displays module metadata, prerequisites, and required fields.
   - **Step 2 — Secure File Upload:** Handles `.xlsx`, `.csv`, and `.tsv` up to 25MB with downloadable schema-matched templates.
   - **Step 3 — Interactive Column Mapping:** Auto-suggests column mappings with header alias detection and manual overrides.
   - **Step 4 — High-Speed Validation:** Performs schema, data type, format, duplicate, and live foreign-key reference lookups with pre-cached lookups.
   - **Step 5 — Conflict Configuration:** Supports `insert_only`, `update_existing`, and `upsert` (insert & update) with optional invalid row skipping.
   - **Step 6 — Dry-Run Impact Analysis:** Simulates database changes without persistent writes, requiring explicit administrator confirmation.
   - **Step 7 — Atomic Batch Execution:** Transactional chunked insertion with row-level outcome logging.
   - **Step 8 — Summary & Auditing:** Provides batch UUIDs and downloadable CSV reports for created, updated, skipped, or failed rows.
3. **Circular Foreign Key Handling:** Solves the circular dependency between `classes.default_room_id` and `rooms.primary_class_id` via a 2-pass transactional reconciliation strategy.
4. **Safe Rollback Engine:** Analyzes downstream dependencies before reverting newly created entities. If dependent entities exist (e.g. students enrolled in a class or attendance taken for students), rollback is blocked to prevent orphaned records.

---

## 2. Verified Module Catalog & Dependency Hierarchy

All modules respect the application's strict database constraints. Imports are arranged in guaranteed safe topological order:

| Stage | Module ID | Label | Category | Prerequisite Modules | Unique Match Key |
|---|---|---|---|---|---|
| **1** | `departments` | Departments | Institutional Structure | None | `code` |
| **2** | `academic_years` | Academic Years | Institutional Structure | None | `year_name` (`name` in DB) |
| **3** | `semesters` | Semesters | Institutional Structure | `academic_years` | `academic_year_name` + `semester_number` |
| **4** | `campus_blocks` | Campus Blocks | Institutional Structure | None | `code` |
| **5** | `campus_floors` | Campus Floors | Institutional Structure | `campus_blocks` | `block_code` + `floor_number` |
| **6** | `rooms` | Rooms & Facilities | Institutional Structure | `campus_blocks` | `room_number` |
| **7** | `classes` | Classes & Sections | Academic Operations | `departments` | `department_code` + `name` + `section` |
| **8** | `subjects` | Subjects & Courses | Academic Operations | `departments` | `code` |
| **9** | `faculty` | Faculty & Teachers | People & Enrollment | `departments` | `email` |
| **10** | `operational_staff`| Operational Staff | People & Enrollment | None | `staff_id` |
| **11** | `students` | Students | People & Enrollment | `departments`, `classes` | `roll_number` |
| **12** | `student_enrollments`| Course Enrollments| People & Enrollment | `students`, `subjects`, `academic_years` | `student_roll_number` + `subject_code` + `academic_year_name` |
| **13** | `timetables` | Timetable Schedules| Academic Operations | `departments`, `classes`, `subjects`, `faculty`, `rooms` | `department_code` + `class_name` + `day_of_week` + `period_number` |
| **14** | `attendance` | Attendance Records | Academic Records | `classes`, `students`, `subjects`, `faculty` | `student_roll_number` + `attendance_date` + `period_number` |

### Circular Dependency Strategy (Stage 6 ↔ Stage 7)
In FAFLOW, `classes.default_room_id` points to `rooms.id`, while `rooms.primary_class_id` points to `classes.id`.
- **Pass 1:** Rooms are imported in Stage 6 with `primary_class_id = NULL`.
- **Pass 2:** Classes are imported in Stage 7 with `default_room_id` linked to the created Room.
- **Reconciliation:** The execution engine immediately updates `room.primary_class_id = class.id` in the same database transaction.

---

## 3. Database Schema Modifications (Migration 014)

### 3.1 New Tables

#### `import_batches`
Tracks execution state, administrator ownership, configuration, and aggregate metrics.
- `id` (SERIAL PRIMARY KEY)
- `batch_uuid` (VARCHAR(36) NOT NULL UNIQUE)
- `module_name` (VARCHAR(50) NOT NULL)
- `file_name` (VARCHAR(255) NOT NULL)
- `file_format` (VARCHAR(10) NOT NULL)
- `file_size_bytes` (BIGINT)
- `import_mode` (VARCHAR(20) NOT NULL DEFAULT `'insert_only'`)
- `status` (VARCHAR(30) NOT NULL DEFAULT `'pending'`)
- `total_rows`, `valid_rows`, `created_count`, `updated_count`, `skipped_count`, `error_count`, `warning_count` (INT)
- `created_by_id` (INT REFERENCES `users.id`)
- `department_id` (INT REFERENCES `departments.id`)
- `mapping_config`, `options`, `summary_report`, `error_details` (JSONB)
- `started_at`, `completed_at`, `created_at`, `updated_at` (TIMESTAMPTZ)

#### `import_batch_rows`
Row-by-row audit trail recording exact inputs, validations, outcomes, and entity references.
- `id` (SERIAL PRIMARY KEY)
- `batch_id` (INT NOT NULL REFERENCES `import_batches.id` ON DELETE CASCADE)
- `row_number` (INT NOT NULL)
- `raw_data` (JSONB NOT NULL)
- `status` (VARCHAR(20) NOT NULL DEFAULT `'valid'`)
- `action_taken` (VARCHAR(20))
- `target_entity_id` (INT)
- `target_entity_type` (VARCHAR(50))
- `errors`, `warnings` (JSONB)
- `created_at` (TIMESTAMPTZ)

#### `import_saved_mappings`
Stores reusable column mapping templates per module.
- `id` (SERIAL PRIMARY KEY)
- `module_name` (VARCHAR(50) NOT NULL)
- `name` (VARCHAR(100) NOT NULL)
- `mapping_config` (JSONB NOT NULL)
- `created_by_id` (INT REFERENCES `users.id`)
- `created_at`, `updated_at` (TIMESTAMPTZ)

### 3.2 Master Entity Extensions
- Added nullable, unique `register_number` column to `students` table for university examination number tracking.

---

## 4. API Endpoints

All endpoints are mounted under `/data-import` (and canonical `/api/data-import`) and secured via `require_system_admin_or_hod`:

| Method | Path | Summary | Access |
|---|---|---|---|
| `GET` | `/data-import/modules` | List all supported modules, schemas & prerequisites | System Admin, HOD |
| `GET` | `/data-import/dependency-order` | Topological sequence for multi-stage import | System Admin, HOD |
| `GET` | `/data-import/modules/{id}/template` | Download schema template (`.xlsx` or `.csv`) | System Admin, HOD |
| `GET` | `/data-import/dashboard` | Aggregate dashboard statistics from database | System Admin, HOD (Dept Scoped) |
| `POST`| `/data-import/inspect` | Parse spreadsheet headers and auto-suggest mapping | System Admin, HOD |
| `POST`| `/data-import/validate` | Validate data types, duplicates & foreign keys | System Admin, HOD (Dept Scoped) |
| `POST`| `/data-import/execute` | Execute transactional batch import or dry run | System Admin, HOD (Dept Scoped) |
| `GET` | `/data-import/batches` | List historical import batches (paginated) | System Admin, HOD (Dept Scoped) |
| `GET` | `/data-import/batches/{uuid}` | Single batch details and rollback eligibility | System Admin, HOD (Dept Scoped) |
| `GET` | `/data-import/batches/{uuid}/rows` | Paginated row-level audit records & error reasons | System Admin, HOD (Dept Scoped) |
| `GET` | `/data-import/batches/{uuid}/report` | Download CSV audit report of batch results | System Admin, HOD (Dept Scoped) |
| `POST`| `/data-import/batches/{uuid}/rollback`| Revert newly created batch entities | System Admin, HOD (Dept Scoped) |
| `GET` | `/data-import/saved-mappings` | Retrieve saved column mappings | System Admin, HOD |
| `POST`| `/data-import/saved-mappings` | Save column mapping configuration | System Admin, HOD |

---

## 5. Security & Authorization

1. **Strict Role-Based Access Control (System Admin & HODs Only):**
   - **Accessible strictly by System Administrators and Department Heads (HODs)**.
   - Enforced by backend dependency `require_system_admin_or_hod` and frontend route guard `SystemAdminOrHodRoute`.
   - **Excluded Roles:** `principal`, `governance`, `manager`, `teacher`, `lab_staff`, and `non_teaching_staff` are completely blocked (HTTP 403 Forbidden even on read requests).
2. **Institutional Root Infrastructure Protection:**
   - Modules defining root organizational infrastructure (`departments`, `academic_years`, `semesters`, `campus_blocks`) can only be inspected, validated, or imported by a **System Administrator**.
   - HODs attempting to import institutional root modules receive `HTTP 403 Forbidden: Institutional infrastructure module is restricted to System Administrators`.
3. **Departmental Scoping & Tenancy Isolation for HODs:**
   - When an HOD (`admin` with `admin_level == 'secondary_admin'`) imports records, the engine validates that all rows belong to their assigned department. Cross-department records are rejected with validation errors.
   - If `department_code` is omitted in the uploaded file, the engine automatically defaults the rows to the HOD's department.
   - Batch listings (`/batches`), details (`/batches/{uuid}`), and rollbacks (`/batches/{uuid}/rollback`) are strictly isolated; an HOD cannot view, download reports for, or rollback batches belonging to another department.
4. **Formula Injection Defense:**
   - Spreadsheet reports escape formulas or prefix dynamic formula characters (`=`, `+`, `-`, `@`) during export.
5. **MIME & Content Validation:**
   - Supported extensions (`.xlsx`, `.csv`, `.tsv`) validated by binary parser (`openpyxl` & CSV sniffer).
   - Unsafe binary `.xls` files are rejected.
6. **Referential Rollback Guards:**
   - Rollback is blocked if downstream records (classes, students, attendance, timetables) have been created referencing the imported records.

---

## 6. Verification & Quality Gates

| Verification Gate | Command | Result |
|---|---|---|
| **Backend Unit Tests** | `pytest tests/test_data_import.py -v` | **10 / 10 Passed** |
| **Full Backend Regression** | `pytest tests/ -q` | **678 / 678 Passed** |
| **OpenAPI Drift Check** | `python scripts/generate_openapi.py --check` | **0 Drift (347 paths match)** |
| **Contract Parity Gate** | `python scripts/ci_contract_check.py` | **PASS (0 HIGH, 0 MEDIUM)** |
| **Frontend Typecheck** | `npm run typecheck` | **0 Errors** |
| **Frontend Unit Tests** | `npm run test:unit` | **59 / 59 Passed** |
| **Production Vite Build** | `npm run build` | **Built in 6.24s (0 warnings)** |
| **Android Unit Tests** | `gradlew.bat testDebugUnitTest` | **BUILD SUCCESSFUL** |
