
from extensions import db

from models import (
    User,
    FacultyProfile,
    Notification,
    Enrollment,
)


# =========================================================
# SINGLE USER NOTIFICATION
# =========================================================

def send_notification(
    user_id,
    title,
    message,
    notification_type="general",
    commit=True,
):
    """Create a notification for one user."""

    user = db.session.get(User, user_id)

    if not user:
        return None

    notification = Notification(
        user_id=user_id,
        title=title,
        message=message,
        notification_type=notification_type,
        is_read=False,
    )

    try:

        db.session.add(notification)

        if commit:
            db.session.commit()

        return notification

    except Exception:

        if commit:
            db.session.rollback()

        return None


# =========================================================
# BULK NOTIFICATIONS
# =========================================================

def send_bulk_notifications(
    user_ids,
    title,
    message,
    notification_type="announcement",
):
    """Send the same notification to multiple approved users."""

    if not user_ids:
        return 0

    unique_ids = set(user_ids)

    users = User.query.filter(
        User.id.in_(unique_ids),
        User.status == "approved",
    ).all()

    notifications = [
        Notification(
            user_id=user.id,
            title=title,
            message=message,
            notification_type=notification_type,
            is_read=False,
        )
        for user in users
    ]

    try:

        db.session.add_all(notifications)
        db.session.commit()

        return len(notifications)

    except Exception:

        db.session.rollback()

        return 0


# =========================================================
# LOW ATTENDANCE NOTIFICATION
# =========================================================

def notify_low_attendance(student, subject, percentage):
    """Notify a student when subject attendance falls below 50%."""

    if not student or percentage >= 50:
        return None

    return send_notification(
        user_id=student.user_id,
        title="Low Attendance Warning",
        message=(
            f"Your attendance in {subject} is "
            f"{percentage:.2f}%. Please attend upcoming lectures "
            "to improve your attendance."
        ),
        notification_type="warning",
    )


# =========================================================
# ENROLLMENT STATUS NOTIFICATION
# =========================================================

def notify_enrollment_status(student, classroom, status):
    """Notify a student when an enrollment request is reviewed."""

    if not student or not classroom:
        return None

    if status not in {"approved", "rejected"}:
        return None

    if status == "approved":

        title = "Enrollment Approved"

        message = (
            f"Your enrollment request for {classroom.subject_name} "
            "has been approved."
        )

        notification_type = "success"

    else:

        title = "Enrollment Rejected"

        message = (
            f"Your enrollment request for {classroom.subject_name} "
            "has been rejected. Please contact your faculty."
        )

        notification_type = "warning"

    return send_notification(
        user_id=student.user_id,
        title=title,
        message=message,
        notification_type=notification_type,
    )


# =========================================================
# ATTENDANCE NOTIFICATION
# =========================================================

def notify_attendance_marked(
    student,
    classroom,
    attendance_status,
):
    """Notify a student about their attendance record."""

    if not student or not classroom:
        return None

    attendance_status = (
        attendance_status or ""
    ).lower()

    if attendance_status not in {"present", "absent"}:
        return None

    return send_notification(
        user_id=student.user_id,
        title="Attendance Updated",
        message=(
            f"You were marked {attendance_status.upper()} "
            f"for {classroom.subject_name}."
        ),
        notification_type=(
            "success"
            if attendance_status == "present"
            else "warning"
        ),
    )


# =========================================================
# ROLE-BASED ANNOUNCEMENTS
# =========================================================

def send_announcement_to_role(
    role,
    title,
    message,
    notification_type="announcement",
):
    """Send an announcement to all approved users of a role."""

    if role not in {"student", "faculty"}:
        return 0

    users = User.query.filter_by(
        role=role,
        status="approved",
    ).all()

    return send_bulk_notifications(
        user_ids=[user.id for user in users],
        title=title,
        message=message,
        notification_type=notification_type,
    )


# =========================================================
# FACULTY ENROLLMENT REQUEST NOTIFICATION
# =========================================================

def notify_class_enrollment_request(classroom, student):
    """Notify the class faculty about a new enrollment request."""

    if not classroom or not student:
        return None

    faculty_profile = db.session.get(
        FacultyProfile,
        classroom.faculty_id,
    )

    if not faculty_profile:
        return None

    faculty_user_id = faculty_profile.user_id

    return send_notification(
        user_id=faculty_user_id,
        title="New Enrollment Request",
        message=(
            f"{student.user.full_name} has requested enrollment "
            f"in {classroom.subject_name}."
        ),
        notification_type="info",
    )


# =========================================================
# CLASS STUDENT NOTIFICATIONS
# =========================================================

def notify_class_students(
    classroom_id,
    title,
    message,
    notification_type="announcement",
):
    """Notify all approved students in a classroom."""

    enrollments = Enrollment.query.filter_by(
        classroom_id=classroom_id,
        status="approved",
    ).all()

    student_user_ids = [
        enrollment.student.user_id
        for enrollment in enrollments
        if enrollment.student and enrollment.student.user
    ]

    return send_bulk_notifications(
        user_ids=student_user_ids,
        title=title,
        message=message,
        notification_type=notification_type,
    )
