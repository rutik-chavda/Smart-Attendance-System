from sqlalchemy import func

from extensions import db
from models import Classroom, Enrollment, StudentProfile, User


def _normalized(value):
    return str(value or "").strip().lower()


def _add_approved_enrollments(student_ids, classrooms):
    if not student_ids or not classrooms:
        return

    classroom_ids = [classroom.id for classroom in classrooms]
    existing_enrollments = (
        Enrollment.query
        .filter(
            Enrollment.student_id.in_(student_ids),
            Enrollment.classroom_id.in_(classroom_ids),
        )
        .all()
    )
    existing_by_key = {
        (enrollment.student_id, enrollment.classroom_id): enrollment
        for enrollment in existing_enrollments
    }

    for student_id in student_ids:
        for classroom in classrooms:
            enrollment = existing_by_key.get(
                (student_id, classroom.id)
            )

            if enrollment:
                enrollment.status = "approved"
                continue

            db.session.add(Enrollment(
                student_id=student_id,
                classroom_id=classroom.id,
                status="approved",
            ))


def enroll_student_in_matching_classrooms(student_profile):
    """Approve enrollments in every active classroom matching a student."""

    if (
        not student_profile.user
        or student_profile.user.role != "student"
        or student_profile.user.status != "approved"
    ):
        return

    classrooms = (
        Classroom.query
        .filter(
            Classroom.is_active.is_(True),
            func.lower(func.trim(Classroom.course))
            == _normalized(student_profile.course),
            func.lower(func.trim(Classroom.department))
            == _normalized(student_profile.department),
            Classroom.semester == student_profile.semester,
            func.lower(func.trim(Classroom.division))
            == _normalized(student_profile.division),
        )
        .all()
    )

    _add_approved_enrollments(
        [student_profile.id],
        classrooms,
    )


def enroll_approved_students_in_matching_classroom(classroom):
    """Approve enrollments for all approved students matching a classroom."""

    if not classroom.is_active:
        return

    students = (
        StudentProfile.query
        .join(User, StudentProfile.user_id == User.id)
        .filter(
            User.role == "student",
            User.status == "approved",
            func.lower(func.trim(StudentProfile.course))
            == _normalized(classroom.course),
            func.lower(func.trim(StudentProfile.department))
            == _normalized(classroom.department),
            StudentProfile.semester == classroom.semester,
            func.lower(func.trim(StudentProfile.division))
            == _normalized(classroom.division),
        )
        .all()
    )

    _add_approved_enrollments(
        [student.id for student in students],
        [classroom],
    )
