"""
Study Planner Agent - Gemini (via CrewAI) proposes a plan; ELEVORA checks it.

The AI answer is never trusted blindly. Every proposed task is validated
(real date inside the window, valid times, daily hours not exceeded, subject
code from the student's own list). The student previews the plan and only
then saves it to their planner.
"""

import json
from datetime import date, datetime, timedelta

from agents import academic_agents
from services import llm_service
from utils.helpers import parse_time

MAX_DAYS = 14


def build_prompt(profile, weak_subjects, subjects, assessments,
                 hours_per_day, start_date, days, earliest_start, focus_note):
    end_date = start_date + timedelta(days=days - 1)
    context = {
        "plan_window": {"first_day": str(start_date), "last_day": str(end_date)},
        "study_hours_available_per_day": hours_per_day,
        "earliest_start_time": earliest_start.strftime("%H:%M"),
        "subjects_allowed": [
            {"subject_code": s["subject_code"], "subject_name": s["subject_name"]}
            for s in subjects],
        "weak_subjects": [{"subject_code": w["subject_code"],
                           "subject_name": w["subject_name"],
                           "status": w["status"]} for w in weak_subjects],
        "upcoming_deadlines": [
            {"title": a.get("title"), "subject_code": a.get("subject_code"),
             "due": str(a.get("deadline"))[:10], "priority": a.get("priority")}
            for a in assessments][:15],
        "student_note": (focus_note or "")[:300],
        "semester_now": (profile or {}).get("current_semester"),
    }
    return f"""Create a day-by-day study plan for the student below.

DATA (JSON):
{json.dumps(context, indent=1, default=str)}

Return ONLY valid JSON, no extra text, in exactly this shape:
{{"tasks": [
  {{"date": "YYYY-MM-DD", "start_time": "HH:MM", "end_time": "HH:MM",
    "subject_code": "one of subjects_allowed or null",
    "title": "short task title", "description": "what to study/practise",
    "priority": "High" | "Medium" | "Low"}}
]}}

Rules:
- Only use dates from first_day to last_day. Never exceed the daily hours.
- Give weak subjects and nearest deadlines more time and High priority.
- Include revision and practice, and leave short breaks between tasks.
- Use only subject codes from subjects_allowed (or null for general tasks)."""


def validate_tasks(raw, subjects, hours_per_day, start_date, days):
    """Return (valid_tasks, dropped_count)."""
    if isinstance(raw, dict):
        raw = raw.get("tasks")
    if not isinstance(raw, list):
        raise llm_service.AIError("The AI did not return a list of study tasks.")

    allowed = {s["subject_code"].upper() for s in subjects}
    last_day = start_date + timedelta(days=days - 1)
    limit_minutes = int(hours_per_day * 60) + 15
    per_day, valid, dropped = {}, [], 0

    for item in raw:
        try:
            day = date.fromisoformat(str(item.get("date"))[:10])
            start, end = parse_time(item.get("start_time")), parse_time(item.get("end_time"))
            title = str(item.get("title") or "").strip()
            if not (start_date <= day <= last_day) or not start or not end \
                    or end <= start or not title:
                raise ValueError
            minutes = int((datetime.combine(day, end)
                           - datetime.combine(day, start)).total_seconds() // 60)
            if per_day.get(day, 0) + minutes > limit_minutes:
                raise ValueError
            code = (item.get("subject_code") or "")
            code = str(code).strip().upper()
            priority = item.get("priority") if item.get("priority") in (
                "High", "Medium", "Low") else "Medium"
            per_day[day] = per_day.get(day, 0) + minutes
            valid.append({
                "study_date": day, "start_time": start, "end_time": end,
                "title": title[:120],
                "subject_code": code if code in allowed else None,
                "description": str(item.get("description") or "")[:500],
                "priority": priority,
            })
        except (ValueError, AttributeError, TypeError):
            dropped += 1
    valid.sort(key=lambda t: (t["study_date"], t["start_time"]))
    return valid, dropped


def generate_plan(profile, weak_subjects, subjects, assessments, hours_per_day,
                  start_date, days, earliest_start, focus_note=""):
    if not subjects:
        raise ValueError("Add at least one subject (Attendance Agent > Subjects) "
                         "so the plan knows what to schedule.")
    days = max(1, min(int(days), MAX_DAYS))
    prompt = build_prompt(profile, weak_subjects, subjects, assessments,
                          hours_per_day, start_date, days, earliest_start, focus_note)
    answer = academic_agents.run_agent(
        academic_agents.STUDY_PLANNER, prompt,
        "Valid JSON containing a list of study tasks.")
    raw = llm_service.extract_json(answer)
    tasks, dropped = validate_tasks(raw, subjects, hours_per_day, start_date, days)
    if not tasks:
        raise llm_service.AIError(
            "The AI plan could not be used (no valid tasks). Please try again.")
    return tasks, dropped
