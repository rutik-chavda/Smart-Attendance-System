
import os
import uuid
from pathlib import Path

from PIL import Image, UnidentifiedImageError
from flask import current_app

from extensions import db
from models import Notification


def allowed_image_file(filename):
    """Check whether an uploaded image has an allowed extension."""

    if not filename or "." not in filename:
        return False

    extension = filename.rsplit(".", 1)[1].lower()

    return extension in current_app.config["ALLOWED_IMAGE_EXTENSIONS"]


def save_uploaded_image(file, upload_folder, prefix="image"):
    """
    Validate and save an uploaded image.
    Returns the relative path for storing in the database.
    """

    if not file or not file.filename:
        raise ValueError("Please select an image.")

    if not allowed_image_file(file.filename):
        raise ValueError("Only JPG, JPEG, PNG and WEBP images are allowed.")

    try:
        image = Image.open(file.stream)
        image.verify()
        file.stream.seek(0)
    except (UnidentifiedImageError, OSError, ValueError):
        raise ValueError("The uploaded file is not a valid image.")

    extension = Path(file.filename).suffix.lower()

    if extension not in {".jpg", ".jpeg", ".png", ".webp"}:
        raise ValueError("Invalid image format.")

    filename = f"{prefix}_{uuid.uuid4().hex}{extension}"

    os.makedirs(upload_folder, exist_ok=True)

    destination = os.path.join(upload_folder, filename)

    file.stream.seek(0)
    file.save(destination)

    # Store a relative path, not the absolute computer path.
    relative_path = os.path.relpath(
        destination,
        current_app.static_folder
    )

    return relative_path.replace("\\", "/")


def delete_uploaded_image(relative_path):
    """Delete an uploaded image safely from the static directory."""

    if not relative_path:
        return

    static_folder = os.path.realpath(current_app.static_folder)
    file_path = os.path.realpath(
        os.path.join(static_folder, relative_path)
    )

    # Prevent deleting files outside the static folder.
    if (
        os.path.commonpath([static_folder, file_path]) == static_folder
        and os.path.isfile(file_path)
    ):
        os.remove(file_path)


def create_notification(user_id, title, message, notification_type="general"):
    """Create an in-app notification for a user."""

    notification = Notification(
        user_id=user_id,
        title=title,
        message=message,
        notification_type=notification_type
    )

    db.session.add(notification)
    return notification


def create_notifications_for_users(
    user_ids,
    title,
    message,
    notification_type="general"
):
    """Create the same notification for multiple users."""

    for user_id in set(user_ids):
        create_notification(
            user_id=user_id,
            title=title,
            message=message,
            notification_type=notification_type
        )


def format_date(value, date_format="%d %b %Y"):
    """Format a date or datetime value for display."""

    if not value:
        return "—"

    return value.strftime(date_format)
