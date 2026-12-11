import logging
from datetime import datetime, timezone, date
from typing import List, Dict, Any, Optional
from sqlalchemy.orm import Session
from fastapi import HTTPException

from app.core.security import hash_password
from app.models.data_import import (
    ImportBatch, ImportBatchRow, ImportBatchStatus, ImportRowStatus, ImportMode
)
from app.models.department import Department
from app.models.academic_calendar import AcademicYear, Semester
from app.models.campus_structure import CampusBlock, CampusFloor
from app.models.room import Room, RoomType
from app.models.class_ import Class
from app.models.subject import Subject, SubjectType
from app.models.user import User, Role
from app.models.operational_staff import OperationalStaff, StaffCategory, EmploymentStatus, ShiftType
from app.models.student import Student
from app.models.student_enrollment import StudentEnrollment
from app.models.timetable import TimetableSlot
from app.models.student_attendance import (
    AttendanceSession, StudentAttendance, AttendanceType, SessionStatus, StudentAttendanceStatus
)
from app.services.import_engine.validator import RowValidationResult

logger = logging.getLogger(__name__)


class ImportExecutor:
    """Executes validated batch imports into the database using chunked transactions."""

    def __init__(self, db: Session, batch: ImportBatch):
        self.db = db
        self.batch = batch
        self.module_id = batch.module_name
        self.mode = batch.import_mode

    def execute(
        self,
        validation_results: List[RowValidationResult],
        dry_run: bool = False,
        skip_invalid: bool = True,
    ) -> Dict[str, Any]:
        has_errors = any(r.status == "error" for r in validation_results)
        if has_errors and not skip_invalid:
            raise HTTPException(
                status_code=400,
                detail="Batch contains validation errors and 'skip_invalid' is not enabled. Import aborted.",
            )

        # Dry run analysis
        if dry_run:
            return self._calculate_dry_run_summary(validation_results)

        self.batch.status = ImportBatchStatus.PROCESSING.value
        self.batch.started_at = datetime.now(timezone.utc)
        self.db.commit()

        created_cnt = 0
        updated_cnt = 0
        skipped_cnt = 0
        error_cnt = 0
        warning_cnt = 0

        # Pre-cache reference lookups needed for entity instantiation
        dept_cache = {d.code.upper(): d.id for d in self.db.query(Department.id, Department.code).all() if d.code}
        ac_cache = {ay.name.upper(): ay.id for ay in self.db.query(AcademicYear.id, AcademicYear.name).all() if ay.name}
        block_cache = {b.code.upper(): b.id for b in self.db.query(CampusBlock.id, CampusBlock.code).all() if b.code}
        room_cache = {r.room_number.upper(): r for r in self.db.query(Room).all() if r.room_number}
        class_cache = {c.name.upper(): c for c in self.db.query(Class).all() if c.name}
        subject_cache = {s.code.upper(): s.id for s in self.db.query(Subject.id, Subject.code).all() if s.code}
        user_cache = {u.email.lower(): u.id for u in self.db.query(User.id, User.email).all() if u.email}
        student_cache = {st.roll_number.upper(): st for st in self.db.query(Student).all() if st.roll_number}

        pending_class_room_reconciliations = []

        try:
            for r in validation_results:
                if r.status == "error":
                    error_cnt += 1
                    batch_row = ImportBatchRow(
                        batch_id=self.batch.id,
                        row_number=r.row_number,
                        raw_data=r.raw_data,
                        status=ImportRowStatus.ERROR.value,
                        action_taken="none",
                        errors=r.errors,
                        warnings=r.warnings,
                    )
                    self.db.add(batch_row)
                    continue

                if r.warnings:
                    warning_cnt += 1

                mapped = r.mapped_data
                action = "skipped"
                target_id = None
                target_type = self.module_id

                # Handle based on import mode and existence
                if r.is_existing:
                    if self.mode == ImportMode.INSERT_ONLY.value:
                        action = "skipped"
                        skipped_cnt += 1
                    else:  # update_existing or upsert
                        target_id = self._update_entity(
                            r.existing_id, mapped, dept_cache, ac_cache, block_cache, room_cache, class_cache
                        )
                        action = "updated"
                        updated_cnt += 1
                else:
                    if self.mode == ImportMode.UPDATE_EXISTING.value:
                        action = "skipped"
                        skipped_cnt += 1
                    else:  # insert_only or upsert
                        target_id, extra_reconcile = self._create_entity(
                            mapped, dept_cache, ac_cache, block_cache, room_cache, class_cache, subject_cache, user_cache, student_cache
                        )
                        if extra_reconcile:
                            pending_class_room_reconciliations.append(extra_reconcile)
                        action = "created"
                        created_cnt += 1

                batch_row = ImportBatchRow(
                    batch_id=self.batch.id,
                    row_number=r.row_number,
                    raw_data=r.raw_data,
                    status=ImportRowStatus.CREATED.value if action == "created" else (
                        ImportRowStatus.UPDATED.value if action == "updated" else ImportRowStatus.SKIPPED.value
                    ),
                    action_taken=action,
                    target_entity_id=target_id,
                    target_entity_type=target_type,
                    errors=r.errors or None,
                    warnings=r.warnings or None,
                )
                self.db.add(batch_row)

            # Flush rows and newly created entities
            self.db.flush()

            # Second-pass reconciliation for classes <-> rooms circular dependency
            for class_id, room_number in pending_class_room_reconciliations:
                rm = room_cache.get(room_number.upper())
                if rm and rm.primary_class_id is None:
                    rm.primary_class_id = class_id

            # Commit batch changes
            self.db.commit()

            # Update batch metadata
            self.batch.total_rows = len(validation_results)
            self.batch.valid_rows = len(validation_results) - error_cnt
            self.batch.created_count = created_cnt
            self.batch.updated_count = updated_cnt
            self.batch.skipped_count = skipped_cnt
            self.batch.error_count = error_cnt
            self.batch.warning_count = warning_cnt
            self.batch.completed_at = datetime.now(timezone.utc)
            self.batch.status = (
                ImportBatchStatus.COMPLETED_WITH_WARNINGS.value
                if (warning_cnt > 0 or error_cnt > 0)
                else ImportBatchStatus.COMPLETED.value
            )
            self.db.commit()

        except Exception as e:
            self.db.rollback()
            logger.exception("Import execution failed for batch %s: %s", self.batch.batch_uuid, e)
            self.batch.status = ImportBatchStatus.FAILED.value
            self.batch.error_details = {"exception": str(e)}
            self.batch.completed_at = datetime.now(timezone.utc)
            self.db.commit()
            raise HTTPException(status_code=500, detail=f"Database execution error: {str(e)}")

        return {
            "batch_uuid": self.batch.batch_uuid,
            "status": self.batch.status,
            "total_rows": self.batch.total_rows,
            "created_count": created_cnt,
            "updated_count": updated_cnt,
            "skipped_count": skipped_cnt,
            "error_count": error_cnt,
            "warning_count": warning_cnt,
            "completed_at": self.batch.completed_at.isoformat() if self.batch.completed_at else None,
        }

    def _calculate_dry_run_summary(self, validation_results: List[RowValidationResult]) -> Dict[str, Any]:
        created = 0
        updated = 0
        skipped = 0
        errors = 0
        warnings = 0

        for r in validation_results:
            if r.status == "error":
                errors += 1
                continue
            if r.warnings:
                warnings += 1

            if r.is_existing:
                if self.mode == ImportMode.INSERT_ONLY.value:
                    skipped += 1
                else:
                    updated += 1
            else:
                if self.mode == ImportMode.UPDATE_EXISTING.value:
                    skipped += 1
                else:
                    created += 1

        return {
            "dry_run": True,
            "total_rows": len(validation_results),
            "created_count": created,
            "updated_count": updated,
            "skipped_count": skipped,
            "error_count": errors,
            "warning_count": warnings,
            "sample_rows": [r.to_dict() for r in validation_results[:10]],
        }

    def _create_entity(self, mapped: Dict[str, Any], dept_cache, ac_cache, block_cache, room_cache, class_cache, subject_cache, user_cache, student_cache):
        mod = self.module_id
        extra_reconcile = None

        if mod == "departments":
            dept = Department(
                code=mapped["code"].upper(),
                name=mapped["name"],
            )
            self.db.add(dept)
            self.db.flush()
            dept_cache[dept.code.upper()] = dept.id
            return dept.id, None

        elif mod == "academic_years":
            ay = AcademicYear(
                name=mapped["year_name"],
                start_date=date.fromisoformat(mapped["start_date"]),
                end_date=date.fromisoformat(mapped["end_date"]),
                is_active=mapped.get("is_active") or False,
            )
            self.db.add(ay)
            self.db.flush()
            ac_cache[ay.name.upper()] = ay.id
            return ay.id, None

        elif mod == "semesters":
            ay_id = ac_cache[mapped["academic_year_name"].upper()]
            sem = Semester(
                academic_year_id=ay_id,
                semester_number=mapped["semester_number"],
                start_date=date.fromisoformat(mapped["start_date"]) if mapped.get("start_date") else None,
                end_date=date.fromisoformat(mapped["end_date"]) if mapped.get("end_date") else None,
                is_active=mapped.get("is_active") or False,
            )
            self.db.add(sem)
            self.db.flush()
            return sem.id, None

        elif mod == "campus_blocks":
            blk = CampusBlock(
                code=mapped["code"].upper(),
                name=mapped["name"],
                description=mapped.get("description"),
            )
            self.db.add(blk)
            self.db.flush()
            block_cache[blk.code.upper()] = blk.id
            return blk.id, None

        elif mod == "campus_floors":
            blk_id = block_cache.get(mapped["block_code"].upper())
            floor = CampusFloor(
                block_id=blk_id,
                floor_number=mapped["floor_number"],
                name=mapped.get("name"),
            )
            self.db.add(floor)
            self.db.flush()
            return floor.id, None

        elif mod == "rooms":
            blk_id = block_cache.get(mapped["block_code"].upper()) if mapped.get("block_code") else None
            dept_id = dept_cache.get(mapped["department_code"].upper()) if mapped.get("department_code") else None
            rt = mapped.get("room_type")
            room = Room(
                room_number=mapped["room_number"],
                capacity=mapped["capacity"],
                room_type=RoomType(rt) if (rt and rt in [e.value for e in RoomType]) else RoomType.classroom,
                block_id=blk_id,
                floor_number=mapped.get("floor_number"),
                department_id=dept_id,
                primary_class_id=None,  # Intentionally null to safely resolve circular FK
            )
            self.db.add(room)
            self.db.flush()
            room_cache[room.room_number.upper()] = room
            return room.id, None

        elif mod == "classes":
            dept_id = dept_cache[mapped["department_code"].upper()]
            default_room = room_cache.get(mapped["default_room_number"].upper()) if mapped.get("default_room_number") else None
            cls_ = Class(
                name=mapped["name"],
                department_id=dept_id,
                semester=mapped["semester"],
                section=mapped.get("section") or "A",
                default_room_id=default_room.id if default_room else None,
            )
            self.db.add(cls_)
            self.db.flush()
            class_cache[cls_.name.upper()] = cls_
            if mapped.get("default_room_number"):
                extra_reconcile = (cls_.id, mapped["default_room_number"])
            return cls_.id, extra_reconcile

        elif mod == "subjects":
            dept_id = dept_cache[mapped["department_code"].upper()]
            st = mapped.get("subject_type")
            subj = Subject(
                code=mapped["code"].upper(),
                name=mapped["name"],
                department_id=dept_id,
                subject_type=SubjectType(st) if st in [e.value for e in SubjectType] else SubjectType.THEORY,
                credits=mapped.get("credits") or 3,
                hours_per_week=mapped.get("hours_per_week") or 4,
            )
            self.db.add(subj)
            self.db.flush()
            subject_cache[subj.code.upper()] = subj.id
            return subj.id, None

        elif mod == "faculty":
            dept_id = dept_cache[mapped["department_code"].upper()]
            default_pwd = hash_password("Faflow@2026")
            user = User(
                email=mapped["email"].lower(),
                name=mapped["name"],
                role=Role.TEACHER,
                department_id=dept_id,
                phone_number=mapped.get("phone_number"),
                max_leaves=mapped.get("max_leaves") or 12,
                hashed_password=default_pwd,
                is_active=True,
            )
            self.db.add(user)
            self.db.flush()
            user_cache[user.email.lower()] = user.id
            return user.id, None

        elif mod == "operational_staff":
            cat = mapped.get("staff_category")
            status = mapped.get("employment_status")
            shift = mapped.get("shift_type")
            staff = OperationalStaff(
                staff_id=mapped["staff_id"].upper(),
                first_name=mapped["first_name"],
                last_name=mapped.get("last_name"),
                email=mapped.get("email"),
                phone_number=mapped.get("phone_number"),
                staff_category=StaffCategory(cat) if cat in [e.value for e in StaffCategory] else StaffCategory.OTHER,
                employment_status=EmploymentStatus(status) if status in [e.value for e in EmploymentStatus] else EmploymentStatus.ACTIVE,
                shift_type=ShiftType(shift) if shift in [e.value for e in ShiftType] else ShiftType.GENERAL,
            )
            self.db.add(staff)
            self.db.flush()
            return staff.id, None

        elif mod == "students":
            dept_id = dept_cache[mapped["department_code"].upper()]
            cls_ = class_cache[mapped["class_name"].upper()]
            student = Student(
                roll_number=mapped["roll_number"].upper(),
                name=mapped["name"],
                class_id=cls_.id,
                department_id=dept_id,
                register_number=mapped.get("register_number"),
                admission_year=mapped.get("admission_year"),
                is_active=True,
            )
            self.db.add(student)
            self.db.flush()
            student_cache[student.roll_number.upper()] = student
            return student.id, None

        elif mod == "student_enrollments":
            st = student_cache[mapped["student_roll_number"].upper()]
            sub_id = subject_cache[mapped["subject_code"].upper()]
            ay_id = ac_cache[mapped["academic_year_name"].upper()]
            enroll = StudentEnrollment(
                student_id=st.id,
                subject_id=sub_id,
                academic_year_id=ay_id,
                semester_number=mapped.get("semester_number") or 1,
            )
            self.db.add(enroll)
            self.db.flush()
            return enroll.id, None

        elif mod == "timetables":
            dept_id = dept_cache[mapped["department_code"].upper()]
            cls_ = class_cache[mapped["class_name"].upper()]
            sub_id = subject_cache[mapped["subject_code"].upper()]
            teacher_id = user_cache[mapped["faculty_email"].lower()]
            rm = room_cache.get(mapped["room_number"].upper()) if mapped.get("room_number") else None

            dow_raw = str(mapped["day_of_week"]).lower()
            days = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday"]
            dow = days.index(dow_raw) if dow_raw in days else int(mapped["day_of_week"])

            slot = TimetableSlot(
                department_id=dept_id,
                class_id=cls_.id,
                subject_id=sub_id,
                teacher_id=teacher_id,
                room_id=rm.id if rm else None,
                day_of_week=dow,
                period_number=mapped["period_number"],
            )
            self.db.add(slot)
            self.db.flush()
            return slot.id, None

        elif mod == "attendance":
            cls_ = class_cache[mapped["class_name"].upper()]
            st = student_cache[mapped["student_roll_number"].upper()]
            att_date = date.fromisoformat(mapped["attendance_date"])
            teacher_id = user_cache.get(mapped["faculty_email"].lower()) if mapped.get("faculty_email") else None
            sub_id = subject_cache.get(mapped["subject_code"].upper()) if mapped.get("subject_code") else None

            # Get or create attendance session
            session = self.db.query(AttendanceSession).filter(
                AttendanceSession.class_id == cls_.id,
                AttendanceSession.attendance_date == att_date,
                AttendanceSession.period_number == mapped["period_number"],
            ).first()

            if not session:
                session = AttendanceSession(
                    class_id=cls_.id,
                    attendance_date=att_date,
                    period_number=mapped["period_number"],
                    subject_id=sub_id,
                    actual_teacher_id=teacher_id,
                    status=SessionStatus.COMPLETED,
                    attendance_type=AttendanceType.PERIOD_WISE,
                )
                self.db.add(session)
                self.db.flush()

            status_map = {
                "present": StudentAttendanceStatus.PRESENT,
                "absent": StudentAttendanceStatus.ABSENT,
                "late": StudentAttendanceStatus.LATE,
                "od": StudentAttendanceStatus.ON_DUTY,
            }
            att = StudentAttendance(
                attendance_session_id=session.id,
                student_id=st.id,
                status=status_map.get(mapped["status"].lower(), StudentAttendanceStatus.PRESENT),
            )
            self.db.add(att)
            self.db.flush()
            return att.id, None

        return None, None

    def _update_entity(self, entity_id: int, mapped: Dict[str, Any], dept_cache, ac_cache, block_cache, room_cache, class_cache) -> int:
        mod = self.module_id

        if mod == "departments":
            dept = self.db.query(Department).filter(Department.id == entity_id).first()
            if dept:
                dept.name = mapped["name"]
            return entity_id

        elif mod == "academic_years":
            ay = self.db.query(AcademicYear).filter(AcademicYear.id == entity_id).first()
            if ay:
                ay.start_date = date.fromisoformat(mapped["start_date"])
                ay.end_date = date.fromisoformat(mapped["end_date"])
                if mapped.get("is_active") is not None:
                    ay.is_active = mapped["is_active"]
            return entity_id

        elif mod == "campus_blocks":
            blk = self.db.query(CampusBlock).filter(CampusBlock.id == entity_id).first()
            if blk:
                blk.name = mapped["name"]
                if mapped.get("description"):
                    blk.description = mapped["description"]
            return entity_id

        elif mod == "rooms":
            room = self.db.query(Room).filter(Room.id == entity_id).first()
            if room:
                room.capacity = mapped["capacity"]
                if mapped.get("room_type"):
                    rt = mapped["room_type"]
                    room.room_type = RoomType(rt) if (rt and rt in [e.value for e in RoomType]) else RoomType.classroom
                if mapped.get("block_code"):
                    room.block_id = block_cache.get(mapped["block_code"].upper())
                if mapped.get("floor_number"):
                    room.floor_number = mapped["floor_number"]
            return entity_id

        elif mod == "classes":
            cls_ = self.db.query(Class).filter(Class.id == entity_id).first()
            if cls_:
                cls_.semester = mapped["semester"]
                if mapped.get("section"):
                    cls_.section = mapped["section"]
            return entity_id

        elif mod == "subjects":
            subj = self.db.query(Subject).filter(Subject.id == entity_id).first()
            if subj:
                subj.name = mapped["name"]
                if mapped.get("credits"):
                    subj.credits = mapped["credits"]
                if mapped.get("hours_per_week"):
                    subj.hours_per_week = mapped["hours_per_week"]
            return entity_id

        elif mod == "faculty":
            user = self.db.query(User).filter(User.id == entity_id).first()
            if user:
                user.name = mapped["name"]
                if mapped.get("phone_number"):
                    user.phone_number = mapped["phone_number"]
                if mapped.get("max_leaves"):
                    user.max_leaves = mapped["max_leaves"]
            return entity_id

        elif mod == "operational_staff":
            staff = self.db.query(OperationalStaff).filter(OperationalStaff.id == entity_id).first()
            if staff:
                staff.first_name = mapped["first_name"]
                if mapped.get("last_name"):
                    staff.last_name = mapped["last_name"]
                if mapped.get("phone_number"):
                    staff.phone_number = mapped["phone_number"]
            return entity_id

        elif mod == "students":
            student = self.db.query(Student).filter(Student.id == entity_id).first()
            if student:
                student.name = mapped["name"]
                if mapped.get("register_number"):
                    student.register_number = mapped["register_number"]
                if mapped.get("admission_year"):
                    student.admission_year = mapped["admission_year"]
            return entity_id

        return entity_id
