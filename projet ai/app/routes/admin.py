import csv
import io
import time
import uuid
from datetime import datetime
from decimal import Decimal

import cv2
import face_recognition
import numpy as np
from flask import Blueprint, Response, current_app, flash, redirect, render_template, request, url_for, jsonify
from flask_login import current_user, login_required, login_user, logout_user

from .. import db
from ..camera import camera_manager
from ..config import Config
from ..face_utils import (
    deserialize_encoding,
    get_student_face_encodings,
    refresh_student_faces,
    serialize_encoding,
    FACE_RECOGNITION_LOCK,
)
from ..models import Admin, Attendance, Fee, FeePayment, Student, StudentFace
from ..services.fees import add_payment, upsert_fee

admin_bp = Blueprint("admin", __name__)

DETECTION_COOLDOWN = 0.02  # seconds - reduced frequency for smoother video
DOWNSCALE_RATIO = 0.5  # More aggressive downscaling for speed
UPSCALE_FACTOR = 1.0 / DOWNSCALE_RATIO
MATCH_THRESHOLD = 0.48  # Strict threshold - only confident matches
BOX_PADDING = 10


def _safe_encodings(image, locations):
    if not locations:
        return []
    try:
        contiguous = np.ascontiguousarray(image)
        with FACE_RECOGNITION_LOCK:
            return face_recognition.face_encodings(contiguous, locations, num_jitters=1)
    except TypeError as exc:
        current_app.logger.warning("face_encodings failed: %s", exc)
        return []


def allowed_file(filename: str) -> bool:
    return "." in filename and filename.rsplit(".", 1)[1].lower() in Config.ALLOWED_EXTENSIONS


@admin_bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username")
        password = request.form.get("password")
        admin = Admin.query.filter_by(username=username).first()
        if admin and admin.check_password(password):
            login_user(admin)
            return redirect(url_for("admin.list_students"))
        flash("Invalid credentials", "danger")
    return render_template("admin/login.html")


@admin_bp.route("/logout")
@login_required
def logout():
    logout_user()
    return redirect(url_for("admin.login"))


@admin_bp.route("/")
@login_required
def dashboard():
    total_students = Student.query.count()
    total_faces = StudentFace.query.count()
    today_marked = Attendance.query.filter_by(date=datetime.today().date()).count()
    return render_template(
        "admin/dashboard.html",
        total_students=total_students,
        total_faces=total_faces,
        today_marked=today_marked,
    )


@admin_bp.route("/students")
@login_required
def list_students():
    students = Student.query.order_by(Student.full_name.asc()).all()
    return render_template("admin/students.html", students=students)


@admin_bp.route("/students/new", methods=["GET", "POST"])
@login_required
def create_student():
    if request.method == "POST":
        student = Student(
            full_name=request.form["full_name"],
            batch=request.form["batch"],
            student_uid=request.form["student_uid"],
            admission_year=int(request.form["admission_year"]),
            guardian_name=request.form.get("guardian_name").strip() or None,
            mother_name=request.form.get("mother_name").strip() or None,
            phone_number=request.form.get("phone_number").strip() or None,
        )
        photo = request.files.get("photo")
        if photo and allowed_file(photo.filename):
            filename = f"{uuid.uuid4().hex}_{photo.filename}"
            save_path = Config.PROFILE_UPLOAD_FOLDER / filename
            photo.save(save_path)
            student.photo_path = f"uploads/profile_photos/{filename}"
        db.session.add(student)
        db.session.commit()
        flash("Student created successfully", "success")
        return redirect(url_for("admin.list_students"))
    return render_template("admin/student_form.html")


@admin_bp.route("/students/<int:student_id>/edit", methods=["GET", "POST"])
@login_required
def edit_student(student_id):
    student = Student.query.get_or_404(student_id)
    if request.method == "POST":
        student.full_name = request.form["full_name"]
        student.batch = request.form["batch"]
        student.student_uid = request.form["student_uid"]
        student.admission_year = int(request.form["admission_year"])
        student.guardian_name = request.form.get("guardian_name").strip() or None
        student.mother_name = request.form.get("mother_name").strip() or None
        student.phone_number = request.form.get("phone_number").strip() or None
        photo = request.files.get("photo")
        if photo and allowed_file(photo.filename):
            filename = f"{uuid.uuid4().hex}_{photo.filename}"
            save_path = Config.PROFILE_UPLOAD_FOLDER / filename
            photo.save(save_path)
            student.photo_path = f"uploads/profile_photos/{filename}"
        db.session.commit()
        flash("Student updated", "success")
        return redirect(url_for("admin.list_students"))
    return render_template("admin/student_form.html", student=student)


@admin_bp.route("/students/<int:student_id>/delete", methods=["POST"])
@login_required
def delete_student(student_id):
    student = Student.query.get_or_404(student_id)
    db.session.delete(student)
    db.session.commit()
    flash("Student deleted", "warning")
    return redirect(url_for("admin.list_students"))


@admin_bp.route("/students/<int:student_id>")
@login_required
def student_detail(student_id):
    student = Student.query.get_or_404(student_id)
    faces = StudentFace.query.filter_by(student_id=student.id).all()
    fee = Fee.query.filter_by(student_id=student.id).first()
    attendance = (
        Attendance.query.filter_by(student_id=student.id)
        .order_by(Attendance.date.desc())
        .limit(10)
        .all()
    )
    return render_template(
        "admin/student_detail.html",
        student=student,
        faces=faces,
        fee=fee,
        attendance=attendance,
    )


@admin_bp.route("/students/<int:student_id>/photos")
@login_required
def student_photos(student_id):
    student = Student.query.get_or_404(student_id)
    student_folder = student.student_uid or f"student_{student.id}"
    pitcher_dir = Config.PITCHER_FOLDER / student_folder
    photos = []
    if pitcher_dir.exists():
        base_static = Config.BASE_DIR / 'app' / 'static'
        files = sorted(
            [f for f in pitcher_dir.iterdir() if f.is_file()],
            key=lambda f: f.stat().st_mtime,
            reverse=True,
        )
        for file in files:
            rel_path = file.relative_to(base_static)
            stats = file.stat()
            photos.append({
                'url': url_for('static', filename=str(rel_path).replace('\\', '/')),
                'name': file.name,
                'size_kb': round(stats.st_size / 1024, 1),
                'display_time': datetime.fromtimestamp(stats.st_mtime).strftime('%Y-%m-%d %H:%M'),
            })
    return render_template(
        "admin/student_photos.html",
        student=student,
        photos=photos,
        storage_hint=f"Files stored under {pitcher_dir}",
    )


@admin_bp.route("/students/<int:student_id>/faces/upload", methods=["POST"])
@login_required
def upload_face(student_id):
    student = Student.query.get_or_404(student_id)
    file = request.files.get("face_image")
    if not file or not allowed_file(file.filename):
        flash("Invalid file", "danger")
        return redirect(url_for("admin.student_detail", student_id=student.id))

    filename = f"{uuid.uuid4().hex}_{file.filename}"
    path = Config.FACE_UPLOAD_FOLDER / filename
    file.save(path)

    image = face_recognition.load_image_file(path)
    with FACE_RECOGNITION_LOCK:
        locations = face_recognition.face_locations(image)
    if not locations:
        flash("No face detected in uploaded image.", "danger")
        path.unlink(missing_ok=True)
        return redirect(url_for("admin.student_detail", student_id=student.id))

    # Use same encoding parameters as recognition for consistency
    with FACE_RECOGNITION_LOCK:
        encoding = face_recognition.face_encodings(image, locations, num_jitters=1)[0]
    face_record = StudentFace(
        student_id=student.id,
        encoding=serialize_encoding(np.array(encoding)),
        image_path=f"uploads/faces/{filename}",
    )
    db.session.add(face_record)
    db.session.commit()
    refresh_student_faces(student.id)
    flash("Face data added", "success")
    return redirect(url_for("admin.student_detail", student_id=student.id))


@admin_bp.route("/students/<int:student_id>/faces/<int:face_id>/delete", methods=["POST"])
@login_required
def delete_face(student_id, face_id):
    face = StudentFace.query.filter_by(id=face_id, student_id=student_id).first_or_404()
    db.session.delete(face)
    db.session.commit()
    refresh_student_faces(student_id)
    flash("Face entry removed", "info")
    return redirect(url_for("admin.student_detail", student_id=student_id))


@admin_bp.route("/students/<int:student_id>/live")
@login_required
def student_live(student_id):
    student = Student.query.get_or_404(student_id)
    return render_template("admin/student_live.html", student=student)


def _generate_student_feed(app, student_id: int):
    with app.app_context():
        known_encodings = get_student_face_encodings(student_id)
        last_detection_ts = 0.0
        last_refresh_ts = 0.0
        last_boxes = []
        status_text = "No face detected"
        status_color = (0, 0, 255)
        frame_count = 0
        last_match_ts = 0.0
        MATCH_GRACE_PERIOD = 2.0  # seconds

        while True:
            frame = camera_manager.get_frame()
            if frame is None:
                time.sleep(0.03)
                continue

            render_boxes = last_boxes
            frame_count += 1
            now = time.time()
            if frame_count % 5 == 0:  # Run detection every 5 frames
                if now - last_refresh_ts >= 15:
                    known_encodings = get_student_face_encodings(student_id)
                    last_refresh_ts = now
                work_frame = (
                    frame
                    if DOWNSCALE_RATIO == 1.0
                    else cv2.resize(frame, (0, 0), fx=DOWNSCALE_RATIO, fy=DOWNSCALE_RATIO, interpolation=cv2.INTER_AREA)
                )
                rgb_small = work_frame[:, :, ::-1]
                with FACE_RECOGNITION_LOCK:
                    raw_locations = face_recognition.face_locations(
                        rgb_small, number_of_times_to_upsample=0, model="hog"
                    )
                
                encodings = []
                if raw_locations:
                    rgb_full = frame[:, :, ::-1]
                    scaled_locations = [
                        (int(top * UPSCALE_FACTOR), int(right * UPSCALE_FACTOR),
                         int(bottom * UPSCALE_FACTOR), int(left * UPSCALE_FACTOR))
                        for (top, right, bottom, left) in raw_locations
                    ]
                    encodings = _safe_encodings(rgb_full, scaled_locations)
                
                render_boxes = []
                matches = False
                
                frame_height, _ = work_frame.shape[:2]
                
                for (top, right, bottom, left), encoding in zip(raw_locations, encodings):
                    box_height = bottom - top
                    if box_height < frame_height * 0.1:  # ignore small faces
                        continue

                    scaled_top = int(top * UPSCALE_FACTOR)
                    scaled_right = int(right * UPSCALE_FACTOR)
                    scaled_bottom = int(bottom * UPSCALE_FACTOR)
                    scaled_left = int(left * UPSCALE_FACTOR)
                    match = False
                    if known_encodings:
                        with FACE_RECOGNITION_LOCK:
                            distances = face_recognition.face_distance(known_encodings, encoding)
                        min_distance = float(np.min(distances))
                        match = min_distance < MATCH_THRESHOLD
                        if match:
                            current_app.logger.info(f"Student {student_id} matched with distance {min_distance:.3f}")
                        else:
                            current_app.logger.debug(f"Student {student_id} not matched, distance {min_distance:.3f} > {MATCH_THRESHOLD}")
                    
                    if match:
                        matches = True
                        color = (0, 255, 0)
                    else:
                        color = (0, 0, 255)
                    
                    render_boxes.append({
                        "rect": (scaled_top, scaled_right, scaled_bottom, scaled_left),
                        "color": color,
                    })

                if matches:
                    last_match_ts = now
                    status_text = "Student detected"
                    status_color = (0, 200, 0)
                elif now - last_match_ts < MATCH_GRACE_PERIOD:
                    status_text = "Student detected"
                    status_color = (0, 200, 0)
                elif not raw_locations:
                    status_text = "No face detected"
                    status_color = (0, 0, 255)
                else:
                    status_text = "Different person"
                    status_color = (0, 0, 255)

                last_boxes = render_boxes
                last_detection_ts = now

            for box in render_boxes:
                top, right, bottom, left = box["rect"]
                top = max(top - BOX_PADDING, 0)
                left = max(left - BOX_PADDING, 0)
                bottom = min(bottom + BOX_PADDING, frame.shape[0])
                right = min(right + BOX_PADDING, frame.shape[1])
                cv2.rectangle(frame, (left, top), (right, bottom), box["color"], 2)

            cv2.putText(
                frame,
                status_text,
                (20, 40),
                cv2.FONT_HERSHEY_SIMPLEX,
                1.0,
                status_color,
                2,
                cv2.LINE_AA,
            )
            ret, buffer = cv2.imencode(".jpg", frame)
            if not ret:
                continue
            yield (
                b"--frame\r\n"
                b"Content-Type: image/jpeg\r\n\r\n" + buffer.tobytes() + b"\r\n"
            )


@admin_bp.route("/students/<int:student_id>/video_feed")
@login_required
def student_video_feed(student_id):
    app = current_app._get_current_object()
    return Response(
        _generate_student_feed(app, student_id),
        mimetype="multipart/x-mixed-replace; boundary=frame",
    )


@admin_bp.route("/students/<int:student_id>/capture_from_live", methods=["POST"])
@login_required
def capture_from_live(student_id):
    def _json_or_redirect(success, message, category="info"):
        if request.headers.get("X-Requested-With") == "XMLHttpRequest" or request.accept_mimetypes.best == "application/json":
            status = 200 if success else 400
            return jsonify({"success": success, "message": message}), status
        if success:
            flash(message, "success")
        else:
            flash(message, category)
        return redirect(url_for("admin.student_live", student_id=student_id))

    student = Student.query.get_or_404(student_id)
    frame = camera_manager.get_frame()
    if frame is None:
        return _json_or_redirect(False, "Camera unavailable", "danger")

    attempts = []
    if abs(DOWNSCALE_RATIO - 1.0) >= 1e-6:
        attempts.append((cv2.resize(frame, (0, 0), fx=DOWNSCALE_RATIO, fy=DOWNSCALE_RATIO), UPSCALE_FACTOR))
    attempts.append((frame, 1.0))

    scaled_locations = []
    for work_frame, scale in attempts:
        rgb_small = work_frame[:, :, ::-1]
        with FACE_RECOGNITION_LOCK:
            raw_locations = face_recognition.face_locations(
                rgb_small, number_of_times_to_upsample=2, model="hog"
            )
        if raw_locations:
            scaled_locations = [
                (
                    int(top * scale),
                    int(right * scale),
                    int(bottom * scale),
                    int(left * scale),
                )
                for (top, right, bottom, left) in raw_locations
            ]
            break

    detection_note = ""
    if not scaled_locations:
        detection_note = " Face not detected; saved raw photo only."
    else:
        detection_note = ""  # face was detected, nothing extra needed

    timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    student_folder = student.student_uid or f"student_{student.id}"
    pitcher_dir = Config.PITCHER_FOLDER / student_folder
    pitcher_dir.mkdir(parents=True, exist_ok=True)
    pitcher_filename = f"{timestamp}_live.jpg"
    pitcher_path = pitcher_dir / pitcher_filename
    cv2.imwrite(str(pitcher_path), frame)

    message = "Snapshot saved to Pitchers folder." + detection_note
    public_path = f"pitchers/{student_folder}/{pitcher_filename}"
    current_app.logger.info("Snapshot stored at %s", public_path)
    return _json_or_redirect(True, message)


@admin_bp.route("/camera/zoom", methods=["POST"])
@login_required
def camera_zoom():
    action = request.json.get("action")
    if action == "in":
        camera_manager.zoom_in()
    elif action == "out":
        camera_manager.zoom_out()
    else:
        camera_manager.reset_zoom()
    return {"zoom": camera_manager.zoom_factor}


@admin_bp.route("/students/<int:student_id>/fees", methods=["POST"])
@login_required
def update_fees(student_id):
    try:
        total_fee = Decimal(request.form["total_fee"])
        paid_amount = Decimal(request.form["paid_amount"])
        upsert_fee(student_id, total_fee, paid_amount)
        flash("Fee details updated", "success")
    except Exception as exc:  # noqa: BLE001
        flash(f"Fee update failed: {exc}", "danger")
    return redirect(url_for("admin.student_detail", student_id=student_id))


@admin_bp.route("/students/<int:student_id>/fees/pay", methods=["POST"])
@login_required
def add_fee_payment(student_id):
    try:
        amount = Decimal(request.form["amount"])
        remarks = request.form.get("remarks", "")
        add_payment(student_id, amount, remarks)
        flash("Payment recorded", "success")
    except Exception as exc:  # noqa: BLE001
        flash(f"Unable to add payment: {exc}", "danger")
    return redirect(url_for("admin.student_detail", student_id=student_id))


@admin_bp.route("/attendance")
@login_required
def attendance_history():
    records = (
        Attendance.query.order_by(Attendance.date.desc(), Attendance.time.desc())
        .limit(200)
        .all()
    )
    return render_template("admin/attendance.html", records=records)


@admin_bp.route("/attendance/export")
@login_required
def export_attendance():
    from_date = request.args.get("from")
    to_date = request.args.get("to")
    query = Attendance.query.join(Student)
    if from_date:
        query = query.filter(Attendance.date >= datetime.strptime(from_date, "%Y-%m-%d").date())
    if to_date:
        query = query.filter(Attendance.date <= datetime.strptime(to_date, "%Y-%m-%d").date())

    records = query.order_by(Attendance.date.asc()).all()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Date", "Time", "Student ID", "Name", "Batch", "Status", "Source"])
    for record in records:
        writer.writerow(
            [
                record.date.isoformat(),
                record.time.strftime("%H:%M:%S"),
                record.student.student_uid,
                record.student.full_name,
                record.student.batch,
                record.status,
                record.source,
            ]
        )

    output.seek(0)
    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={
            "Content-Disposition": f"attachment; filename=attendance_{datetime.now():%Y%m%d}.csv"
        },
    )

