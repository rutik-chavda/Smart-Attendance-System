
# SmartAttend - LJ University

A web-based Smart Attendance Management System designed for LJ University.

## Project Overview

SmartAttend is a role-based attendance management platform designed to simplify student attendance, faculty classroom management and administrative operations.

The application uses Flask and SQLite, with a responsive interface built using HTML, CSS and JavaScript.

## Technology Stack

| Component | Technology |
|---|---|
| Backend | Python, Flask |
| Database | SQLite |
| ORM | Flask-SQLAlchemy |
| Authentication | Flask-Login |
| Form Security | Flask-WTF |
| Frontend | HTML, CSS, JavaScript |
| Image Processing | OpenCV, Pillow |
| PDF Reports | ReportLab |
| Excel Reports | OpenPyXL |

## User Roles

### 1. Student
- Register with profile information and photograph.
- Wait for administrator approval.
- View attendance overview.
- Check subject-wise attendance.
- View lecture-wise attendance records.
- Request classroom enrollment.
- Receive notifications.
- Manage profile information.
- Recover account using security questions.

### 2. Faculty
- Register and wait for approval.
- Create and manage classrooms.
- Review student enrollment requests.
- Create attendance sessions.
- Mark attendance manually.
- Access camera-based attendance interface.
- Generate PDF and Excel reports.

### 3. Administrator
- Manage student and faculty registrations.
- Approve or reject accounts.
- View users and classrooms.
- Monitor low attendance.
- Send announcements.
- View approval history.

## Project Structure

```text
Smart_Attendance_Website/
│
├── app.py
├── config.py
├── database.py
├── extensions.py
├── models.py
├── utils.py
├── requirements.txt
├── README.md
├── .env.example
├── .gitignore
│
├── instance/
│   └── smart_attendance.db
│
├── routes/
│   ├── __init__.py
│   ├── decorators.py
│   ├── auth.py
│   ├── main.py
│   ├── student.py
│   ├── faculty.py
│   ├── admin.py
│   ├── face.py
│   ├── notifications.py
│   └── reports.py
│
├── services/
│   ├── __init__.py
│   ├── attendance_service.py
│   ├── notification_service.py
│   ├── approval_service.py
│   └── face_recognition_service.py
│
├── templates/
│   ├── base.html
│   ├── main/
│   ├── auth/
│   ├── shared/
│   ├── student/
│   ├── faculty/
│   ├── admin/
│   └── errors/
│
└── static/
    ├── css/
    │   └── style.css
    ├── js/
    │   └── main.js
    └── uploads/
        ├── students/
        ├── faculty/
        └── face_data/
```

## Database

The application is configured to use:

```text
instance/smart_attendance.db
```

The existing root-level `attendance.db` is not intentionally overwritten by this configuration.

SQLAlchemy models manage:
- Users
- Student profiles
- Faculty profiles
- Security questions
- Classrooms
- Enrollments
- Attendance sessions
- Attendance records
- Notifications
- Approval history

## Security

- Passwords are stored as hashes.
- Flask-WTF CSRF protection is enabled.
- Uploaded images are validated.
- Role-based access control is implemented.
- Pending accounts cannot access approved-user dashboards.
- Face detection alone must never mark attendance.

## Face Recognition Status

Face attendance uses OpenCV Haar detection and a spatially binned
local-binary-pattern (LBPH) histogram matcher. It compares a captured/uploaded face with each
approved student's registered `profile_image` and optional paths in
`face_images`, limited to students approved in the attendance session's class.
Attendance is saved as `present` only when the configured LBPH similarity
score and unambiguous-match checks pass. Existing present records are not
duplicated; an existing absent record is updated to present.

LBPH histogram scores are similarity scores, not calibrated probabilities. Results
depend on lighting, pose, camera quality and the quality/number of enrolled
photos. Haar/LBPH does not provide liveness detection and can be vulnerable
to photo or screen spoofing. Use manual review for uncertain matches and
validate thresholds with consented representative images before relying on
automated attendance.

## Development Status

This repository contains the initial application structure, routes, templates and reusable services.

Backend-template integration, database compatibility checks, end-to-end testing and actual biometric identity verification must be completed before production deployment.

## Institution

LJ University  
Application: SmartAttend  
Version: 1.0.0
