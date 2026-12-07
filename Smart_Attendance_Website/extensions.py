
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager
from flask_wtf.csrf import CSRFProtect
from sqlalchemy import event
from sqlalchemy.engine import Engine


# =========================================================
# DATABASE
# =========================================================

db = SQLAlchemy()


# =========================================================
# LOGIN MANAGEMENT
# =========================================================

login_manager = LoginManager()

login_manager.login_view = "auth.login"

login_manager.login_message = (
    "Please log in to access this page."
)

login_manager.login_message_category = "warning"

login_manager.session_protection = "strong"


# =========================================================
# CSRF PROTECTION
# =========================================================

csrf = CSRFProtect()


# =========================================================
# INITIALIZE ALL EXTENSIONS
# =========================================================

def initialize_extensions(app):
    """Initialize Flask extensions."""

    db.init_app(app)

    if app.config["SQLALCHEMY_DATABASE_URI"].startswith("sqlite"):
        @event.listens_for(Engine, "connect")
        def set_sqlite_pragma(dbapi_connection, connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    login_manager.init_app(app)

    csrf.init_app(app)
