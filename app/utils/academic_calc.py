"""
Pure academic calculations (no database, no Streamlit) so they are easy to test.

IMPORTANT RULES
- A missing mark is NEVER treated as a failure.
- Exam attempts are never overwritten. A subject's status is worked out from
  ALL of its attempts.
- CGPA/SGPA are only computed from real saved numbers. If credits or grade
  points are missing we say "not available" instead of guessing.

GRADE SCALE (VTU 2021/2022 scheme, used only when a grade is missing):
    90-100 O (10)   80-89 A+ (9)   70-79 A (8)   60-69 B+ (7)
    55-59  B (6)    50-54 C (5)    40-49 P (4)   below 40 F (0)
Check this against your own scheme. Grades printed on your marksheet are
always preferred over this table.
"""

from utils.helpers import to_float

# Attempt-level statuses (saved in academic_exam_attempts.result_status)
PASSED = "Passed"
FAILED = "Failed"
ABSENT = "Absent"
WITHHELD = "Withheld"
PENDING = "Pending"
NOT_AVAILABLE = "Not available"
ATTEMPT_STATUSES = [PASSED, FAILED, ABSENT, WITHHELD, PENDING, NOT_AVAILABLE]

# Subject-level statuses (worked out from all attempts)
BACKLOG = "Backlog"
CLEARED_BACKLOG = "Cleared backlog"

_RESULT_MAP = {
    "P": PASSED, "PASS": PASSED, "PASSED": PASSED,
    "F": FAILED, "FAIL": FAILED, "FAILED": FAILED,
    "A": ABSENT, "AB": ABSENT, "ABSENT": ABSENT,
    "W": WITHHELD, "WH": WITHHELD, "WITHHELD": WITHHELD,
    "X": NOT_AVAILABLE, "NE": NOT_AVAILABLE, "NA": NOT_AVAILABLE,
    "N/A": NOT_AVAILABLE, "NOT AVAILABLE": NOT_AVAILABLE,
    "NOT ELIGIBLE": NOT_AVAILABLE, "": NOT_AVAILABLE,
    "PENDING": PENDING, "PEND": PENDING, "PD": PENDING,
}


def normalize_result(value):
    """Convert VTU codes / words into one of ATTEMPT_STATUSES."""
    if value is None:
        return NOT_AVAILABLE
    text = str(value).strip().upper()
    if text in _RESULT_MAP:
        return _RESULT_MAP[text]
    for status in ATTEMPT_STATUSES:
        if text == status.upper():
            return status
    return NOT_AVAILABLE


_GRADE_TABLE = [
    (90, "O", 10), (80, "A+", 9), (70, "A", 8), (60, "B+", 7),
    (55, "B", 6), (50, "C", 5), (40, "P", 4),
]

GRADE_POINTS = {"O": 10, "S": 10, "A+": 9, "A": 8, "B+": 7, "B": 6,
                "C": 5, "P": 4, "D": 4, "E": 4, "F": 0}


def grade_from_marks(total, maximum):
    """Return (grade, grade_points) from marks, or (None, None) if unknown."""
    total, maximum = to_float(total), to_float(maximum)
    if total is None or not maximum or maximum <= 0:
        return None, None
    percent = total / maximum * 100
    for limit, grade, points in _GRADE_TABLE:
        if percent >= limit:
            return grade, points
    return "F", 0


def points_for_grade(grade):
    if not grade:
        return None
    return GRADE_POINTS.get(str(grade).strip().upper())


def percentage(total, maximum):
    total, maximum = to_float(total), to_float(maximum)
    if total is None or not maximum or maximum <= 0:
        return None
    return round(total / maximum * 100, 2)


# --------------------------------------------------
# SUBJECT STATUS FROM ALL ATTEMPTS
# --------------------------------------------------

def _attempt_key(attempt):
    return (
        to_float(attempt.get("attempt_number"), 1) or 1,
        str(attempt.get("created_at") or ""),
        str(attempt.get("id") or ""),
    )


def _grade_points_of(attempt):
    points = to_float(attempt.get("grade_points"))
    if points is not None:
        return points
    points = points_for_grade(attempt.get("grade"))
    if points is not None:
        return float(points)
    _, derived = grade_from_marks(attempt.get("total_marks"),
                                  attempt.get("maximum_marks"))
    return None if derived is None else float(derived)


def summarize_subjects(attempts):
    """
    Group attempts by subject code and work out each subject's CURRENT status.

    Returns a list of dicts, sorted by semester then subject code.
    """
    groups = {}
    for attempt in attempts or []:
        code = (attempt.get("subject_code") or "").strip().upper()
        if not code:
            continue
        groups.setdefault(code, []).append(attempt)

    summary = []
    for code, group in groups.items():
        group = sorted(group, key=_attempt_key)
        statuses = [normalize_result(a.get("result_status")) for a in group]

        first_pass_index = next(
            (i for i, s in enumerate(statuses) if s == PASSED), None)

        if first_pass_index is not None:
            passes = [(i, a) for i, a in enumerate(group) if statuses[i] == PASSED]
            # Count the passed attempt with the best grade points (latest on ties)
            best_i, counted = max(
                passes,
                key=lambda pair: ((_grade_points_of(pair[1]) or -1), pair[0]))
            earlier_bad = any(s in (FAILED, ABSENT)
                              for s in statuses[:first_pass_index])
            current = CLEARED_BACKLOG if earlier_bad else PASSED
        else:
            counted = group[-1]
            latest = statuses[-1]
            current = BACKLOG if latest == FAILED else latest

        grade = counted.get("grade")
        points = _grade_points_of(counted)
        if not grade:
            derived_grade, derived_points = grade_from_marks(
                counted.get("total_marks"), counted.get("maximum_marks"))
            grade = derived_grade
            if points is None:
                points = derived_points
        if current in (BACKLOG,) and points is None:
            points = 0.0 if statuses[-1] == FAILED else None

        names = [a.get("subject_name") for a in group if a.get("subject_name")]
        credits = to_float(counted.get("credits"))
        if credits is None:
            credits = next((to_float(a.get("credits")) for a in reversed(group)
                            if to_float(a.get("credits")) is not None), None)

        summary.append({
            "subject_code": code,
            "subject_name": names[-1] if names else code,
            "semester_number": counted.get("semester_number"),
            "credits": credits,
            "attempts": len(group),
            "status": current,
            "latest_attempt_status": statuses[-1],
            "internal_marks": to_float(counted.get("internal_marks")),
            "external_marks": to_float(counted.get("external_marks")),
            "total_marks": to_float(counted.get("total_marks")),
            "maximum_marks": to_float(counted.get("maximum_marks")),
            "percentage": percentage(counted.get("total_marks"),
                                     counted.get("maximum_marks")),
            "grade": grade,
            "grade_points": points,
        })

    summary.sort(key=lambda r: (r["semester_number"] or 99, r["subject_code"]))
    return summary


# --------------------------------------------------
# SGPA / CGPA
# --------------------------------------------------

def compute_sgpa(subject_rows):
    """
    SGPA = sum(credits x grade_points) / sum(credits), using only subjects
    that have BOTH credits and grade points. Returns None if impossible.
    """
    total_credits = weighted = 0.0
    for row in subject_rows:
        credits, points = to_float(row.get("credits")), to_float(row.get("grade_points"))
        if credits is None or credits <= 0 or points is None:
            continue
        if row.get("status") not in (PASSED, CLEARED_BACKLOG, BACKLOG):
            continue
        total_credits += credits
        weighted += credits * points
    if total_credits == 0:
        return None
    return round(weighted / total_credits, 2)


def compute_cgpa(semesters, subject_rows):
    """
    Work out the overall CGPA. Returns (value_or_None, method_text).

    Order of preference:
    1. Credit-weighted mean of saved SGPAs (needs SGPA + total credits).
    2. Computed from subject credits x grade points.
    3. Plain average of saved SGPAs (credits unknown) - clearly labelled.
    """
    weighted = credits_sum = 0.0
    sgpas = []
    all_weighted = True
    for sem in semesters or []:
        sgpa = to_float(sem.get("sgpa"))
        if sgpa is None:
            continue
        sgpas.append(sgpa)
        credits = to_float(sem.get("total_credits"))
        if not credits:  # fall back to the sum of this semester's subject credits
            credits = sum((to_float(r.get("credits")) or 0) for r in (subject_rows or [])
                          if r.get("semester_number") == sem.get("semester_number")) or None
        if credits and credits > 0:
            weighted += sgpa * credits
            credits_sum += credits
        else:
            all_weighted = False

    if sgpas and all_weighted and credits_sum > 0:
        return round(weighted / credits_sum, 2), "credit-weighted SGPA"

    computed = compute_sgpa(subject_rows or [])
    if computed is not None:
        return computed, "subject credits x grade points"

    if sgpas:
        return round(sum(sgpas) / len(sgpas), 2), "simple average of SGPA (credits unavailable)"

    points = [to_float(r.get("grade_points")) for r in (subject_rows or [])
              if r.get("status") in (PASSED, CLEARED_BACKLOG, BACKLOG)
              and to_float(r.get("grade_points")) is not None]
    if points:
        return (round(sum(points) / len(points), 2),
                "ESTIMATE: average grade points, every subject counted equally "
                "(add credits for an accurate CGPA)")

    return None, "not available"


def semester_sgpa_table(semesters, subject_rows):
    """List of {semester_number, sgpa, source} using saved SGPA first."""
    result = []
    by_sem = {}
    for row in subject_rows or []:
        by_sem.setdefault(row.get("semester_number"), []).append(row)

    seen = set()
    for sem in sorted(semesters or [], key=lambda s: s.get("semester_number") or 0):
        number = sem.get("semester_number")
        sgpa = to_float(sem.get("sgpa"))
        source = "marksheet"
        if sgpa is None:
            sgpa = compute_sgpa(by_sem.get(number, []))
            source = "computed" if sgpa is not None else "not available"
        result.append({"semester_number": number, "sgpa": sgpa, "source": source})
        seen.add(number)
    for number in sorted(n for n in by_sem if n is not None and n not in seen):
        sgpa = compute_sgpa(by_sem[number])
        result.append({"semester_number": number, "sgpa": sgpa,
                       "source": "computed" if sgpa is not None else "not available"})
    return result


def overall_stats(subject_rows):
    """Counts used by the dashboard."""
    rows = subject_rows or []
    count = lambda *names: sum(1 for r in rows if r["status"] in names)  # noqa: E731
    earned = sum((to_float(r.get("credits")) or 0) for r in rows
                 if r["status"] in (PASSED, CLEARED_BACKLOG))
    known_total = sum((to_float(r.get("credits")) or 0) for r in rows)
    return {
        "subjects": len(rows),
        "passed": count(PASSED),
        "cleared_backlogs": count(CLEARED_BACKLOG),
        "backlogs": count(BACKLOG),
        "absent": count(ABSENT),
        "withheld": count(WITHHELD),
        "pending": count(PENDING),
        "not_available": count(NOT_AVAILABLE),
        "credits_earned": earned,
        "credits_known": known_total,
    }
