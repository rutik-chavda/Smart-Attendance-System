
from io import BytesIO
from datetime import datetime

from flask import (
    Blueprint,
    send_file,
    abort,
)

from flask_login import current_user

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter

from models import (
    StudentProfile,
    FacultyProfile,
    Classroom,
    Enrollment,
    AttendanceSession,
    AttendanceRecord,
)

from routes.decorators import role_required


reports_bp = Blueprint(
    "reports",
    __name__,
    url_prefix="/reports",
)


# =========================================================
# REPORT HELPERS
# =========================================================

def get_student_attendance_rows(student_id):

    records = (
        AttendanceRecord.query
        .join(
            AttendanceSession,
            AttendanceRecord.session_id == AttendanceSession.id,
        )
        .filter(
            AttendanceRecord.student_id == student_id,
            AttendanceSession.status == "closed",
            AttendanceRecord.attendance_status.in_(
                ["present", "absent"]
            ),
        )
        .order_by(
            AttendanceSession.session_date.asc(),
            AttendanceSession.lecture_number.asc(),
        )
        .all()
    )

    rows = []

    for record in records:

        session = record.session

        if not session or not session.classroom:
            continue

        classroom = session.classroom

        rows.append([
            session.session_date.strftime("%d-%m-%Y"),
            classroom.subject_name,
            session.lecture_number,
            session.topic or "—",
            record.attendance_status.title(),
            record.method.title() if record.method else "—",
        ])

    return rows


def get_classroom_attendance_rows(classroom_id):

    enrollments = (
        Enrollment.query
        .filter_by(
            classroom_id=classroom_id,
            status="approved",
        )
        .all()
    )

    sessions = (
        AttendanceSession.query
        .filter_by(
            classroom_id=classroom_id,
            status="closed",
        )
        .order_by(
            AttendanceSession.session_date.asc()
        )
        .all()
    )

    session_ids = [
        session.id for session in sessions
    ]

    rows = []

    for enrollment in enrollments:

        student = enrollment.student

        if not student:
            continue

        records = (
            AttendanceRecord.query
            .filter(
                AttendanceRecord.student_id == student.id,
                AttendanceRecord.session_id.in_(session_ids),
                AttendanceRecord.attendance_status.in_(
                    ["present", "absent"]
                ),
            )
            .all()
            if session_ids else []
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

        percentage = (
            round((present / total) * 100, 1)
            if total else 0
        )

        rows.append([
            student.enrollment_number or "—",
            (
                student.user.full_name
                if student.user else "Unknown Student"
            ),
            present,
            absent,
            total,
            f"{percentage}%",
        ])

    return rows


# =========================================================
# PDF GENERATOR
# =========================================================

def build_pdf(title, subtitle, headers, rows):

    buffer = BytesIO()

    document = SimpleDocTemplate(
        buffer,
        pagesize=landscape(A4),
        rightMargin=15 * mm,
        leftMargin=15 * mm,
        topMargin=15 * mm,
        bottomMargin=15 * mm,
    )

    styles = getSampleStyleSheet()

    elements = []

    elements.append(
        Paragraph(
            "<b>SmartAttend - LJ University</b>",
            styles["Title"],
        )
    )

    elements.append(Spacer(1, 5 * mm))

    elements.append(
        Paragraph(title, styles["Heading2"])
    )

    elements.append(
        Paragraph(subtitle, styles["Normal"])
    )

    elements.append(Spacer(1, 8 * mm))

    table_data = [headers] + (
        rows if rows else [
            ["No attendance records available."]
            + [""] * (len(headers) - 1)
        ]
    )

    table = Table(
        table_data,
        repeatRows=1,
    )

    table.setStyle(
        TableStyle([
            (
                "BACKGROUND",
                (0, 0),
                (-1, 0),
                colors.HexColor("#047857"),
            ),
            (
                "TEXTCOLOR",
                (0, 0),
                (-1, 0),
                colors.white,
            ),
            (
                "FONTNAME",
                (0, 0),
                (-1, 0),
                "Helvetica-Bold",
            ),
            (
                "FONTSIZE",
                (0, 0),
                (-1, -1),
                8,
            ),
            (
                "GRID",
                (0, 0),
                (-1, -1),
                0.4,
                colors.HexColor("#D1D5DB"),
            ),
            (
                "ROWBACKGROUNDS",
                (0, 1),
                (-1, -1),
                [
                    colors.white,
                    colors.HexColor("#ECFDF5"),
                ],
            ),
            (
                "VALIGN",
                (0, 0),
                (-1, -1),
                "MIDDLE",
            ),
            (
                "LEFTPADDING",
                (0, 0),
                (-1, -1),
                7,
            ),
            (
                "RIGHTPADDING",
                (0, 0),
                (-1, -1),
                7,
            ),
            (
                "TOPPADDING",
                (0, 0),
                (-1, -1),
                7,
            ),
            (
                "BOTTOMPADDING",
                (0, 0),
                (-1, -1),
                7,
            ),
        ])
    )

    elements.append(table)

    elements.append(Spacer(1, 8 * mm))

    elements.append(
        Paragraph(
            f"Generated on: {datetime.now().strftime('%d %b %Y, %I:%M %p')}",
            styles["Normal"],
        )
    )

    document.build(elements)

    buffer.seek(0)

    return buffer


# =========================================================
# EXCEL GENERATOR
# =========================================================

def build_excel(title, headers, rows):

    workbook = Workbook()

    worksheet = workbook.active
    worksheet.title = "Attendance Report"

    if not headers:
        raise ValueError("Report headers are required.")

    worksheet.merge_cells(
        start_row=1,
        start_column=1,
        end_row=1,
        end_column=len(headers),
    )

    title_cell = worksheet.cell(
        row=1,
        column=1,
        value=f"SmartAttend - LJ University | {title}",
    )

    title_cell.font = Font(
        bold=True,
        size=15,
        color="FFFFFF",
    )

    title_cell.fill = PatternFill(
        "solid",
        fgColor="047857",
    )

    title_cell.alignment = Alignment(
        horizontal="center",
    )

    for column, header in enumerate(headers, start=1):

        cell = worksheet.cell(
            row=3,
            column=column,
            value=header,
        )

        cell.font = Font(
            bold=True,
            color="FFFFFF",
        )

        cell.fill = PatternFill(
            "solid",
            fgColor="059669",
        )

        cell.alignment = Alignment(
            horizontal="center",
        )

    for row_index, row in enumerate(rows, start=4):

        for column_index, value in enumerate(row, start=1):

            worksheet.cell(
                row=row_index,
                column=column_index,
                value=value,
            )

    if not rows:

        worksheet.cell(
            row=4,
            column=1,
            value="No attendance records available.",
        )

    for column_index in range(1, len(headers) + 1):

        column_letter = get_column_letter(column_index)

        values = [
            str(
                worksheet.cell(
                    row=row,
                    column=column_index,
                ).value or ""
            )
            for row in range(3, worksheet.max_row + 1)
        ]

        max_length = max(
            (len(value) for value in values),
            default=12,
        )

        worksheet.column_dimensions[column_letter].width = min(
            max(max_length + 4, 15),
            35,
        )

    worksheet.freeze_panes = "A4"
    worksheet.auto_filter.ref = worksheet.dimensions

    buffer = BytesIO()

    workbook.save(buffer)

    buffer.seek(0)

    return buffer


# =========================================================
# SEND REPORT
# =========================================================

def send_report(buffer, filename, file_format):

    if file_format == "pdf":

        mimetype = "application/pdf"

    elif file_format == "xlsx":

        mimetype = (
            "application/vnd.openxmlformats-officedocument."
            "spreadsheetml.sheet"
        )

    else:

        abort(400)

    return send_file(
        buffer,
        mimetype=mimetype,
        as_attachment=True,
        download_name=filename,
    )


# =========================================================
# STUDENT ATTENDANCE REPORT
# =========================================================

@reports_bp.route(
    "/student/<string:file_format>",
)
@role_required("student")
def student_report(file_format):

    if file_format not in ("pdf", "xlsx"):
        abort(400)

    profile = StudentProfile.query.filter_by(
        user_id=current_user.id
    ).first()

    if not profile:
        abort(404)

    headers = [
        "Date",
        "Subject",
        "Lecture",
        "Topic",
        "Status",
        "Method",
    ]

    rows = get_student_attendance_rows(profile.id)

    if file_format == "pdf":

        buffer = build_pdf(
            "Student Attendance Report",
            f"Student: {current_user.full_name}",
            headers,
            rows,
        )

    else:

        buffer = build_excel(
            "Student Attendance Report",
            headers,
            rows,
        )

    filename = (
        f"student_attendance_{profile.id}.{file_format}"
    )

    return send_report(
        buffer,
        filename,
        file_format,
    )


# =========================================================
# FACULTY CLASS ATTENDANCE REPORT
# =========================================================

@reports_bp.route(
    "/faculty/class/<int:classroom_id>/<string:file_format>",
)
@role_required("faculty")
def faculty_class_report(classroom_id, file_format):

    if file_format not in ("pdf", "xlsx"):
        abort(400)

    faculty_profile = FacultyProfile.query.filter_by(
        user_id=current_user.id
    ).first()

    if not faculty_profile:
        abort(404)

    classroom = Classroom.query.filter_by(
        id=classroom_id,
        faculty_id=faculty_profile.id,
    ).first()

    if not classroom:
        abort(404)

    headers = [
        "Enrollment Number",
        "Student Name",
        "Present",
        "Absent",
        "Total",
        "Percentage",
    ]

    rows = get_classroom_attendance_rows(classroom.id)

    subtitle = (
        f"Subject: {classroom.subject_name} | "
        f"Code: {classroom.subject_code} | "
        f"Semester: {classroom.semester} | "
        f"Division: {classroom.division}"
    )

    if file_format == "pdf":

        buffer = build_pdf(
            "Class Attendance Report",
            subtitle,
            headers,
            rows,
        )

    else:

        buffer = build_excel(
            "Class Attendance Report",
            headers,
            rows,
        )

    filename = (
        f"class_{classroom.id}_attendance.{file_format}"
    )

    return send_report(
        buffer,
        filename,
        file_format,
    )
