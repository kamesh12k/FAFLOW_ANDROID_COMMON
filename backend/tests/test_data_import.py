import io
import csv
import json
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.department import Department
from app.models.room import Room, RoomType
from app.models.class_ import Class
from app.models.student import Student
from app.models.user import User, Role, AdminLevel
from app.models.data_import import ImportBatch, ImportBatchStatus, ImportMode
from app.services.import_engine.module_registry import get_module, suggest_mapping


def test_list_import_modules(client: TestClient, auth_headers_admin: dict):
    res = client.get("/data-import/modules", headers=auth_headers_admin)
    assert res.status_code == 200
    data = res.json()
    assert len(data) >= 10
    mod_ids = [m["id"] for m in data]
    assert "departments" in mod_ids
    assert "classes" in mod_ids
    assert "rooms" in mod_ids
    assert "students" in mod_ids
    assert "timetables" in mod_ids


def test_dependency_order(client: TestClient, auth_headers_admin: dict):
    res = client.get("/data-import/dependency-order", headers=auth_headers_admin)
    assert res.status_code == 200
    order = res.json()
    assert "departments" in order
    assert "classes" in order
    assert "students" in order
    # Verify departments comes before classes, and classes comes before students
    assert order.index("departments") < order.index("classes")
    assert order.index("classes") < order.index("students")


def test_download_templates(client: TestClient, auth_headers_admin: dict):
    # CSV template
    res_csv = client.get("/data-import/modules/departments/template?format=csv", headers=auth_headers_admin)
    assert res_csv.status_code == 200
    assert "text/csv" in res_csv.headers["content-type"]
    assert "code,name" in res_csv.text

    # XLSX template
    res_xlsx = client.get("/data-import/modules/departments/template?format=xlsx", headers=auth_headers_admin)
    assert res_xlsx.status_code == 200
    assert "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" in res_xlsx.headers["content-type"]
    assert len(res_xlsx.content) > 100

    # Query string token authentication (for direct browser download links)
    raw_token = auth_headers_admin["Authorization"].replace("Bearer ", "")
    res_token_csv = client.get(f"/data-import/modules/departments/template?format=csv&token={raw_token}")
    assert res_token_csv.status_code == 200
    assert "code,name" in res_token_csv.text

    res_token_xlsx = client.get(f"/data-import/modules/departments/template?format=xlsx&token={raw_token}")
    assert res_token_xlsx.status_code == 200
    assert len(res_token_xlsx.content) > 100

    # Unauthenticated download request must be rejected with 401
    res_no_auth = client.get("/data-import/modules/departments/template?format=xlsx")
    assert res_no_auth.status_code == 401


def test_inspect_file_auto_mapping(client: TestClient, auth_headers_admin: dict):
    csv_content = "dept_code,dept_name\nCSE,Computer Science\nECE,Electronics"
    files = {"file": ("test_depts.csv", csv_content, "text/csv")}
    data = {"module_name": "departments"}

    res = client.post("/data-import/inspect", data=data, files=files, headers=auth_headers_admin)
    assert res.status_code == 200
    body = res.json()
    assert body["file_format"] == "csv"
    assert body["total_rows_detected"] == 2
    assert body["suggested_mapping"]["code"] == "dept_code"
    assert body["suggested_mapping"]["name"] == "dept_name"


def test_validate_data_workflow(client: TestClient, auth_headers_admin: dict, db_session: Session):
    # Prepare department CSV with valid row, missing field row, and duplicate row
    csv_content = (
        "code,name\n"
        "AI_DS,Artificial Intelligence\n"
        ",Missing Code Dept\n"
        "AI_DS,Duplicate In File Dept\n"
    )
    files = {"file": ("departments.csv", csv_content, "text/csv")}
    data = {
        "module_name": "departments",
        "mapping_config": json.dumps({"code": "code", "name": "name"}),
    }

    res = client.post("/data-import/validate", data=data, files=files, headers=auth_headers_admin)
    assert res.status_code == 200
    body = res.json()
    assert body["total_rows"] == 3
    assert body["valid_rows"] == 1
    assert body["error_rows"] == 2
    assert body["duplicate_rows"] == 1


def test_dry_run_does_not_persist(client: TestClient, auth_headers_admin: dict, db_session: Session):
    csv_content = "code,name\nDRY_1,Dry Run Department 1\nDRY_2,Dry Run Department 2\n"
    files = {"file": ("departments.csv", csv_content, "text/csv")}
    data = {
        "module_name": "departments",
        "mapping_config": json.dumps({"code": "code", "name": "name"}),
        "import_mode": "insert_only",
        "dry_run": "true",
    }

    res = client.post("/data-import/execute", data=data, files=files, headers=auth_headers_admin)
    assert res.status_code == 200
    body = res.json()
    assert body["dry_run"] is True
    assert body["created_count"] == 2

    # Verify NOT in database
    dept = db_session.query(Department).filter(Department.code == "DRY_1").first()
    assert dept is None


def test_actual_import_execution_and_upsert(client: TestClient, auth_headers_admin: dict, db_session: Session):
    # 1. Insert Only
    csv_content = "code,name\nBIO,Bio Engineering\nCHEM,Chemical Engineering\n"
    files = {"file": ("departments.csv", csv_content, "text/csv")}
    data = {
        "module_name": "departments",
        "mapping_config": json.dumps({"code": "code", "name": "name"}),
        "import_mode": "insert_only",
        "dry_run": "false",
    }

    res = client.post("/data-import/execute", data=data, files=files, headers=auth_headers_admin)
    assert res.status_code == 200
    body = res.json()
    assert body["created_count"] == 2
    assert body["status"] == "completed"

    dept = db_session.query(Department).filter(Department.code == "BIO").first()
    assert dept is not None
    assert dept.name == "Bio Engineering"

    # 2. Re-import in insert_only -> should skip
    files2 = {"file": ("departments.csv", csv_content, "text/csv")}
    res2 = client.post("/data-import/execute", data=data, files=files2, headers=auth_headers_admin)
    assert res2.status_code == 200
    body2 = res2.json()
    assert body2["created_count"] == 0
    assert body2["skipped_count"] == 2

    # 3. Update existing via Upsert
    csv_update = "code,name\nBIO,Biotechnology and Genetic Engineering\nNEW_D,New Department\n"
    files3 = {"file": ("departments.csv", csv_update, "text/csv")}
    data_upsert = {
        "module_name": "departments",
        "mapping_config": json.dumps({"code": "code", "name": "name"}),
        "import_mode": "upsert",
        "dry_run": "false",
    }
    res3 = client.post("/data-import/execute", data=data_upsert, files=files3, headers=auth_headers_admin)
    assert res3.status_code == 200
    body3 = res3.json()
    assert body3["created_count"] == 1
    assert body3["updated_count"] == 1

    db_session.refresh(dept)
    assert dept.name == "Biotechnology and Genetic Engineering"


def test_circular_dependency_class_room_reconciliation(client: TestClient, auth_headers_admin: dict, db_session: Session):
    # Ensure department exists
    dept = db_session.query(Department).filter(Department.code == "CS").first()
    if not dept:
        dept = Department(code="CS", name="Computer Science")
        db_session.add(dept)
        db_session.commit()

    # Create room without primary class
    room = Room(room_number="R-CIRC-1", capacity=60, room_type=RoomType.classroom)
    db_session.add(room)
    db_session.commit()

    # Import class specifying default_room_number="R-CIRC-1"
    csv_class = "name,department_code,semester,section,batch,default_room_number\nCLASS-CIRC,CS,3,A,2024,R-CIRC-1\n"
    files = {"file": ("classes.csv", csv_class, "text/csv")}
    data = {
        "module_name": "classes",
        "mapping_config": json.dumps({
            "name": "name",
            "department_code": "department_code",
            "semester": "semester",
            "section": "section",
            "batch": "batch",
            "default_room_number": "default_room_number",
        }),
        "import_mode": "insert_only",
        "dry_run": "false",
    }

    res = client.post("/data-import/execute", data=data, files=files, headers=auth_headers_admin)
    assert res.status_code == 200

    # Verify Class has default_room_id set AND Room has primary_class_id reconciled!
    cls_obj = db_session.query(Class).filter(Class.name == "CLASS-CIRC").first()
    assert cls_obj is not None
    assert cls_obj.default_room_id == room.id

    db_session.refresh(room)
    assert room.primary_class_id == cls_obj.id


def test_rollback_safe_and_blocked(client: TestClient, auth_headers_admin: dict, db_session: Session):
    # 1. Import a standalone department
    csv_content = "code,name\nROLL_DEPT,Rollback Test Dept\n"
    files = {"file": ("departments.csv", csv_content, "text/csv")}
    data = {
        "module_name": "departments",
        "mapping_config": json.dumps({"code": "code", "name": "name"}),
        "import_mode": "insert_only",
        "dry_run": "false",
    }

    res = client.post("/data-import/execute", data=data, files=files, headers=auth_headers_admin)
    assert res.status_code == 200
    batch_uuid = res.json()["batch_uuid"]

    # 2. Check details & eligibility
    res_details = client.get(f"/data-import/batches/{batch_uuid}", headers=auth_headers_admin)
    assert res_details.status_code == 200
    details = res_details.json()
    assert details["rollback_eligibility"]["eligible"] is True

    # 3. Execute rollback
    res_rb = client.post(f"/data-import/batches/{batch_uuid}/rollback", headers=auth_headers_admin)
    assert res_rb.status_code == 200
    assert res_rb.json()["success"] is True

    # Entity is deleted
    assert db_session.query(Department).filter(Department.code == "ROLL_DEPT").first() is None


def test_saved_mappings_api(client: TestClient, auth_headers_admin: dict):
    payload = {
        "module_name": "students",
        "name": "Standard College Student Format",
        "mapping_config": {"roll_number": "Roll No", "name": "Full Name", "class_name": "Class"},
    }
    res = client.post("/data-import/saved-mappings", json=payload, headers=auth_headers_admin)
    assert res.status_code == 200
    saved = res.json()
    assert saved["name"] == "Standard College Student Format"

    res_list = client.get("/data-import/saved-mappings?module_name=students", headers=auth_headers_admin)
    assert res_list.status_code == 200
    assert len(res_list.json()) >= 1


# ── RBAC Security & Role Restriction Tests ────────────────────────────────────

def test_rbac_system_admin_and_hod_allowed(
    client: TestClient,
    auth_headers_system_admin: dict,
    test_secondary_admin: User,
    db_session: Session,
):
    from tests.conftest import make_auth_headers

    # 1. System Admin has full access
    res_sys = client.get("/data-import/modules", headers=auth_headers_system_admin)
    assert res_sys.status_code == 200

    res_dash = client.get("/data-import/dashboard", headers=auth_headers_system_admin)
    assert res_dash.status_code == 200

    # 2. HOD (Secondary Admin) has access to modules and dashboard
    auth_hod = make_auth_headers(test_secondary_admin)
    res_hod = client.get("/data-import/modules", headers=auth_hod)
    assert res_hod.status_code == 200

    res_hod_dash = client.get("/data-import/dashboard", headers=auth_hod)
    assert res_hod_dash.status_code == 200


def test_rbac_unauthorized_roles_forbidden(
    client: TestClient,
    auth_headers_principal: dict,
    auth_headers_teacher: dict,
):
    # 1. Principal is forbidden (403)
    res_p = client.get("/data-import/modules", headers=auth_headers_principal)
    assert res_p.status_code == 403
    assert "Access restricted to System Administrators and Department Heads (HODs) only" in res_p.json()["detail"]

    # 2. Teacher is forbidden (403)
    res_t = client.get("/data-import/modules", headers=auth_headers_teacher)
    assert res_t.status_code == 403
    assert "Access restricted to System Administrators and Department Heads (HODs) only" in res_t.json()["detail"]

    # 3. Unauthenticated request is rejected (401)
    res_anon = client.get("/data-import/modules")
    assert res_anon.status_code == 401


def test_hod_restricted_from_institutional_root_modules(
    client: TestClient,
    test_secondary_admin: User,
    db_session: Session,
):
    from tests.conftest import make_auth_headers
    auth_hod = make_auth_headers(test_secondary_admin)

    csv_content = "code,name\nNEW_DEPT,New Dept\n"
    files = {"file": ("departments.csv", csv_content, "text/csv")}
    data = {
        "module_name": "departments",
        "mapping_config": json.dumps({"code": "code", "name": "name"}),
    }

    # HOD validating institutional root entity -> 403
    res_val = client.post("/data-import/validate", data=data, files=files, headers=auth_hod)
    assert res_val.status_code == 403
    assert "restricted to System Administrators" in res_val.json()["detail"]

    # HOD executing import for root entity -> 403
    res_exec = client.post("/data-import/execute", data=data, files=files, headers=auth_hod)
    assert res_exec.status_code == 403
    assert "restricted to System Administrators" in res_exec.json()["detail"]


def test_hod_departmental_scoping_and_cross_dept_isolation(
    client: TestClient,
    db_session: Session,
):
    from tests.conftest import make_auth_headers, _make_user
    from app.models.user import Role, AdminLevel

    dept_cs = Department(name="Computer Science & Engineering", code="CS")
    dept_mech = Department(name="Mechanical Engineering", code="MECH")
    db_session.add_all([dept_cs, dept_mech])
    db_session.commit()

    cls_cs = Class(name="CS-ALPHA", section="A", semester=1, department_id=dept_cs.id)
    db_session.add(cls_cs)
    db_session.commit()

    hod_cs = _make_user(
        db_session,
        name="CS HOD",
        email=None,
        username="cs_hod_user",
        role=Role.admin,
        admin_level=AdminLevel.secondary_admin,
        department=dept_cs.name,
    )
    hod_cs.department_id = dept_cs.id

    hod_mech = _make_user(
        db_session,
        name="MECH HOD",
        email=None,
        username="mech_hod_user",
        role=Role.admin,
        admin_level=AdminLevel.secondary_admin,
        department=dept_mech.name,
    )
    hod_mech.department_id = dept_mech.id
    db_session.commit()

    auth_cs = make_auth_headers(hod_cs)
    auth_mech = make_auth_headers(hod_mech)

    # 1. CS HOD validating students with MECH department code -> validation error
    csv_cross = "roll_number,name,class_name,department_code\nCS001,John Doe,CS-ALPHA,MECH\n"
    files = {"file": ("students.csv", csv_cross, "text/csv")}
    data = {
        "module_name": "students",
        "mapping_config": json.dumps({"roll_number": "roll_number", "name": "name", "class_name": "class_name", "department_code": "department_code"}),
    }
    res_cross = client.post("/data-import/validate", data=data, files=files, headers=auth_cs)
    assert res_cross.status_code == 200
    res_cross_json = res_cross.json()
    assert res_cross_json["error_rows"] == 1
    err_msgs = [e["message"] for e in res_cross_json["sample_results"][0]["errors"]]
    assert any("Department Head (HOD) is restricted to their own department 'CS'" in m for m in err_msgs)

    # 2. CS HOD executing valid import for CS
    csv_valid = "roll_number,name,class_name,department_code\nCS999,Jane CS,CS-ALPHA,CS\n"
    files_valid = {"file": ("students.csv", csv_valid, "text/csv")}
    res_exec = client.post("/data-import/execute", data=data, files=files_valid, headers=auth_cs)
    assert res_exec.status_code == 200
    cs_batch_uuid = res_exec.json()["batch_uuid"]

    # 3. MECH HOD attempting to view or rollback CS batch -> 403 Forbidden
    res_mech_view = client.get(f"/data-import/batches/{cs_batch_uuid}", headers=auth_mech)
    assert res_mech_view.status_code == 403
    assert "Access denied: batch belongs to another department" in res_mech_view.json()["detail"]

    res_mech_rb = client.post(f"/data-import/batches/{cs_batch_uuid}/rollback", headers=auth_mech)
    assert res_mech_rb.status_code == 403
    assert "Access denied: cannot rollback batch belonging to another department" in res_mech_rb.json()["detail"]

    # 4. CS HOD viewing own batch -> 200 OK
    res_cs_view = client.get(f"/data-import/batches/{cs_batch_uuid}", headers=auth_cs)
    assert res_cs_view.status_code == 200

