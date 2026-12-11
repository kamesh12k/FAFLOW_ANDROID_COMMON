from sqlalchemy import text
from sqlalchemy.orm import Session


def lock_room_assignment(db: Session) -> None:
    """Serialize single-record room assignment edits until commit or rollback."""
    if db.get_bind().dialect.name == "postgresql":
        db.execute(text("SELECT pg_advisory_xact_lock(186902, 1)"))
