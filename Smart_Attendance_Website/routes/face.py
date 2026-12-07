
import base64
import binascii
import re
from datetime import datetime, timezone
from io import BytesIO

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    render_template,
    request,
    redirect,
    url_for,
    jsonify,
)

from flask_login import current_user
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from models import (
    AttendanceRecord,
    AttendanceSession,
    Enrollment,
    FacultyProfile,
    StudentProfile,
    User,
)
from extensions import db

from routes.decorators import faculty_required

from services.face_recognition_service import (
    FACE_MATCH_CONFIDENCE_THRESHOLD,
    FaceRecognitionUnavailableError,
    analyze_live_frame,
    validate_camera_image,
)


face_bp = Blueprint(
    "face",
    __name__,
    url_prefix="/face",
)


# =========================================================
# HELPER: DECODE CAMERA IMAGE
# =========================================================

def decode_camera_image(data_url):

    if not data_url:
        raise ValueError("No camera image received.")

    if not isinstance(data_url, str):
        raise ValueError("Invalid image format.")

    match = re.fullmatch(
        r"data:image/(jpeg|jpg|png);base64,([A-Za-z0-9+/=\s]+)",
        data_url,
    )

    if not match:
        raise ValueError("Unsupported camera image format.")

    encoded_data = re.sub(r"\s+", "", match.group(2))

    try:

        image_bytes = base64.b64decode(
            encoded_data,
            validate=True,
        )

    except (binascii.Error, ValueError):
        raise ValueError("Invalid base64 image data.")

    if not image_bytes:
        raise ValueError("Captured image is empty.")

    if len(image_bytes) > 5 * 1024 * 1024:
        raise ValueError("Image size must not exceed 5 MB.")

    return BytesIO(image_bytes)


# =========================================================
# HELPER: VERIFY FACULTY SESSION OWNERSHIP
# =========================================================

def get_faculty_attendance_session(session_id):

    faculty_profile = FacultyProfile.query.filter_by(
        user_id=current_user.id
    ).first()

    if not faculty_profile:
        return None

    attendance_session = AttendanceSession.query.filter_by(
        id=session_id,
        created_by=current_user.id,
        status="open",
    ).first()

    if not attendance_session:
        return None

    classroom = attendance_session.classroom

    if not classroom:
        return None

    if classroom.faculty_id != faculty_profile.id:
        return None

    return attendance_session


def finalize_face_attendance(session_id):
    faculty_profile = FacultyProfile.query.filter_by(
        user_id=current_user.id
    ).first()
    attendance_session = AttendanceSession.query.filter_by(
        id=session_id,
        created_by=current_user.id,
    ).first()

    if (
        not faculty_profile
        or not attendance_session
        or not attendance_session.classroom
        or attendance_session.classroom.faculty_id != faculty_profile.id
    ):
        abort(404)

    classroom_id = attendance_session.classroom_id
    if attendance_session.status != "open":
        flash("This attendance session is already closed.", "warning")
        return redirect(
            url_for(
                "faculty.class_details",
                classroom_id=classroom_id,
            )
        )

    try:
        completed_at = datetime.now(timezone.utc).replace(tzinfo=None)
        enrolled_students = (
            StudentProfile.query
            .join(Enrollment, Enrollment.student_id == StudentProfile.id)
            .join(User, StudentProfile.user_id == User.id)
            .filter(
                Enrollment.classroom_id == classroom_id,
                Enrollment.status == "approved",
                User.role == "student",
                User.status == "approved",
            )
            .all()
        )
        attendance_records = {
            record.student_id: record
            for record in AttendanceRecord.query.filter_by(
                session_id=attendance_session.id,
            ).all()
        }

        present_count = 0
        absent_count = 0
        for student in enrolled_students:
            record = attendance_records.get(student.id)
            if record and record.attendance_status == "present":
                present_count += 1
                continue

            if record:
                record.attendance_status = "absent"
                record.method = "face"
                record.marked_by = current_user.id
                record.marked_at = completed_at
            else:
                db.session.add(
                    AttendanceRecord(
                        session_id=attendance_session.id,
                        student_id=student.id,
                        attendance_status="absent",
                        method="face",
                        marked_by=current_user.id,
                        marked_at=completed_at,
                    )
                )
            absent_count += 1

        attendance_session.status = "closed"
        attendance_session.ended_at = completed_at
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception(
            "Unable to finalize face attendance session %s",
            attendance_session.id,
        )
        flash(
            "Unable to submit attendance. Please try again.",
            "danger",
        )
        return redirect(
            url_for(
                "faculty.class_details",
                classroom_id=classroom_id,
            )
        )

    flash(
        "Attendance submitted successfully! "
        f"Present: {present_count}, Absent: {absent_count}",
        "success",
    )
    return redirect(
        url_for(
            "faculty.class_details",
            classroom_id=classroom_id,
        )
    )


# =========================================================
# FACE ATTENDANCE CAMERA PAGE
# =========================================================

@face_bp.route(
    "/attendance/<int:session_id>",
)
@faculty_required
def camera(session_id):

    attendance_session = get_faculty_attendance_session(
        session_id
    )

    if not attendance_session:
        return jsonify({
            "success": False,
            "message": "Attendance session not found or unavailable.",
        }), 404

    enrolled_students = (
        StudentProfile.query
        .join(Enrollment, Enrollment.student_id == StudentProfile.id)
        .join(User, StudentProfile.user_id == User.id)
        .filter(
            Enrollment.classroom_id == attendance_session.classroom_id,
            Enrollment.status == "approved",
            User.role == "student",
            User.status == "approved",
        )
        .order_by(User.full_name.asc())
        .all()
    )
    present_student_ids = {
        record.student_id
        for record in AttendanceRecord.query.filter_by(
            session_id=attendance_session.id,
            attendance_status="present",
        ).all()
    }

    return render_template(
        "faculty/face_attendance.html",
        session=attendance_session,
        enrolled_count=len(enrolled_students),
        enrolled_students=enrolled_students,
        present_student_ids=present_student_ids,
    )


@face_bp.route(
    "/attendance/<int:session_id>/complete",
    methods=["POST"],
)
@faculty_required
def complete_attendance(session_id):
    return finalize_face_attendance(session_id)


# =========================================================
# VERIFY CAMERA IMAGE
# =========================================================

@face_bp.route(
    "/verify",
    methods=["POST"],
)
@face_bp.route(
    "/frame",
    methods=["POST"],
)
@faculty_required
def verify_face():

    session_id = request.form.get(
        "session_id",
        ""
    ).strip()

    try:
        session_id = int(session_id)

    except (ValueError, TypeError):

        return jsonify({
            "success": False,
            "message": "Invalid attendance session.",
        }), 400

    attendance_session = get_faculty_attendance_session(
        session_id
    )

    if not attendance_session:

        return jsonify({
            "success": False,
            "message": "Attendance session is unavailable.",
        }), 404

    upload = request.files.get("face_image")

    try:
        if upload and upload.filename:
            image_data = upload.stream.read(5 * 1024 * 1024 + 1)
            if len(image_data) > 5 * 1024 * 1024:
                return jsonify({
                    "success": False,
                    "message": "Image size must not exceed 5 MB.",
                }), 400
            image_stream = BytesIO(image_data)
        else:
            image_stream = decode_camera_image(
                request.form.get("captured_image", "").strip()
            )

        if not validate_camera_image(image_stream):
            return jsonify({
                "success": False,
                "message": "Captured image must be a valid JPEG or PNG.",
            }), 400

        enrolled_students = (
            StudentProfile.query
            .join(Enrollment, Enrollment.student_id == StudentProfile.id)
            .join(User, StudentProfile.user_id == User.id)
            .filter(
                Enrollment.classroom_id == attendance_session.classroom_id,
                Enrollment.status == "approved",
                User.role == "student",
                User.status == "approved",
            )
            .all()
        )

        face_results = analyze_live_frame(
            image_stream,
            enrolled_students,
            session_id=attendance_session.id,
            faculty_user_id=current_user.id,
            confidence_threshold=FACE_MATCH_CONFIDENCE_THRESHOLD,
        )

    except ValueError as error:
        return jsonify({
            "success": False,
            "message": str(error),
        }), 400
    except FaceRecognitionUnavailableError as error:
        current_app.logger.error("Face recognition unavailable: %s", error)
        return jsonify({
            "success": False,
            "message": str(error),
            "faces": [],
        }), 503
    except Exception:
        current_app.logger.exception(
            "Face matching failed for attendance session %s",
            attendance_session.id,
        )
        return jsonify({
            "success": False,
            "message": "Unable to process the face match.",
            "faces": [],
        }), 500

    enrolled_students_by_id = {
        student.id: student
        for student in enrolled_students
    }
    records = {
        record.student_id: record
        for record in AttendanceRecord.query.filter_by(
            session_id=attendance_session.id,
        ).all()
    }
    processed_student_ids = set()
    try:
        for face_result in face_results:
            student_id = face_result.get("student_id")
            face_result.setdefault(
                "full_name",
                face_result.get("student_name"),
            )
            if (
                face_result["status"] in ("matched", "pending")
                and student_id not in enrolled_students_by_id
            ):
                face_result.update(
                    status="unknown",
                    student_id=None,
                    student_name=None,
                    full_name=None,
                    enrollment_number=None,
                    attendance_marked=False,
                    message="Unknown / Not Enrolled",
                )
                continue

            record = records.get(student_id)
            if (
                face_result["status"] == "pending"
                and record
                and record.attendance_status == "present"
            ):
                face_result.update(
                    status="matched",
                    attendance_marked=True,
                    already_marked=True,
                    message="Student is already marked present.",
                )

            if face_result["status"] != "matched":
                continue

            if student_id in processed_student_ids:
                continue
            processed_student_ids.add(student_id)

            if record and record.attendance_status == "present":
                face_result["attendance_marked"] = True
                face_result["already_marked"] = True
                continue

            if record:
                record.attendance_status = "present"
                record.method = "face"
                record.marked_by = current_user.id
                record.marked_at = datetime.now(timezone.utc).replace(
                    tzinfo=None
                )
            else:
                db.session.add(
                    AttendanceRecord(
                        session_id=attendance_session.id,
                        student_id=student_id,
                        attendance_status="present",
                        method="face",
                        marked_by=current_user.id,
                    )
                )
            face_result["attendance_marked"] = True

        if processed_student_ids:
            db.session.commit()
    except IntegrityError:
        db.session.rollback()
        current_app.logger.info(
            "Concurrent face attendance update for session %s",
            attendance_session.id,
        )
        return jsonify({
            "success": False,
            "message": "Attendance changed concurrently; scanning will retry.",
            "faces": face_results,
        }), 409
    except Exception:
        db.session.rollback()
        current_app.logger.exception(
            "Unable to save face attendance for session %s",
            attendance_session.id,
        )
        return jsonify({
            "success": False,
            "message": "The face matched, but attendance could not be saved.",
            "faces": face_results,
        }), 500

    present_student_ids = {
        record.student_id
        for record in AttendanceRecord.query.filter_by(
            session_id=attendance_session.id,
            attendance_status="present",
        ).all()
    }
    return jsonify({
        "success": True,
        "faces": face_results,
        "students": [
            {
                "id": student.id,
                "name": student.user.full_name,
                "full_name": student.user.full_name,
                "enrollment_number": student.enrollment_number,
                "status": (
                    "present"
                    if student.id in present_student_ids
                    else "absent"
                ),
            }
            for student in enrolled_students
        ],
    }), 200
