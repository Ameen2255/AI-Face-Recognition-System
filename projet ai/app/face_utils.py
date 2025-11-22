import time
from collections import defaultdict
from typing import Dict, List, Tuple
from threading import RLock

import numpy as np

from . import db
from .models import Student, StudentFace

FACE_RECOGNITION_LOCK = RLock()

_FACE_CACHE: Dict[str, object] = {
    "encodings_map": {},
    "students": {},
    "loaded_at": 0,
}
_CACHE_TTL = 2  # seconds


def serialize_encoding(encoding: np.ndarray) -> bytes:
    """Convert a numpy vector to bytes for DB storage."""
    return encoding.astype(np.float64).tobytes()


def deserialize_encoding(data: bytes) -> np.ndarray:
    """Convert bytes back to numpy vector."""
    return np.frombuffer(data, dtype=np.float64)


def _refresh_cache(force: bool = False):
    now = time.time()
    if not force and now - _FACE_CACHE["loaded_at"] < _CACHE_TTL:
        return

    faces = StudentFace.query.join(Student).all()
    grouped_encodings: Dict[int, List[np.ndarray]] = defaultdict(list)
    student_lookup: Dict[int, Student] = {}

    for face in faces:
        try:
            encoding = deserialize_encoding(face.encoding)
            if encoding.size == 128:  # Verify encoding is valid (128 dimensions)
                grouped_encodings[face.student_id].append(encoding)
                if face.student_id not in student_lookup:
                    student_lookup[face.student_id] = face.student
            else:
                print(f"Warning: Invalid encoding size {encoding.size} for face_id {face.id}")
        except Exception as e:
            print(f"Error deserializing encoding for face_id {face.id}: {e}")

    encodings_map: Dict[int, np.ndarray] = {}
    for student_id, vectors in grouped_encodings.items():
        if vectors:
            encodings_map[student_id] = np.vstack(vectors)
            print(f"Loaded {len(vectors)} encodings for student_id {student_id}")

    _FACE_CACHE["encodings_map"] = encodings_map
    _FACE_CACHE["students"] = student_lookup
    _FACE_CACHE["loaded_at"] = now
    print(f"Face bank refreshed: {len(encodings_map)} students, {len(faces)} total face records")


def get_face_bank(force: bool = False) -> Tuple[Dict[int, np.ndarray], Dict[int, Student]]:
    """Return cached encodings per student and student lookup."""
    _refresh_cache(force=force)
    return _FACE_CACHE["encodings_map"], _FACE_CACHE["students"]


def refresh_student_faces(student_id: int):
    """Force refresh for a specific student's faces."""
    db.session.expire_all()
    _refresh_cache(force=True)


def get_student_face_encodings(student_id: int) -> List[np.ndarray]:
    faces = StudentFace.query.filter_by(student_id=student_id).all()
    return [deserialize_encoding(face.encoding) for face in faces]

