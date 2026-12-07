
from extensions import db

from models import (
    User,
    AttendanceRecord,
    AttendanceSession,
    Classroom,
    Enrollment,
    StudentProfile,
)


LOW_ATTENDANCE_LIMIT = 50.0


# =========================================================
# ATTENDANCE PERCENTAGE
# =========================================================

def calculate_percentage(present, total):
    """Calculate attendance percentage safely."""

    if total <= 0:
        return 0.0

    return round((present / total) * 100, 2)


# =========================================================
# ATTENDANCE COUNTS
# =========================================================

def get_attendance_counts(student_id, classroom_id=None):
    """Return present, absent and total attendance counts."""

    query = (
        AttendanceRecord.query
        .join(AttendanceSession)
        .filter(
            AttendanceRecord.student_id == student_id,
            AttendanceSession.status == "closed",
            AttendanceRecord.attendance_status.in_(
                ["present", "absent"]
            ),
        )
    )

    if classroom_id is not None:
        query = query.filter(
            AttendanceSession.classroom_id == classroom_id
        )

    records = query.all()

    present = sum(
        1 for record in records
        if record.attendance_status.lower() == "present"
    )

    absent = sum(
        1 for record in records
        if record.attendance_status.lower() == "absent"
    )

    total = present + absent

    return {
        "present": present,
        "absent": absent,
        "total": total,
        "percentage": calculate_percentage(present, total),
    }


# =========================================================
# STUDENT SUBJECT ATTENDANCE
# =========================================================

def get_student_subject_attendance(student_id):
    """Return attendance statistics for each enrolled subject."""

    enrollments = (
        Enrollment.query
        .filter_by(
            student_id=student_id,
            status="approved",
        )
        .all()
    )

    subject_data = []

    for enrollment in enrollments:

        classroom = enrollment.classroom

        if not classroom:
            continue

        counts = get_attendance_counts(
            student_id=student_id,
            classroom_id=classroom.id,
        )

        subject_data.append({
            "classroom_id": classroom.id,
            "subject": classroom.subject_name,
            "subject_code": classroom.subject_code,
            "present": counts["present"],
            "absent": counts["absent"],
            "total": counts["total"],
            "percentage": counts["percentage"],
            "is_low_attendance": (
                counts["total"] > 0
                and counts["percentage"] < LOW_ATTENDANCE_LIMIT
            ),
        })

    return subject_data


# =========================================================
# OVERALL STUDENT ATTENDANCE
# =========================================================

def get_student_overall_attendance(student_id):
    """Calculate overall attendance across approved enrollments."""

    approved_classroom_ids = [
        enrollment.classroom_id
        for enrollment in Enrollment.query.filter_by(
            student_id=student_id,
            status="approved",
        ).all()
    ]

    if not approved_classroom_ids:
        counts = {
            "present": 0,
            "absent": 0,
            "total": 0,
            "percentage": 0.0,
        }

    else:

        records = (
            AttendanceRecord.query
            .join(AttendanceSession)
            .filter(
                AttendanceRecord.student_id == student_id,
                AttendanceSession.classroom_id.in_(
                    approved_classroom_ids
                ),
                AttendanceSession.status == "closed",
                AttendanceRecord.attendance_status.in_(
                    ["present", "absent"]
                ),
            )
            .all()
        )

        present = sum(
            1 for record in records
            if record.attendance_status == "present"
        )

        absent = sum(
            1 for record in records
            if record.attendance_status == "absent"
        )

        total = present + absent

        counts = {
            "present": present,
            "absent": absent,
            "total": total,
            "percentage": calculate_percentage(present, total),
        }

    return {
        **counts,
        "is_low_attendance": (
            counts["total"] > 0
            and counts["percentage"] < LOW_ATTENDANCE_LIMIT
        ),
    }


# =========================================================
# LOW ATTENDANCE STUDENTS
# =========================================================

def get_low_attendance_students():
    """Find approved students with less than 50% attendance."""

    enrollments = (
        Enrollment.query
        .filter_by(status="approved")
        .all()
    )

    low_attendance = []

    for enrollment in enrollments:

        student = enrollment.student
        classroom = enrollment.classroom

        if not student or not classroom:
            continue

        counts = get_attendance_counts(
            student_id=student.id,
            classroom_id=classroom.id,
        )

        if (
            counts["total"] > 0
            and counts["percentage"] < LOW_ATTENDANCE_LIMIT
        ):

            low_attendance.append({
                "student_id": student.id,
                "student_name": (
                    student.user.full_name
                    if student.user else "Unknown Student"
                ),
                "enrollment_number": student.enrollment_number,
                "department": student.department,
                "subject": classroom.subject_name,
                "present": counts["present"],
                "absent": counts["absent"],
                "total": counts["total"],
                "percentage": counts["percentage"],
            })

    return sorted(
        low_attendance,
        key=lambda item: item["percentage"],
    )


# =========================================================
# CLASSROOM ATTENDANCE STATISTICS
# =========================================================

def get_classroom_attendance_stats(classroom_id):
    """Get attendance statistics for approved students in a class."""

    enrollments = (
        Enrollment.query
        .filter_by(
            classroom_id=classroom_id,
            status="approved",
        )
        .all()
    )

    results = []

    for enrollment in enrollments:

        student = enrollment.student

        if not student:
            continue

        counts = get_attendance_counts(
            student_id=student.id,
            classroom_id=classroom_id,
        )

        results.append({
            "student": student,
            "present": counts["present"],
            "absent": counts["absent"],
            "total": counts["total"],
            "percentage": counts["percentage"],
        })

    return results


# =========================================================
# STUDENT ATTENDANCE HISTORY
# =========================================================

def get_student_attendance_records(student_id, classroom_id=None):
    """Return a student's lecture-wise attendance history."""

    query = (
        AttendanceRecord.query
        .join(AttendanceSession)
        .filter(
            AttendanceRecord.student_id == student_id,
            AttendanceSession.status == "closed",
        )
    )

    if classroom_id is not None:
        query = query.filter(
            AttendanceSession.classroom_id == classroom_id
        )

    return query.order_by(
        AttendanceSession.session_date.desc(),
        AttendanceSession.lecture_number.desc(),
    ).all()


# =========================================================
# SAVE ATTENDANCE
# =========================================================

def save_attendance(
    session_id,
    student_id,
    attendance_status,
    marked_by,
    method="manual",
    remarks=None,
):
    """Create or update attendance after validating the session."""

    attendance_status = (
        attendance_status or ""
    ).strip().lower()

    method = (
        method or "manual"
    ).strip().lower()

    if attendance_status not in {"present", "absent"}:
        return False, "Invalid attendance status."

    if method not in {"manual", "face"}:
        return False, "Invalid attendance marking method."

    attendance_session = db.session.get(
        AttendanceSession,
        session_id,
    )

    if not attendance_session:
        return False, "Attendance session not found."

    if attendance_session.status != "open":
        return False, "This attendance session is already closed."

    student = db.session.get(
        StudentProfile,
        student_id,
    )

    if not student:
        return False, "Student not found."

    marking_user = db.session.get(
        User,
        marked_by,
    )

    if not marking_user:
        return False, "Attendance marker not found."

    enrollment = Enrollment.query.filter_by(
        student_id=student_id,
        classroom_id=attendance_session.classroom_id,
        status="approved",
    ).first()

    if not enrollment:
        return False, "Student is not approved for this class."

    try:

        record = AttendanceRecord.query.filter_by(
            session_id=session_id,
            student_id=student_id,
        ).first()

        if record:

            record.attendance_status = attendance_status
            record.method = method
            record.marked_by = marked_by
            record.remarks = remarks

        else:

            record = AttendanceRecord(
                session_id=session_id,
                student_id=student_id,
                attendance_status=attendance_status,
                method=method,
                marked_by=marked_by,
                remarks=remarks,
            )

            db.session.add(record)

        db.session.commit()

        return True, "Attendance saved successfully."

    except Exception:

        db.session.rollback()

        return False, (
            "Unable to save attendance. Please try again."
        )
