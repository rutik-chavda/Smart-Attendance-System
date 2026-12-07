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
| Image Processing & AI | OpenCV (YuNet & SFace), Pillow |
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
- Receive low-attendance alerts and notifications.
- Manage profile information.
- Recover account using security questions.

### 2. Faculty
- Register and wait for approval.
- Create and manage classrooms with department, semester, and division filters.
- Review student enrollment requests.
- Create attendance sessions.
- Mark attendance manually.
- Access camera-based face recognition attendance interface with session finalization.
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
├── wsgi.py
├── requirements.txt
├── .env.example
│
├── instance/
│   └── smart_attendance.db
│
├── models/
│   └── face_models/
│       ├── face_detection_yunet_2023mar.onnx
│       └── face_recognition_sface_2021dec.onnx
│
├── routes/
│   ├── __init__.py
│   ├── academic_options.py
│   ├── admin.py
│   ├── auth.py
│   ├── decorators.py
│   ├── face.py
│   ├── faculty.py
│   ├── main.py
│   ├── notifications.py
│   ├── reports.py
│   ├── student.py
│   └── utils.py
│
├── services/
│   ├── __init__.py
│   ├── approval_service.py
│   ├── attendance_service.py
│   ├── enrollment_service.py
│   ├── face_recognition_service.py
│   └── notification_service.py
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
    │   ├── dashboard.css
    │   └── style.css
    ├── js/
    │   ├── faculty_quick_attendance.js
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
- Face detection alone never marks attendance without liveness and embedding verification.

## Face Recognition & Liveness Verification

Face attendance uses OpenCV **YuNet** face detection (`face_detection_yunet_2023mar.onnx`) and **SFace** deep learning facial embeddings (`face_recognition_sface_2021dec.onnx`). It compares captured live camera frames with each approved student's registered `profile_image` and enrolled facial embeddings, limited to students approved in the active attendance session's class.

Attendance is saved as `present` only when multi-face liveness checks, anti-spoofing validations, and SFace cosine similarity thresholds pass. Existing `present` records are never duplicated; an existing `absent` record is updated to `present` upon session completion and submission.

## Local Setup & Installation

1. **Clone the repository:**
   ```bash
   git clone https://github.com/rutik-chavda/Smart-Attendance-System.git
   cd Smart-Attendance-System
   ```

2. **Create and activate a virtual environment:**
   ```bash
   python -m venv venv
   venv\Scripts\activate
   ```

3. **Install dependencies and run:**
   ```bash
   pip install -r requirements.txt
   cd Smart_Attendance_Website
   python app.py
   ```
   Open `http://127.0.0.1:5000` in your browser.

## Development Status & Institution

- **Status:** Complete v1.0.0 release with full frontend-backend integration, SQLite persistence, role-based dashboards, PDF/Excel reporting, and YuNet/SFace biometric verification.
- **Institution:** LJ University, Ahmedabad (BCA 2025–2026)
- **Created By:** Rutik Chavda
- **Application:** SmartAttend
- **Version:** 1.0.0
