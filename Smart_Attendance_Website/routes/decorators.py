
from functools import wraps

from flask import abort, flash, redirect, url_for
from flask_login import current_user, login_required, logout_user


def role_required(*allowed_roles):
    """
    Restrict a route to authenticated users with approved accounts
    and one of the specified roles.
    """
    def decorator(view_function):

        @wraps(view_function)
        @login_required
        def wrapped_view(*args, **kwargs):

            if current_user.status != "approved":
                logout_user()
                flash(
                    "Your account is not approved yet. "
                    "Please contact the administrator.",
                    "warning",
                )
                return redirect(url_for("auth.login"))

            if current_user.role not in allowed_roles:
                abort(403)

            return view_function(*args, **kwargs)

        return wrapped_view

    return decorator


def admin_required(view_function):
    """Allow only approved administrators."""
    return role_required("admin")(view_function)


def faculty_required(view_function):
    """Allow only approved faculty members."""
    return role_required("faculty")(view_function)


def student_required(view_function):
    """Allow only approved students."""
    return role_required("student")(view_function)
