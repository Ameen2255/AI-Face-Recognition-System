from datetime import date, datetime
from typing import Tuple

from .. import db
from ..models import Attendance


def mark_attendance(student_id: int, source: str = "live_recognition") -> Tuple[bool, Attendance]:
    """Mark attendance for today. Returns (created, record)."""
    today = date.today()
    existing = Attendance.query.filter_by(student_id=student_id, date=today).first()
    if existing:
        return False, existing

    record = Attendance(
        student_id=student_id,
        date=today,
        time=datetime.now().time(),
        status="Marked",
        source=source,
    )
    db.session.add(record)
    db.session.commit()
    return True, record

