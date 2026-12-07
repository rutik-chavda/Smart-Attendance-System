
from datetime import datetime

from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash
from sqlalchemy import UniqueConstraint

from extensions import db


class User(UserMixin, db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(150), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)

    role = db.Column(db.String(20), nullable=False)
    status = db.Column(db.String(20), default="pending", nullable=False)

    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(
        db.DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
    )

    student_profile = db.relationship(
        "StudentProfile",
        back_populates="user",
        uselist=False,
        cascade="all, delete-orphan",
    )

    faculty_profile = db.relationship(
        "FacultyProfile",
        back_populates="user",
        uselist=False,
        cascade="all, delete-orphan",
    )

    security_questions = db.relationship(
        "SecurityQuestion",
        back_populates="user",
        cascade="all, delete-orphan",
    )

    notifications = db.relationship(
        "Notification",
        back_populates="user",
        cascade="all, delete-orphan",
    )

    submitted_approval_logs = db.relationship(
        "ApprovalLog",
        foreign_keys="ApprovalLog.user_id",
        back_populates="user",
        cascade="all, delete-orphan",
    )

    reviewed_approval_logs = db.relationship(
        "ApprovalLog",
        foreign_keys="ApprovalLog.reviewed_by",
        back_populates="reviewer",
    )

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    @property
    def is_approved(self):
        return self.status == "approved"

    def __repr__(self):
        return f"<User {self.email}>"


class StudentProfile(db.Model):
    __tablename__ = "student_profiles"

    id = db.Column(db.Integer, primary_key=True)

    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id"),
        unique=True,
        nullable=False,
    )

    enrollment_number = db.Column(
        db.String(50),
        unique=True,
        nullable=False,
    )

    department = db.Column(db.String(100), nullable=False)
    course = db.Column(db.String(100), nullable=False)
    semester = db.Column(db.Integer, nullable=False)
    division = db.Column(db.String(20), nullable=False)

    phone = db.Column(db.String(20))
    profile_image = db.Column(db.String(255), nullable=False)
    face_images = db.Column(db.Text, default="[]")

    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    user = db.relationship(
        "User",
        back_populates="student_profile",
    )

    enrollments = db.relationship(
        "Enrollment",
        back_populates="student",
        cascade="all, delete-orphan",
    )

    attendance_records = db.relationship(
        "AttendanceRecord",
        back_populates="student",
    )

    def __repr__(self):
        return f"<StudentProfile {self.enrollment_number}>"


class FacultyProfile(db.Model):
    __tablename__ = "faculty_profiles"

    id = db.Column(db.Integer, primary_key=True)

    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id"),
        unique=True,
        nullable=False,
    )

    employee_id = db.Column(
        db.String(50),
        unique=True,
        nullable=False,
    )

    department = db.Column(db.String(100), nullable=False)
    designation = db.Column(db.String(100), default="Faculty")
    phone = db.Column(db.String(20))
    profile_image = db.Column(db.String(255))

    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    user = db.relationship(
        "User",
        back_populates="faculty_profile",
    )

    classrooms = db.relationship(
        "Classroom",
        back_populates="faculty",
        cascade="all, delete-orphan",
    )

    def __repr__(self):
        return f"<FacultyProfile {self.employee_id}>"


class SecurityQuestion(db.Model):
    __tablename__ = "security_questions"

    id = db.Column(db.Integer, primary_key=True)

    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id"),
        nullable=False,
    )

    question_number = db.Column(db.Integer, nullable=False)
    question_text = db.Column(db.String(255), nullable=False)
    answer_hash = db.Column(db.String(255), nullable=False)

    user = db.relationship(
        "User",
        back_populates="security_questions",
    )

    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "question_number",
            name="unique_user_security_question",
        ),
    )

    def set_answer(self, answer):
        self.answer_hash = generate_password_hash(
            answer.strip().lower()
        )

    def check_answer(self, answer):
        return check_password_hash(
            self.answer_hash,
            answer.strip().lower(),
        )


class Classroom(db.Model):
    __tablename__ = "classrooms"

    id = db.Column(db.Integer, primary_key=True)

    faculty_id = db.Column(
        db.Integer,
        db.ForeignKey("faculty_profiles.id"),
        nullable=False,
    )

    course = db.Column(db.String(100), nullable=False)
    department = db.Column(db.String(100), nullable=False)
    semester = db.Column(db.Integer, nullable=False)
    division = db.Column(db.String(20), nullable=False)
    subject_name = db.Column(db.String(120), nullable=False)
    subject_code = db.Column(db.String(30))
    academic_year = db.Column(db.String(20))

    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    faculty = db.relationship(
        "FacultyProfile",
        back_populates="classrooms",
    )

    enrollments = db.relationship(
        "Enrollment",
        back_populates="classroom",
        cascade="all, delete-orphan",
    )

    attendance_sessions = db.relationship(
        "AttendanceSession",
        back_populates="classroom",
        cascade="all, delete-orphan",
    )

    def __repr__(self):
        return f"<Classroom {self.subject_name}>"


class Enrollment(db.Model):
    __tablename__ = "enrollments"

    id = db.Column(db.Integer, primary_key=True)

    student_id = db.Column(
        db.Integer,
        db.ForeignKey("student_profiles.id"),
        nullable=False,
    )

    classroom_id = db.Column(
        db.Integer,
        db.ForeignKey("classrooms.id"),
        nullable=False,
    )

    status = db.Column(db.String(20), default="pending", nullable=False)
    enrolled_at = db.Column(db.DateTime, default=datetime.utcnow)

    student = db.relationship(
        "StudentProfile",
        back_populates="enrollments",
    )

    classroom = db.relationship(
        "Classroom",
        back_populates="enrollments",
    )

    __table_args__ = (
        UniqueConstraint(
            "student_id",
            "classroom_id",
            name="unique_student_classroom",
        ),
    )


class AttendanceSession(db.Model):
    __tablename__ = "attendance_sessions"

    id = db.Column(db.Integer, primary_key=True)

    classroom_id = db.Column(
        db.Integer,
        db.ForeignKey("classrooms.id"),
        nullable=False,
    )

    session_date = db.Column(db.Date, nullable=False)
    lecture_number = db.Column(db.Integer, default=1)
    topic = db.Column(db.String(150))

    created_by = db.Column(
        db.Integer,
        db.ForeignKey("users.id"),
        nullable=False,
    )

    started_at = db.Column(db.DateTime, default=datetime.utcnow)
    ended_at = db.Column(db.DateTime)
    status = db.Column(db.String(20), default="open")

    classroom = db.relationship(
        "Classroom",
        back_populates="attendance_sessions",
    )

    records = db.relationship(
        "AttendanceRecord",
        back_populates="session",
        cascade="all, delete-orphan",
    )


class AttendanceRecord(db.Model):
    __tablename__ = "attendance_records"

    id = db.Column(db.Integer, primary_key=True)

    session_id = db.Column(
        db.Integer,
        db.ForeignKey("attendance_sessions.id"),
        nullable=False,
    )

    student_id = db.Column(
        db.Integer,
        db.ForeignKey("student_profiles.id"),
        nullable=False,
    )

    attendance_status = db.Column(
        db.String(20),
        default="present",
        nullable=False,
    )

    method = db.Column(db.String(20), default="manual")

    marked_by = db.Column(
        db.Integer,
        db.ForeignKey("users.id"),
        nullable=False,
    )

    marked_at = db.Column(db.DateTime, default=datetime.utcnow)
    remarks = db.Column(db.String(255))

    session = db.relationship(
        "AttendanceSession",
        back_populates="records",
    )

    student = db.relationship(
        "StudentProfile",
        back_populates="attendance_records",
    )

    __table_args__ = (
        UniqueConstraint(
            "session_id",
            "student_id",
            name="unique_student_attendance_per_session",
        ),
    )


class Notification(db.Model):
    __tablename__ = "notifications"

    id = db.Column(db.Integer, primary_key=True)

    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id"),
        nullable=False,
    )

    title = db.Column(db.String(150), nullable=False)
    message = db.Column(db.Text, nullable=False)
    notification_type = db.Column(
        db.String(30),
        default="general",
    )

    is_read = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    user = db.relationship(
        "User",
        back_populates="notifications",
    )


class ApprovalLog(db.Model):
    __tablename__ = "approval_logs"

    id = db.Column(db.Integer, primary_key=True)

    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id"),
        nullable=False,
    )

    reviewed_by = db.Column(
        db.Integer,
        db.ForeignKey("users.id"),
        nullable=False,
    )

    action = db.Column(db.String(20), nullable=False)
    remarks = db.Column(db.Text)
    reviewed_at = db.Column(db.DateTime, default=datetime.utcnow)

    user = db.relationship(
        "User",
        foreign_keys=[user_id],
        back_populates="submitted_approval_logs",
    )

    reviewer = db.relationship(
        "User",
        foreign_keys=[reviewed_by],
        back_populates="reviewed_approval_logs",
    )
