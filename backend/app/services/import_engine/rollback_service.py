import logging
from typing import Dict, Any, List, Tuple
from sqlalchemy.orm import Session
from fastapi import HTTPException

from app.models.data_import import ImportBatch, ImportBatchRow, ImportBatchStatus
from app.models.audit_log import AuditLog
from app.models.department import Department
from app.models.class_ import Class
from app.models.subject import Subject
from app.models.user import User
from app.models.student import Student
from app.models.student_enrollment import StudentEnrollment
from app.models.student_attendance import StudentAttendance, AttendanceSession
from app.models.timetable import TimetableSlot
from app.models.room import Room
from app.models.campus_structure import CampusBlock, CampusFloor
from app.models.academic_calendar import AcademicYear, Semester
from app.models.operational_staff import OperationalStaff

logger = logging.getLogger(__name__)


class ImportRollbackService:
    """Safely previews and executes rollbacks of import batches with strict referential safety checks."""

    @classmethod
    def check_rollback_eligibility(cls, db: Session, batch: ImportBatch) -> Dict[str, Any]:
        if batch.status == ImportBatchStatus.ROLLED_BACK.value:
            return {
                "eligible": False,
                "reason": "This batch has already been rolled back.",
                "created_count": 0,
                "safe_to_revert_count": 0,
                "blocked_count": 0,
                "blocking_reasons": ["Already rolled back"],
            }

        if batch.status not in (ImportBatchStatus.COMPLETED.value, ImportBatchStatus.COMPLETED_WITH_WARNINGS.value):
            return {
                "eligible": False,
                "reason": f"Only completed batches can be rolled back. Current status is '{batch.status}'.",
                "created_count": 0,
                "safe_to_revert_count": 0,
                "blocked_count": 0,
                "blocking_reasons": [f"Status is {batch.status}"],
            }

        created_rows = (
            db.query(ImportBatchRow)
            .filter(
                ImportBatchRow.batch_id == batch.id,
                ImportBatchRow.action_taken == "created",
                ImportBatchRow.target_entity_id.isnot(None),
            )
            .all()
        )

        if not created_rows:
            return {
                "eligible": True,
                "reason": "No newly created entities in this batch to revert (records were only updated or skipped).",
                "created_count": 0,
                "safe_to_revert_count": 0,
                "blocked_count": 0,
                "blocking_reasons": [],
            }

        entity_ids = [r.target_entity_id for r in created_rows]
        mod_id = batch.module_name
        blocking_reasons: List[str] = []

        # Check downstream references by module type
        if mod_id == "departments":
            has_classes = db.query(Class.id).filter(Class.department_id.in_(entity_ids)).first()
            if has_classes:
                blocking_reasons.append("Classes exist referencing these departments.")
            has_subjects = db.query(Subject.id).filter(Subject.department_id.in_(entity_ids)).first()
            if has_subjects:
                blocking_reasons.append("Subjects exist referencing these departments.")
            has_students = db.query(Student.id).filter(Student.department_id.in_(entity_ids)).first()
            if has_students:
                blocking_reasons.append("Students exist referencing these departments.")

        elif mod_id == "classes":
            has_students = db.query(Student.id).filter(Student.class_id.in_(entity_ids)).first()
            if has_students:
                blocking_reasons.append("Students are enrolled in these classes.")
            has_slots = db.query(TimetableSlot.id).filter(TimetableSlot.class_id.in_(entity_ids)).first()
            if has_slots:
                blocking_reasons.append("Timetable slots exist for these classes.")

        elif mod_id == "students":
            has_att = db.query(StudentAttendance.id).filter(StudentAttendance.student_id.in_(entity_ids)).first()
            if has_att:
                blocking_reasons.append("Attendance records have already been recorded for these students.")
            has_enroll = db.query(StudentEnrollment.id).filter(StudentEnrollment.student_id.in_(entity_ids)).first()
            if has_enroll:
                blocking_reasons.append("Course registrations/enrollments exist for these students.")

        elif mod_id == "subjects":
            has_slots = db.query(TimetableSlot.id).filter(TimetableSlot.subject_id.in_(entity_ids)).first()
            if has_slots:
                blocking_reasons.append("Timetable schedules exist for these subjects.")

        elif mod_id == "faculty":
            has_slots = db.query(TimetableSlot.id).filter(TimetableSlot.teacher_id.in_(entity_ids)).first()
            if has_slots:
                blocking_reasons.append("Timetable slots are assigned to these faculty members.")

        elif mod_id == "rooms":
            has_classes = db.query(Class.id).filter(Class.default_room_id.in_(entity_ids)).first()
            if has_classes:
                blocking_reasons.append("Classes are using these rooms as their primary classroom.")

        is_eligible = len(blocking_reasons) == 0

        return {
            "eligible": is_eligible,
            "reason": "Safe to rollback" if is_eligible else "Cannot roll back due to active downstream dependencies.",
            "created_count": len(created_rows),
            "safe_to_revert_count": len(created_rows) if is_eligible else 0,
            "blocked_count": len(created_rows) if not is_eligible else 0,
            "blocking_reasons": blocking_reasons,
        }

    @classmethod
    def execute_rollback(cls, db: Session, batch: ImportBatch, actor_user_id: int) -> Dict[str, Any]:
        check = cls.check_rollback_eligibility(db, batch)
        if not check["eligible"]:
            raise HTTPException(
                status_code=400,
                detail=f"Rollback rejected: {check['reason']} Details: {', '.join(check['blocking_reasons'])}",
            )

        created_rows = (
            db.query(ImportBatchRow)
            .filter(
                ImportBatchRow.batch_id == batch.id,
                ImportBatchRow.action_taken == "created",
                ImportBatchRow.target_entity_id.isnot(None),
            )
            .all()
        )

        entity_ids = [r.target_entity_id for r in created_rows]
        mod_id = batch.module_name
        deleted_count = 0

        try:
            if entity_ids:
                if mod_id == "departments":
                    deleted_count = db.query(Department).filter(Department.id.in_(entity_ids)).delete(synchronize_session=False)
                elif mod_id == "academic_years":
                    deleted_count = db.query(AcademicYear).filter(AcademicYear.id.in_(entity_ids)).delete(synchronize_session=False)
                elif mod_id == "semesters":
                    deleted_count = db.query(Semester).filter(Semester.id.in_(entity_ids)).delete(synchronize_session=False)
                elif mod_id == "campus_blocks":
                    deleted_count = db.query(CampusBlock).filter(CampusBlock.id.in_(entity_ids)).delete(synchronize_session=False)
                elif mod_id == "campus_floors":
                    deleted_count = db.query(CampusFloor).filter(CampusFloor.id.in_(entity_ids)).delete(synchronize_session=False)
                elif mod_id == "rooms":
                    deleted_count = db.query(Room).filter(Room.id.in_(entity_ids)).delete(synchronize_session=False)
                elif mod_id == "classes":
                    deleted_count = db.query(Class).filter(Class.id.in_(entity_ids)).delete(synchronize_session=False)
                elif mod_id == "subjects":
                    deleted_count = db.query(Subject).filter(Subject.id.in_(entity_ids)).delete(synchronize_session=False)
                elif mod_id == "faculty":
                    deleted_count = db.query(User).filter(User.id.in_(entity_ids)).delete(synchronize_session=False)
                elif mod_id == "operational_staff":
                    deleted_count = db.query(OperationalStaff).filter(OperationalStaff.id.in_(entity_ids)).delete(synchronize_session=False)
                elif mod_id == "students":
                    deleted_count = db.query(Student).filter(Student.id.in_(entity_ids)).delete(synchronize_session=False)
                elif mod_id == "student_enrollments":
                    deleted_count = db.query(StudentEnrollment).filter(StudentEnrollment.id.in_(entity_ids)).delete(synchronize_session=False)
                elif mod_id == "timetables":
                    deleted_count = db.query(TimetableSlot).filter(TimetableSlot.id.in_(entity_ids)).delete(synchronize_session=False)

            batch.status = ImportBatchStatus.ROLLED_BACK.value

            # Record in AuditLog
            audit = AuditLog(
                actor_user_id=actor_user_id,
                action="IMPORT_BATCH_ROLLBACK",
                target_type="import_batch",
                target_id=batch.id,
                details={
                    "batch_uuid": batch.batch_uuid,
                    "module": batch.module_name,
                    "reverted_entities_count": deleted_count,
                },
            )
            db.add(audit)
            db.commit()

        except Exception as e:
            db.rollback()
            logger.exception("Rollback failed for batch %s: %s", batch.batch_uuid, e)
            raise HTTPException(status_code=500, detail=f"Rollback execution failed: {str(e)}")

        return {
            "success": True,
            "batch_uuid": batch.batch_uuid,
            "status": batch.status,
            "reverted_count": deleted_count,
        }
