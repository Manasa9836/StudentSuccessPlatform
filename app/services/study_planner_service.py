"""
Study planner (table: study_plans).

Columns: id, student_id, title, subject_code, description, study_date,
start_time, end_time, priority, status, created_at, updated_at.
"Duration" is simply end_time minus start_time.
"""

from datetime import date, datetime, timedelta

from services.db import fetch, table, write, write_one
from utils.helpers import clean_text, parse_date, parse_time
from utils.validators import normalize_subject_code

PRIORITIES = ["High", "Medium", "Low"]
STATUSES = ["Pending", "Completed"]


def duration_minutes(start, end):
    start, end = parse_time(start), parse_time(end)
    if not start or not end:
        return 0
    delta = (datetime.combine(date.today(), end)
             - datetime.combine(date.today(), start))
    return max(0, int(delta.total_seconds() // 60))


def _payload(title, subject_code, description, study_date, start_time,
             end_time, priority):
    title = (title or "").strip()
    if not title:
        raise ValueError("Study task title is required.")
    if not isinstance(study_date, date):
        raise ValueError("Choose a valid study date.")
    if not start_time or not end_time or end_time <= start_time:
        raise ValueError("End time must be after start time.")
    if priority not in PRIORITIES:
        raise ValueError("Choose a valid priority.")
    return {
        "title": title,
        "subject_code": normalize_subject_code(subject_code) or None,
        "description": clean_text(description),
        "study_date": str(study_date),
        "start_time": start_time.strftime("%H:%M:%S"),
        "end_time": end_time.strftime("%H:%M:%S"),
        "priority": priority,
    }


def list_plans(student_id, start=None, end=None):
    query = table("study_plans").select("*").eq("student_id", str(student_id))
    if start:
        query = query.gte("study_date", str(start))
    if end:
        query = query.lte("study_date", str(end))
    return fetch(query.order("study_date").order("start_time"),
                 "load your study plan")


def add_plan(student_id, title, subject_code, description, study_date,
             start_time, end_time, priority):
    payload = _payload(title, subject_code, description, study_date,
                       start_time, end_time, priority)
    payload.update({"student_id": str(student_id), "status": "Pending"})
    return write_one(table("study_plans").insert(payload), "save the study task")


def add_many(student_id, plans):
    """Insert several validated plans (used for AI-generated plans)."""
    rows = []
    for plan in plans:
        row = _payload(plan.get("title"), plan.get("subject_code"),
                       plan.get("description"), plan.get("study_date"),
                       plan.get("start_time"), plan.get("end_time"),
                       plan.get("priority") or "Medium")
        row.update({"student_id": str(student_id), "status": "Pending"})
        rows.append(row)
    if not rows:
        raise ValueError("There are no study tasks to add.")
    return write(table("study_plans").insert(rows), "save the study tasks")


def set_status(student_id, plan_id, status):
    if status not in STATUSES:
        raise ValueError("Status must be Pending or Completed.")
    return write_one(
        table("study_plans").update({"status": status})
        .eq("id", str(plan_id)).eq("student_id", str(student_id)),
        "update the study task")


def delete_plan(student_id, plan_id):
    return write(table("study_plans").delete()
                 .eq("id", str(plan_id)).eq("student_id", str(student_id)),
                 "delete the study task")


def week_bounds(day=None):
    day = day or date.today()
    start = day - timedelta(days=day.weekday())
    return start, start + timedelta(days=6)


def weekly_progress(plans, start):
    """Per-day planned vs completed minutes for the 7 days starting at `start`."""
    rows = []
    for offset in range(7):
        day = start + timedelta(days=offset)
        day_plans = [p for p in plans if parse_date(p.get("study_date")) == day]
        planned = sum(duration_minutes(p.get("start_time"), p.get("end_time"))
                      for p in day_plans)
        done = sum(duration_minutes(p.get("start_time"), p.get("end_time"))
                   for p in day_plans if p.get("status") == "Completed")
        rows.append({"day": day.strftime("%a %d"), "date": day,
                     "planned_min": planned, "completed_min": done,
                     "tasks": len(day_plans),
                     "tasks_done": sum(1 for p in day_plans
                                       if p.get("status") == "Completed")})
    return rows
