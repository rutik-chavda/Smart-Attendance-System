
from flask import (
    Blueprint,
    render_template,
    request,
    redirect,
    url_for,
    flash,
)

from flask_login import current_user
from sqlalchemy import or_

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
    ApprovalLog,
)

from routes.decorators import admin_required
from services.enrollment_service import (
    enroll_student_in_matching_classrooms,
)


admin_bp = Blueprint("admin", __name__, url_prefix="/admin")


# =========================================================
# HELPER: LOW ATTENDANCE DATA
# =========================================================

def build_low_attendance_data():

    results = []

    enrollments = (
        Enrollment.query
        .filter_by(status="approved")
        .all()
    )

    for enrollment in enrollments:

        student = enrollment.student
        classroom = enrollment.classroom

        if not student or not classroom:
            continue

        sessions = (
            AttendanceSession.query
            .filter_by(classroom_id=classroom.id)
            .filter(AttendanceSession.status == "closed")
            .all()
        )

        session_ids = [session.id for session in sessions]

        if not session_ids:
            continue

        records = (
            AttendanceRecord.query
            .filter(
                AttendanceRecord.student_id == student.id,
                AttendanceRecord.session_id.in_(session_ids),
            )
            .all()
        )

        present = sum(
            1 for record in records
            if record.attendance_status == "present"
        )

        total = sum(
            1 for record in records
            if record.attendance_status in ("present", "absent")
        )

        if total == 0:
            continue

        percentage = (present / total) * 100

        if percentage < 50:

            results.append({
                "student_id": student.id,
                "student_name": (
                    student.user.full_name
                    if student.user else "Unknown Student"
                ),
                "enrollment_number": student.enrollment_number,
                "department": student.department,
                "subject": classroom.subject_name,
                "present": present,
                "total": total,
                "percentage": round(percentage, 1),
            })

    return sorted(
        results,
        key=lambda item: item["percentage"]
    )


# =========================================================
# ADMIN DASHBOARD
# =========================================================

@admin_bp.route("/dashboard")
@admin_required
def dashboard():

    total_students = (
        StudentProfile.query
        .join(User)
        .filter(User.status == "approved")
        .count()
    )

    total_faculty = (
        FacultyProfile.query
        .join(User)
        .filter(User.status == "approved")
        .count()
    )

    pending_approvals = (
        User.query
        .filter_by(status="pending")
        .filter(User.role.in_(["student", "faculty"]))
        .count()
    )

    total_classes = Classroom.query.count()

    pending_users = (
        User.query
        .filter_by(status="pending")
        .filter(User.role.in_(["student", "faculty"]))
        .order_by(User.created_at.desc())
        .limit(10)
        .all()
    )

    low_attendance = build_low_attendance_data()[:10]

    return render_template(
        "admin/dashboard.html",
        total_students=total_students,
        total_faculty=total_faculty,
        pending_approvals=pending_approvals,
        total_classes=total_classes,
        pending_users=pending_users,
        low_attendance=low_attendance,
    )


# =========================================================
# USER MANAGEMENT
# =========================================================

@admin_bp.route("/users")
@admin_required
def users():

    search = request.args.get("search", "").strip()
    role = request.args.get("role", "").strip()
    status = request.args.get("status", "").strip()

    query = User.query

    if search:
        query = query.filter(
            or_(
                User.full_name.ilike(f"%{search}%"),
                User.email.ilike(f"%{search}%"),
            )
        )

    if role in ("student", "faculty", "admin"):
        query = query.filter_by(role=role)

    if status in ("pending", "approved", "rejected", "blocked"):
        query = query.filter_by(status=status)

    users_list = (
        query
        .order_by(User.created_at.desc())
        .all()
    )

    return render_template(
        "admin/users.html",
        users=users_list,
    )


# =========================================================
# REVIEW USER REGISTRATION
# =========================================================

@admin_bp.route("/users/<int:user_id>/review", methods=["POST"])
@admin_required
def review_user(user_id):

    user = db.session.get(User, user_id)

    if not user:
        flash("User not found.", "danger")
        return redirect(url_for("admin.users"))

    if user.role == "admin":
        flash(
            "Administrator accounts cannot be reviewed here.",
            "danger"
        )
        return redirect(url_for("admin.users"))

    action = request.form.get("action", "").strip()
    remarks = request.form.get("remarks", "").strip()

    if action not in ("approve", "reject", "block", "unblock"):
        flash("Invalid review action.", "danger")
        return redirect(url_for("admin.users"))

    if action in ("approve", "reject") and user.status != "pending":
        flash("Only pending registrations can be approved or rejected.", "warning")
        return redirect(url_for("admin.users"))

    if action == "block" and user.status != "approved":
        flash("Only approved accounts can be blocked.", "warning")
        return redirect(url_for("admin.users"))

    if action == "unblock" and user.status not in ("blocked", "rejected"):
        flash("This account cannot be unblocked.", "warning")
        return redirect(url_for("admin.users"))

    try:

        if action in ("approve", "unblock"):
            user.status = "approved"
        elif action == "reject":
            user.status = "rejected"
        else:
            user.status = "blocked"

        approval_log = ApprovalLog(
            user_id=user.id,
            reviewed_by=current_user.id,
            action=action,
            remarks=remarks or None,
        )

        notification = Notification(
            user_id=user.id,
            title={
                "approve": "Registration Approved",
                "reject": "Registration Rejected",
                "block": "Account Blocked",
                "unblock": "Account Unblocked",
            }[action],
            message=(
                "Your SmartAttend account has been approved."
                if action in ("approve", "unblock")
                else "Your account status has changed. Please contact the administrator."
                if action in ("reject", "block")
                else "Your account status has changed."
            ),
            notification_type="approval",
        )

        db.session.add(approval_log)
        db.session.add(notification)

        if (
            action in ("approve", "unblock")
            and user.role == "student"
            and user.student_profile
        ):
            enroll_student_in_matching_classrooms(
                user.student_profile
            )

        db.session.commit()

        action_message = {
            "approve": "approved",
            "reject": "rejected",
            "block": "blocked",
            "unblock": "unblocked",
        }[action]

        flash(
            f"{user.full_name}'s registration has been {action_message}.",
            "success"
        )

    except Exception:

        db.session.rollback()

        flash(
            "Unable to review this registration. Please try again.",
            "danger"
        )

    return redirect(url_for("admin.users"))


# =========================================================
# STUDENT DIRECTORY
# =========================================================

@admin_bp.route("/students")
@admin_required
def students():

    students_list = (
        StudentProfile.query
        .join(User)
        .order_by(User.full_name.asc())
        .all()
    )

    return render_template(
        "admin/students.html",
        students=students_list,
    )


# =========================================================
# FACULTY DIRECTORY
# =========================================================

@admin_bp.route("/faculty")
@admin_required
def faculty():

    faculty_members = (
        FacultyProfile.query
        .join(User)
        .order_by(User.full_name.asc())
        .all()
    )

    return render_template(
        "admin/faculty.html",
        faculty_members=faculty_members,
    )


# =========================================================
# CLASS MANAGEMENT
# =========================================================

@admin_bp.route("/classes")
@admin_required
def classes():

    classrooms = (
        Classroom.query
        .order_by(
            Classroom.department.asc(),
            Classroom.semester.asc(),
            Classroom.subject_name.asc(),
        )
        .all()
    )

    return render_template(
        "admin/classes.html",
        classrooms=classrooms,
    )


@admin_bp.route(
    "/classes/<int:classroom_id>/toggle",
    methods=["POST"],
)
@admin_required
def toggle_class(classroom_id):

    classroom = db.session.get(Classroom, classroom_id)

    if not classroom:
        flash("Classroom not found.", "danger")
        return redirect(url_for("admin.classes"))

    action = request.form.get("action", "").strip()

    if action == "deactivate":
        classroom.is_active = False
        message = "Classroom deactivated successfully."

    elif action == "activate":
        classroom.is_active = True
        message = "Classroom activated successfully."

    else:
        flash("Invalid classroom action.", "danger")
        return redirect(url_for("admin.classes"))

    try:

        db.session.commit()
        flash(message, "success")

    except Exception:

        db.session.rollback()

        flash(
            "Unable to update classroom status. Please try again.",
            "danger"
        )

    return redirect(url_for("admin.classes"))


# =========================================================
# LOW ATTENDANCE MONITORING
# =========================================================

@admin_bp.route("/low-attendance")
@admin_required
def low_attendance():

    attendance_data = build_low_attendance_data()

    return render_template(
        "admin/low_attendance.html",
        low_attendance=attendance_data,
    )


@admin_bp.route(
    "/low-attendance/send-alert",
    methods=["POST"],
)
@admin_required
def send_low_attendance_alert():

    student_id = request.form.get("student_id", type=int)
    subject_name = request.form.get("subject_name", "").strip()
    attendance_percentage = request.form.get(
        "attendance_percentage",
        type=float,
    )

    if (
        student_id is None
        or not subject_name
        or attendance_percentage is None
    ):
        flash("Invalid low attendance alert details.", "danger")
        return redirect(url_for("admin.low_attendance"))

    student = db.session.get(StudentProfile, student_id)

    if (
        not student
        or not student.user
        or student.user.role != "student"
        or student.user.status != "approved"
    ):
        flash("The selected approved student could not be found.", "danger")
        return redirect(url_for("admin.low_attendance"))

    current_alert = next(
        (
            alert
            for alert in build_low_attendance_data()
            if alert["student_id"] == student.id
            and alert["subject"] == subject_name
        ),
        None,
    )

    if (
        current_alert is None
        or round(attendance_percentage, 1) != current_alert["percentage"]
        or current_alert["percentage"] >= 50
    ):
        flash(
            "This low attendance alert is no longer current. Refresh the page and try again.",
            "warning",
        )
        return redirect(url_for("admin.low_attendance"))

    percentage = current_alert["percentage"]
    notification = Notification(
        user_id=student.user_id,
        title=f"Low Attendance Warning: {subject_name}",
        message=(
            f"Your attendance in {subject_name} is currently "
            f"{percentage:.1f}%, which is below the required 50% "
            "threshold. Please attend upcoming lectures regularly."
        ),
        notification_type="low_attendance",
        is_read=False,
    )

    try:
        db.session.add(notification)
        db.session.commit()
        flash(
            f"Low attendance alert sent to {student.user.full_name}.",
            "success",
        )
    except Exception:
        db.session.rollback()
        flash(
            "Unable to send the low attendance alert. Please try again.",
            "danger",
        )

    return redirect(url_for("admin.low_attendance"))


# =========================================================
# ADMIN ANNOUNCEMENTS
# =========================================================

@admin_bp.route("/notifications", methods=["GET", "POST"])
@admin_required
def notifications():

    if request.method == "POST":

        title = request.form.get("title", "").strip()
        message = request.form.get("message", "").strip()

        notification_type = request.form.get(
            "notification_type",
            "announcement",
        ).strip()

        recipient_type = request.form.get(
            "recipient_type",
            "all",
        ).strip()

        valid_types = {
            "announcement",
            "academic",
            "attendance",
            "important",
        }

        valid_recipients = {
            "all",
            "student",
            "faculty",
        }

        if not title or not message:
            flash("Title and message are required.", "danger")
            return redirect(url_for("admin.notifications"))

        if notification_type not in valid_types:
            flash("Invalid notification type.", "danger")
            return redirect(url_for("admin.notifications"))

        if recipient_type not in valid_recipients:
            flash("Invalid notification selection.", "danger")
            return redirect(url_for("admin.notifications"))

        recipients_query = User.query.filter_by(
            status="approved"
        )

        if recipient_type in ("student", "faculty"):

            recipients_query = recipients_query.filter_by(
                role=recipient_type
            )

        recipients = recipients_query.all()

        try:

            db.session.add_all(
                [
                    Notification(
                        user_id=user.id,
                        title=title,
                        message=message,
                        notification_type=notification_type,
                        is_read=False,
                    )
                    for user in recipients
                ]
            )

            db.session.commit()

            if recipients:
                flash(
                    f"Announcement sent to {len(recipients)} users.",
                    "success"
                )
            else:
                flash(
                    "No approved users matched the selected audience. "
                    "No announcement was sent.",
                    "warning",
                )

        except Exception:

            db.session.rollback()

            flash(
                "Unable to send the announcement. Please try again.",
                "danger"
            )

        return redirect(url_for("admin.notifications"))

    recent_notifications = (
        Notification.query
        .order_by(Notification.created_at.desc())
        .limit(30)
        .all()
    )

    return render_template(
        "admin/notifications.html",
        recent_notifications=recent_notifications,
    )


# =========================================================
# APPROVAL HISTORY
# =========================================================

@admin_bp.route("/approval-history")
@admin_required
def approval_history():

    approval_logs = (
        ApprovalLog.query
        .order_by(ApprovalLog.reviewed_at.desc())
        .all()
    )

    return render_template(
        "admin/approval_history.html",
        approval_logs=approval_logs,
    )
