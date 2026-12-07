
import secrets
import time
import traceback

from flask import (
    Blueprint,
    current_app,
    render_template,
    request,
    redirect,
    url_for,
    flash,
    session,
)

from flask_login import (
    login_user,
    logout_user,
    current_user,
)

from werkzeug.security import generate_password_hash

from extensions import db

from models import (
    User,
    StudentProfile,
    FacultyProfile,
    SecurityQuestion,
)

from routes.academic_options import (
    ACADEMIC_COURSES,
    ACADEMIC_DEPARTMENTS,
    ACADEMIC_DIVISIONS,
    ACADEMIC_SEMESTERS,
    normalize_academic_choice,
)

from utils import (
    save_uploaded_image,
    delete_uploaded_image,
)

from routes.decorators import role_required


auth_bp = Blueprint(
    "auth",
    __name__,
    url_prefix="/auth",
)


SECURITY_QUESTIONS = [
    "What was the name of your first school?",
    "What is the name of your childhood best friend?",
    "What was your childhood nickname?",
    "What is the name of your favourite teacher?",
    "In which city were you born?",
    "What was the name of your first pet?",
]

RECOVERY_TOKEN_EXPIRY_SECONDS = 600
MAX_RECOVERY_ATTEMPTS = 5


# =========================================================
# PASSWORD RECOVERY SESSION HELPERS
# =========================================================

def clear_recovery_session():

    session.pop("password_recovery_token", None)
    session.pop("password_recovery_user_id", None)
    session.pop("password_recovery_created_at", None)
    session.pop("password_recovery_attempts", None)


# =========================================================
# ROLE DASHBOARD
# =========================================================

def get_role_dashboard(role):

    dashboards = {
        "student": "student.dashboard",
        "faculty": "faculty.dashboard",
        "admin": "admin.dashboard",
    }

    return dashboards.get(role, "main.home")


def get_authenticated_session_user():

    if current_user.is_authenticated:
        return current_user

    session_user_id = session.get("user_id")
    if session_user_id is None:
        return None

    try:
        user = db.session.get(User, int(session_user_id))
    except (TypeError, ValueError):
        return None

    if user and user.status == "approved":
        return user

    return None


# =========================================================
# LOGIN
# =========================================================

@auth_bp.route("/login", methods=["GET", "POST"])
def login():

    active_user = get_authenticated_session_user()
    if active_user:
        return redirect(
            url_for(get_role_dashboard(active_user.role))
        )

    if request.method == "POST":

        email = request.form.get(
            "email", ""
        ).strip().lower()

        password = request.form.get("password", "")

        user = User.query.filter_by(email=email).first()

        if not user or not user.check_password(password):

            flash(
                "Invalid email or password.",
                "danger",
            )

            return render_template("auth/login.html")

        if user.status == "pending":

            flash(
                "Your account is pending Admin approval.",
                "warning",
            )

            return render_template("auth/login.html")

        if user.status == "rejected":

            flash(
                "Your registration request was rejected by Admin.",
                "danger",
            )

            return render_template("auth/login.html")

        if user.status != "approved":

            flash(
                "Your account is not active.",
                "danger",
            )

            return render_template("auth/login.html")

        remember_value = request.form.get(
            "remember", ""
        ).strip().lower()

        remember = remember_value in (
            "1",
            "true",
            "yes",
            "on",
        )

        login_user(
            user,
            remember=remember,
        )

        flash(
            "Welcome back!",
            "success",
        )

        return redirect(
            url_for(get_role_dashboard(user.role))
        )

    return render_template("auth/login.html")


# =========================================================
# REGISTRATION
# =========================================================

@auth_bp.route("/register", methods=["GET", "POST"])
def register():

    active_user = get_authenticated_session_user()
    if active_user:
        return redirect(
            url_for(get_role_dashboard(active_user.role))
        )

    if request.method == "POST":

        full_name = request.form.get(
            "full_name", ""
        ).strip()

        email = request.form.get(
            "email", ""
        ).strip().lower()

        password = request.form.get(
            "password", ""
        )

        confirm_password = request.form.get(
            "confirm_password", ""
        )

        role = request.form.get(
            "role", ""
        ).strip()

        phone = request.form.get(
            "phone", ""
        ).strip()

        if not all([
            full_name,
            email,
            password,
            confirm_password,
            role,
            phone,
        ]):

            flash(
                "Please complete all required fields.",
                "danger",
            )

            return redirect(url_for("auth.register"))

        if role not in ("student", "faculty"):

            flash(
                "Invalid registration role.",
                "danger",
            )

            return redirect(url_for("auth.register"))

        if len(password) < 8:

            flash(
                "Password must contain at least 8 characters.",
                "danger",
            )

            return redirect(url_for("auth.register"))

        if password != confirm_password:

            flash(
                "Passwords do not match.",
                "danger",
            )

            return redirect(url_for("auth.register"))

        if User.query.filter_by(email=email).first():

            flash(
                "An account with this email already exists.",
                "danger",
            )

            return redirect(url_for("auth.register"))

        profile_image = None

        try:

            user = User(
                full_name=full_name,
                email=email,
                role=role,
                status="pending",
            )

            user.set_password(password)

            db.session.add(user)
            db.session.flush()

            # -------------------------------------------------
            # STUDENT REGISTRATION
            # -------------------------------------------------

            if role == "student":

                enrollment_number = request.form.get(
                    "enrollment_number", ""
                ).strip()

                department = normalize_academic_choice(
                    request.form.get("department"),
                    ACADEMIC_DEPARTMENTS,
                )

                course = normalize_academic_choice(
                    request.form.get("course"),
                    ACADEMIC_COURSES,
                )

                semester = normalize_academic_choice(
                    request.form.get("semester"),
                    ACADEMIC_SEMESTERS,
                )

                division = normalize_academic_choice(
                    request.form.get("division"),
                    ACADEMIC_DIVISIONS,
                )

                image = request.files.get("profile_image")

                if not all([
                    enrollment_number,
                    department,
                    course,
                    semester,
                    division,
                    image,
                ]):

                    raise ValueError(
                        "All student details and a profile photo are required."
                    )

                existing_enrollment = (
                    StudentProfile.query
                    .filter_by(
                        enrollment_number=enrollment_number
                    )
                    .first()
                )

                if existing_enrollment:

                    raise ValueError(
                        "This enrollment number is already registered."
                    )

                profile_image = save_uploaded_image(
                    image,
                    "students",
                )

                student = StudentProfile(
                    user_id=user.id,
                    enrollment_number=enrollment_number,
                    department=department,
                    course=course,
                    semester=semester,
                    division=division,
                    phone=phone or None,
                    profile_image=profile_image,
                )

                db.session.add(student)

            # -------------------------------------------------
            # FACULTY REGISTRATION
            # -------------------------------------------------

            else:

                employee_id = request.form.get(
                    "employee_id", ""
                ).strip()

                department = request.form.get(
                    "department", ""
                ).strip()

                designation = request.form.get(
                    "designation", ""
                ).strip()

                image = request.files.get("profile_image")

                if not all([
                    employee_id,
                    department,
                    designation,
                    phone,
                    image,
                ]):

                    raise ValueError(
                        "All faculty details and a profile photo are required."
                    )

                existing_faculty = (
                    FacultyProfile.query
                    .filter_by(employee_id=employee_id)
                    .first()
                )

                if existing_faculty:

                    raise ValueError(
                        "This employee ID is already registered."
                    )

                profile_image = save_uploaded_image(
                    image,
                    "faculty",
                )

                faculty = FacultyProfile(
                    user_id=user.id,
                    employee_id=employee_id,
                    department=department,
                    designation=designation,
                    phone=phone,
                    profile_image=profile_image,
                )

                db.session.add(faculty)

            # -------------------------------------------------
            # SECURITY QUESTIONS
            # -------------------------------------------------

            first_question = request.form.get(
                "security_question_1", ""
            ).strip()

            for question_number in (1, 2):

                question_text = request.form.get(
                    f"security_question_{question_number}",
                    "",
                ).strip()

                answer = request.form.get(
                    f"security_answer_{question_number}",
                    "",
                ).strip()

                if (
                    question_text not in SECURITY_QUESTIONS
                    or not answer
                ):

                    raise ValueError(
                        "Please select and answer both security questions."
                    )

                if (
                    question_number == 2
                    and question_text == first_question
                ):

                    raise ValueError(
                        "Please select two different security questions."
                    )

                security_question = SecurityQuestion(
                    user_id=user.id,
                    question_number=question_number,
                    question_text=question_text,
                )

                security_question.set_answer(answer)

                db.session.add(security_question)

            db.session.commit()

        except ValueError as error:

            db.session.rollback()

            if profile_image:
                delete_uploaded_image(profile_image)

            flash(
                str(error),
                "danger",
            )

            return redirect(url_for("auth.register"))

        except Exception as error:

            db.session.rollback()

            if profile_image:
                delete_uploaded_image(profile_image)

            current_app.logger.error(
                "Registration failed:\n%s",
                traceback.format_exc(),
            )

            flash(
                str(error).strip()
                or "Registration could not be completed.",
                "danger",
            )

            return redirect(url_for("auth.register"))

        if role == "faculty":
            flash(
                "Faculty registration submitted! Wait for Admin approval.",
                "success",
            )
        else:
            flash(
                "Registration submitted successfully. "
                "Your account will be available after administrator approval.",
                "success",
            )

        return redirect(url_for("auth.login"))

    return render_template(
        "auth/register.html",
        security_questions=SECURITY_QUESTIONS,
        academic_courses=ACADEMIC_COURSES,
        academic_departments=ACADEMIC_DEPARTMENTS,
        academic_semesters=ACADEMIC_SEMESTERS,
        academic_divisions=ACADEMIC_DIVISIONS,
    )


# =========================================================
# FORGOT PASSWORD
# =========================================================

@auth_bp.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():

    if request.method == "POST":

        email = request.form.get(
            "email", ""
        ).strip().lower()

        if not email:

            flash(
                "Please enter your registered email.",
                "danger",
            )

            return redirect(url_for("auth.forgot_password"))

        user = User.query.filter_by(email=email).first()

        if not user or user.status != "approved":

            flash(
                "If an eligible account exists, you can continue recovery.",
                "info",
            )

            return redirect(url_for("auth.forgot_password"))

        questions = (
            SecurityQuestion.query
            .filter_by(user_id=user.id)
            .order_by(SecurityQuestion.question_number)
            .all()
        )

        if len(questions) != 2:

            flash(
                "Password recovery is unavailable. Contact the administrator.",
                "warning",
            )

            return redirect(url_for("auth.forgot_password"))

        recovery_token = secrets.token_urlsafe(32)

        session["password_recovery_token"] = recovery_token
        session["password_recovery_user_id"] = user.id
        session["password_recovery_created_at"] = time.time()
        session["password_recovery_attempts"] = 0

        return render_template(
            "auth/verify_security_questions.html",
            questions=questions,
            user=user,
            email=user.email,
            recovery_token=recovery_token,
        )

    return render_template("auth/forgot_password.html")


# =========================================================
# VERIFY SECURITY QUESTIONS AND RESET PASSWORD
# =========================================================

@auth_bp.route(
    "/verify-security-questions",
    methods=["POST"],
)
def verify_security_questions():

    submitted_token = request.form.get(
        "recovery_token", ""
    )

    saved_token = session.get(
        "password_recovery_token"
    )

    user_id = session.get(
        "password_recovery_user_id"
    )

    created_at = session.get(
        "password_recovery_created_at"
    )

    if (
        not saved_token
        or not user_id
        or not created_at
        or not secrets.compare_digest(
            submitted_token,
            saved_token,
        )
    ):

        clear_recovery_session()

        flash(
            "Your recovery session has expired. Start again.",
            "danger",
        )

        return redirect(url_for("auth.forgot_password"))

    # -----------------------------------------------------
    # RECOVERY TOKEN EXPIRY
    # -----------------------------------------------------

    if (
        time.time() - created_at
        > RECOVERY_TOKEN_EXPIRY_SECONDS
    ):

        clear_recovery_session()

        flash(
            "Your recovery session has expired. Start again.",
            "danger",
        )

        return redirect(url_for("auth.forgot_password"))

    user = db.session.get(User, user_id)

    if not user or user.status != "approved":

        clear_recovery_session()

        flash(
            "Password recovery is unavailable.",
            "danger",
        )

        return redirect(url_for("auth.forgot_password"))

    security_questions = (
        SecurityQuestion.query
        .filter_by(user_id=user.id)
        .order_by(
            SecurityQuestion.question_number.asc()
        )
        .all()
    )

    if len(security_questions) != 2:

        clear_recovery_session()

        flash(
            "Security questions are unavailable.",
            "danger",
        )

        return redirect(url_for("auth.forgot_password"))

    # -----------------------------------------------------
    # SECURITY ANSWER VERIFICATION
    # -----------------------------------------------------

    answers = [
        request.form.get("answer_1", "").strip(),
        request.form.get("answer_2", "").strip(),
    ]

    all_answers_correct = all(
        question.check_answer(answer)
        for question, answer in zip(
            security_questions,
            answers,
        )
    )

    if not all_answers_correct:

        attempts = session.get(
            "password_recovery_attempts", 0
        ) + 1

        session["password_recovery_attempts"] = attempts

        if attempts >= MAX_RECOVERY_ATTEMPTS:

            clear_recovery_session()

            flash(
                "Too many incorrect attempts. Start password recovery again.",
                "danger",
            )

            return redirect(url_for("auth.forgot_password"))

        flash(
            f"Security answers do not match. "
            f"{MAX_RECOVERY_ATTEMPTS - attempts} attempts remaining.",
            "danger",
        )

        return render_template(
            "auth/verify_security_questions.html",
            questions=security_questions,
            user=user,
            email=user.email,
            recovery_token=saved_token,
        )

    # -----------------------------------------------------
    # NEW PASSWORD VALIDATION
    # -----------------------------------------------------

    new_password = request.form.get(
        "new_password", ""
    )

    confirm_password = request.form.get(
        "confirm_password", ""
    )

    if len(new_password) < 8:

        flash(
            "New password must contain at least 8 characters.",
            "danger",
        )

        return render_template(
            "auth/verify_security_questions.html",
            questions=security_questions,
            user=user,
            email=user.email,
            recovery_token=saved_token,
        )

    if new_password != confirm_password:

        flash(
            "New passwords do not match.",
            "danger",
        )

        return render_template(
            "auth/verify_security_questions.html",
            questions=security_questions,
            user=user,
            email=user.email,
            recovery_token=saved_token,
        )

    # -----------------------------------------------------
    # SAVE NEW PASSWORD
    # -----------------------------------------------------

    try:

        user.password_hash = generate_password_hash(
            new_password
        )

        db.session.commit()

    except Exception:

        db.session.rollback()

        flash(
            "Password could not be reset. Please try again.",
            "danger",
        )

        return redirect(url_for("auth.forgot_password"))

    clear_recovery_session()

    flash(
        "Password reset successfully. Please log in.",
        "success",
    )

    return redirect(url_for("auth.login"))


# =========================================================
# LOGOUT
# =========================================================

@auth_bp.route("/logout", methods=["POST"])
@role_required("student", "faculty", "admin")
def logout():

    logout_user()

    clear_recovery_session()

    flash(
        "You have been logged out successfully.",
        "success",
    )

    return redirect(url_for("main.home"))
