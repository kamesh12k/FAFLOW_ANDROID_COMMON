"""Opt-in integration checks; use a disposable PostgreSQL database with schema creation rights."""
import os
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.database import Base
from app.models.class_ import Class
from app.models.department import Department
from app.models.room import Room
from app.schemas.class_ import ClassUpdate
from app.schemas.room import RoomUpdate
from app.services.class_service import update_class
from app.services.room_service import update_room


@pytest.fixture
def pg_rooms():
    url = os.getenv("FAFLOW_TEST_POSTGRES_URL")
    if not url:
        pytest.skip("Set FAFLOW_TEST_POSTGRES_URL to a disposable PostgreSQL database")
    schema = "room_test_" + uuid4().hex
    admin = create_engine(url)
    assert admin.dialect.name == "postgresql"
    with admin.begin() as conn:
        conn.execute(text(f"CREATE SCHEMA {schema}"))
    engine = create_engine(url, connect_args={"options": f"-c search_path={schema},public -c statement_timeout=8000"})
    try:
        Base.metadata.create_all(engine)
        with Session(engine) as db:
            db.add(Department(id=1, name="Science", code="SCI"))
            db.commit()
            db.add_all(Room(id=i, room_number=str(i)) for i in (1, 2))
            db.add_all(Class(id=i, name=f"Class {i}", section="A", semester=1, department_id=1) for i in (1, 2))
            db.commit()
        yield engine
    finally:
        engine.dispose()
        with admin.begin() as conn:
            conn.execute(text(f"DROP SCHEMA {schema} CASCADE"))
        admin.dispose()


def test_competing_classroom_claims(pg_rooms):
    gate = Barrier(2)

    def assign(class_id):
        with Session(pg_rooms) as db:
            db.execute(text("SELECT 1"))
            gate.wait(timeout=5)
            update_class(class_id, ClassUpdate(default_room_id=1), db)

    with ThreadPoolExecutor(2) as pool:
        list(pool.map(assign, [1, 2]))
    with Session(pg_rooms) as db:
        owners = [row.id for row in db.query(Class).filter_by(default_room_id=1)]
        assert owners == [db.get(Room, 1).primary_class_id]


def test_transfer_respects_department_and_releases_old_room(pg_rooms):
    with Session(pg_rooms) as db:
        db.add(Department(id=2, name="Arts", code="ART"))
        db.commit()
        db.get(Class, 2).department_id = 2
        db.commit()
        update_class(1, ClassUpdate(default_room_id=1), db, 1)
        update_class(2, ClassUpdate(default_room_id=2), db, 2)
        with pytest.raises(HTTPException) as denied:
            update_class(2, ClassUpdate(default_room_id=1), db, 2)
        assert denied.value.status_code == 403
        db.rollback()
        assert db.get(Class, 2).default_room_id == 2
        assert db.get(Room, 1).primary_class_id == 1
        update_class(2, ClassUpdate(default_room_id=1), db)
        assert db.get(Class, 1).default_room_id is None
        assert db.get(Class, 2).default_room_id == 1
        assert db.get(Room, 1).primary_class_id == 2
        assert db.get(Room, 2).primary_class_id is None


def test_room_and_class_editors_assign_same_class(pg_rooms):
    gate = Barrier(2)

    def assign(from_room):
        with Session(pg_rooms) as db:
            db.execute(text("SELECT 1"))
            gate.wait(timeout=5)
            if from_room:
                update_room(2, RoomUpdate(primary_class_id=1), db)
            else:
                update_class(1, ClassUpdate(default_room_id=1), db)

    with ThreadPoolExecutor(2) as pool:
        list(pool.map(assign, [True, False]))
    with Session(pg_rooms) as db:
        base_room = db.get(Class, 1).default_room_id
        assert base_room in (1, 2)
        assert [r.id for r in db.query(Room).filter_by(primary_class_id=1)] == [base_room]
