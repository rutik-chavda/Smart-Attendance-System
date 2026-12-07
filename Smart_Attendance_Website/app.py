
import click
from dotenv import load_dotenv

from flask import Flask, request
from flask_login import current_user
from sqlalchemy import func

from config import Config
from extensions import db, login_manager, initialize_extensions

from models import User, Notification

from routes.main import main_bp
from routes.auth import auth_bp
from routes.student import student_bp
from routes.faculty import faculty_bp
from routes.admin import admin_bp
from routes.face import face_bp
from routes.notifications import notifications_bp
from routes.reports import reports_bp


load_dotenv()


# =========================================================
# APPLICATION FACTORY
# =========================================================

def create_app(config_class=Config):

    app = Flask(__name__)

    app.config.from_object(config_class)

    # -----------------------------------------------------
    # INITIALIZE EXTENSIONS
    # -----------------------------------------------------

    initialize_extensions(app)

    # -----------------------------------------------------
    # REGISTER BLUEPRINTS
    # -----------------------------------------------------

    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(student_bp)
    app.register_blueprint(faculty_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(face_bp)
    app.register_blueprint(notifications_bp)
    app.register_blueprint(reports_bp)

    @app.after_request
    def prevent_authenticated_response_caching(response):

        if current_user.is_authenticated or request.blueprint == "auth":
            response.headers["Cache-Control"] = (
                "no-cache, no-store, must-revalidate"
            )
            response.headers["Pragma"] = "no-cache"
            response.headers["Expires"] = "0"

        return response

    # -----------------------------------------------------
    # LOAD AUTHENTICATED USERS
    # -----------------------------------------------------

    @login_manager.user_loader
    def load_user(user_id):

        try:

            user_id = int(user_id)

            return db.session.get(User, user_id)

        except (ValueError, TypeError):

            return None

    # -----------------------------------------------------
    # GLOBAL TEMPLATE CONTEXT
    # -----------------------------------------------------

    @app.context_processor
    def inject_global_data():

        unread_notifications = 0

        if current_user.is_authenticated:

            unread_notifications = (
                Notification.query
                .filter_by(
                    user_id=current_user.id,
                    is_read=False,
                )
                .count()
            )

        return {
            "unread_notifications": unread_notifications,
            "university_name": app.config["UNIVERSITY_NAME"],
            "application_name": app.config["APPLICATION_NAME"],
        }

    # -----------------------------------------------------
    # DATABASE INITIALIZATION
    # -----------------------------------------------------

    with app.app_context():

        # Creates missing tables.
        # Does not delete existing database records.
        db.create_all()

    # =====================================================
    # CLI COMMAND: CREATE ADMIN
    # =====================================================

    @app.cli.command("create-admin")
    def create_admin():

        """Create the first or an additional administrator account."""

        full_name = click.prompt(
            "Administrator full name"
        ).strip()

        email = click.prompt(
            "Administrator email"
        ).strip().lower()

        if not full_name or len(full_name) < 2:

            raise click.ClickException(
                "Enter a valid administrator name."
            )

        if len(full_name) > 150:

            raise click.ClickException(
                "Administrator name is too long."
            )

        if (
            not email
            or "@" not in email
            or len(email) > 254
        ):

            raise click.ClickException(
                "Enter a valid email address."
            )

        existing_user = User.query.filter(
            func.lower(User.email) == email
        ).first()

        if existing_user:
            raise click.ClickException(
                f"An account with this email already exists "
                f"(role: {existing_user.role}, status: {existing_user.status}). "
                "Use 'flask reset-admin-password' to reset an existing "
                "administrator password."
            )

        password = click.prompt(
            "Administrator password",
            hide_input=True,
            confirmation_prompt=True,
        )

        if len(password) < 8:

            raise click.ClickException(
                "Password must contain at least 8 characters."
            )

        administrator = User(
            full_name=full_name,
            email=email,
            role="admin",
            status="approved",
        )

        try:

            administrator.set_password(password)

            db.session.add(administrator)
            db.session.commit()

        except Exception:

            db.session.rollback()

            raise click.ClickException(
                "Administrator account could not be created."
            )

        click.echo(
            "Administrator account created successfully!"
        )

    # =====================================================
    # CLI COMMAND: RESET ADMIN PASSWORD
    # =====================================================

    @app.cli.command("reset-admin-password")
    @click.option("--email", prompt=True)
    def reset_admin_password(email):
        """Reset the password of an existing administrator account."""

        email = email.strip().lower()

        administrator = User.query.filter(
            func.lower(User.email) == email,
            User.role == "admin",
        ).first()

        if not administrator:
            raise click.ClickException(
                "No administrator account exists with that email."
            )

        password = click.prompt(
            "New administrator password",
            hide_input=True,
            confirmation_prompt=True,
        )

        if len(password) < 8:
            raise click.ClickException(
                "Password must contain at least 8 characters."
            )

        try:
            administrator.set_password(password)
            administrator.status = "approved"
            db.session.commit()
        except Exception:
            db.session.rollback()
            raise click.ClickException(
                "Administrator password could not be reset."
            )

        click.echo(
            "Administrator password reset successfully."
        )

    # =====================================================
    # CLI COMMAND: DATABASE INFO
    # =====================================================

    @app.cli.command("database-info")
    def database_info():

        """Display basic database information."""

        click.echo(
            f"Database: {app.config['SQLALCHEMY_DATABASE_URI']}"
        )

        click.echo(
            f"Total users: {User.query.count()}"
        )

        click.echo(
            f"Total notifications: {Notification.query.count()}"
        )

    return app


# =========================================================
# CREATE APPLICATION INSTANCE
# =========================================================

app = create_app()


# =========================================================
# DEVELOPMENT SERVER
# =========================================================

if __name__ == "__main__":

    app.run(
        host="127.0.0.1",
        port=5000,
        debug=app.config["DEBUG"],
    )
