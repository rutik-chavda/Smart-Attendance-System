import json
import os
import re
import threading
import time
from collections import OrderedDict
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen

import cv2
import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

from flask import current_app


FACE_MATCH_CONFIDENCE_THRESHOLD = 0.36
LIVE_HISTORY_SECONDS = 20
LIVE_HISTORY_LIMIT = 256
MAX_FACE_MODEL_BYTES = 100 * 1024 * 1024

FACE_DETECTION_MODEL = (
    "face_detection_yunet_2023mar.onnx",
    "https://github.com/opencv/opencv_zoo/raw/refs/heads/main/"
    "models/face_detection_yunet/face_detection_yunet_2023mar.onnx",
    100_000,
)
FACE_RECOGNITION_MODEL = (
    "face_recognition_sface_2021dec.onnx",
    "https://github.com/opencv/opencv_zoo/raw/refs/heads/main/"
    "models/face_recognition_sface/face_recognition_sface_2021dec.onnx",
    1_000_000,
)


class FaceRecognitionUnavailableError(RuntimeError):
    """Raised when the configured OpenCV face detector is unavailable."""


eye_cascade = None

if hasattr(cv2, "data") and hasattr(cv2.data, "haarcascades"):
    eye_cascade_path = os.path.join(
        cv2.data.haarcascades,
        "haarcascade_eye.xml",
    )
    if os.path.exists(eye_cascade_path):
        eye_cascade = cv2.CascadeClassifier(eye_cascade_path)
        if eye_cascade.empty():
            eye_cascade = None

_profile_descriptor_cache = OrderedDict()
_profile_descriptor_cache_lock = threading.Lock()
_live_observations = OrderedDict()
_live_observations_lock = threading.Lock()
_face_model_lock = threading.RLock()
_face_detector = None
_face_recognizer = None


def validate_camera_image(image_stream):
    """Validate a JPEG/PNG image stream and leave it ready to read again."""

    if not hasattr(image_stream, "read"):
        return False

    try:
        image_stream.seek(0)
        with Image.open(image_stream) as image:
            if image.format not in ("JPEG", "PNG"):
                return False
            width, height = image.size
            if (
                width < 100
                or height < 100
                or width > 5000
                or height > 5000
            ):
                return False
            image.verify()
        return True
    except (
        UnidentifiedImageError,
        OSError,
        ValueError,
        Image.DecompressionBombError,
    ):
        return False
    finally:
        try:
            image_stream.seek(0)
        except OSError:
            pass


def decode_image(image_stream):
    """Decode a validated image stream to an OpenCV BGR image."""

    if not validate_camera_image(image_stream):
        return None

    try:
        image_stream.seek(0)
        with Image.open(image_stream) as pil_image:
            image = ImageOps.exif_transpose(pil_image).convert("RGB")
            return cv2.cvtColor(
                np.asarray(image),
                cv2.COLOR_RGB2BGR,
            )
    except (UnidentifiedImageError, OSError, ValueError, cv2.error):
        return None
    finally:
        try:
            image_stream.seek(0)
        except OSError:
            pass


def _ensure_model_file(model_details):
    model_name, model_url, minimum_size = model_details
    model_directory = (
        Path(current_app.root_path) / "models" / "face_models"
    )
    model_path = model_directory / model_name
    temporary_path = model_path.with_name(model_path.name + ".download")
    try:
        model_directory.mkdir(parents=True, exist_ok=True)
        if model_path.is_file() and model_path.stat().st_size >= minimum_size:
            return model_path

        request = Request(
            model_url,
            headers={"User-Agent": "SmartAttendance/OpenCV-face-model"},
        )
        total_bytes = 0
        with urlopen(request, timeout=60) as response:
            content_length = response.headers.get("Content-Length")
            if content_length and int(content_length) > MAX_FACE_MODEL_BYTES:
                raise FaceRecognitionUnavailableError(
                    f"The {model_name} download is unexpectedly large."
                )
            with temporary_path.open("wb") as target:
                while True:
                    chunk = response.read(1024 * 1024)
                    if not chunk:
                        break
                    total_bytes += len(chunk)
                    if total_bytes > MAX_FACE_MODEL_BYTES:
                        raise FaceRecognitionUnavailableError(
                            f"The {model_name} download is unexpectedly large."
                        )
                    target.write(chunk)

        if total_bytes < minimum_size:
            raise OSError(
                f"The downloaded {model_name} file is incomplete."
            )
        with temporary_path.open("rb") as downloaded:
            signature = downloaded.read(64).lstrip().lower()
        if signature.startswith((b"<html", b"<!doctype", b"version https://")):
            raise OSError(
                f"The {model_name} URL did not return an ONNX model."
            )

        os.replace(temporary_path, model_path)
        current_app.logger.info("Downloaded OpenCV face model %s", model_name)
        return model_path
    except FaceRecognitionUnavailableError:
        if temporary_path.exists():
            temporary_path.unlink()
        raise
    except (OSError, URLError, ValueError) as error:
        if temporary_path.exists():
            temporary_path.unlink()
        current_app.logger.warning(
            "Unable to download OpenCV face model %s: %s",
            model_name,
            error,
        )
        raise FaceRecognitionUnavailableError(
            "YuNet/SFace models are unavailable. Check network access and "
            "write permissions for models/face_models/."
        ) from error


def _get_face_models():
    global _face_detector
    global _face_recognizer

    if _face_detector is not None and _face_recognizer is not None:
        return _face_detector, _face_recognizer

    with _face_model_lock:
        if _face_detector is not None and _face_recognizer is not None:
            return _face_detector, _face_recognizer
        if not (
            hasattr(cv2, "FaceDetectorYN")
            and hasattr(cv2, "FaceRecognizerSF")
        ):
            raise FaceRecognitionUnavailableError(
                "This OpenCV build does not provide YuNet and SFace."
            )

        detector_path = _ensure_model_file(FACE_DETECTION_MODEL)
        recognizer_path = _ensure_model_file(FACE_RECOGNITION_MODEL)
        try:
            _face_detector = cv2.FaceDetectorYN.create(
                model=str(detector_path),
                config="",
                input_size=(320, 320),
                score_threshold=0.6,
                nms_threshold=0.3,
                top_k=5000,
            )
            _face_recognizer = cv2.FaceRecognizerSF.create(
                model=str(recognizer_path),
                config="",
            )
        except cv2.error as error:
            _face_detector = None
            _face_recognizer = None
            current_app.logger.exception(
                "Unable to initialize the YuNet/SFace face models."
            )
            raise FaceRecognitionUnavailableError(
                "Unable to initialize YuNet/SFace. Verify the cached ONNX "
                "models and OpenCV installation."
            ) from error

    return _face_detector, _face_recognizer


def _normalized_embedding(recognizer, aligned_face):
    feature = np.asarray(
        recognizer.feature(aligned_face),
        dtype=np.float32,
    ).reshape(1, -1)
    if feature.size != 128:
        raise FaceRecognitionUnavailableError(
            "SFace returned an unexpected embedding size."
        )
    norm = float(np.linalg.norm(feature))
    if not norm:
        return None
    return feature / norm


def _detect_faces(image):
    detector, recognizer = _get_face_models()
    height, width = image.shape[:2]
    detected = []
    with _face_model_lock:
        detector.setInputSize((width, height))
        _, faces = detector.detect(image)
        if faces is None:
            return detected

        for face in faces:
            x, y, face_width, face_height = face[:4]
            left = max(0, int(x))
            top = max(0, int(y))
            right = min(width, int(np.ceil(x + face_width)))
            bottom = min(height, int(np.ceil(y + face_height)))
            if right - left < 10 or bottom - top < 10:
                continue
            try:
                aligned_face = recognizer.alignCrop(image, face)
                embedding = _normalized_embedding(
                    recognizer,
                    aligned_face,
                )
            except cv2.error as error:
                current_app.logger.debug(
                    "Skipping an unalignable YuNet face: %s",
                    error,
                )
                continue
            if embedding is None:
                continue

            detected.append(
                (
                    {
                        "x": left,
                        "y": top,
                        "w": right - left,
                        "h": bottom - top,
                        "top": top,
                        "right": right,
                        "bottom": bottom,
                        "left": left,
                    },
                    embedding,
                    cv2.cvtColor(aligned_face, cv2.COLOR_BGR2GRAY),
                )
            )
    return detected


def detect_faces(image_stream):
    """Return YuNet face rectangles for a validated camera image."""

    image = decode_image(image_stream)
    if image is None:
        return []

    return [
        {key: rectangle[key] for key in ("x", "y", "w", "h")}
        for rectangle, _, _ in _detect_faces(image)
    ]


def check_single_face(image_stream):
    """Return whether the image contains exactly one detectable face."""

    return len(detect_faces(image_stream)) == 1


def _profile_image_paths(student):
    paths = []
    if isinstance(student, dict):
        profile_path = student.get("profile_image")
        additional_paths = student.get("face_images", "[]")
    else:
        profile_path = getattr(student, "profile_image", None)
        additional_paths = getattr(student, "face_images", "[]")

    if profile_path:
        paths.append(profile_path)

    try:
        parsed_paths = (
            json.loads(additional_paths)
            if isinstance(additional_paths, str)
            else additional_paths
        )
    except (TypeError, ValueError):
        parsed_paths = []

    if isinstance(parsed_paths, list):
        paths.extend(
            path for path in parsed_paths
            if isinstance(path, str) and path
        )

    return paths


def _resolve_profile_image_path(path_value):
    if not isinstance(path_value, str) or not path_value.strip():
        return None

    root = Path(current_app.root_path).resolve()
    static_root = Path(current_app.static_folder).resolve()
    uploads_root = (static_root / "uploads").resolve()
    normalized_path = path_value.strip().replace("\\", "/")
    if normalized_path.startswith("/") and not re.match(
        r"^[A-Za-z]:/",
        normalized_path,
    ):
        normalized_path = normalized_path.lstrip("/")
    image_path = Path(normalized_path)
    if not image_path.is_absolute():
        normalized_path = normalized_path.lstrip("/")
        image_path = Path(normalized_path)

    candidates = []
    if image_path.is_absolute():
        candidates.append(image_path)
    else:
        if normalized_path.lower().startswith("static/"):
            candidates.append(root / image_path)
            candidates.append(
                static_root / normalized_path[len("static/"):]
            )
        candidates.extend((
            static_root / image_path,
            uploads_root / image_path,
            root / image_path,
        ))

    for candidate in candidates:
        try:
            resolved_path = candidate.resolve()
            resolved_path.relative_to(uploads_root)
        except (OSError, ValueError):
            continue
        if resolved_path.is_file():
            return resolved_path

    current_app.logger.warning(
        "Profile image path does not resolve under static/uploads: %s",
        path_value,
    )
    return None


def _load_profile_embedding(path_value):
    image_path = _resolve_profile_image_path(path_value)
    if image_path is None:
        return None

    image = cv2.imread(str(image_path), cv2.IMREAD_COLOR)
    if image is None:
        current_app.logger.warning(
            "OpenCV could not read profile image: %s",
            image_path,
        )
        return None
    if image.shape[0] > 5000 or image.shape[1] > 5000:
        current_app.logger.warning(
            "Profile image exceeds supported dimensions: %s",
            image_path,
        )
        return None

    faces = _detect_faces(image)
    if not faces:
        current_app.logger.warning(
            "No face detected in student profile image: %s",
            image_path,
        )
        return None

    _, embedding, _ = max(
        faces,
        key=lambda item: item[0]["w"] * item[0]["h"],
    )
    return embedding


def _profile_embeddings(student):
    paths = _profile_image_paths(student)
    if not paths:
        return []

    resolved_paths = []
    for path_value in paths:
        image_path = _resolve_profile_image_path(path_value)
        if image_path is None:
            continue
        try:
            resolved_paths.append(
                (image_path, image_path.stat().st_mtime_ns)
            )
        except OSError as error:
            current_app.logger.warning(
                "Unable to inspect student profile image %s: %s",
                image_path,
                error,
            )

    if not resolved_paths:
        return []

    cache_key = tuple(
        (str(image_path), modified_at)
        for image_path, modified_at in resolved_paths
    )
    with _profile_descriptor_cache_lock:
        cached = _profile_descriptor_cache.get(cache_key)
        if cached is not None:
            _profile_descriptor_cache.move_to_end(cache_key)
            return cached

    embeddings = []
    for image_path, _ in resolved_paths:
        embedding = _load_profile_embedding(str(image_path))
        if embedding is not None:
            embeddings.append(embedding)

    with _profile_descriptor_cache_lock:
        _profile_descriptor_cache[cache_key] = embeddings
        _profile_descriptor_cache.move_to_end(cache_key)
        while len(_profile_descriptor_cache) > 1024:
            _profile_descriptor_cache.popitem(last=False)
    return embeddings


def _student_value(student, key, default=None):
    if isinstance(student, dict):
        return student.get(key, default)
    return getattr(student, key, default)


def _student_full_name(student):
    user = _student_value(student, "user")
    if isinstance(user, dict):
        return user.get("full_name")
    if user is not None:
        return getattr(user, "full_name", None)
    return _student_value(student, "full_name")


def _match_face(embedding, enrolled_students, confidence_threshold):
    _, recognizer = _get_face_models()
    candidate_scores = []
    for student in enrolled_students:
        student_id = _student_value(
            student,
            "id",
            _student_value(student, "student_id"),
        )
        if student_id is None:
            continue

        profile_embeddings = _profile_embeddings(student)
        if not profile_embeddings:
            continue

        with _face_model_lock:
            confidence = max(
                float(
                    recognizer.match(
                        embedding,
                        profile_embedding,
                        cv2.FaceRecognizerSF_FR_COSINE,
                    )
                )
                for profile_embedding in profile_embeddings
            )
        candidate_scores.append((confidence, student))

    if not candidate_scores:
        return None, 0.0

    candidate_scores.sort(key=lambda result: result[0], reverse=True)
    best_confidence, best_student = candidate_scores[0]
    if best_confidence < confidence_threshold:
        return None, round(best_confidence, 3)
    return best_student, round(best_confidence, 3)


def _screen_artifact_score(image, face_rect):
    """Return a heuristic score for screen-photo artifacts, not a proof of spoofing."""

    face = image[
        face_rect["top"]:face_rect["bottom"],
        face_rect["left"]:face_rect["right"],
    ]
    if face.size == 0:
        return 0

    hsv = cv2.cvtColor(face, cv2.COLOR_BGR2HSV)
    glare_ratio = float(
        np.mean((hsv[:, :, 2] >= 245) & (hsv[:, :, 1] <= 35))
    )
    gray = cv2.cvtColor(face, cv2.COLOR_BGR2GRAY)
    sharpness = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    resized = cv2.resize(gray, (128, 128), interpolation=cv2.INTER_AREA)
    spectrum = cv2.dft(
        np.float32(resized),
        flags=cv2.DFT_COMPLEX_OUTPUT,
    )
    magnitude = np.fft.fftshift(
        cv2.magnitude(spectrum[:, :, 0], spectrum[:, :, 1])
    )
    log_magnitude = np.log1p(magnitude)
    center_y, center_x = np.array(log_magnitude.shape) // 2
    yy, xx = np.ogrid[:128, :128]
    high_frequency = (
        (xx - center_x) ** 2 + (yy - center_y) ** 2 > 18 ** 2
    )
    high_values = log_magnitude[high_frequency]
    moire_peaks = float(
        np.mean(
            high_values > high_values.mean() + 4 * high_values.std()
        )
    )

    score = 0
    if glare_ratio > 0.18:
        score += 1
    if moire_peaks > 0.004 and sharpness > 350:
        score += 1

    edges = cv2.Canny(gray, 80, 180)
    contours, _ = cv2.findContours(
        edges,
        cv2.RETR_LIST,
        cv2.CHAIN_APPROX_SIMPLE,
    )
    face_area = float(gray.shape[0] * gray.shape[1])
    for contour in contours:
        perimeter = cv2.arcLength(contour, True)
        polygon = cv2.approxPolyDP(contour, 0.03 * perimeter, True)
        area = cv2.contourArea(polygon)
        if (
            len(polygon) == 4
            and cv2.isContourConvex(polygon)
            and 0.55 <= area / face_area <= 0.95
            and glare_ratio > 0.12
        ):
            score = max(score, 2)
            break
    return score


def _eye_open(face):
    if eye_cascade is None:
        return None

    upper_face = face[: int(face.shape[0] * 0.65), :]
    eyes = eye_cascade.detectMultiScale(
        upper_face,
        scaleFactor=1.1,
        minNeighbors=4,
        minSize=(8, 8),
    )
    return len(eyes) > 0


def _update_liveness(key, face, eye_open):
    now = time.monotonic()
    normalized_face = cv2.resize(face, (64, 64), interpolation=cv2.INTER_AREA)

    with _live_observations_lock:
        for old_key, observation in list(_live_observations.items()):
            if now - observation["updated_at"] > LIVE_HISTORY_SECONDS:
                del _live_observations[old_key]

        observation = _live_observations.get(key)
        if (
            observation is None
            or now - observation["updated_at"] > LIVE_HISTORY_SECONDS
        ):
            observation = {
                "previous_face": normalized_face,
                "eye_states": (
                    [eye_open] if eye_open is not None else []
                ),
                "motion_samples": 0,
                "frozen_samples": 0,
                "frame_samples": 1,
                "updated_at": now,
            }
        else:
            difference = cv2.absdiff(
                normalized_face,
                observation["previous_face"],
            )
            mean_difference = float(difference.mean())
            if mean_difference >= 0.15:
                observation["motion_samples"] += 1
                observation["frozen_samples"] = 0
            elif mean_difference <= 0.01:
                observation["frozen_samples"] += 1
            else:
                observation["frozen_samples"] = 0
            observation["frame_samples"] = (
                observation.get("frame_samples", 1) + 1
            )
            observation["previous_face"] = normalized_face
            if eye_open is not None:
                observation["eye_states"].append(eye_open)
                observation["eye_states"] = observation["eye_states"][-8:]
            observation["updated_at"] = now

        _live_observations[key] = observation
        _live_observations.move_to_end(key)
        while len(_live_observations) > LIVE_HISTORY_LIMIT:
            _live_observations.popitem(last=False)

        states = observation["eye_states"]
        blink_observed = any(
            states[index] and not states[index + 1] and states[index + 2]
            for index in range(max(0, len(states) - 2))
        )
        if observation["motion_samples"] >= 1 or blink_observed:
            return "live"
        if observation["frozen_samples"] >= 8:
            return "spoof"
        if (
            observation["frame_samples"] >= 4
            and observation["frozen_samples"] == 0
        ):
            return "live"
        return "pending"


def analyze_live_frame(
    image_stream,
    enrolled_students,
    session_id,
    faculty_user_id,
    confidence_threshold=FACE_MATCH_CONFIDENCE_THRESHOLD,
):
    """Detect and classify all frame faces using enrolled profiles only."""

    image = decode_image(image_stream)
    if image is None:
        raise ValueError("The camera frame is invalid.")
    results = []
    for rectangle, embedding, aligned_face in _detect_faces(image):
        student, confidence = _match_face(
            embedding,
            enrolled_students,
            confidence_threshold,
        )
        result = {
            **rectangle,
            "status": "unknown",
            "student_id": None,
            "student_name": None,
            "full_name": None,
            "enrollment_number": None,
            "confidence": confidence,
            "attendance_marked": False,
            "message": "Unknown / Not Enrolled",
        }

        if student is None:
            if _screen_artifact_score(image, rectangle) >= 2:
                result.update(
                    status="spoof",
                    message="Spoof / Screen Photo Rejected",
                )
            results.append(result)
            continue

        student_id = _student_value(
            student,
            "id",
            _student_value(student, "student_id"),
        )
        full_name = _student_full_name(student)
        result.update(
            student_id=student_id,
            student_name=full_name,
            full_name=full_name,
            enrollment_number=_student_value(
                student,
                "enrollment_number",
            ),
        )
        if _screen_artifact_score(image, rectangle) >= 2:
            result.update(
                status="spoof",
                message="Spoof / Screen Photo Rejected",
            )
        else:
            gray_face = aligned_face
            liveness_status = _update_liveness(
                (faculty_user_id, session_id, student_id),
                gray_face,
                _eye_open(gray_face),
            )
            if liveness_status == "live":
                result.update(
                    status="matched",
                    message="Live enrolled student matched.",
                )
            elif liveness_status == "spoof":
                result.update(
                    status="spoof",
                    message="Spoof / Screen Photo Rejected",
                )
            else:
                result.update(
                    status="pending",
                    message="Liveness check in progress; move naturally.",
                )
        results.append(result)

    return results


def verify_student_identity(
    captured_image,
    enrolled_face_images,
    confidence_threshold=FACE_MATCH_CONFIDENCE_THRESHOLD,
):
    """
    Match one captured face against enrolled students' registered photos.

    `enrolled_face_images` contains StudentProfile-like objects or mappings
    with `id`/`student_id`, `profile_image`, and optional `face_images`.
    SFace cosine similarity is bounded, not a calibrated probability.
    """

    result = {
        "verified": False,
        "student_id": None,
        "confidence": 0.0,
        "message": "No enrolled student face matched this image.",
    }

    captured = decode_image(captured_image)
    if captured is None:
        result["message"] = "The captured image is invalid."
        return result

    captured_faces = _detect_faces(captured)
    if len(captured_faces) != 1:
        result["message"] = "Please capture exactly one clear face."
        return result

    student, confidence = _match_face(
        captured_faces[0][1],
        enrolled_face_images,
        confidence_threshold,
    )
    result["confidence"] = confidence
    if student is None:
        if not any(_profile_image_paths(item) for item in enrolled_face_images):
            result["message"] = (
                "No enrolled student has a usable registered face photo."
            )
        else:
            result["message"] = (
                "Face match confidence is below the required threshold."
            )
        return result

    student_id = _student_value(
        student,
        "id",
        _student_value(student, "student_id"),
    )
    if student_id is None:
        result["message"] = (
            "The matched face has no student identifier."
        )
        return result

    result.update(
        verified=True,
        student_id=student_id,
        full_name=_student_full_name(student),
        message="Student face matched.",
    )
    return result
