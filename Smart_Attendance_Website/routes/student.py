
from flask import (
    Blueprint,
    current_app,
    render_template,
    request,
    redirect,
    url_for,
    flash,
    abort,
)

from flask_login import current_user
from sqlalchemy import func
from sqlalchemy.exc import SQLAlchemyError

from extensions import db

from models import (
    User,
    StudentProfile,
    Classroom,
    Enrollment,
    AttendanceSession,
    AttendanceRecord,
    Notification,
)

from routes.decorators import student_required
from routes.academic_options import (
    ACADEMIC_COURSES,
    ACADEMIC_DEPARTMENTS,
    ACADEMIC_DIVISIONS,
    ACADEMIC_SEMESTERS,
    normalize_academic_choice,
)
from utils import save_uploaded_image, delete_uploaded_image
from services.enrollment_service import (
    enroll_student_in_matching_classrooms,
)


student_bp = Blueprint(
    "student",
    __name__,
    url_prefix="/student",
)


# =========================================================
# HELPER FUNCTIONS
# =========================================================

def get_student_profile():

    profile = StudentProfile.query.filter_by(
        user_id=current_user.id
    ).first()

    if not profile:
        abort(404, description="Student profile not found.")

    return profile


def get_matching_active_classrooms(profile):
    """Return only active classrooms matching the student's full profile."""

    return Classroom.query.filter(
        Classroom.is_active.is_(True),
        func.lower(func.trim(Classroom.course))
        == profile.course.strip().casefold(),
        func.lower(func.trim(Classroom.department))
        == profile.department.strip().casefold(),
        Classroom.semester == profile.semester,
        func.lower(func.trim(Classroom.division))
        == profile.division.strip().casefold(),
    )


def get_student_enrollments(status="approved"):

    profile = get_student_profile()

    return (
        Enrollment.query
        .filter_by(
            student_id=profile.id,
            status=status,
        )
        .all()
    )


def calculate_percentage(present, total):

    if total == 0:
        return 0

    return round((present / total) * 100, 1)


def get_subject_attendance(profile):

    enrollments = get_student_enrollments("approved")

    attendance_data = []

    for enrollment in enrollments:

        classroom = enrollment.classroom

        if not classroom:
            continue

        sessions = (
            AttendanceSession.query
            .filter_by(
                classroom_id=classroom.id,
                status="closed",
            )
            .all()
        )

        session_ids = [session.id for session in sessions]

        if session_ids:

            records = (
                AttendanceRecord.query
                .filter(
                    AttendanceRecord.student_id == profile.id,
                    AttendanceRecord.session_id.in_(session_ids),
                )
                .all()
            )

        else:
            records = []

        present = sum(
            1 for record in records
            if record.attendance_status == "present"
        )

        absent = sum(
            1 for record in records
            if record.attendance_status == "absent"
        )

        total = present + absent

        attendance_data.append({
            "subject": classroom.subject_name,
            "subject_code": classroom.subject_code,
            "present": present,
            "absent": absent,
            "total": total,
            "percentage": calculate_percentage(present, total),
        })

    return attendance_data


# =========================================================
# STUDENT DASHBOARD
# =========================================================

@student_bp.route("/dashboard")
@student_required
def dashboard():

    profile = get_student_profile()

    attendance_data = get_subject_attendance(profile)

    total_present = sum(
        item["present"] for item in attendance_data
    )

    total_absent = sum(
        item["absent"] for item in attendance_data
    )

    total_lectures = total_present + total_absent

    overall_percentage = calculate_percentage(
        total_present,
        total_lectures,
    )

    total_classes = len(attendance_data)

    low_attendance = [
        item for item in attendance_data
        if item["total"] > 0 and item["percentage"] < 50
    ]

    recent_notifications = (
        Notification.query
        .filter_by(user_id=current_user.id)
        .order_by(Notification.created_at.desc())
        .limit(5)
        .all()
    )

    unread_notifications = (
        Notification.query
        .filter_by(
            user_id=current_user.id,
            is_read=False,
        )
        .count()
    )

    return render_template(
        "student/dashboard.html",
        profile=profile,
        attendance_data=attendance_data,
        total_present=total_present,
        total_absent=total_absent,
        total_lectures=total_lectures,
        total_classes=total_classes,
        overall_percentage=overall_percentage,
        low_attendance=low_attendance,
        recent_notifications=recent_notifications,
        unread_notifications=unread_notifications,
    )


# =========================================================
# STUDENT PROFILE
# =========================================================

@student_bp.route("/profile", methods=["GET", "POST"])
@student_required
def profile():

    student_profile = get_student_profile()

    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        phone = request.form.get("phone", "").strip()
        department = normalize_academic_choice(
            request.form.get("department"),
            ACADEMIC_DEPARTMENTS,
        )
        course = normalize_academic_choice(
            request.form.get("course"),
            ACADEMIC_COURSES,
        )
        semester = normalize_academic_choice(
            request.form.get("semester"),
            ACADEMIC_SEMESTERS,
        )
        division = normalize_academic_choice(
            request.form.get("division"),
            ACADEMIC_DIVISIONS,
        )

        if not full_name:
            flash("Full name is required.", "danger")
            return redirect(url_for("student.profile"))

        if not all([department, course, semester, division]):
            flash("Choose valid department, course, semester, and division values.", "danger")
            return redirect(url_for("student.profile"))

        previous_profile_image = student_profile.profile_image
        new_profile_image = None

        try:
            new_profile_image = save_uploaded_image(
                request.files.get("profile_image"),
                "students",
            )
            current_user.full_name = full_name
            student_profile.phone = phone or None
            student_profile.department = department
            student_profile.course = course
            student_profile.semester = semester
            student_profile.division = division
            if new_profile_image:
                student_profile.profile_image = new_profile_image
            enroll_student_in_matching_classrooms(student_profile)
            db.session.commit()

        except ValueError as error:
            db.session.rollback()
            if new_profile_image:
                delete_uploaded_image(new_profile_image)
            flash(str(error), "danger")
            return redirect(url_for("student.profile"))
        except SQLAlchemyError:
            db.session.rollback()
            if new_profile_image:
                delete_uploaded_image(new_profile_image)
            current_app.logger.exception("Unable to update student profile.")
            flash("Unable to update your profile. Please try again.", "danger")
            return redirect(url_for("student.profile"))

        if new_profile_image and previous_profile_image:
            delete_uploaded_image(previous_profile_image)

        flash("Profile updated successfully.", "success")

        return redirect(url_for("student.profile"))

    return render_template(
        "student/profile.html",
        profile=student_profile,
        full_name=current_user.full_name,
        phone=student_profile.phone,
        academic_courses=ACADEMIC_COURSES,
        academic_departments=ACADEMIC_DEPARTMENTS,
        academic_semesters=ACADEMIC_SEMESTERS,
        academic_divisions=ACADEMIC_DIVISIONS,
    )


# =========================================================
# STUDENT ATTENDANCE
# =========================================================

@student_bp.route("/attendance")
@student_required
def attendance():

    profile = get_student_profile()

    attendance_data = get_subject_attendance(profile)

    attendance_records = (
        AttendanceRecord.query
        .join(
            AttendanceSession,
            AttendanceRecord.session_id == AttendanceSession.id,
        )
        .filter(
            AttendanceRecord.student_id == profile.id,
            AttendanceSession.status == "closed",
        )
        .order_by(
            AttendanceSession.session_date.desc(),
            AttendanceSession.lecture_number.desc(),
        )
        .all()
    )

    total_present = sum(
        item["present"] for item in attendance_data
    )

    total_absent = sum(
        item["absent"] for item in attendance_data
    )

    total_lectures = total_present + total_absent

    overall_percentage = calculate_percentage(
        total_present,
        total_lectures,
    )

    return render_template(
        "student/attendance.html",
        attendance_data=attendance_data,
        attendance_records=attendance_records,
        total_present=total_present,
        total_absent=total_absent,
        total_lectures=total_lectures,
        overall_percentage=overall_percentage,
    )


# =========================================================
# STUDENT CLASSES
# =========================================================

@student_bp.route("/classes")
@student_required
def classes():

    profile = get_student_profile()

    matching_classrooms = get_matching_active_classrooms(
        profile
    ).order_by(
        Classroom.department.asc(),
        Classroom.semester.asc(),
        Classroom.subject_name.asc(),
    ).all()
    matching_class_ids = [
        classroom.id for classroom in matching_classrooms
    ]

    matching_enrollments = (
        Enrollment.query
        .filter(
            Enrollment.student_id == profile.id,
            Enrollment.classroom_id.in_(matching_class_ids),
        )
        .all()
        if matching_class_ids else []
    )

    approved_class_ids = {
        enrollment.classroom_id
        for enrollment in matching_enrollments
        if enrollment.status == "approved"
    }
    pending_class_ids = [
        enrollment.classroom_id
        for enrollment in matching_enrollments
        if enrollment.status == "pending"
    ]

    classrooms = sorted(
        (
            classroom
            for classroom in matching_classrooms
            if classroom.id in approved_class_ids
        ),
        key=lambda classroom: classroom.subject_name.casefold(),
    )
    excluded_class_ids = approved_class_ids.union(
        pending_class_ids
    )
    available_classes = [
        classroom
        for classroom in matching_classrooms
        if classroom.id not in excluded_class_ids
    ]

    return render_template(
        "student/classes.html",
        classrooms=classrooms,
        available_classes=available_classes,
        pending_class_ids=pending_class_ids,
        profile=profile,
    )


# =========================================================
# REQUEST CLASS ENROLLMENT
# =========================================================

@student_bp.route(
    "/classes/<int:classroom_id>/enroll",
    methods=["POST"],
)
@student_required
def request_enrollment(classroom_id):

    profile = get_student_profile()

    classroom = db.session.get(Classroom, classroom_id)

    if not classroom or not classroom.is_active:
        flash("This classroom is unavailable.", "danger")
        return redirect(url_for("student.classes"))

    classroom_profile_values = (
        classroom.course,
        classroom.department,
        classroom.semester,
        classroom.division,
    )
    student_profile_values = (
        profile.course,
        profile.department,
        profile.semester,
        profile.division,
    )
    if any(
        str(classroom_value or "").strip().casefold()
        != str(student_value or "").strip().casefold()
        for classroom_value, student_value in zip(
            classroom_profile_values,
            student_profile_values,
        )
    ):
        flash(
            "You can only enroll in classes matching your course, department, semester, and division.",
            "danger",
        )
        return redirect(url_for("student.classes"))

    existing_enrollment = Enrollment.query.filter_by(
        student_id=profile.id,
        classroom_id=classroom.id,
    ).first()

    if existing_enrollment:

        if existing_enrollment.status == "approved":

            flash(
                "You are already enrolled in this class.",
                "info"
            )

        elif existing_enrollment.status == "pending":

            flash(
                "Your enrollment request is already pending.",
                "warning"
            )

        else:

            try:

                existing_enrollment.status = "pending"
                db.session.commit()

                flash(
                    "Enrollment request submitted again.",
                    "success"
                )

            except Exception:

                db.session.rollback()

                flash(
                    "Unable to submit enrollment request. Please try again.",
                    "danger"
                )

        return redirect(url_for("student.classes"))

    try:

        enrollment = Enrollment(
            student_id=profile.id,
            classroom_id=classroom.id,
            status="pending",
        )

        db.session.add(enrollment)
        db.session.commit()

        flash(
            "Enrollment request submitted. Wait for faculty approval.",
            "success"
        )

    except Exception:

        db.session.rollback()

        flash(
            "Unable to submit enrollment request. Please try again.",
            "danger"
        )

    return redirect(url_for("student.classes"))


# =========================================================
# STUDENT NOTIFICATIONS
# =========================================================

@student_bp.route("/notifications")
@student_required
def notifications():

    return redirect(url_for("notifications.index"))
