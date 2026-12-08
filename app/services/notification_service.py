"""
In-app notifications (table: notifications).

HONEST NOTE: these are notices stored in the database and shown inside
ELEVORA. They are created when the student opens the app. ELEVORA does NOT
send emails or phone alerts, and nothing runs in the background. Real
automatic notifications would need a separate scheduled backend job.
"""

from services.db import fetch, table, write, write_one
from services import assessment_service, settings_service
from utils.helpers import now_local, parse_datetime


def get_notifications(student_id, limit=30, unread_only=False):
    query = table("notifications").select("*").eq("student_id", str(student_id))
    if unread_only:
        query = query.eq("is_read", False)
    return fetch(query.order("created_at", desc=True).limit(int(limit)),
                 "load notifications")


def unread_count(student_id):
    return len(get_notifications(student_id, limit=200, unread_only=True))


def mark_read(student_id, notification_id):
    return write_one(
        table("notifications").update({"is_read": True})
        .eq("id", str(notification_id)).eq("student_id", str(student_id)),
        "mark the notification as read")


def mark_all_read(student_id):
    return write(
        table("notifications").update({"is_read": True})
        .eq("student_id", str(student_id)).eq("is_read", False),
        "mark notifications as read", expect_rows=False)


def create_notification(student_id, title, message, notification_type,
                        related_record_id=None, scheduled_at=None):
    return write_one(table("notifications").insert({
        "student_id": str(student_id), "title": title, "message": message,
        "notification_type": notification_type,
        "related_record_id": related_record_id,
        "is_read": False,
        "scheduled_at": scheduled_at,
    }), "create a notification")


def sync_assessment_reminders(student_id):
    """
    Create in-app notices for assessment reminders that are due today (or whose
    reminder date has passed while the deadline has not). Each reminder is
    created once. Returns the number of new notices.
    """
    settings = settings_service.get_user_settings(student_id) or {}
    if settings and settings.get("assessment_reminders") is False:
        return 0

    now = now_local()
    today = now.date()
    existing = fetch(
        table("notifications").select("notification_type,related_record_id")
        .eq("student_id", str(student_id)), "check existing notifications")
    done = {(n.get("notification_type"), str(n.get("related_record_id")))
            for n in existing}

    created = 0
    for assessment in assessment_service.list_assessments(student_id):
        if (assessment.get("status") or "Pending") == "Completed":
            continue
        deadline = parse_datetime(assessment.get("deadline"))
        if not deadline or deadline.date() < today:
            continue
        for days_before, remind_on in assessment_service.reminder_dates(assessment):
            if remind_on > today:
                continue
            kind = f"assessment_reminder_{days_before}d"
            key = (kind, str(assessment["id"]))
            if key in done:
                continue
            when = ("today" if days_before == 0
                    else f"in {(deadline.date() - today).days} day(s)")
            create_notification(
                student_id,
                f"Reminder: {assessment['title']}",
                f"'{assessment['title']}' is due {when} "
                f"({deadline.strftime('%d %b %Y, %I:%M %p')}).",
                kind, assessment["id"],
                scheduled_at=remind_on.isoformat())
            done.add(key)
            created += 1
    return created
