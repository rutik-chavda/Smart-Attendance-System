
import uuid
from io import BytesIO
from pathlib import Path

from flask import current_app
from PIL import (
    Image,
    UnidentifiedImageError,
)
from werkzeug.utils import secure_filename

from extensions import db
from models import User, Notification


ALLOWED_IMAGE_EXTENSIONS = {
    "png",
    "jpg",
    "jpeg",
    "webp",
}

MAX_IMAGE_SIZE = 5 * 1024 * 1024


# =========================================================
# IMAGE EXTENSION VALIDATION
# =========================================================

def allowed_image_file(filename):
    """Check whether an uploaded filename has an allowed extension."""

    if not filename or "." not in filename:
        return False

    extension = filename.rsplit(".", 1)[1].lower()

    return extension in ALLOWED_IMAGE_EXTENSIONS


# =========================================================
# SAVE UPLOADED IMAGE
# =========================================================

def save_uploaded_image(image_file, subfolder="profiles"):
    """
    Validate and save an uploaded image inside static/uploads.

    Returns a static-relative path such as:
    uploads/students/abc.jpg
    """

    if not image_file or not image_file.filename:
        return None

    if not allowed_image_file(image_file.filename):
        raise ValueError(
            "Only PNG, JPG, JPEG and WEBP images are allowed."
        )

    try:

        image_file.stream.seek(0)

        image_data = image_file.stream.read(
            MAX_IMAGE_SIZE + 1
        )

        if not image_data:
            raise ValueError(
                "The uploaded image is empty."
            )

        if len(image_data) > MAX_IMAGE_SIZE:
            raise ValueError(
                "Image size must not exceed 5 MB."
            )

        image = Image.open(
            BytesIO(image_data)
        )

        if image.format not in {
            "PNG",
            "JPEG",
            "WEBP",
        }:
            raise ValueError(
                "Invalid image format."
            )

        width, height = image.size

        if width < 20 or height < 20:
            raise ValueError(
                "Image dimensions are too small."
            )

        if width > 8000 or height > 8000:
            raise ValueError(
                "Image dimensions are too large."
            )

        image.verify()

        image = Image.open(
            BytesIO(image_data)
        )

        image.load()

    except ValueError:
        raise

    except (
        UnidentifiedImageError,
        OSError,
        Image.DecompressionBombError,
    ):
        raise ValueError(
            "The uploaded file is not a valid image."
        )

    except Exception:
        raise ValueError(
            "Unable to process the uploaded image."
        )

    finally:

        try:
            image_file.stream.seek(0)
        except Exception:
            pass

    safe_subfolder = secure_filename(
        str(subfolder)
    )

    if not safe_subfolder:
        raise ValueError(
            "Invalid upload folder."
        )

    extension = (
        image_file.filename
        .rsplit(".", 1)[1]
        .lower()
    )

    filename = f"{uuid.uuid4().hex}.{extension}"

    upload_directory = (
        Path(current_app.static_folder)
        / "uploads"
        / safe_subfolder
    )

    upload_directory.mkdir(
        parents=True,
        exist_ok=True,
    )

    destination = upload_directory / filename

    try:

        with destination.open("wb") as output_file:
            output_file.write(image_data)

    except OSError:
        raise ValueError(
            "Unable to save the uploaded image."
        )

    return (
        f"uploads/{safe_subfolder}/{filename}"
    )


# =========================================================
# DELETE UPLOADED IMAGE
# =========================================================

def delete_uploaded_image(relative_path):
    """Safely delete an uploaded image from static/uploads."""

    if not relative_path:
        return False

    static_directory = (
        Path(current_app.static_folder).resolve()
    )

    uploads_directory = (
        static_directory / "uploads"
    ).resolve()

    target_path = (
        static_directory / relative_path
    ).resolve()

    try:

        # Prevent deletion outside the uploads directory.
        target_path.relative_to(uploads_directory)

        if target_path.is_file():
            target_path.unlink()
            return True

    except (ValueError, OSError):
        return False

    return False


# =========================================================
# CREATE SINGLE NOTIFICATION
# =========================================================

def create_notification(
    user_id,
    title,
    message,
    notification_type="general",
    commit=True,
):
    """Create a notification for a specific user."""

    user = db.session.get(
        User,
        user_id,
    )

    if not user:
        return None

    notification = Notification(
        user_id=user.id,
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
# CREATE BULK NOTIFICATIONS
# =========================================================

def create_notifications_for_users(
    user_ids,
    title,
    message,
    notification_type="announcement",
    commit=True,
):
    """Create notifications for multiple users."""

    if not user_ids:
        return []

    unique_user_ids = set(user_ids)

    users = User.query.filter(
        User.id.in_(unique_user_ids)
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

    if not notifications:
        return []

    try:

        db.session.add_all(notifications)

        if commit:
            db.session.commit()

        return notifications

    except Exception:

        if commit:
            db.session.rollback()

        return []


# =========================================================
# FORMAT DATE
# =========================================================

def format_date(
    value,
    date_format="%d %b %Y",
):
    """Format a date or datetime value for display."""

    if not value:
        return "—"

    return value.strftime(date_format)
