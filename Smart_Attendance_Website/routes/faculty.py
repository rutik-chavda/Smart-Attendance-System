
from datetime import date, datetime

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
    FacultyProfile,
    Classroom,
    Enrollment,
    AttendanceSession,
    AttendanceRecord,
    Notification,
)

from routes.academic_options import (
    ACADEMIC_COURSES,
    ACADEMIC_DEPARTMENTS,
    ACADEMIC_DIVISIONS,
    ACADEMIC_SEMESTERS,
    normalize_academic_choice,
)

from routes.decorators import faculty_required
from routes.face import finalize_face_attendance
from services.enrollment_service import (
    enroll_approved_students_in_matching_classroom,
)


faculty_bp = Blueprint(
    "faculty",
    __name__,
    url_prefix="/faculty",
)


# =========================================================
# HELPER FUNCTIONS
# =========================================================

def get_faculty_profile():
    """Return the logged-in faculty member's profile."""

    profile = FacultyProfile.query.filter_by(
        user_id=current_user.id
    ).first()

    if not profile:
        abort(404, description="Faculty profile not found.")

    return profile


def get_faculty_classroom(classroom_id):
    """Return a classroom only if it belongs to the logged-in faculty."""

    faculty_profile = get_faculty_profile()

    classroom = Classroom.query.filter_by(
        id=classroom_id,
        faculty_id=faculty_profile.id,
    ).first()

    if not classroom:
        abort(404)

    return classroom


def get_faculty_session(session_id):
    """Return an attendance session owned by the logged-in faculty."""

    attendance_session = db.session.get(
        AttendanceSession,
        session_id,
    )

    if not attendance_session:
        abort(404)

    get_faculty_classroom(attendance_session.classroom_id)

    return attendance_session


def get_classroom_form_data():
    """Validate and normalize classroom fields submitted by faculty."""

    classroom_data = {
        "course": normalize_academic_choice(
            request.form.get("course"),
            ACADEMIC_COURSES,
        ),
        "department": normalize_academic_choice(
            request.form.get("department"),
            ACADEMIC_DEPARTMENTS,
        ),
        "semester": normalize_academic_choice(
            request.form.get("semester"),
            ACADEMIC_SEMESTERS,
        ),
        "division": normalize_academic_choice(
            request.form.get("division"),
            ACADEMIC_DIVISIONS,
        ),
        "subject_name": request.form.get("subject_name", "").strip(),
        "subject_code": request.form.get("subject_code", "").strip(),
        "academic_year": request.form.get("academic_year", "").strip(),
    }

    if not all(classroom_data.values()):
        return None

    return classroom_data


def get_quick_attendance_classes(faculty_profile):
    """Return active classrooms and their approved student counts."""

    classrooms = (
        Classroom.query
        .filter_by(
            faculty_id=faculty_profile.id,
            is_active=True,
        )
        .order_by(Classroom.subject_name.asc())
        .all()
    )

    if not classrooms:
        return []

    classroom_ids = [classroom.id for classroom in classrooms]
    student_counts = dict(
        db.session.query(
            Enrollment.classroom_id,
            func.count(Enrollment.id),
        )
        .join(
            StudentProfile,
            Enrollment.student_id == StudentProfile.id,
        )
        .join(
            User,
            StudentProfile.user_id == User.id,
        )
        .filter(
            Enrollment.classroom_id.in_(classroom_ids),
            Enrollment.status == "approved",
            User.role == "student",
            User.status == "approved",
        )
        .group_by(Enrollment.classroom_id)
        .all()
    )

    return [
        {
            "classroom": classroom,
            "student_count": student_counts.get(classroom.id, 0),
        }
        for classroom in classrooms
    ]


# =========================================================
# FACULTY DASHBOARD
# =========================================================

@faculty_bp.route("/dashboard")
@faculty_required
def dashboard():

    faculty_profile = get_faculty_profile()

    classrooms = Classroom.query.filter_by(
        faculty_id=faculty_profile.id
    ).order_by(
        Classroom.subject_name.asc()
    ).all()

    classroom_ids = [
        classroom.id for classroom in classrooms
    ]

    if classroom_ids:

        total_students = (
            Enrollment.query
            .filter(
                Enrollment.classroom_id.in_(classroom_ids),
                Enrollment.status == "approved",
            )
            .count()
        )

        pending_enrollments = (
            Enrollment.query
            .filter(
                Enrollment.classroom_id.in_(classroom_ids),
                Enrollment.status == "pending",
            )
            .order_by(Enrollment.id.desc())
            .all()
        )

        today_sessions = (
            AttendanceSession.query
            .filter(
                AttendanceSession.classroom_id.in_(classroom_ids),
                AttendanceSession.session_date == date.today(),
            )
            .order_by(AttendanceSession.started_at.desc())
            .all()
        )

    else:
        total_students = 0
        pending_enrollments = []
        today_sessions = []

    recent_notifications = (
        Notification.query
        .filter_by(user_id=current_user.id)
        .order_by(Notification.created_at.desc())
        .limit(5)
        .all()
    )

    return render_template(
        "faculty/dashboard.html",
        classrooms=classrooms,
        total_classes=len(classrooms),
        total_students=total_students,
        pending_requests=len(pending_enrollments),
        pending_enrollments=pending_enrollments,
        today_sessions=today_sessions,
        recent_notifications=recent_notifications,
        quick_attendance_classes=get_quick_attendance_classes(
            faculty_profile
        ),
        academic_courses=ACADEMIC_COURSES,
        academic_departments=ACADEMIC_DEPARTMENTS,
        academic_semesters=ACADEMIC_SEMESTERS,
        academic_divisions=ACADEMIC_DIVISIONS,
        quick_attendance_return="dashboard",
        today_date=date.today().isoformat(),
    )


# =========================================================
# FACULTY PROFILE
# =========================================================

@faculty_bp.route("/profile", methods=["GET", "POST"])
@faculty_required
def profile():

    faculty_profile = get_faculty_profile()

    if request.method == "POST":

        full_name = request.form.get(
            "full_name", ""
        ).strip()

        phone = request.form.get(
            "phone", ""
        ).strip()

        if not full_name:
            flash("Full name is required.", "danger")
            return redirect(url_for("faculty.profile"))

        current_user.full_name = full_name
        faculty_profile.phone = phone or None

        db.session.commit()

        flash("Profile updated successfully.", "success")

        return redirect(url_for("faculty.profile"))

    return render_template(
        "faculty/profile.html",
        profile=faculty_profile,
        full_name=current_user.full_name,
        phone=faculty_profile.phone,
    )


# =========================================================
# CLASS LIST
# =========================================================

@faculty_bp.route("/classes")
@faculty_required
def classes():

    faculty_profile = get_faculty_profile()

    classrooms = Classroom.query.filter_by(
        faculty_id=faculty_profile.id
    ).order_by(
        Classroom.subject_name.asc()
    ).all()

    total_students = sum(
        Enrollment.query.filter_by(
            classroom_id=classroom.id,
            status="approved",
        ).count()
        for classroom in classrooms
    )

    return render_template(
        "faculty/classes.html",
        classrooms=classrooms,
        total_students=total_students,
        quick_attendance_classes=get_quick_attendance_classes(
            faculty_profile
        ),
        academic_courses=ACADEMIC_COURSES,
        academic_departments=ACADEMIC_DEPARTMENTS,
        academic_semesters=ACADEMIC_SEMESTERS,
        academic_divisions=ACADEMIC_DIVISIONS,
        quick_attendance_return="classes",
        today_date=date.today().isoformat(),
    )


# =========================================================
# CREATE CLASS
# =========================================================

@faculty_bp.route(
    "/classes/create",
    methods=["GET", "POST"],
)
@faculty_required
def create_class():

    faculty_profile = get_faculty_profile()

    if request.method == "POST":
        classroom_data = get_classroom_form_data()

        if not classroom_data:
            flash(
                "Choose valid academic options and complete all class details.",
                "danger",
            )
            return redirect(url_for("faculty.create_class"))

        classroom = Classroom(
            faculty_id=faculty_profile.id,
            **classroom_data,
            is_active=True,
        )

        try:
            db.session.add(classroom)
            db.session.flush()
            enroll_approved_students_in_matching_classroom(
                classroom
            )
            db.session.commit()

        except SQLAlchemyError:
            db.session.rollback()
            current_app.logger.exception("Unable to create classroom.")
            flash(
                "Unable to create classroom. Please try again.",
                "danger",
            )
            return redirect(url_for("faculty.create_class"))

        flash("Classroom created successfully.", "success")

        return redirect(
            url_for(
                "faculty.class_details",
                classroom_id=classroom.id,
            )
        )

    return render_template(
        "faculty/create_class.html",
        profile=faculty_profile,
        academic_courses=ACADEMIC_COURSES,
        academic_departments=ACADEMIC_DEPARTMENTS,
        academic_semesters=ACADEMIC_SEMESTERS,
        academic_divisions=ACADEMIC_DIVISIONS,
    )


# =========================================================
# EDIT AND DELETE CLASS
# =========================================================

@faculty_bp.route(
    "/classes/<int:classroom_id>/edit",
    methods=["GET", "POST"],
)
@faculty_required
def edit_class(classroom_id):

    classroom = get_faculty_classroom(classroom_id)

    if request.method == "POST":
        classroom_data = get_classroom_form_data()

        if not classroom_data:
            flash(
                "Choose valid academic options and complete all class details.",
                "danger",
            )
            return redirect(
                url_for(
                    "faculty.edit_class",
                    classroom_id=classroom.id,
                )
            )

        for field, value in classroom_data.items():
            setattr(classroom, field, value)

        try:
            enroll_approved_students_in_matching_classroom(
                classroom
            )
            db.session.commit()
        except SQLAlchemyError:
            db.session.rollback()
            current_app.logger.exception("Unable to update classroom.")
            flash(
                "Unable to update classroom. Please try again.",
                "danger",
            )
            return redirect(
                url_for(
                    "faculty.edit_class",
                    classroom_id=classroom.id,
                )
            )

        flash("Classroom updated successfully.", "success")
        return redirect(
            url_for(
                "faculty.class_details",
                classroom_id=classroom.id,
            )
        )

    return render_template(
        "faculty/edit_class.html",
        classroom=classroom,
        academic_courses=ACADEMIC_COURSES,
        academic_departments=ACADEMIC_DEPARTMENTS,
        academic_semesters=ACADEMIC_SEMESTERS,
        academic_divisions=ACADEMIC_DIVISIONS,
    )


@faculty_bp.route(
    "/classes/<int:classroom_id>/delete",
    methods=["POST"],
)
@faculty_required
def delete_class(classroom_id):

    classroom = get_faculty_classroom(classroom_id)

    try:
        db.session.delete(classroom)
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception("Unable to delete classroom.")
        flash(
            "Unable to delete classroom. Please try again.",
            "danger",
        )
        return redirect(url_for("faculty.classes"))

    flash("Classroom and its attendance data deleted.", "success")
    return redirect(url_for("faculty.classes"))


# =========================================================
# CLASS DETAILS
# =========================================================

@faculty_bp.route("/classes/<int:classroom_id>")
@faculty_required
def class_details(classroom_id):

    classroom = get_faculty_classroom(classroom_id)

    enrolled_students = (
        Enrollment.query
        .filter_by(
            classroom_id=classroom.id,
            status="approved",
        )
        .order_by(Enrollment.id.desc())
        .all()
    )

    pending_enrollments = (
        Enrollment.query
        .filter_by(
            classroom_id=classroom.id,
            status="pending",
        )
        .order_by(Enrollment.id.desc())
        .all()
    )

    sessions = (
        AttendanceSession.query
        .filter_by(classroom_id=classroom.id)
        .order_by(AttendanceSession.session_date.desc())
        .all()
    )

    return render_template(
        "faculty/class_details.html",
        classroom=classroom,
        enrolled_students=enrolled_students,
        pending_enrollments=pending_enrollments,
        sessions=sessions,
    )


# =========================================================
# REVIEW STUDENT ENROLLMENT
# =========================================================

@faculty_bp.route(
    "/enrollments/<int:enrollment_id>/review",
    methods=["POST"],
)
@faculty_required
def review_enrollment(enrollment_id):

    enrollment = db.session.get(
        Enrollment,
        enrollment_id,
    )

    if not enrollment:
        abort(404)

    classroom = get_faculty_classroom(
        enrollment.classroom_id
    )

    if enrollment.status != "pending":

        flash(
            "This enrollment request has already been reviewed.",
            "warning",
        )

        return redirect(
            url_for(
                "faculty.class_details",
                classroom_id=classroom.id,
            )
        )

    action = request.form.get(
        "action", ""
    ).strip().lower()

    if action not in ("approve", "reject"):

        flash("Invalid enrollment action.", "danger")

        return redirect(
            url_for(
                "faculty.class_details",
                classroom_id=classroom.id,
            )
        )

    enrollment.status = (
        "approved" if action == "approve" else "rejected"
    )

    student = enrollment.student

    if student and student.user:

        notification = Notification(
            user_id=student.user.id,
            title=(
                "Class Enrollment Approved"
                if action == "approve"
                else "Class Enrollment Rejected"
            ),
            message=(
                f"Your request to join {classroom.subject_name} "
                "has been approved."
                if action == "approve"
                else f"Your request to join {classroom.subject_name} "
                "has been rejected."
            ),
            notification_type="academic",
        )

        db.session.add(notification)

    try:
        db.session.commit()

    except Exception:
        db.session.rollback()
        flash("Unable to review enrollment request.", "danger")

        return redirect(
            url_for(
                "faculty.class_details",
                classroom_id=classroom.id,
            )
        )

    flash(
        f"Enrollment request {action}d successfully.",
        "success",
    )

    return redirect(
        url_for(
            "faculty.class_details",
            classroom_id=classroom.id,
        )
    )


# =========================================================
# CREATE ATTENDANCE SESSION
# =========================================================

@faculty_bp.route(
    "/classes/<int:classroom_id>/attendance/create",
    methods=["GET", "POST"],
)
@faculty_required
def create_attendance_session(classroom_id):

    classroom = get_faculty_classroom(classroom_id)

    if not classroom.is_active:

        flash("This classroom is inactive.", "warning")

        return redirect(
            url_for(
                "faculty.class_details",
                classroom_id=classroom.id,
            )
        )

    if request.method == "POST":

        session_date = request.form.get(
            "session_date", ""
        ).strip()

        lecture_number = request.form.get(
            "lecture_number", ""
        ).strip()

        topic = request.form.get(
            "topic", ""
        ).strip()

        try:
            parsed_date = date.fromisoformat(session_date)
            parsed_lecture = int(lecture_number)

            if parsed_lecture < 1:
                raise ValueError

        except (ValueError, TypeError):

            flash(
                "Enter a valid date and lecture number.",
                "danger",
            )

            return redirect(
                url_for(
                    "faculty.create_attendance_session",
                    classroom_id=classroom.id,
                )
            )

        attendance_session = AttendanceSession(
            classroom_id=classroom.id,
            session_date=parsed_date,
            lecture_number=parsed_lecture,
            topic=topic or None,
            created_by=current_user.id,
            started_at=datetime.utcnow(),
            status="open",
        )

        try:
            db.session.add(attendance_session)
            db.session.commit()

        except Exception:
            db.session.rollback()

            flash(
                "Unable to create attendance session.",
                "danger",
            )

            return redirect(
                url_for(
                    "faculty.class_details",
                    classroom_id=classroom.id,
                )
            )

        flash(
            "Attendance session created successfully.",
            "success",
        )

        return redirect(
            url_for(
                "faculty.take_attendance",
                session_id=attendance_session.id,
            )
        )

    return render_template(
        "faculty/create_attendance.html",
        classroom=classroom,
    )


@faculty_bp.route(
    "/attendance/quick",
    methods=["POST"],
)
@faculty_required
def quick_attendance():

    return_endpoint = (
        "faculty.dashboard"
        if request.form.get("return_to") == "dashboard"
        else "faculty.classes"
    )

    def redirect_to_quick_form():
        return redirect(url_for(return_endpoint))

    try:
        classroom_id = int(
            request.form.get("classroom_id", "").strip()
        )
    except (ValueError, TypeError):
        flash("Choose a valid class.", "danger")
        return redirect_to_quick_form()

    classroom = get_faculty_classroom(classroom_id)

    if not classroom.is_active:
        flash("Quick attendance is available for active classes only.", "warning")
        return redirect_to_quick_form()

    course = normalize_academic_choice(
        request.form.get("course"),
        ACADEMIC_COURSES,
    )
    department = normalize_academic_choice(
        request.form.get("department"),
        ACADEMIC_DEPARTMENTS,
    )
    semester = normalize_academic_choice(
        request.form.get("semester"),
        ACADEMIC_SEMESTERS,
    )
    division = normalize_academic_choice(
        request.form.get("division"),
        ACADEMIC_DIVISIONS,
    )

    classroom_matches_filters = (
        normalize_academic_choice(
            classroom.course,
            ACADEMIC_COURSES,
        ) == course
        and normalize_academic_choice(
            classroom.department,
            ACADEMIC_DEPARTMENTS,
        ) == department
        and classroom.semester == semester
        and normalize_academic_choice(
            classroom.division,
            ACADEMIC_DIVISIONS,
        ) == division
    )

    if (
        not all([course, department, semester, division])
        or not classroom_matches_filters
    ):
        flash("Choose filters that match the selected class.", "danger")
        return redirect_to_quick_form()

    try:
        session_date = date.fromisoformat(
            request.form.get("session_date", "").strip()
        )
        lecture_number = int(
            request.form.get("lecture_number", "").strip()
        )
    except (ValueError, TypeError):
        flash("Enter a valid lecture date and number.", "danger")
        return redirect_to_quick_form()

    topic = request.form.get("topic", "").strip()
    mode = request.form.get("mode", "").strip().lower()

    if not 1 <= lecture_number <= 20 or len(topic) > 150:
        flash(
            "Lecture number must be between 1 and 20, and topic must be 150 characters or fewer.",
            "danger",
        )
        return redirect_to_quick_form()

    if mode not in ("manual", "face"):
        flash("Choose Manual or Face Recognition mode.", "danger")
        return redirect_to_quick_form()

    attendance_session = AttendanceSession(
        classroom_id=classroom.id,
        session_date=session_date,
        lecture_number=lecture_number,
        topic=topic or None,
        created_by=current_user.id,
        status="open",
    )

    try:
        db.session.add(attendance_session)
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception(
            "Unable to start quick attendance."
        )
        flash("Unable to start attendance. Please try again.", "danger")
        return redirect_to_quick_form()

    flash("Attendance session created successfully.", "success")

    endpoint = (
        "face.camera"
        if mode == "face"
        else "faculty.take_attendance"
    )
    return redirect(
        url_for(
            endpoint,
            session_id=attendance_session.id,
        )
    )


# =========================================================
# FACE ATTENDANCE PAGE ALIAS
# =========================================================

@faculty_bp.route("/face-attendance/<int:session_id>")
@faculty_required
def face_attendance(session_id):

    return redirect(
        url_for(
            "face.camera",
            session_id=session_id,
        )
    )


@faculty_bp.route(
    "/face-attendance/<int:session_id>/complete",
    methods=["POST"],
)
@faculty_required
def complete_face_attendance(session_id):
    return finalize_face_attendance(session_id)


# =========================================================
# TAKE MANUAL ATTENDANCE
# =========================================================

@faculty_bp.route(
    "/attendance/<int:session_id>",
    methods=["GET", "POST"],
)
@faculty_required
def take_attendance(session_id):

    attendance_session = get_faculty_session(session_id)

    if attendance_session.status != "open":

        flash(
            "This attendance session is already closed.",
            "warning",
        )

        return redirect(
            url_for(
                "faculty.class_details",
                classroom_id=attendance_session.classroom_id,
            )
        )

    enrollments = (
        Enrollment.query
        .filter_by(
            classroom_id=attendance_session.classroom_id,
            status="approved",
        )
        .all()
    )

    students = [
        enrollment.student
        for enrollment in enrollments
        if enrollment.student is not None
    ]

    existing_records = AttendanceRecord.query.filter_by(
        session_id=attendance_session.id
    ).all()

    present_student_ids = [
        record.student_id
        for record in existing_records
        if record.attendance_status == "present"
    ]

    if request.method == "POST":

        selected_ids = set()

        for value in request.form.getlist("present_students"):

            try:
                selected_ids.add(int(value))

            except (ValueError, TypeError):
                continue

        valid_student_ids = {
            student.id for student in students
        }

        if not selected_ids.issubset(valid_student_ids):

            flash("Invalid student selection.", "danger")

            return redirect(
                url_for(
                    "faculty.take_attendance",
                    session_id=attendance_session.id,
                )
            )

        try:
            for student in students:

                attendance_status = (
                    "present"
                    if student.id in selected_ids
                    else "absent"
                )

                record = AttendanceRecord.query.filter_by(
                    session_id=attendance_session.id,
                    student_id=student.id,
                ).first()

                if record:

                    record.attendance_status = attendance_status
                    record.method = "manual"
                    record.marked_by = current_user.id
                    record.marked_at = datetime.utcnow()

                else:

                    db.session.add(
                        AttendanceRecord(
                            session_id=attendance_session.id,
                            student_id=student.id,
                            attendance_status=attendance_status,
                            method="manual",
                            marked_by=current_user.id,
                            marked_at=datetime.utcnow(),
                        )
                    )

            db.session.commit()

        except Exception:
            db.session.rollback()

            flash(
                "Unable to save attendance. Please try again.",
                "danger",
            )

            return redirect(
                url_for(
                    "faculty.take_attendance",
                    session_id=attendance_session.id,
                )
            )

        flash("Attendance saved successfully.", "success")

        return redirect(
            url_for(
                "faculty.take_attendance",
                session_id=attendance_session.id,
            )
        )

    return render_template(
        "faculty/take_attendance.html",
        session=attendance_session,
        students=students,
        present_student_ids=present_student_ids,
    )


# =========================================================
# CLOSE ATTENDANCE SESSION
# Unmarked enrolled students become absent.
# =========================================================

@faculty_bp.route(
    "/attendance/<int:session_id>/close",
    methods=["POST"],
)
@faculty_required
def close_attendance(session_id):

    attendance_session = get_faculty_session(session_id)

    if attendance_session.status != "open":

        flash(
            "This attendance session is already closed.",
            "warning",
        )

        return redirect(
            url_for(
                "faculty.class_details",
                classroom_id=attendance_session.classroom_id,
            )
        )

    enrollments = (
        Enrollment.query
        .filter_by(
            classroom_id=attendance_session.classroom_id,
            status="approved",
        )
        .all()
    )

    try:
        for enrollment in enrollments:

            student = enrollment.student

            if not student:
                continue

            record = AttendanceRecord.query.filter_by(
                session_id=attendance_session.id,
                student_id=student.id,
            ).first()

            if not record:

                db.session.add(
                    AttendanceRecord(
                        session_id=attendance_session.id,
                        student_id=student.id,
                        attendance_status="absent",
                        method="manual",
                        marked_by=current_user.id,
                        marked_at=datetime.utcnow(),
                        remarks=(
                            "Automatically marked absent "
                            "when session closed."
                        ),
                    )
                )

        attendance_session.status = "closed"
        attendance_session.ended_at = datetime.utcnow()

        db.session.commit()

    except Exception:
        db.session.rollback()

        flash(
            "Unable to close attendance session.",
            "danger",
        )

        return redirect(
            url_for(
                "faculty.take_attendance",
                session_id=attendance_session.id,
            )
        )

    flash(
        "Attendance session closed. "
        "Unmarked students were marked absent.",
        "success",
    )

    return redirect(
        url_for(
            "faculty.class_details",
            classroom_id=attendance_session.classroom_id,
        )
    )
