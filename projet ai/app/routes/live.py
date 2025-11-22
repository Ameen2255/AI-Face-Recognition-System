import time
from datetime import datetime

import cv2
import face_recognition
import numpy as np
from flask import Blueprint, Response, current_app, jsonify, render_template, request

from ..camera import camera_manager
from ..face_utils import get_face_bank, FACE_RECOGNITION_LOCK
from ..services.attendance import mark_attendance

live_bp = Blueprint("live", __name__, template_folder="live")

live_state = {
    "timestamp": None,
    "student_uid": None,
    "name": None,
    "batch": None,
    "admission_year": None,
    "guardian_name": None,
    "mother_name": None,
    "phone_number": None,
    "photo_path": None,
    "status": "No detection",
    "message": "Camera ready",
}

DETECTION_COOLDOWN = 0.02  # seconds - reduced frequency for smoother video
DOWNSCALE_RATIO = 0.5  # More aggressive downscaling for speed
UPSCALE_FACTOR = 1.0 / DOWNSCALE_RATIO
MATCH_THRESHOLD = 0.45  # Very strict threshold - only very confident matches
STRICT_THRESHOLD = 0.40  # Extremely strict when multiple faces present
MATCH_MARGIN = 0.10  # Very large margin - reject any ambiguous matches
ACTIVE_MATCH_TTL = 5.0  # seconds to keep last recognized student
BOX_PADDING = 10


@live_bp.route("/")
def live_index():
    return render_template("live/index.html")


def _update_live_state(student=None, status="No detection", message=""):
    live_state["timestamp"] = datetime.utcnow().isoformat()
    live_state["status"] = status
    live_state["message"] = message
    if student:
        live_state["student_uid"] = student.student_uid
        live_state["name"] = student.full_name
        live_state["batch"] = student.batch
        live_state["admission_year"] = student.admission_year
        live_state["guardian_name"] = student.guardian_name
        live_state["mother_name"] = student.mother_name
        live_state["phone_number"] = student.phone_number
        live_state["photo_path"] = student.photo_path
    else:
        live_state["student_uid"] = None
        live_state["name"] = None
        live_state["batch"] = None
        live_state["admission_year"] = None
        live_state["guardian_name"] = None
        live_state["mother_name"] = None
        live_state["phone_number"] = None
        live_state["photo_path"] = None


def _safe_encodings(image, locations):
    if not locations:
        return []
    try:
        contiguous = np.ascontiguousarray(image)
        with FACE_RECOGNITION_LOCK:
            return face_recognition.face_encodings(contiguous, locations, num_jitters=1)
    except TypeError as exc:  # dlib occasionally throws when detections are cropped
        current_app.logger.warning("face_encodings failed: %s", exc)
        return []


def _match_student(face_encoding, face_bank, student_lookup, logger=None):
    best_student = None
    best_distance = 1.0
    second_best = 1.0
    for student_id, vectors in face_bank.items():
        if vectors.size == 0:
            continue
        with FACE_RECOGNITION_LOCK:
            distances = face_recognition.face_distance(vectors, face_encoding)
        distance = float(np.min(distances))
        if logger and distance < 0.7:  # Log potential matches
            logger.debug(f"Student {student_id}: distance={distance:.3f}")
        if distance < best_distance:
            second_best = best_distance
            best_distance = distance
            best_student = student_lookup.get(student_id)
        elif distance < second_best:
            second_best = distance
    if logger:
        logger.debug(f"Best match: student_id={best_student.id if best_student else None}, "
                    f"distance={best_distance:.3f}, second={second_best:.3f}, "
                    f"threshold={MATCH_THRESHOLD}, margin={MATCH_MARGIN}")
    return best_student, best_distance, second_best




def _generate_live_feed(app):
    with app.app_context():
        last_refresh_ts = 0.0
        cached_face_bank = {}
        cached_lookup = {}
        frame_count = 0
        
        # --- Face Tracking State ---
        last_known_student = None
        last_recognition_time = 0
        RECOGNITION_INTERVAL_FRAMES = 5  # Run recognition every 5 frames
        RECOGNITION_TTL = 3.0 # seconds to keep displaying student info

        while True:
            frame = camera_manager.get_frame()
            if frame is None:
                time.sleep(0.02)
                continue

            now = time.time()
            frame_count += 1
            
            # --- Refresh Face Bank periodically ---
            if (now - last_refresh_ts) >= 15.0 or not cached_face_bank:
                cached_face_bank, cached_lookup = get_face_bank(force=True)
                last_refresh_ts = now
            face_data_ready = bool(cached_face_bank)

            recognized_student_this_frame = None
            
            # --- Run Detection and Recognition periodically ---
            if frame_count % RECOGNITION_INTERVAL_FRAMES == 0:
                work_frame = cv2.resize(frame, (0, 0), fx=DOWNSCALE_RATIO, fy=DOWNSCALE_RATIO, interpolation=cv2.INTER_AREA)
                rgb_small = work_frame[:, :, ::-1]
                
                with FACE_RECOGNITION_LOCK:
                    raw_locations = face_recognition.face_locations(rgb_small, model='hog')

                if raw_locations:
                    rgb_full = frame[:, :, ::-1]
                    scaled_locations = [
                        (int(top * UPSCALE_FACTOR), int(right * UPSCALE_FACTOR),
                         int(bottom * UPSCALE_FACTOR), int(left * UPSCALE_FACTOR))
                        for (top, right, bottom, left) in raw_locations
                    ]
                    encodings = _safe_encodings(rgb_full, scaled_locations)

                    best_match_student = None
                    min_dist = 1.0

                    for i, face_encoding in enumerate(encodings):
                        student, distance, second_best = _match_student(face_encoding, cached_face_bank, cached_lookup)
                        
                        threshold = STRICT_THRESHOLD if len(scaled_locations) > 1 else MATCH_THRESHOLD
                        margin_required = MATCH_MARGIN if len(scaled_locations) > 1 else (MATCH_MARGIN * 0.5)
                        margin_ok = second_best == 1.0 or (second_best - distance) >= margin_required

                        (top, right, bottom, left) = scaled_locations[i]
                        label = 'Unknown'
                        color = (0, 0, 255)  # Red

                        if student and distance < threshold and margin_ok:
                            if distance < min_dist:
                                min_dist = distance
                                best_match_student = student
                            
                            created, _ = mark_attendance(student.id)
                            label = f"{student.full_name}"
                            color = (46, 204, 113)  # Green
                        
                        cv2.rectangle(frame, (left, top), (right, bottom), color, 2)
                        cv2.putText(frame, label, (left, top - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2, cv2.LINE_AA)

                    if best_match_student:
                        recognized_student_this_frame = best_match_student
                        last_known_student = best_match_student
                        last_recognition_time = now
            
            # --- Update Live State ---
            if recognized_student_this_frame:
                _update_live_state(recognized_student_this_frame, "Recognized", datetime.now().strftime('%H:%M:%S'))
            elif last_known_student and (now - last_recognition_time) < RECOGNITION_TTL:
                # Keep showing last known student for a while
                _update_live_state(last_known_student, "Recognized (cached)", datetime.now().strftime('%H:%M:%S'))
            else:
                last_known_student = None
                if not face_data_ready:
                    _update_live_state(None, 'No enrollment', 'No students have face data.')
                else:
                    _update_live_state(None, 'No detection', 'No face in frame')


            # --- Encode and Yield Frame ---
            ret, buffer = cv2.imencode('.jpg', frame)
            if not ret:
                continue
            yield (b'--frame\r\n'
                   b'Content-Type: image/jpeg\r\n\r\n' + buffer.tobytes() + b'\r\n')

@live_bp.route("/video_feed")
def live_video_feed():
    app = current_app._get_current_object()
    return Response(
        _generate_live_feed(app),
        mimetype="multipart/x-mixed-replace; boundary=frame",
    )


@live_bp.route("/status")
def live_status():
    return jsonify(live_state)


@live_bp.route("/zoom", methods=["POST"])
def live_zoom():
    action = request.json.get("action")
    if action == "in":
        camera_manager.zoom_in()
    elif action == "out":
        camera_manager.zoom_out()
    else:
        camera_manager.reset_zoom()
    return {"zoom": camera_manager.zoom_factor}


@live_bp.route("/debug/face_bank")
def debug_face_bank():
    """Debug endpoint to check face bank status."""
    from ..models import StudentFace
    face_bank, student_lookup = get_face_bank(force=True)
    
    # Also check database directly
    db_faces = StudentFace.query.count()
    
    status = {
        "students_count": len(face_bank),
        "database_faces_count": db_faces,
        "cache_loaded": len(face_bank) > 0,
        "students": {}
    }
    for student_id, encodings in face_bank.items():
        student = student_lookup.get(student_id)
        status["students"][student_id] = {
            "name": student.full_name if student else "Unknown",
            "student_uid": student.student_uid if student else None,
            "encodings_count": encodings.shape[0] if encodings.size > 0 else 0,
            "encoding_dimensions": encodings.shape[1] if encodings.size > 0 else 0
        }
    
    # If face bank is empty but database has records, there's a problem
    if db_faces > 0 and len(face_bank) == 0:
        status["error"] = "Database has face records but face bank is empty - cache refresh issue"
    
    return jsonify(status)


@live_bp.route("/debug/test_recognition")
def debug_test_recognition():
    """Test endpoint to verify recognition is working."""
    from ..models import StudentFace
    import face_recognition
    
    # Get a test face encoding if available
    test_face = StudentFace.query.first()
    if not test_face:
        return jsonify({"error": "No face data in database. Add face samples first."})
    
    face_bank, student_lookup = get_face_bank(force=True)
    
    result = {
        "database_has_faces": StudentFace.query.count() > 0,
        "face_bank_loaded": len(face_bank) > 0,
        "face_bank_students": len(face_bank),
        "test_face_student_id": test_face.student_id,
        "test_face_encoding_valid": len(test_face.encoding) == 1024,  # 128 floats * 8 bytes
    }
    
    if len(face_bank) > 0:
        result["face_bank_details"] = {
            student_id: {
                "name": student_lookup.get(student_id).full_name if student_lookup.get(student_id) else "Unknown",
                "encodings": encodings.shape[0]
            }
            for student_id, encodings in face_bank.items()
        }
    
    return jsonify(result)

