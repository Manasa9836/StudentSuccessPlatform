"""
Academic records: semesters, subjects and exam attempts.

Tables used (all linked by student_profiles.id = student_id):
  academic_semesters, subjects, academic_exam_attempts

Key rules
- An exam attempt is NEVER overwritten. A revised marksheet with different
  marks becomes a NEW attempt (attempt_number + 1). A marksheet that matches
  an existing attempt exactly is skipped as a duplicate.
- Missing marks are saved as empty (NULL), never as zero.
"""

from services.db import DatabaseError, fetch, fetch_one, table, write, write_one
from utils import academic_calc as calc
from utils.helpers import clean_text, to_float, to_int
from utils.validators import normalize_subject_code, validate_semester

EXAM_TYPES = ["Regular", "Supplementary", "Revaluation", "Makeup", "Summer"]


# --------------------------------------------------
# READ
# --------------------------------------------------

def get_semesters(student_id):
    return fetch(
        table("academic_semesters").select("*")
        .eq("student_id", str(student_id)).order("semester_number"),
        "load semesters")


def get_subjects(student_id, semester_number=None):
    query = table("subjects").select("*").eq("student_id", str(student_id))
    if semester_number is not None:
        query = query.eq("semester_number", int(semester_number))
    return fetch(query.order("subject_code"), "load subjects")


def get_attempts(student_id):
    return fetch(
        table("academic_exam_attempts").select("*")
        .eq("student_id", str(student_id))
        .order("semester_number").order("subject_code").order("attempt_number"),
        "load exam attempts")


def get_academic_snapshot(student_id):
    """Everything the dashboard/performance/mentor pages need, in one call."""
    semesters = get_semesters(student_id)
    attempts = get_attempts(student_id)
    subjects = calc.summarize_subjects(attempts)
    cgpa, cgpa_method = calc.compute_cgpa(semesters, subjects)
    return {
        "semesters": semesters,
        "attempts": attempts,
        "subjects": subjects,
        "sgpa_table": calc.semester_sgpa_table(semesters, subjects),
        "cgpa": cgpa,
        "cgpa_method": cgpa_method,
        "stats": calc.overall_stats(subjects),
    }


def has_academic_data(student_id):
    row = fetch_one(
        table("academic_exam_attempts").select("id").eq("student_id", str(student_id)),
        "check your academic records")
    return row is not None


# --------------------------------------------------
# SEMESTERS AND SUBJECTS
# --------------------------------------------------

def ensure_semester(student_id, semester_number, sgpa=None, total_credits=None,
                    status=None, academic_year=None):
    """Find (or create) the semester row. Only fills in values that are given."""
    semester_number = validate_semester(semester_number)
    existing = fetch_one(
        table("academic_semesters").select("*")
        .eq("student_id", str(student_id)).eq("semester_number", semester_number),
        "look up the semester")

    updates = {}
    if sgpa is not None:
        sgpa = to_float(sgpa)
        if sgpa is not None:
            if not 0 <= sgpa <= 10:
                raise ValueError("SGPA must be between 0 and 10.")
            updates["sgpa"] = sgpa
    if total_credits is not None and to_float(total_credits) is not None:
        updates["total_credits"] = to_float(total_credits)
    if status:
        updates["semester_status"] = status
    if academic_year:
        updates["academic_year"] = academic_year

    if existing:
        changed = {k: v for k, v in updates.items() if existing.get(k) != v}
        if changed:
            return write_one(
                table("academic_semesters").update(changed).eq("id", existing["id"]),
                "update the semester")
        return existing

    # Your database only allows: 'In Progress', 'Completed', 'Pending'.
    payload = {"student_id": str(student_id), "semester_number": semester_number,
               "semester_status": status or "In Progress", **updates}
    return write_one(table("academic_semesters").insert(payload), "create the semester")


def ensure_subject(student_id, semester_number, subject_code, subject_name=None,
                   credits=None, subject_type=None):
    """Find (or create) a subject for the student. Existing values are kept."""
    code = normalize_subject_code(subject_code)
    if not code:
        raise ValueError("Subject code is required.")
    semester = ensure_semester(student_id, semester_number)

    existing = fetch_one(
        table("subjects").select("*")
        .eq("student_id", str(student_id)).eq("subject_code", code),
        "look up the subject")
    if existing:
        fill = {}
        if credits is not None and to_float(credits) is not None \
                and existing.get("credits") is None:
            fill["credits"] = to_float(credits)
        if subject_name and (not existing.get("subject_name")
                             or existing.get("subject_name") == code):
            fill["subject_name"] = subject_name
        if fill:
            return write_one(table("subjects").update(fill).eq("id", existing["id"]),
                             "update the subject")
        return existing

    payload = {
        "student_id": str(student_id),
        "semester_id": semester["id"],
        "semester_number": int(semester_number),
        "subject_code": code,
        "subject_name": clean_text(subject_name) or code,
        "credits": to_float(credits),
        "subject_type": clean_text(subject_type),
    }
    return write_one(table("subjects").insert(payload), "add the subject")


def set_subject_credits(student_id, subject_code, credits):
    """Save credits for a subject (subjects table AND its saved exam attempts)."""
    code = normalize_subject_code(subject_code)
    credits = to_float(credits)
    if credits is None or not 0 < credits <= 30:
        raise ValueError(f"{code}: credits must be between 1 and 30.")
    a = write(table("subjects").update({"credits": credits})
              .eq("student_id", str(student_id)).eq("subject_code", code),
              "save the credits", expect_rows=False)
    b = write(table("academic_exam_attempts").update({"credits": credits})
              .eq("student_id", str(student_id)).eq("subject_code", code),
              "save the credits", expect_rows=False)
    if not a and not b:
        raise DatabaseError(f"{code}: subject not found.")
    return True


def set_semester_sgpa(student_id, semester_number, sgpa, total_credits=None):
    return ensure_semester(student_id, semester_number, sgpa=sgpa,
                           total_credits=total_credits)


def delete_subject(student_id, subject_id):
    return write(table("subjects").delete()
                 .eq("id", str(subject_id)).eq("student_id", str(student_id)),
                 "delete the subject")


# --------------------------------------------------
# EXAM ATTEMPTS
# --------------------------------------------------

def _same_numbers(row, attempt):
    def same(a, b):
        a, b = to_float(a), to_float(b)
        return (a is None and b is None) or (a is not None and b is not None
                                             and abs(a - b) < 1e-9)
    return (same(row.get("internal_marks"), attempt.get("internal_marks"))
            and same(row.get("external_marks"), attempt.get("external_marks"))
            and same(row.get("total_marks"), attempt.get("total_marks"))
            and calc.normalize_result(row.get("result_status"))
            == calc.normalize_result(attempt.get("result_status")))


def save_reviewed_marksheet(student_id, review, marksheet_upload_id=None):
    """
    Save one reviewed marksheet.

    review = {
      "semester": int, "exam_session": str, "exam_type": str,
      "sgpa": float|None, "total_credits": float|None,
      "subjects": [ {subject_code, subject_name, credits, internal_marks,
                     external_marks, total_marks, maximum_marks,
                     result_status, grade, grade_points}, ... ]
    }
    Returns {"saved": n, "duplicates": n, "revised": n, "skipped": [..]}.
    """
    semester_number = validate_semester(review.get("semester"))
    exam_session = clean_text(review.get("exam_session"))
    exam_type = review.get("exam_type") or "Regular"
    if not exam_session:
        raise ValueError("Please enter the exam session (for example June 2024).")

    subjects = review.get("subjects") or []
    if not subjects:
        raise ValueError("Add at least one subject before saving.")

    ensure_semester(student_id, semester_number,
                    sgpa=review.get("sgpa"),
                    total_credits=review.get("total_credits"),
                    status="Completed")

    existing_all = get_attempts(student_id)
    report = {"saved": 0, "duplicates": 0, "revised": 0, "skipped": []}
    seen_codes = set()

    for raw in subjects:
        code = normalize_subject_code(raw.get("subject_code"))
        if not code:
            report["skipped"].append("A row without a subject code was skipped.")
            continue
        if code in seen_codes:
            report["skipped"].append(f"{code} appears twice in this marksheet; second row skipped.")
            continue
        seen_codes.add(code)

        status = calc.normalize_result(raw.get("result_status"))
        internal = to_float(raw.get("internal_marks"))
        external = to_float(raw.get("external_marks"))
        total = to_float(raw.get("total_marks"))
        maximum = to_float(raw.get("maximum_marks"))
        for label, value in (("internal", internal), ("external", external),
                             ("total", total)):
            if value is not None and value < 0:
                raise ValueError(f"{code}: {label} marks cannot be negative.")
        if total is not None and maximum is not None and total > maximum:
            raise ValueError(f"{code}: total marks ({total}) exceed maximum marks ({maximum}).")
        if total is None and internal is not None and external is not None:
            total = internal + external

        grade = clean_text(raw.get("grade"))
        points = to_float(raw.get("grade_points"))
        if grade is None and points is None and status in (calc.PASSED, calc.FAILED):
            grade, points = calc.grade_from_marks(total, maximum)
        if points is None and grade:
            points = calc.points_for_grade(grade)

        attempt = {
            "internal_marks": internal, "external_marks": external,
            "total_marks": total, "result_status": status,
        }

        previous = [a for a in existing_all
                    if (a.get("subject_code") or "").upper() == code]
        same_session = [a for a in previous
                        if (a.get("exam_session") or "") == exam_session
                        and (a.get("exam_type") or "") == exam_type]
        if any(_same_numbers(a, attempt) for a in same_session):
            report["duplicates"] += 1
            continue
        if same_session:
            report["revised"] += 1  # same exam, different marks -> new attempt

        subject = ensure_subject(student_id, semester_number, code,
                                 raw.get("subject_name"), raw.get("credits"))
        attempt_number = 1 + max(
            [to_int(a.get("attempt_number"), 1) or 1 for a in previous] or [0])

        payload = {
            "student_id": str(student_id),
            "subject_id": subject["id"],
            "subject_code": code,
            "subject_name": clean_text(raw.get("subject_name")) or subject.get("subject_name"),
            "semester_number": semester_number,
            "exam_session": exam_session,
            "exam_type": exam_type,
            "attempt_number": attempt_number,
            "internal_marks": internal,
            "external_marks": external,
            "total_marks": total,
            "maximum_marks": maximum,
            "credits": to_float(raw.get("credits")) if to_float(raw.get("credits")) is not None
            else to_float(subject.get("credits")),
            "grade": grade,
            "grade_points": points,
            "result_status": status,
            "marksheet_upload_id": marksheet_upload_id,
        }
        saved = write_one(table("academic_exam_attempts").insert(payload),
                          f"save the exam attempt for {code}")
        existing_all.append(saved)
        report["saved"] += 1

    return report


def delete_attempt(student_id, attempt_id):
    return write(table("academic_exam_attempts").delete()
                 .eq("id", str(attempt_id)).eq("student_id", str(student_id)),
                 "delete the exam attempt")


# --------------------------------------------------
# INTERNAL ASSESSMENT MARKS (table: internal_assessments)
# --------------------------------------------------

def get_internal_marks(student_id):
    return fetch(
        table("internal_assessments").select("*")
        .eq("student_id", str(student_id)).order("assessment_date", desc=True),
        "load internal marks")


def add_internal_mark(student_id, subject_code, title, obtained, maximum,
                      assessment_date=None, remarks=None):
    code = normalize_subject_code(subject_code)
    title = (title or "").strip()
    obtained, maximum = to_float(obtained), to_float(maximum)
    if not code:
        raise ValueError("Subject code is required.")
    if not title:
        raise ValueError("Assessment title is required.")
    if maximum is None or maximum <= 0:
        raise ValueError("Maximum marks must be greater than zero.")
    if obtained is None or obtained < 0 or obtained > maximum:
        raise ValueError("Obtained marks must be between 0 and the maximum marks.")
    payload = {
        "student_id": str(student_id), "subject_code": code,
        "assessment_title": title, "obtained_marks": obtained,
        "maximum_marks": maximum,
        "assessment_date": str(assessment_date) if assessment_date else None,
        "remarks": clean_text(remarks),
    }
    return write_one(table("internal_assessments").insert(payload),
                     "save the internal marks")


def delete_internal_mark(student_id, record_id):
    return write(table("internal_assessments").delete()
                 .eq("id", str(record_id)).eq("student_id", str(student_id)),
                 "delete the internal marks")


# --------------------------------------------------
# SELF RATINGS (table: subject_self_ratings - created by the SQL migration)
# --------------------------------------------------

def get_self_ratings(student_id, semester_number):
    return fetch(
        table("subject_self_ratings").select("*")
        .eq("student_id", str(student_id)).eq("semester_number", int(semester_number)),
        "load your subject ratings (did you run the SQL migration?)")


def save_self_rating(student_id, semester_number, subject_code, confidence, opinion=None):
    code = normalize_subject_code(subject_code)
    confidence = to_int(confidence)
    if confidence is None or not 1 <= confidence <= 5:
        raise ValueError("Confidence must be between 1 and 5.")
    semester_number = validate_semester(semester_number)
    existing = fetch_one(
        table("subject_self_ratings").select("*").eq("student_id", str(student_id))
        .eq("semester_number", semester_number).eq("subject_code", code),
        "look up your rating")
    values = {"confidence": confidence, "opinion": clean_text(opinion)}
    if existing:
        return write_one(table("subject_self_ratings").update(values)
                         .eq("id", existing["id"]), "save your rating")
    return write_one(table("subject_self_ratings").insert({
        "student_id": str(student_id), "semester_number": semester_number,
        "subject_code": code, **values}), "save your rating")
