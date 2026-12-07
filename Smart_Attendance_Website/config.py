
import os
from pathlib import Path

# ==========================================
# PROJECT DIRECTORY
# ==========================================

BASE_DIR = Path(__file__).resolve().parent

INSTANCE_DIR = BASE_DIR / "instance"

STATIC_DIR = BASE_DIR / "static"

UPLOAD_DIR = STATIC_DIR / "uploads"

STUDENT_UPLOAD_DIR = UPLOAD_DIR / "students"

FACULTY_UPLOAD_DIR = UPLOAD_DIR / "faculty"

FACE_UPLOAD_DIR = UPLOAD_DIR / "face_data"


# ==========================================
# CREATE REQUIRED DIRECTORIES
# ==========================================

for folder in [
    INSTANCE_DIR,
    STUDENT_UPLOAD_DIR,
    FACULTY_UPLOAD_DIR,
    FACE_UPLOAD_DIR
]:
    folder.mkdir(parents=True, exist_ok=True)


# ==========================================
# APPLICATION CONFIGURATION
# ==========================================

class Config:

    # Security
    SECRET_KEY = os.getenv(
        "SECRET_KEY",
        "smartattend-development-key-change-before-deployment"
    )

    # Database
    SQLALCHEMY_DATABASE_URI = (
        f"sqlite:///{(INSTANCE_DIR / 'smart_attendance.db').as_posix()}"
    )

    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # Upload Settings
    MAX_CONTENT_LENGTH = 5 * 1024 * 1024

    STUDENT_UPLOAD_DIR = STUDENT_UPLOAD_DIR

    FACULTY_UPLOAD_DIR = FACULTY_UPLOAD_DIR

    FACE_UPLOAD_DIR = FACE_UPLOAD_DIR

    ALLOWED_IMAGE_EXTENSIONS = {
        "jpg",
        "jpeg",
        "png",
        "webp"
    }

    # Website Branding
    UNIVERSITY_NAME = "LJ University"

    APPLICATION_NAME = "SmartAttend"

    APPLICATION_VERSION = "1.0.0"

    # Attendance Settings
    LOW_ATTENDANCE_LIMIT = 50

    # Session Security
    SESSION_COOKIE_HTTPONLY = True

    SESSION_COOKIE_SAMESITE = "Lax"

    REMEMBER_COOKIE_HTTPONLY = True

    REMEMBER_COOKIE_DURATION = 60 * 60 * 24 * 14

    REMEMBER_COOKIE_SAMESITE = "Lax"

    SESSION_COOKIE_SECURE = os.getenv(
        "SESSION_COOKIE_SECURE",
        "0",
    ) == "1"

    # Development Settings
    DEBUG = os.getenv("FLASK_DEBUG", "1") == "1"
