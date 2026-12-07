
from flask import (
    Blueprint,
    render_template,
    redirect,
    url_for,
    flash,
    abort,
)

from flask_login import current_user

from extensions import db
from models import Notification

from routes.decorators import role_required


notifications_bp = Blueprint(
    "notifications",
    __name__,
    url_prefix="/notifications",
)


# =========================================================
# NOTIFICATION LIST
# =========================================================

@notifications_bp.route("/")
@role_required("student", "faculty", "admin")
def index():

    notifications = (
        Notification.query
        .filter_by(user_id=current_user.id)
        .order_by(Notification.created_at.desc())
        .all()
    )

    unread_count = (
        Notification.query
        .filter_by(
            user_id=current_user.id,
            is_read=False,
        )
        .count()
    )

    return render_template(
        "shared/notifications.html",
        notifications=notifications,
        unread_count=unread_count,
    )


# =========================================================
# MARK ONE NOTIFICATION AS READ
# =========================================================

@notifications_bp.route(
    "/<int:notification_id>/read",
    methods=["POST"],
)
@role_required("student", "faculty", "admin")
def mark_read(notification_id):

    notification = Notification.query.filter_by(
        id=notification_id,
        user_id=current_user.id,
    ).first()

    if notification is None:
        abort(404)

    if not notification.is_read:

        try:
            notification.is_read = True
            db.session.commit()

            flash(
                "Notification marked as read.",
                "success",
            )

        except Exception:
            db.session.rollback()

            flash(
                "Unable to update notification. Please try again.",
                "danger",
            )

    return redirect(url_for("notifications.index"))


# =========================================================
# MARK ALL NOTIFICATIONS AS READ
# =========================================================

@notifications_bp.route(
    "/read-all",
    methods=["POST"],
)
@role_required("student", "faculty", "admin")
def mark_all_read():

    try:

        unread_notifications = Notification.query.filter_by(
            user_id=current_user.id,
            is_read=False,
        )

        unread_count = unread_notifications.count()

        if unread_count > 0:

            unread_notifications.update(
                {"is_read": True},
                synchronize_session=False,
            )

            db.session.commit()

            flash(
                "All notifications marked as read.",
                "success",
            )

        else:

            flash(
                "You have no unread notifications.",
                "info",
            )

    except Exception:
        db.session.rollback()

        flash(
            "Unable to update notifications. Please try again.",
            "danger",
        )

    return redirect(url_for("notifications.index"))
