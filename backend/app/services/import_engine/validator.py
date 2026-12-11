import re
from datetime import datetime, date
from typing import List, Dict, Any, Tuple, Optional, Set
from sqlalchemy.orm import Session

from app.models.department import Department
from app.models.academic_calendar import AcademicYear, Semester
from app.models.campus_structure import CampusBlock, CampusFloor
from app.models.room import Room
from app.models.class_ import Class
from app.models.subject import Subject
from app.models.user import User, Role
from app.models.operational_staff import OperationalStaff
from app.models.student import Student
from app.services.import_engine.module_registry import get_module, ModuleDefinition, ModuleField

EMAIL_REGEX = re.compile(r"^[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+$")


class RowValidationResult:
    def __init__(self, row_number: int, raw_data: Dict[str, Any]):
        self.row_number = row_number
        self.raw_data = raw_data
        self.mapped_data: Dict[str, Any] = {}
        self.errors: List[Dict[str, str]] = []
        self.warnings: List[Dict[str, str]] = []
        self.status: str = "valid"  # 'valid', 'warning', 'error'
        self.is_existing: bool = False
        self.existing_id: Optional[int] = None

    def add_error(self, field: str, message: str, suggestion: str = ""):
        self.errors.append({"field": field, "message": message, "suggestion": suggestion})
        self.status = "error"

    def add_warning(self, field: str, message: str):
        self.warnings.append({"field": field, "message": message})
        if self.status != "error":
            self.status = "warning"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "row_number": self.row_number,
            "raw_data": self.raw_data,
            "mapped_data": self.mapped_data,
            "status": self.status,
            "errors": self.errors,
            "warnings": self.warnings,
            "is_existing": self.is_existing,
            "existing_id": self.existing_id,
        }


class ImportValidator:
    """Performs high-speed schema, type, foreign key reference, and duplicate validations."""

    def __init__(
        self,
        db: Session,
        module_id: str,
        mapping: Dict[str, str],
        hod_department_id: Optional[int] = None,
    ):
        self.db = db
        self.module_id = module_id
        self.module = get_module(module_id)
        if not self.module:
            raise ValueError(f"Unknown module '{module_id}'")
        self.mapping = mapping  # {app_field_name: uploaded_header_or_None}
        self.hod_department_id = hod_department_id
        self.hod_department_code: Optional[str] = None
        self.hod_department_name: Optional[str] = None
        self._ref_cache: Dict[str, Any] = {}

    def _preload_reference_data(self):
        """Pre-loads foreign-key reference caches in single queries to prevent N+1 overhead."""
        # Departments: code -> id
        depts = self.db.query(Department.id, Department.code, Department.name).all()
        self._ref_cache["departments_by_code"] = {d.code.upper(): d.id for d in depts if d.code}
        if self.hod_department_id:
            hod_d = next((d for d in depts if d.id == self.hod_department_id), None)
            if hod_d:
                self.hod_department_code = (hod_d.code or "").upper()
                self.hod_department_name = hod_d.name

        # Academic Years: name -> id
        ac_years = self.db.query(AcademicYear.id, AcademicYear.name).all()
        self._ref_cache["academic_years_by_name"] = {ay.name.upper(): ay.id for ay in ac_years if ay.name}

        # Campus Blocks: code -> id
        blocks = self.db.query(CampusBlock.id, CampusBlock.code).all()
        self._ref_cache["blocks_by_code"] = {b.code.upper(): b.id for b in blocks if b.code}

        # Rooms: room_number -> id
        rooms = self.db.query(Room.id, Room.room_number).all()
        self._ref_cache["rooms_by_number"] = {r.room_number.upper(): r.id for r in rooms if r.room_number}

        # Classes: name -> id and department_id
        classes = self.db.query(Class.id, Class.name, Class.department_id).all()
        self._ref_cache["classes_by_name"] = {c.name.upper(): c.id for c in classes if c.name}
        self._ref_cache["classes_dept_by_name"] = {c.name.upper(): c.department_id for c in classes if c.name}

        # Subjects: code -> id
        subjects = self.db.query(Subject.id, Subject.code).all()
        self._ref_cache["subjects_by_code"] = {s.code.upper(): s.id for s in subjects if s.code}

        # Faculty: email -> id (only users with role='teacher' or similar)
        teachers = self.db.query(User.id, User.email).all()
        self._ref_cache["teachers_by_email"] = {u.email.lower(): u.id for u in teachers if u.email}

        # Students: roll_number -> id
        students = self.db.query(Student.id, Student.roll_number).all()
        self._ref_cache["students_by_roll"] = {s.roll_number.upper(): s.id for s in students if s.roll_number}

    def _preload_existing_records(self) -> Dict[str, int]:
        """Preloads existing records for duplicate/update detection based on module unique key."""
        existing_map: Dict[str, int] = {}
        mod_id = self.module_id

        if mod_id == "departments":
            for d in self.db.query(Department.id, Department.code).all():
                if d.code:
                    existing_map[d.code.upper()] = d.id
        elif mod_id == "academic_years":
            for ay in self.db.query(AcademicYear.id, AcademicYear.name).all():
                if ay.name:
                    existing_map[ay.name.upper()] = ay.id
        elif mod_id == "campus_blocks":
            for b in self.db.query(CampusBlock.id, CampusBlock.code).all():
                if b.code:
                    existing_map[b.code.upper()] = b.id
        elif mod_id == "rooms":
            for r in self.db.query(Room.id, Room.room_number).all():
                if r.room_number:
                    existing_map[r.room_number.upper()] = r.id
        elif mod_id == "classes":
            for c in self.db.query(Class.id, Class.name).all():
                if c.name:
                    existing_map[c.name.upper()] = c.id
        elif mod_id == "subjects":
            for s in self.db.query(Subject.id, Subject.code).all():
                if s.code:
                    existing_map[s.code.upper()] = s.id
        elif mod_id == "faculty":
            for u in self.db.query(User.id, User.email).all():
                if u.email:
                    existing_map[u.email.lower()] = u.id
        elif mod_id == "operational_staff":
            for st in self.db.query(OperationalStaff.id, OperationalStaff.staff_id).all():
                if st.staff_id:
                    existing_map[st.staff_id.upper()] = st.id
        elif mod_id == "students":
            for st in self.db.query(Student.id, Student.roll_number).all():
                if st.roll_number:
                    existing_map[st.roll_number.upper()] = st.id

        return existing_map

    def validate_rows(self, rows: List[Dict[str, Any]]) -> List[RowValidationResult]:
        self._preload_reference_data()
        existing_records = self._preload_existing_records()

        results: List[RowValidationResult] = []
        seen_in_batch: Set[str] = set()

        for idx, raw_row in enumerate(rows, start=2):
            res = RowValidationResult(row_number=idx, raw_data=raw_row)
            mapped = {}

            # 1. Extract values according to mapping
            for f in self.module.fields:
                header = self.mapping.get(f.name)
                val = raw_row.get(header, "").strip() if header else ""

                # If HOD is importing and department_code is omitted, auto-default to HOD's department
                if f.name == "department_code" and (val is None or val == "") and self.hod_department_code:
                    val = self.hod_department_code

                # Required field check
                if f.required and (val is None or val == ""):
                    res.add_error(f.name, f"Required field '{f.label}' is missing or empty.", "Provide a non-empty value.")
                    continue

                if val == "":
                    mapped[f.name] = None
                    continue

                # Type parsing
                parsed_val, err = self._parse_field_type(f, val)
                if err:
                    res.add_error(f.name, err, f"Format expected: {f.type}")
                else:
                    mapped[f.name] = parsed_val

            res.mapped_data = mapped

            # 2. Module-specific Foreign Key validations
            self._validate_foreign_keys(res, mapped)

            # 3. Duplicate checks within batch and against DB
            unique_key_val = self._extract_unique_key_value(mapped)
            if unique_key_val:
                if unique_key_val in seen_in_batch:
                    res.add_error(
                        "duplicate_in_file",
                        f"Duplicate record with key '{unique_key_val}' found within the uploaded file.",
                        "Remove or consolidate duplicate rows in the spreadsheet.",
                    )
                else:
                    seen_in_batch.add(unique_key_val)

                if unique_key_val in existing_records:
                    res.is_existing = True
                    res.existing_id = existing_records[unique_key_val]

            results.append(res)

        return results

    def _extract_unique_key_value(self, mapped: Dict[str, Any]) -> Optional[str]:
        keys = self.module.unique_keys
        if not keys:
            return None
        parts = []
        for k in keys:
            val = mapped.get(k)
            if val is None or val == "":
                return None
            parts.append(str(val).strip().upper())
        return "::".join(parts)

    def _parse_field_type(self, field: ModuleField, val: str) -> Tuple[Any, Optional[str]]:
        t = field.type
        val_clean = val.strip()

        if t == "string":
            return val_clean, None

        elif t == "integer":
            try:
                # Handle possible float representations e.g. "60.0" from excel
                return int(float(val_clean)), None
            except ValueError:
                return None, f"'{val_clean}' is not a valid integer."

        elif t == "float":
            try:
                return float(val_clean), None
            except ValueError:
                return None, f"'{val_clean}' is not a valid decimal number."

        elif t == "boolean":
            lower = val_clean.lower()
            if lower in ["true", "1", "yes", "y", "t"]:
                return True, None
            elif lower in ["false", "0", "no", "n", "f"]:
                return False, None
            return None, f"'{val_clean}' must be a boolean ('true' or 'false')."

        elif t == "date":
            # Try ISO YYYY-MM-DD
            for fmt in ["%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%Y/%m/%d"]:
                try:
                    dt = datetime.strptime(val_clean, fmt).date()
                    return dt.isoformat(), None
                except ValueError:
                    continue
            return None, f"'{val_clean}' is not a valid date. Expected format: YYYY-MM-DD."

        elif t == "email":
            lower_email = val_clean.lower()
            if not EMAIL_REGEX.match(lower_email):
                return None, f"'{val_clean}' is not a valid email address."
            return lower_email, None

        elif t == "enum":
            lower_val = val_clean.lower()
            allowed = [v.lower() for v in (field.enum_values or [])]
            if lower_val not in allowed:
                return None, f"Invalid value '{val_clean}'. Must be one of: {', '.join(field.enum_values or [])}."
            return lower_val, None

        return val_clean, None

    def _validate_foreign_keys(self, res: RowValidationResult, mapped: Dict[str, Any]):
        mod_id = self.module_id

        # Department Code reference check
        dept_code = mapped.get("department_code")
        if dept_code:
            dept_key = str(dept_code).strip().upper()
            if dept_key not in self._ref_cache.get("departments_by_code", {}):
                res.add_error(
                    "department_code",
                    f"Department '{dept_code}' does not exist in the database.",
                    "Verify the department code or import departments first.",
                )
            elif self.hod_department_id and self.hod_department_code and dept_key != self.hod_department_code:
                res.add_error(
                    "department_code",
                    f"Department Head (HOD) is restricted to their own department '{self.hod_department_code}'. Record belongs to '{dept_code}'.",
                    f"Change department code to '{self.hod_department_code}' or contact the System Administrator.",
                )

        # Academic Year reference check
        ac_year = mapped.get("academic_year_name")
        if ac_year:
            ac_key = str(ac_year).strip().upper()
            if ac_key not in self._ref_cache.get("academic_years_by_name", {}):
                res.add_error(
                    "academic_year_name",
                    f"Academic Year '{ac_year}' does not exist in the database.",
                    "Import or configure the Academic Year first.",
                )

        # Campus Block reference check
        block_code = mapped.get("block_code")
        if block_code:
            blk_key = str(block_code).strip().upper()
            if blk_key not in self._ref_cache.get("blocks_by_code", {}):
                res.add_warning("block_code", f"Campus Block '{block_code}' not found; block association will be skipped.")

        # Class reference check
        class_name = mapped.get("class_name")
        if class_name:
            cls_key = str(class_name).strip().upper()
            if cls_key not in self._ref_cache.get("classes_by_name", {}):
                res.add_error(
                    "class_name",
                    f"Class '{class_name}' does not exist in the database.",
                    "Import classes first before students or attendance.",
                )
            elif self.hod_department_id:
                class_dept = self._ref_cache.get("classes_dept_by_name", {}).get(cls_key)
                if class_dept and class_dept != self.hod_department_id:
                    res.add_error(
                        "class_name",
                        f"Class '{class_name}' belongs to another department.",
                        f"HOD can only import data for classes belonging to '{self.hod_department_code}'.",
                    )

        # Subject reference check
        sub_code = mapped.get("subject_code")
        if sub_code:
            sub_key = str(sub_code).strip().upper()
            if sub_key not in self._ref_cache.get("subjects_by_code", {}):
                res.add_error(
                    "subject_code",
                    f"Subject '{sub_code}' does not exist in the database.",
                    "Import subjects first.",
                )

        # Faculty email reference check
        teacher_email = mapped.get("faculty_email")
        if teacher_email:
            t_key = str(teacher_email).strip().lower()
            if t_key not in self._ref_cache.get("teachers_by_email", {}):
                res.add_error(
                    "faculty_email",
                    f"Faculty with email '{teacher_email}' not found.",
                    "Ensure the faculty user is registered or import faculty first.",
                )

        # Student roll number reference check
        student_roll = mapped.get("student_roll_number")
        if student_roll:
            s_key = str(student_roll).strip().upper()
            if s_key not in self._ref_cache.get("students_by_roll", {}):
                res.add_error(
                    "student_roll_number",
                    f"Student with roll number '{student_roll}' not found.",
                    "Ensure students are registered before importing enrollments or attendance.",
                )
