
from datetime import datetime

from extensions import db

from models import (
    User,
    ApprovalLog,
    StudentProfile,
    FacultyProfile,
    Notification,
)


# =========================================================
# REVIEW USER REGISTRATION
# =========================================================

def review_user_registration(
    user_id,
    reviewer_id,
    action,
    remarks=None,
):
    """
    Approve or reject a pending student/faculty registration.
    Creates an approval history entry and notification.
    """

    action = (action or "").strip().lower()

    if action not in {"approve", "reject"}:
        return False, "Invalid review action."

    user = db.session.get(User, user_id)

    if not user:
        return False, "User not found."

    reviewer = db.session.get(User, reviewer_id)

    if (
        not reviewer
        or reviewer.role != "admin"
        or reviewer.status != "approved"
    ):
        return False, "Only an approved administrator can review registrations."

    if user.role not in {"student", "faculty"}:
        return False, "Only student and faculty registrations can be reviewed."

    if user.status != "pending":
        return False, "This registration has already been reviewed."

    try:

        if action == "approve":

            user.status = "approved"

            notification_title = "Registration Approved"

            notification_message = (
                "Your SmartAttend registration has been approved. "
                "You can now log in to your account."
            )

            notification_type = "success"

        else:

            user.status = "rejected"

            notification_title = "Registration Rejected"

            notification_message = (
                "Your SmartAttend registration has been rejected. "
                "Please contact the administrator for more information."
            )

            notification_type = "warning"

        approval_log = ApprovalLog(
            user_id=user.id,
            reviewed_by=reviewer.id,
            action=action,
            remarks=(remarks or "").strip() or None,
            reviewed_at=datetime.utcnow(),
        )

        notification = Notification(
            user_id=user.id,
            title=notification_title,
            message=notification_message,
            notification_type=notification_type,
            is_read=False,
        )

        db.session.add_all([
            approval_log,
            notification,
        ])

        db.session.commit()

        return True, (
            "Registration approved successfully."
            if action == "approve"
            else "Registration rejected successfully."
        )

    except Exception:

        db.session.rollback()

        return False, (
            "Unable to update registration. Please try again."
        )


# =========================================================
# GET PENDING REGISTRATIONS
# =========================================================

def get_pending_registrations(role=None):
    """Return pending student and faculty registrations."""

    query = User.query.filter_by(
        status="pending"
    )

    if role in {"student", "faculty"}:

        query = query.filter_by(
            role=role
        )

    else:

        query = query.filter(
            User.role.in_(["student", "faculty"])
        )

    return (
        query
        .order_by(User.created_at.asc())
        .all()
    )


# =========================================================
# GET APPROVAL HISTORY
# =========================================================

def get_approval_history(limit=100):
    """Return recent registration approval and rejection records."""

    try:
        limit = max(1, min(int(limit), 500))
    except (TypeError, ValueError):
        limit = 100

    return (
        ApprovalLog.query
        .order_by(ApprovalLog.reviewed_at.desc())
        .limit(limit)
        .all()
    )


# =========================================================
# GET REGISTRATION DETAILS
# =========================================================

def get_registration_details(user_id):
    """Return a user's registration profile based on their role."""

    user = db.session.get(
        User,
        user_id,
    )

    if not user:
        return None

    if user.role == "student":

        profile = StudentProfile.query.filter_by(
            user_id=user.id
        ).first()

    elif user.role == "faculty":

        profile = FacultyProfile.query.filter_by(
            user_id=user.id
        ).first()

    else:

        profile = None

    return {
        "user": user,
        "profile": profile,
    }
