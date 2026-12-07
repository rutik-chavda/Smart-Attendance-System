
from flask import (
    Blueprint,
    render_template,
    request,
    flash,
    redirect,
    url_for,
)
from flask_login import current_user

from models import User, Classroom


main_bp = Blueprint(
    "main",
    __name__,
)


# =========================================================
# HOME PAGE
# =========================================================

@main_bp.route("/")
def home():

    if current_user.is_authenticated:
        dashboards = {
            "student": "student.dashboard",
            "faculty": "faculty.dashboard",
            "admin": "admin.dashboard",
        }
        dashboard_endpoint = dashboards.get(current_user.role)
        if dashboard_endpoint:
            return redirect(url_for(dashboard_endpoint))

    total_students = User.query.filter_by(
        role="student",
        status="approved",
    ).count()

    total_faculty = User.query.filter_by(
        role="faculty",
        status="approved",
    ).count()

    total_classes = Classroom.query.filter_by(
        is_active=True,
    ).count()

    return render_template(
        "main/home.html",
        total_students=total_students,
        total_faculty=total_faculty,
        total_classes=total_classes,
    )


# =========================================================
# ABOUT PAGE
# =========================================================

@main_bp.route("/about")
def about():

    return render_template(
        "main/about.html"
    )


# =========================================================
# CONTACT PAGE
# =========================================================

@main_bp.route(
    "/contact",
    methods=["GET", "POST"],
)
def contact():

    if request.method == "POST":

        name = request.form.get(
            "name", ""
        ).strip()

        email = request.form.get(
            "email", ""
        ).strip()

        subject = request.form.get(
            "subject", ""
        ).strip()

        message = request.form.get(
            "message", ""
        ).strip()

        # -------------------------------------------------
        # REQUIRED FIELD VALIDATION
        # -------------------------------------------------

        if not all([
            name,
            email,
            subject,
            message,
        ]):

            flash(
                "Please complete all contact form fields.",
                "danger",
            )

        # -------------------------------------------------
        # INPUT LENGTH VALIDATION
        # -------------------------------------------------

        elif (
            len(name) > 100
            or len(email) > 254
            or len(subject) > 200
        ):

            flash(
                "One or more fields exceed the allowed length.",
                "danger",
            )

        elif len(message) > 3000:

            flash(
                "Your message is too long.",
                "danger",
            )

        # -------------------------------------------------
        # CONTACT FORM NOT YET CONNECTED
        # -------------------------------------------------

        else:

            flash(
                "Thank you for your interest in SmartAttend. "
                "The contact form is not connected to message storage "
                "or email delivery yet.",
                "info",
            )

            return redirect(
                url_for("main.contact")
            )

    return render_template(
        "main/contact.html"
    )


# =========================================================
# GLOBAL ERROR HANDLERS
# =========================================================

@main_bp.app_errorhandler(403)
def forbidden(error):

    return render_template(
        "errors/403.html"
    ), 403


@main_bp.app_errorhandler(404)
def page_not_found(error):

    return render_template(
        "errors/404.html"
    ), 404


@main_bp.app_errorhandler(500)
def internal_server_error(error):

    return render_template(
        "errors/500.html"
    ), 500
