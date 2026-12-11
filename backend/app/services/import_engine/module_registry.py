from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field


class ModuleField(BaseModel):
    name: str
    label: str
    type: str  # 'string', 'integer', 'float', 'boolean', 'date', 'email', 'enum'
    required: bool = False
    is_unique: bool = False
    description: str = ""
    aliases: List[str] = Field(default_factory=list)
    enum_values: Optional[List[str]] = None


class ModuleDefinition(BaseModel):
    id: str
    label: str
    category: str  # institutional_structure, academic_operations, people_and_enrollment, academic_records
    category_label: str
    description: str
    prerequisites: List[str] = Field(default_factory=list)
    unique_keys: List[str] = Field(default_factory=list)
    fields: List[ModuleField]
    sample_data: Dict[str, Any]
    allow_update: bool = True
    supports_rollback: bool = True


MODULE_DEFINITIONS: List[ModuleDefinition] = [
    # ── Institutional Structure ──────────────────────────────────────────────
    ModuleDefinition(
        id="departments",
        label="Departments",
        category="institutional_structure",
        category_label="Institutional Structure",
        description="Academic disciplines and operational departments",
        prerequisites=[],
        unique_keys=["code"],
        fields=[
            ModuleField(
                name="code",
                label="Department Code",
                type="string",
                required=True,
                is_unique=True,
                description="Unique uppercase identifier (e.g. CSE, ECE, MECH)",
                aliases=["dept_code", "department_code", "dept", "department_id", "code"],
            ),
            ModuleField(
                name="name",
                label="Department Name",
                type="string",
                required=True,
                description="Full title of the department",
                aliases=["dept_name", "department_name", "department", "title", "name"],
            ),
        ],
        sample_data={"code": "CSE", "name": "Computer Science and Engineering"},
    ),
    ModuleDefinition(
        id="academic_years",
        label="Academic Years",
        category="institutional_structure",
        category_label="Institutional Structure",
        description="Institutional academic session periods and calendar bounds",
        prerequisites=[],
        unique_keys=["year_name"],
        fields=[
            ModuleField(
                name="year_name",
                label="Academic Year",
                type="string",
                required=True,
                is_unique=True,
                description="Session format e.g. 2024-2025",
                aliases=["year", "academic_year", "session", "ac_year", "name"],
            ),
            ModuleField(
                name="start_date",
                label="Start Date",
                type="date",
                required=True,
                description="Commencement date (YYYY-MM-DD)",
                aliases=["start", "commencement_date", "start_date"],
            ),
            ModuleField(
                name="end_date",
                label="End Date",
                type="date",
                required=True,
                description="Completion date (YYYY-MM-DD)",
                aliases=["end", "completion_date", "end_date"],
            ),
            ModuleField(
                name="is_active",
                label="Is Active",
                type="boolean",
                required=False,
                description="Set true if current active institutional session",
                aliases=["active", "is_active", "current"],
            ),
        ],
        sample_data={
            "year_name": "2024-2025",
            "start_date": "2024-06-01",
            "end_date": "2025-05-31",
            "is_active": "true",
        },
    ),
    ModuleDefinition(
        id="semesters",
        label="Semesters",
        category="institutional_structure",
        category_label="Institutional Structure",
        description="Term semesters linked to academic years",
        prerequisites=["academic_years"],
        unique_keys=["academic_year_name", "semester_number"],
        fields=[
            ModuleField(
                name="academic_year_name",
                label="Academic Year",
                type="string",
                required=True,
                description="Target academic year name (e.g. 2024-2025)",
                aliases=["academic_year", "year_name", "year"],
            ),
            ModuleField(
                name="semester_number",
                label="Semester Number",
                type="integer",
                required=True,
                description="Semester ordinal (1 to 8)",
                aliases=["sem", "semester", "term", "semester_num"],
            ),
            ModuleField(
                name="start_date",
                label="Start Date",
                type="date",
                required=False,
                description="Term start date (YYYY-MM-DD)",
                aliases=["start", "term_start"],
            ),
            ModuleField(
                name="end_date",
                label="End Date",
                type="date",
                required=False,
                description="Term end date (YYYY-MM-DD)",
                aliases=["end", "term_end"],
            ),
            ModuleField(
                name="is_active",
                label="Is Active",
                type="boolean",
                required=False,
                description="Active semester flag",
                aliases=["active", "is_active"],
            ),
        ],
        sample_data={
            "academic_year_name": "2024-2025",
            "semester_number": "1",
            "start_date": "2024-06-15",
            "end_date": "2024-11-30",
            "is_active": "true",
        },
    ),
    ModuleDefinition(
        id="campus_blocks",
        label="Campus Blocks & Buildings",
        category="institutional_structure",
        category_label="Institutional Structure",
        description="Physical campus buildings and structural blocks",
        prerequisites=[],
        unique_keys=["code"],
        fields=[
            ModuleField(
                name="code",
                label="Block Code",
                type="string",
                required=True,
                is_unique=True,
                description="Unique building code (e.g. BLOCK-A, TECH-1)",
                aliases=["block_code", "building_code", "block", "code"],
            ),
            ModuleField(
                name="name",
                label="Block Name",
                type="string",
                required=True,
                description="Descriptive building name",
                aliases=["block_name", "building_name", "building", "name"],
            ),
            ModuleField(
                name="description",
                label="Description",
                type="string",
                required=False,
                description="Wings, facilities or department occupants",
                aliases=["desc", "notes", "description"],
            ),
        ],
        sample_data={
            "code": "MAIN-A",
            "name": "Main Academic Block A",
            "description": "Technology & Science Wings",
        },
    ),
    ModuleDefinition(
        id="campus_floors",
        label="Campus Floors",
        category="institutional_structure",
        category_label="Institutional Structure",
        description="Floor levels residing in campus blocks",
        prerequisites=["campus_blocks"],
        unique_keys=["block_code", "floor_number"],
        fields=[
            ModuleField(
                name="block_code",
                label="Block Code",
                type="string",
                required=True,
                description="Parent campus block code",
                aliases=["block", "building_code", "block_code"],
            ),
            ModuleField(
                name="floor_number",
                label="Floor Number",
                type="integer",
                required=True,
                description="Floor level (0 for Ground, 1 for First, etc.)",
                aliases=["floor", "level", "floor_number", "floor_no"],
            ),
            ModuleField(
                name="name",
                label="Floor Name",
                type="string",
                required=False,
                description="Optional friendly name (e.g. Ground Floor, Labs)",
                aliases=["floor_name", "name"],
            ),
        ],
        sample_data={"block_code": "MAIN-A", "floor_number": "1", "name": "First Floor"},
    ),
    ModuleDefinition(
        id="rooms",
        label="Rooms & Facilities",
        category="institutional_structure",
        category_label="Institutional Structure",
        description="Classrooms, laboratories, seminar halls, and faculty rooms",
        prerequisites=["campus_blocks"],
        unique_keys=["room_number"],
        fields=[
            ModuleField(
                name="room_number",
                label="Room Number",
                type="string",
                required=True,
                is_unique=True,
                description="Unique room tag (e.g. A-101, LAB-3)",
                aliases=["room", "room_no", "hall_number", "facility_no", "room_number"],
            ),
            ModuleField(
                name="capacity",
                label="Seating Capacity",
                type="integer",
                required=True,
                description="Total student seating capacity",
                aliases=["seats", "intake", "seating_capacity", "capacity"],
            ),
            ModuleField(
                name="room_type",
                label="Room Type",
                type="enum",
                required=False,
                enum_values=["lecture", "lab", "seminar", "auditorium"],
                description="lecture, lab, seminar, or auditorium",
                aliases=["type", "room_type", "category"],
            ),
            ModuleField(
                name="block_code",
                label="Block Code",
                type="string",
                required=False,
                description="Optional block code",
                aliases=["block", "building", "block_code"],
            ),
            ModuleField(
                name="floor_number",
                label="Floor Number",
                type="integer",
                required=False,
                description="Optional floor level",
                aliases=["floor", "floor_number"],
            ),
            ModuleField(
                name="department_code",
                label="Department Code",
                type="string",
                required=False,
                description="Optional owning department",
                aliases=["dept", "department", "department_code"],
            ),
        ],
        sample_data={
            "room_number": "A-101",
            "capacity": "60",
            "room_type": "lecture",
            "block_code": "MAIN-A",
            "floor_number": "1",
            "department_code": "CSE",
        },
    ),

    # ── Academic Operations ──────────────────────────────────────────────────
    ModuleDefinition(
        id="classes",
        label="Classes & Sections",
        category="academic_operations",
        category_label="Academic Operations",
        description="Departmental cohort classes, semesters, and sections",
        prerequisites=["departments"],
        unique_keys=["department_code", "name", "section", "batch"],
        fields=[
            ModuleField(
                name="name",
                label="Class Name",
                type="string",
                required=True,
                description="Class label (e.g. CSE-3A or III-CSE)",
                aliases=["class_name", "class", "name"],
            ),
            ModuleField(
                name="department_code",
                label="Department Code",
                type="string",
                required=True,
                description="Parent department code (e.g. CSE)",
                aliases=["dept", "department", "department_code"],
            ),
            ModuleField(
                name="semester",
                label="Semester",
                type="integer",
                required=True,
                description="Current semester (1 to 8)",
                aliases=["sem", "term", "semester"],
            ),
            ModuleField(
                name="section",
                label="Section",
                type="string",
                required=False,
                description="Section letter (e.g. A, B, C)",
                aliases=["sec", "section"],
            ),
            ModuleField(
                name="batch",
                label="Batch / Admission Year",
                type="string",
                required=False,
                description="Batch admission year (e.g. 2024)",
                aliases=["batch_year", "admission_batch", "batch"],
            ),
            ModuleField(
                name="capacity",
                label="Class Capacity",
                type="integer",
                required=False,
                description="Expected student intake (default 60)",
                aliases=["seats", "intake", "capacity"],
            ),
            ModuleField(
                name="default_room_number",
                label="Default Room Number",
                type="string",
                required=False,
                description="Dedicated base classroom (auto-reconciled)",
                aliases=["room", "default_room", "classroom", "default_room_number"],
            ),
        ],
        sample_data={
            "name": "CSE-3A",
            "department_code": "CSE",
            "semester": "3",
            "section": "A",
            "batch": "2024",
            "capacity": "60",
            "default_room_number": "A-101",
        },
    ),
    ModuleDefinition(
        id="subjects",
        label="Subjects & Courses",
        category="academic_operations",
        category_label="Academic Operations",
        description="Curriculum subjects, theory/lab types, credits, and weekly hours",
        prerequisites=["departments"],
        unique_keys=["code"],
        fields=[
            ModuleField(
                name="code",
                label="Subject Code",
                type="string",
                required=True,
                is_unique=True,
                description="Official subject code (e.g. CS301)",
                aliases=["subject_code", "course_code", "sub_code", "code"],
            ),
            ModuleField(
                name="name",
                label="Subject Name",
                type="string",
                required=True,
                description="Full course subject title",
                aliases=["subject_name", "course_name", "subject", "title", "name"],
            ),
            ModuleField(
                name="department_code",
                label="Department Code",
                type="string",
                required=True,
                description="Offering department code",
                aliases=["dept", "department", "department_code"],
            ),
            ModuleField(
                name="subject_type",
                label="Subject Type",
                type="enum",
                required=False,
                enum_values=["theory", "lab"],
                description="theory or lab",
                aliases=["type", "subject_type"],
            ),
            ModuleField(
                name="credits",
                label="Credits",
                type="integer",
                required=False,
                description="Course credit weight (default 3)",
                aliases=["credit_hours", "credit", "credits"],
            ),
            ModuleField(
                name="hours_per_week",
                label="Hours Per Week",
                type="integer",
                required=False,
                description="Weekly lecture/practical hours (default 4)",
                aliases=["hours", "contact_hours", "hours_per_week"],
            ),
        ],
        sample_data={
            "code": "CS301",
            "name": "Data Structures & Algorithms",
            "department_code": "CSE",
            "subject_type": "theory",
            "credits": "4",
            "hours_per_week": "4",
        },
    ),
    ModuleDefinition(
        id="timetables",
        label="Timetable Schedules",
        category="academic_operations",
        category_label="Academic Operations",
        description="Weekly timetable slots linking class, day, period, subject, faculty & room",
        prerequisites=["departments", "classes", "subjects", "faculty", "rooms"],
        unique_keys=["department_code", "class_name", "day_of_week", "period_number"],
        fields=[
            ModuleField(
                name="department_code",
                label="Department Code",
                type="string",
                required=True,
                description="Department code",
                aliases=["dept", "department", "department_code"],
            ),
            ModuleField(
                name="class_name",
                label="Class Name",
                type="string",
                required=True,
                description="Target class name",
                aliases=["class", "class_name"],
            ),
            ModuleField(
                name="day_of_week",
                label="Day of Week",
                type="string",
                required=True,
                description="Monday to Saturday or 0 to 5",
                aliases=["day", "weekday", "day_name", "day_of_week"],
            ),
            ModuleField(
                name="period_number",
                label="Period Number",
                type="integer",
                required=True,
                description="Period slot number (1 to 8)",
                aliases=["period", "hour", "slot", "period_number"],
            ),
            ModuleField(
                name="subject_code",
                label="Subject Code",
                type="string",
                required=True,
                description="Taught subject code",
                aliases=["subject", "course_code", "subject_code"],
            ),
            ModuleField(
                name="faculty_email",
                label="Faculty Email",
                type="email",
                required=True,
                description="Assigned instructor email",
                aliases=["faculty", "teacher_email", "teacher", "faculty_email"],
            ),
            ModuleField(
                name="room_number",
                label="Room Number",
                type="string",
                required=False,
                description="Room where session takes place",
                aliases=["room", "classroom", "room_number"],
            ),
        ],
        sample_data={
            "department_code": "CSE",
            "class_name": "CSE-3A",
            "day_of_week": "Monday",
            "period_number": "1",
            "subject_code": "CS301",
            "faculty_email": "prof.alan@college.edu",
            "room_number": "A-101",
        },
    ),

    # ── People and Enrollment ────────────────────────────────────────────────
    ModuleDefinition(
        id="faculty",
        label="Faculty & Teachers",
        category="people_and_enrollment",
        category_label="People and Enrollment",
        description="Teaching faculty members, educators, and course instructors",
        prerequisites=["departments"],
        unique_keys=["email"],
        fields=[
            ModuleField(
                name="email",
                label="Email Address",
                type="email",
                required=True,
                is_unique=True,
                description="Primary login institutional email",
                aliases=["mail", "faculty_email", "user_email", "email"],
            ),
            ModuleField(
                name="name",
                label="Full Name",
                type="string",
                required=True,
                description="Official faculty full name",
                aliases=["faculty_name", "teacher_name", "full_name", "name"],
            ),
            ModuleField(
                name="department_code",
                label="Department Code",
                type="string",
                required=True,
                description="Assigned academic department code",
                aliases=["dept", "department", "department_code"],
            ),
            ModuleField(
                name="phone_number",
                label="Phone Number",
                type="string",
                required=False,
                description="Contact mobile or phone number",
                aliases=["phone", "mobile", "contact", "phone_number"],
            ),
            ModuleField(
                name="max_leaves",
                label="Annual Leave Allowance",
                type="integer",
                required=False,
                description="Default annual paid leave balance (default 12)",
                aliases=["leave_allowance", "leaves", "max_leaves"],
            ),
        ],
        sample_data={
            "email": "prof.alan@college.edu",
            "name": "Dr. Alan Turing",
            "department_code": "CSE",
            "phone_number": "9876543210",
            "max_leaves": "12",
        },
    ),
    ModuleDefinition(
        id="operational_staff",
        label="Operational & Support Staff",
        category="people_and_enrollment",
        category_label="People and Enrollment",
        description="Non-teaching operational personnel, drivers, security, lab technicians",
        prerequisites=[],
        unique_keys=["staff_id"],
        fields=[
            ModuleField(
                name="staff_id",
                label="Staff ID",
                type="string",
                required=True,
                is_unique=True,
                description="Unique employee badge/staff ID",
                aliases=["emp_id", "employee_id", "staff_code", "staff_id"],
            ),
            ModuleField(
                name="first_name",
                label="First Name",
                type="string",
                required=True,
                description="Staff member's first name",
                aliases=["name", "fname", "first_name"],
            ),
            ModuleField(
                name="last_name",
                label="Last Name",
                type="string",
                required=False,
                description="Staff member's last name/surname",
                aliases=["lname", "surname", "last_name"],
            ),
            ModuleField(
                name="email",
                label="Email Address",
                type="email",
                required=False,
                is_unique=True,
                description="Optional email address",
                aliases=["mail", "email"],
            ),
            ModuleField(
                name="phone_number",
                label="Phone Number",
                type="string",
                required=False,
                description="Contact mobile number",
                aliases=["phone", "mobile", "phone_number"],
            ),
            ModuleField(
                name="staff_category",
                label="Staff Category",
                type="enum",
                required=False,
                enum_values=["driver", "security", "maintenance", "peon", "lab_assistant", "other"],
                description="driver, security, maintenance, peon, lab_assistant, other",
                aliases=["category", "role", "staff_category"],
            ),
            ModuleField(
                name="employment_status",
                label="Employment Status",
                type="enum",
                required=False,
                enum_values=["active", "inactive", "on_leave"],
                description="active, inactive, on_leave",
                aliases=["status", "employment_status"],
            ),
            ModuleField(
                name="shift_type",
                label="Shift Type",
                type="enum",
                required=False,
                enum_values=["morning", "evening", "night", "general"],
                description="morning, evening, night, general",
                aliases=["shift", "shift_type"],
            ),
        ],
        sample_data={
            "staff_id": "STF-101",
            "first_name": "Ravi",
            "last_name": "Kumar",
            "email": "ravi.k@college.edu",
            "phone_number": "9845012345",
            "staff_category": "lab_assistant",
            "shift_type": "general",
        },
    ),
    ModuleDefinition(
        id="students",
        label="Students",
        category="people_and_enrollment",
        category_label="People and Enrollment",
        description="Student master records, cohort class affiliations, and university register numbers",
        prerequisites=["departments", "classes"],
        unique_keys=["roll_number"],
        fields=[
            ModuleField(
                name="roll_number",
                label="Student Roll Number",
                type="string",
                required=True,
                is_unique=True,
                description="Unique institution roll number (e.g. 24CS001)",
                aliases=["roll_no", "rollno", "student_id", "id_number", "roll_number"],
            ),
            ModuleField(
                name="name",
                label="Full Name",
                type="string",
                required=True,
                description="Student's official registered full name",
                aliases=["student_name", "full_name", "student", "name"],
            ),
            ModuleField(
                name="class_name",
                label="Class Name",
                type="string",
                required=True,
                description="Enrolled class cohort name (e.g. CSE-3A)",
                aliases=["class", "section_class", "class_name"],
            ),
            ModuleField(
                name="department_code",
                label="Department Code",
                type="string",
                required=True,
                description="Parent department code",
                aliases=["dept", "department", "department_code"],
            ),
            ModuleField(
                name="register_number",
                label="University Register Number",
                type="string",
                required=False,
                is_unique=True,
                description="Official university exam register number",
                aliases=["reg_no", "register_no", "reg_number", "university_reg_no", "register_number"],
            ),
            ModuleField(
                name="admission_year",
                label="Admission Year",
                type="integer",
                required=False,
                description="Year admitted to college (e.g. 2024)",
                aliases=["admission", "batch", "admission_year"],
            ),
        ],
        sample_data={
            "roll_number": "24CS001",
            "name": "Aditya Verma",
            "class_name": "CSE-3A",
            "department_code": "CSE",
            "register_number": "910024104001",
            "admission_year": "2024",
        },
    ),
    ModuleDefinition(
        id="student_enrollments",
        label="Course Enrollments",
        category="people_and_enrollment",
        category_label="People and Enrollment",
        description="Student registration in specific academic subjects and sessions",
        prerequisites=["students", "subjects", "academic_years"],
        unique_keys=["student_roll_number", "subject_code", "academic_year_name"],
        fields=[
            ModuleField(
                name="student_roll_number",
                label="Student Roll Number",
                type="string",
                required=True,
                description="Registered student roll number",
                aliases=["roll_number", "roll_no", "student", "student_roll_number"],
            ),
            ModuleField(
                name="subject_code",
                label="Subject Code",
                type="string",
                required=True,
                description="Registered course subject code",
                aliases=["subject", "course_code", "subject_code"],
            ),
            ModuleField(
                name="academic_year_name",
                label="Academic Year",
                type="string",
                required=True,
                description="Target academic session",
                aliases=["academic_year", "year", "academic_year_name"],
            ),
            ModuleField(
                name="semester_number",
                label="Semester Number",
                type="integer",
                required=False,
                description="Enrollment semester number (1 to 8)",
                aliases=["semester", "sem", "semester_number"],
            ),
        ],
        sample_data={
            "student_roll_number": "24CS001",
            "subject_code": "CS301",
            "academic_year_name": "2024-2025",
            "semester_number": "3",
        },
    ),

    # ── Academic Records ─────────────────────────────────────────────────────
    ModuleDefinition(
        id="attendance",
        label="Student Attendance Records",
        category="academic_records",
        category_label="Academic Records",
        description="Historical or batch period-wise attendance records",
        prerequisites=["classes", "students", "subjects", "faculty"],
        unique_keys=["student_roll_number", "attendance_date", "period_number"],
        fields=[
            ModuleField(
                name="class_name",
                label="Class Name",
                type="string",
                required=True,
                description="Class cohort name",
                aliases=["class", "class_name"],
            ),
            ModuleField(
                name="student_roll_number",
                label="Student Roll Number",
                type="string",
                required=True,
                description="Student roll number",
                aliases=["roll_number", "roll_no", "student", "student_roll_number"],
            ),
            ModuleField(
                name="attendance_date",
                label="Attendance Date",
                type="date",
                required=True,
                description="Session date (YYYY-MM-DD)",
                aliases=["date", "attendance_date"],
            ),
            ModuleField(
                name="period_number",
                label="Period Number",
                type="integer",
                required=True,
                description="Period slot number (1 to 8)",
                aliases=["period", "hour", "period_number"],
            ),
            ModuleField(
                name="status",
                label="Attendance Status",
                type="enum",
                required=True,
                enum_values=["present", "absent", "late", "od"],
                description="present, absent, late, or od",
                aliases=["attendance_status", "state", "status"],
            ),
            ModuleField(
                name="subject_code",
                label="Subject Code",
                type="string",
                required=False,
                description="Optional subject code",
                aliases=["subject", "course_code", "subject_code"],
            ),
            ModuleField(
                name="faculty_email",
                label="Faculty Email",
                type="email",
                required=False,
                description="Instructor who verified the session",
                aliases=["faculty", "teacher", "faculty_email"],
            ),
        ],
        sample_data={
            "class_name": "CSE-3A",
            "student_roll_number": "24CS001",
            "attendance_date": "2024-10-01",
            "period_number": "1",
            "status": "present",
            "subject_code": "CS301",
            "faculty_email": "prof.alan@college.edu",
        },
    ),
]

_MODULE_DICT: Dict[str, ModuleDefinition] = {m.id: m for m in MODULE_DEFINITIONS}


def get_module(module_id: str) -> Optional[ModuleDefinition]:
    return _MODULE_DICT.get(module_id)


def get_all_modules() -> List[ModuleDefinition]:
    return MODULE_DEFINITIONS


def suggest_mapping(module_id: str, uploaded_headers: List[str]) -> Dict[str, Optional[str]]:
    """
    Given an uploaded spreadsheet's headers, automatically suggests field mapping
    for the selected module based on exact matches and known aliases.
    Returns: {app_field_name: matched_uploaded_header_or_None}
    """
    module = get_module(module_id)
    if not module:
        return {}

    mapping: Dict[str, Optional[str]] = {}
    normalized_uploaded = {h.strip().lower().replace(" ", "_").replace("-", "_"): h for h in uploaded_headers}

    for f in module.fields:
        matched_header = None
        
        # 1. Exact field name match
        norm_fname = f.name.lower().replace(" ", "_").replace("-", "_")
        if norm_fname in normalized_uploaded:
            matched_header = normalized_uploaded[norm_fname]
        else:
            # 2. Check aliases
            for alias in f.aliases:
                norm_alias = alias.lower().replace(" ", "_").replace("-", "_")
                if norm_alias in normalized_uploaded:
                    matched_header = normalized_uploaded[norm_alias]
                    break

        mapping[f.name] = matched_header

    return mapping


def get_topological_import_order() -> List[str]:
    """Returns modules in guaranteed safe dependency sequence."""
    return [
        "departments",
        "academic_years",
        "semesters",
        "campus_blocks",
        "campus_floors",
        "rooms",
        "classes",
        "subjects",
        "faculty",
        "operational_staff",
        "students",
        "student_enrollments",
        "timetables",
        "attendance",
    ]
