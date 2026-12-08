"""
Attendance (table: attendance_records, plus subjects for the subject list).

Only REAL classes the student marks are stored - nothing is ever generated.

Formulas (p = target percentage, a = classes attended, t = classes held):
  attendance %                 = a / t x 100
  extra classes to attend      = ceil( (p x t - 100 x a) / (100 - p) )
        (every one of the next classes must be attended; impossible if p = 100)
  classes you can still miss   = floor( 100 x a / p - t )
  with a planned total T:      must attend  ceil(p x T / 100) - a  of the remaining T - t
"""

import math
from datetime import date

from services.db import fetch, table, write, write_one
from services import academic_service
from utils.helpers import to_float, to_int
from utils.validators import normalize_subject_code

STATUSES = ["Present", "Absent"]
EPS = 1e-9


# --------------------------------------------------
# PURE CALCULATIONS
# --------------------------------------------------

def attendance_percentage(attended, held):
    held = to_float(held, 0) or 0
    if held <= 0:
        return None
    return round((to_float(attended, 0) or 0) / held * 100, 2)


def classes_needed(attended, held, target):
    """
    Extra classes that must ALL be attended to reach the target.
    Returns 0 if already there, or None if it is mathematically impossible.
    """
    attended, held, target = int(attended), int(held), float(target)
    if not 0 < target <= 100:
        raise ValueError("Target must be above 0 and at most 100.")
    if held == 0:
        return 0
    if attended / held * 100 >= target - EPS:
        return 0
    if target >= 100:
        return None
    needed = (target * held - 100 * attended) / (100 - target)
    return max(0, math.ceil(needed - EPS))


def classes_can_miss(attended, held, target):
    """How many upcoming classes can be missed and still stay at the target."""
    attended, held, target = int(attended), int(held), float(target)
    if not 0 < target <= 100:
        raise ValueError("Target must be above 0 and at most 100.")
    if held == 0:
        return 0
    if attended / held * 100 < target - EPS:
        return 0
    return max(0, math.floor(100 * attended / target - held + EPS))


def plan_with_total(attended, held, target, planned_total):
    """Use the semester's planned total classes. Returns a small dict."""
    attended, held, planned_total = int(attended), int(held), int(planned_total)
    target = float(target)
    if planned_total < held:
        return {"valid": False,
                "message": "Planned total classes is less than the classes already held."}
    remaining = planned_total - held
    must_have = math.ceil(target * planned_total / 100 - EPS)
    must_attend = max(0, must_have - attended)
    if must_attend > remaining:
        return {"valid": True, "reachable": False, "remaining": remaining,
                "must_attend": must_attend, "can_miss": 0,
                "message": (f"Even attending all {remaining} remaining classes "
                            f"cannot reach {target:g}%.")}
    return {"valid": True, "reachable": True, "remaining": remaining,
            "must_attend": must_attend, "can_miss": remaining - must_attend,
            "message": (f"Attend at least {must_attend} of the remaining "
                        f"{remaining} classes (you can miss {remaining - must_attend}).")}


def summarize(records, subjects=None):
    """Per-subject and overall attendance from real records."""
    names = {}
    planned = {}
    for subject in subjects or []:
        code = (subject.get("subject_code") or "").upper()
        names[code] = subject.get("subject_name") or code
        planned[code] = to_int(subject.get("planned_total_classes"))

    counts = {code: {"held": 0, "attended": 0} for code in names}
    for record in records or []:
        code = (record.get("subject_code") or "").upper()
        bucket = counts.setdefault(code, {"held": 0, "attended": 0})
        bucket["held"] += 1
        if record.get("attendance_status") == "Present":
            bucket["attended"] += 1

    rows = []
    for code, bucket in sorted(counts.items()):
        held, attended = bucket["held"], bucket["attended"]
        rows.append({
            "subject_code": code,
            "subject_name": names.get(code, code),
            "held": held,
            "attended": attended,
            "absent": held - attended,
            "percentage": attendance_percentage(attended, held),
            "planned_total": planned.get(code),
        })
    total_held = sum(r["held"] for r in rows)
    total_att = sum(r["attended"] for r in rows)
    overall = {"held": total_held, "attended": total_att,
               "absent": total_held - total_att,
               "percentage": attendance_percentage(total_att, total_held)}
    return rows, overall


# --------------------------------------------------
# DATABASE
# --------------------------------------------------

def get_records(student_id, subject_code=None):
    query = table("attendance_records").select("*").eq("student_id", str(student_id))
    if subject_code:
        query = query.eq("subject_code", normalize_subject_code(subject_code))
    return fetch(query.order("class_date", desc=True), "load attendance")


def mark_attendance(student_id, class_date, entries, allow_extra=False):
    """
    entries = {"BCS501": "Present", "BCS502": "Absent"}  (subjects with no class
    that day are simply left out). Returns {"saved": n, "skipped": [codes]}.
    """
    if not isinstance(class_date, date):
        raise ValueError("Choose a valid class date.")
    if class_date > date.today():
        raise ValueError("You cannot mark attendance for a future date.")

    existing = get_records(student_id)
    taken = {(r["subject_code"], str(r["class_date"])) for r in existing}
    saved, skipped = 0, []
    for raw_code, status in entries.items():
        code = normalize_subject_code(raw_code)
        if status not in STATUSES:
            continue
        if (code, str(class_date)) in taken and not allow_extra:
            skipped.append(code)
            continue
        write_one(table("attendance_records").insert({
            "student_id": str(student_id), "subject_code": code,
            "class_date": str(class_date), "attendance_status": status}),
            f"save attendance for {code}")
        saved += 1
    return {"saved": saved, "skipped": skipped}


def update_record(student_id, record_id, status):
    if status not in STATUSES:
        raise ValueError("Status must be Present or Absent.")
    return write_one(
        table("attendance_records").update({"attendance_status": status})
        .eq("id", str(record_id)).eq("student_id", str(student_id)),
        "update the attendance record")


def delete_record(student_id, record_id):
    return write(table("attendance_records").delete()
                 .eq("id", str(record_id)).eq("student_id", str(student_id)),
                 "delete the attendance record")


def set_planned_total(student_id, subject_id, planned_total):
    planned_total = to_int(planned_total)
    if planned_total is not None and planned_total < 0:
        raise ValueError("Total classes cannot be negative.")
    return write_one(
        table("subjects").update({"planned_total_classes": planned_total})
        .eq("id", str(subject_id)).eq("student_id", str(student_id)),
        "save the total classes (did you run the SQL migration?)")


def add_subject(student_id, semester_number, code, name, credits=None,
                planned_total=None):
    subject = academic_service.ensure_subject(
        student_id, semester_number, code, name, credits)
    if planned_total not in (None, ""):
        subject = set_planned_total(student_id, subject["id"], planned_total)
    return subject
