"""
Assessments and deadlines (table: assessments).

Columns used: id, student_id, title, subject_code, description,
assessment_type, deadline (timestamptz), status, completed_at,
reminder_enabled, created_at, updated_at
plus two columns added by sql/01_elevora_migration.sql:
    priority (text)   and   reminder_days (integer[]).

REMINDERS - two different things:
  * "Reminder settings": which days before the deadline (5, 2, 0) the student
    wants a reminder. Saved on the assessment.
  * "In-app notifications": created by notification_service when the student
    opens ELEVORA on/after a reminder date. They are NOT emails or phone
    pushes. Real automatic delivery needs a separate scheduled job.
"""

from datetime import datetime, time, timedelta

from services.db import fetch, table, write, write_one
from utils.helpers import app_tz, clean_text, now_local, parse_datetime
from utils.validators import normalize_subject_code

ASSESSMENT_TYPES = ["Assignment", "Internal Examination", "Lab Assessment",
                    "Project", "Record Submission", "Other"]
PRIORITIES = ["High", "Medium", "Low"]
STATUSES = ["Pending", "In Progress", "Completed"]
REMINDER_OPTIONS = {5: "5 days before", 2: "2 days before", 0: "On the due date"}


def effective_status(assessment, now=None):
    """Pending / In Progress / Completed / Overdue (Overdue is worked out)."""
    status = assessment.get("status") or "Pending"
    if status == "Completed":
        return "Completed"
    deadline = parse_datetime(assessment.get("deadline"))
    now = now or now_local()
    if deadline and deadline < now:
        return "Overdue"
    return status


def days_left(assessment, now=None):
    deadline = parse_datetime(assessment.get("deadline"))
    if not deadline:
        return None
    now = now or now_local()
    return (deadline.date() - now.date()).days


def build_deadline(due_date, due_time=None):
    due_time = due_time or time(23, 59)
    return datetime.combine(due_date, due_time, tzinfo=app_tz())


def _clean_reminders(days):
    allowed = set(REMINDER_OPTIONS)
    return sorted({int(d) for d in (days or []) if int(d) in allowed}, reverse=True)


def _payload(title, subject_code, assessment_type, description, due_date,
             due_time, priority, status, reminder_days):
    title = (title or "").strip()
    if not title:
        raise ValueError("Title is required.")
    if assessment_type not in ASSESSMENT_TYPES:
        raise ValueError("Choose a valid assessment type.")
    if priority not in PRIORITIES:
        raise ValueError("Choose a valid priority.")
    if status not in STATUSES:
        raise ValueError("Choose a valid status.")
    if not due_date:
        raise ValueError("Due date is required.")
    days = _clean_reminders(reminder_days)
    payload = {
        "title": title,
        "subject_code": normalize_subject_code(subject_code) or None,
        "assessment_type": assessment_type,
        "description": clean_text(description),
        "deadline": build_deadline(due_date, due_time).isoformat(),
        "priority": priority,
        "status": status,
        "reminder_days": days,
        "reminder_enabled": bool(days),
        "completed_at": now_local().isoformat() if status == "Completed" else None,
    }
    return payload


def list_assessments(student_id):
    return fetch(
        table("assessments").select("*").eq("student_id", str(student_id))
        .order("deadline"), "load assessments")


def create_assessment(student_id, title, subject_code, assessment_type,
                      description, due_date, due_time, priority, status,
                      reminder_days):
    payload = _payload(title, subject_code, assessment_type, description,
                       due_date, due_time, priority, status, reminder_days)
    payload["student_id"] = str(student_id)
    return write_one(table("assessments").insert(payload), "save the assessment")


def update_assessment(student_id, assessment_id, title, subject_code,
                      assessment_type, description, due_date, due_time,
                      priority, status, reminder_days):
    payload = _payload(title, subject_code, assessment_type, description,
                       due_date, due_time, priority, status, reminder_days)
    return write_one(
        table("assessments").update(payload)
        .eq("id", str(assessment_id)).eq("student_id", str(student_id)),
        "update the assessment")


def set_status(student_id, assessment_id, status):
    if status not in STATUSES:
        raise ValueError("Choose a valid status.")
    changes = {"status": status,
               "completed_at": now_local().isoformat() if status == "Completed" else None}
    return write_one(
        table("assessments").update(changes)
        .eq("id", str(assessment_id)).eq("student_id", str(student_id)),
        "update the status")


def delete_assessment(student_id, assessment_id):
    return write(table("assessments").delete()
                 .eq("id", str(assessment_id)).eq("student_id", str(student_id)),
                 "delete the assessment")


def reminder_dates(assessment):
    """[(days_before, date)] for the reminders chosen on this assessment."""
    deadline = parse_datetime(assessment.get("deadline"))
    if not deadline:
        return []
    days = assessment.get("reminder_days") or []
    return [(int(d), deadline.date() - timedelta(days=int(d))) for d in days]
