"""Tests for app.services.class_service."""
import pytest
from fastapi import HTTPException
from sqlalchemy import event

from app.services.class_service import list_classes, create_class, update_class, delete_class
from app.schemas.class_ import ClassCreate, ClassUpdate
from tests.conftest import create_department, create_class as factory_class, create_timetable_slot, create_subject, _make_user


class TestClassService:
    def test_room_patch_preserves_intervening_class_edit(
        self, client, db_session, auth_headers_system_admin, auth_headers_teacher
    ):
        from tests.conftest import create_room

        dept = create_department(db_session)
        cls = factory_class(db_session, department_id=dept.id)
        room = create_room(db_session)
        path = f"/classes/{cls.id}"
        patch = {"default_room_id": room.id}
        assert client.patch(path, headers=auth_headers_teacher, json=patch).status_code == 403
        edit = client.patch(path, headers=auth_headers_system_admin, json={"semester": 5})
        assert edit.status_code == 200
        result = client.patch(path, headers=auth_headers_system_admin, json=patch)
        assert result.status_code == 200
        db_session.refresh(cls)
        db_session.refresh(room)
        assert (cls.semester, cls.default_room_id, room.primary_class_id) == (5, room.id, cls.id)

    @pytest.mark.parametrize("assigned_only", [False, True])
    def test_class_list_loads_display_fields_in_one_query(self, db_session, assigned_only):
        from tests.conftest import create_room

        teacher = _make_user(db_session)
        assigned = factory_class(db_session, name="Assigned", department_id=teacher.department_id)
        factory_class(db_session, name="Vacant", department_id=teacher.department_id)
        assigned.default_room_id = create_room(db_session).id
        assigned.incharge_teacher_id = teacher.id
        db_session.commit()
        teacher_id = teacher.id
        db_session.expunge_all()
        statements = []
        def record(conn, cursor, statement, parameters, context, executemany):
            statements.append(statement)

        event.listen(db_session.bind, "before_cursor_execute", record)
        try:
            rows = list_classes(db_session, incharge_teacher_id=teacher_id if assigned_only else None)
        finally:
            event.remove(db_session.bind, "before_cursor_execute", record)
        expected = [("Assigned", "R101", "Test Teacher")]
        if not assigned_only:
            expected.append(("Vacant", None, None))
        assert [(row.name, row.default_room_number, row.incharge_teacher_name) for row in rows] == expected
        assert len(statements) == 1

    def test_list_empty(self, db_session):
        assert list_classes(db_session) == []

    def test_create_and_list(self, db_session):
        dept = create_department(db_session)
        data = ClassCreate(name="CSE", section="A", department_id=dept.id, semester=1)
        cls = create_class(data, db_session)
        assert cls.name == "CSE"
        assert len(list_classes(db_session)) == 1

    def test_duplicate(self, db_session):
        dept = create_department(db_session)
        data = ClassCreate(name="CSE", section="A", department_id=dept.id, semester=1)
        create_class(data, db_session)
        with pytest.raises(HTTPException) as exc:
            create_class(data, db_session)
        assert exc.value.status_code == 400

    def test_update(self, db_session):
        dept = create_department(db_session)
        cls = factory_class(db_session, department_id=dept.id)
        data = ClassUpdate(name="Updated")
        result = update_class(cls.id, data, db_session)
        assert result.name == "Updated"

    def test_update_not_found(self, db_session):
        with pytest.raises(HTTPException) as exc:
            update_class(999, ClassUpdate(name="X"), db_session)
        assert exc.value.status_code == 404

    def test_delete(self, db_session):
        dept = create_department(db_session)
        cls = factory_class(db_session, department_id=dept.id)
        delete_class(cls.id, db_session)
        assert list_classes(db_session) == []

    def test_delete_not_found(self, db_session):
        with pytest.raises(HTTPException) as exc:
            delete_class(999, db_session)
        assert exc.value.status_code == 404

    def test_delete_in_use(self, db_session):
        dept = create_department(db_session)
        subj = create_subject(db_session, department_id=dept.id)
        cls = factory_class(db_session, department_id=dept.id)
        teacher = _make_user(db_session, email="tt@test.com")
        create_timetable_slot(db_session, teacher.id, subj.id, cls.id)
        delete_class(cls.id, db_session)
        assert list_classes(db_session) == []

    def test_bulk_create_numeric_range(self, db_session):
        from app.services.class_service import bulk_create_classes
        from app.schemas.class_ import BulkClassCreate
        dept = create_department(db_session)
        data = BulkClassCreate(
            mode="numeric_range",
            name_prefix="Year ",
            start_num=1,
            end_num=4,
            section="A",
            department_id=dept.id,
            semester=1,
            auto_increment_semester=True,
        )
        res = bulk_create_classes(data, db_session)
        assert res.created_count == 4
        assert res.skipped_count == 0
        classes = list_classes(db_session)
        assert len(classes) == 4
        assert [(c.name, c.section, c.semester) for c in classes] == [
            ("Year 1", "A", 1),
            ("Year 2", "A", 3),
            ("Year 3", "A", 5),
            ("Year 4", "A", 7),
        ]

    def test_bulk_create_section_range(self, db_session):
        from app.services.class_service import bulk_create_classes
        from app.schemas.class_ import BulkClassCreate
        dept = create_department(db_session)
        data = BulkClassCreate(
            mode="section_range",
            name_prefix="CSE Year 1",
            start_section="A",
            end_section="C",
            department_id=dept.id,
            semester=1,
        )
        res = bulk_create_classes(data, db_session)
        assert res.created_count == 3
        assert res.skipped_count == 0
        classes = list_classes(db_session)
        assert len(classes) == 3
        assert [(c.name, c.section) for c in classes] == [
            ("CSE Year 1", "A"),
            ("CSE Year 1", "B"),
            ("CSE Year 1", "C"),
        ]

    def test_create_class_hod_department_mismatch(self, db_session):
        dept1 = create_department(db_session, name="CSE", code="CSE")
        dept2 = create_department(db_session, name="ECE", code="ECE")
        data = ClassCreate(name="ECE Class", section="A", department_id=dept2.id, semester=1)
        with pytest.raises(HTTPException) as exc:
            create_class(data, db_session, tenant_department_id=dept1.id)
        assert exc.value.status_code == 403

    def test_bulk_create_class_hod_department_mismatch(self, db_session):
        from app.services.class_service import bulk_create_classes
        from app.schemas.class_ import BulkClassCreate
        dept1 = create_department(db_session, name="CSE", code="CSE")
        dept2 = create_department(db_session, name="ECE", code="ECE")
        data = BulkClassCreate(
            mode="numeric_range",
            name_prefix="Year ",
            start_num=1,
            end_num=2,
            section="A",
            department_id=dept2.id,
            semester=1,
        )
        with pytest.raises(HTTPException) as exc:
            bulk_create_classes(data, db_session, tenant_department_id=dept1.id)
        assert exc.value.status_code == 403

    def test_create_and_update_with_default_room(self, db_session):
        from app.models.room import Room, RoomType
        from app.services.class_directory_service import list_class_directory, get_class_faculty

        dept = create_department(db_session, name="MECH", code="MECH")
        room = Room(room_number="Lab 101", room_type=RoomType.lab, capacity=40, department_id=dept.id)
        db_session.add(room)
        db_session.commit()

        # Create class with default room
        data = ClassCreate(name="Mech Class", section="A", department_id=dept.id, semester=2, default_room_id=room.id)
        cls = create_class(data, db_session)
        assert cls.default_room_id == room.id
        assert cls.default_room_number == "Lab 101"
        assert cls.default_room_type == "lab"

        # Check in list_classes
        all_classes = list_classes(db_session)
        assert len(all_classes) == 1
        assert all_classes[0].default_room_number == "Lab 101"

        # Check directory
        dir_res = list_class_directory(db_session)
        assert len(dir_res) == 1
        assert dir_res[0]["default_room_number"] == "Lab 101"

        # Update room to None
        update_class(cls.id, ClassUpdate(default_room_id=None), db_session)
        updated = list_classes(db_session)[0]
        assert updated.default_room_id is None
        assert updated.default_room_number is None

    def test_base_room_bidirectional_sync(self, db_session):
        from app.models.room import Room, RoomType
        from app.services.room_service import update_room
        from app.schemas.room import RoomUpdate

        dept = create_department(db_session, name="ECE", code="ECE")
        room1 = Room(room_number="R-201", room_type=RoomType.classroom, capacity=60, department_id=dept.id)
        room2 = Room(room_number="R-202", room_type=RoomType.classroom, capacity=60, department_id=dept.id)
        db_session.add_all([room1, room2])
        db_session.commit()

        cls = factory_class(db_session, department_id=dept.id, name="ECE-A")
        assert cls.default_room_id is None

        # 1. Assign room via update_class -> Room.primary_class_id syncs
        updated_cls = update_class(cls.id, ClassUpdate(default_room_id=room1.id), db_session)
        assert updated_cls.default_room_id == room1.id
        assert updated_cls.default_room_number == "R-201"
        
        db_session.refresh(room1)
        assert room1.primary_class_id == cls.id

        # 2. Reassign to room2 -> room1 unlinked, room2 linked
        update_class(cls.id, ClassUpdate(default_room_id=room2.id), db_session)
        db_session.refresh(room1)
        db_session.refresh(room2)
        assert room1.primary_class_id is None
        assert room2.primary_class_id == cls.id

        # 3. Assign via update_room -> Class.default_room_id syncs
        cls2 = factory_class(db_session, department_id=dept.id, name="ECE-B")
        update_room(room1.id, RoomUpdate(primary_class_id=cls2.id), db_session)
        db_session.refresh(cls2)
        assert cls2.default_room_id == room1.id




