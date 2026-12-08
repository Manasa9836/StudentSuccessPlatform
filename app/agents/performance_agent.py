"""
Performance Agent.

Part 1 (rule-based, always available): strong/weak subjects, SGPA trend,
backlog status - calculated from the student's saved records.
Part 2 (Gemini via CrewAI, on demand): a personalised written analysis.
"""

import json
import math
import re

from agents import academic_agents
from utils import academic_calc as calc
from services import llm_service
from utils.helpers import to_float

STRONG_PERCENT = 75.0   # at or above -> strong
WEAK_PERCENT = 55.0     # below -> weak
STRONG_POINTS = 9.0
WEAK_POINTS = 6.0
TREND_TOLERANCE = 0.2   # SGPA changes smaller than this count as "stable"


def _score(row):
    """Percentage if known, else grade points scaled to 100, else None."""
    if row.get("percentage") is not None:
        return row["percentage"]
    if row.get("grade_points") is not None:
        return row["grade_points"] * 10
    return None


def classify_subjects(subject_rows):
    strong, weak, unknown = [], [], []
    for row in subject_rows:
        status = row["status"]
        item = {k: row.get(k) for k in (
            "subject_code", "subject_name", "semester_number", "percentage",
            "grade", "grade_points", "status")}
        if status == calc.BACKLOG:
            weak.append(item)
            continue
        if status in (calc.WITHHELD, calc.PENDING, calc.NOT_AVAILABLE, calc.ABSENT):
            unknown.append(item)
            continue
        pct, points = row.get("percentage"), row.get("grade_points")
        if pct is not None:
            if pct >= STRONG_PERCENT:
                strong.append(item)
            elif pct < WEAK_PERCENT:
                weak.append(item)
        elif points is not None:
            if points >= STRONG_POINTS:
                strong.append(item)
            elif points <= WEAK_POINTS:
                weak.append(item)
        else:
            unknown.append(item)
    key = lambda r: -(_score(r) or 0)  # noqa: E731
    strong.sort(key=key)
    weak.sort(key=lambda r: (_score(r) if _score(r) is not None else -1))
    return strong, weak, unknown


def sgpa_trend(sgpa_table):
    points = [(r["semester_number"], r["sgpa"]) for r in sgpa_table
              if r.get("sgpa") is not None]
    points.sort()
    if len(points) < 2:
        return {"direction": "not enough data", "points": points,
                "change": None, "steps": []}
    steps = [{"from_semester": a[0], "to_semester": b[0],
              "change": round(b[1] - a[1], 2)}
             for a, b in zip(points, points[1:])]
    change = round(points[-1][1] - points[0][1], 2)
    last_step = steps[-1]["change"]
    if abs(last_step) < TREND_TOLERANCE:
        direction = "stable recently"
    else:
        direction = "improving recently" if last_step > 0 else "declining recently"
    return {"direction": direction, "points": points, "change": change,
            "steps": steps}


def analyze(snapshot):
    """Rule-based analysis of an academic snapshot."""
    strong, weak, unknown = classify_subjects(snapshot["subjects"])
    stats = snapshot["stats"]
    return {
        "cgpa": snapshot["cgpa"],
        "cgpa_method": snapshot["cgpa_method"],
        "trend": sgpa_trend(snapshot["sgpa_table"]),
        "strong": strong,
        "weak": weak,
        "unknown": unknown,
        "backlogs": [s for s in snapshot["subjects"] if s["status"] == calc.BACKLOG],
        "cleared": [s for s in snapshot["subjects"] if s["status"] == calc.CLEARED_BACKLOG],
        "stats": stats,
    }


def suggestions(analysis):
    """Plain, rule-based tips (no AI needed)."""
    tips = []
    if analysis["backlogs"]:
        codes = ", ".join(s["subject_code"] for s in analysis["backlogs"])
        tips.append(f"Clear your backlog(s) first: {codes}. Plan for the next "
                    "supplementary exam and revise the previous question papers.")
    if analysis["weak"]:
        names = ", ".join(s["subject_code"] for s in analysis["weak"][:4])
        tips.append(f"Give extra time to your weaker subjects ({names}). "
                    "Start with the topics carrying most marks.")
    trend = analysis["trend"]
    if trend["direction"] == "declining recently":
        tips.append("Your latest SGPA dropped compared with the previous semester. "
                    "Look at which subjects dragged it down and fix those first.")
    elif trend["direction"] == "improving recently":
        tips.append("Your SGPA is improving - keep the study routine that worked.")
    if analysis["unknown"]:
        tips.append("Some results are Absent / Withheld / Pending / Not available. "
                    "ELEVORA does not count them as failures; check their status "
                    "with your college.")
    if not tips:
        tips.append("Keep a steady weekly study routine and revise regularly.")
    return tips


def _context_text(snapshot, analysis, profile, internal_marks):
    def short(rows):
        return [{k: r.get(k) for k in ("subject_code", "subject_name", "semester_number",
                                       "status", "percentage", "grade", "credits")}
                for r in rows]
    data = {
        "student": {"semester_now": (profile or {}).get("current_semester"),
                    "department": (profile or {}).get("department")},
        "cgpa": snapshot["cgpa"], "cgpa_method": snapshot["cgpa_method"],
        "sgpa_by_semester": [{"semester": r["semester_number"], "sgpa": r["sgpa"],
                              "source": r["source"]} for r in snapshot["sgpa_table"]],
        "trend": analysis["trend"]["direction"],
        "subjects": short(snapshot["subjects"]),
        "backlogs": [s["subject_code"] for s in analysis["backlogs"]],
        "internal_marks": [
            {"subject": m.get("subject_code"), "title": m.get("assessment_title"),
             "obtained": to_float(m.get("obtained_marks")),
             "maximum": to_float(m.get("maximum_marks"))}
            for m in (internal_marks or [])][:30],
    }
    return json.dumps(data, default=str, indent=1)


def generate_ai_insights(snapshot, analysis, profile=None, internal_marks=None):
    if not snapshot["subjects"] and not snapshot["sgpa_table"]:
        raise ValueError("There are no academic records yet. Add a marksheet first.")
    context = _context_text(snapshot, analysis, profile, internal_marks)
    task = f"""Write a personalised academic performance report for this student.

STUDENT DATA (JSON):
{context}

Include these sections with short headings:
1. Overall summary (CGPA and how it was obtained)
2. SGPA trend
3. Strong subjects
4. Subjects needing attention (mention backlogs only if listed)
5. Five practical, specific suggestions for improvement
Keep it under 400 words. Do not mention any subject that is not in the data."""
    return academic_agents.run_agent(
        academic_agents.PERFORMANCE_ANALYST, task,
        "A clear, structured performance report in simple English.")


# ==================================================
# CURRENT SEMESTER (IA marks + student's own opinion)
# ==================================================

# VTU 2022 scheme assumption (theory subjects): CIE 50 + SEE 50.
# The SEE paper is marked out of 100 and scaled to 50; passing needs at least
# 35 in SEE (out of 100) and 40 in total. Check your college circular.
GRADE_TARGETS = [("P (pass)", 40), ("C", 50), ("B", 55), ("B+", 60),
                 ("A", 70), ("A+", 80), ("O", 90)]
MIN_SEE_SCALED = 17.5
IA_AT_RISK, IA_ATTENTION, IA_STRONG = 40.0, 55.0, 75.0


def infer_current_semester(attempts):
    """Work out the semester from saved marksheets (highest semester + 1)."""
    sems = [a.get("semester_number") for a in attempts or []
            if a.get("semester_number")]
    if not sems:
        return None
    last = max(sems)
    return {"last_completed": last, "current": min(last + 1, 8),
            "all_done": last >= 8}


def see_needed(cie_out_of_50, target_total):
    """SEE marks (scaled to 50) needed for a target total, or None if impossible."""
    needed = max(target_total - cie_out_of_50, MIN_SEE_SCALED)
    needed = math.ceil(needed * 2) / 2
    return None if needed > 50 else needed


def analyze_current_semester(subjects, internal_marks, ratings):
    """One analysis row per current-semester subject."""
    rating_by = {r["subject_code"].upper(): r for r in ratings or []}
    rows = []
    for subject in subjects:
        code = subject["subject_code"].upper()
        marks = [m for m in internal_marks or []
                 if (m.get("subject_code") or "").upper() == code]
        got = sum(to_float(m.get("obtained_marks"), 0) for m in marks)
        top = sum(to_float(m.get("maximum_marks"), 0) for m in marks)
        pct = round(got / top * 100, 1) if top > 0 else None
        rating = rating_by.get(code) or {}
        confidence = rating.get("confidence")

        if pct is None:
            level = "No IA marks yet"
        elif pct < IA_AT_RISK:
            level = "At risk"
        elif pct < IA_ATTENTION:
            level = "Needs attention"
        elif pct < IA_STRONG:
            level = "Okay"
        else:
            level = "Strong"

        notes = []
        if pct is not None and pct < IA_ATTENTION and confidence and confidence >= 4:
            notes.append("You feel confident but your IA marks are low - review "
                         "where marks were lost.")
        if pct is not None and pct >= IA_STRONG and confidence and confidence <= 2:
            notes.append("Your IA marks are good but you feel unsure - revise "
                         "the weaker topics to build confidence.")
        if pct is not None and pct < IA_ATTENTION and confidence and confidence <= 2:
            notes.append("Low marks and low confidence - make this subject a priority.")
        if confidence and confidence <= 2 and pct is None:
            notes.append("You feel unsure here. Add your IA marks to see the real picture.")

        priority = 0.0
        priority += (100 - pct) if pct is not None else 40
        priority += (5 - confidence) * 8 if confidence else 10

        see = {}
        if pct is not None:
            cie = pct / 100 * 50
            see = {label: see_needed(cie, total) for label, total in GRADE_TARGETS}
        rows.append({
            "subject_code": code, "subject_name": subject["subject_name"],
            "ia_obtained": got, "ia_maximum": top, "ia_percent": pct,
            "ia_count": len(marks), "level": level,
            "confidence": confidence, "opinion": rating.get("opinion"),
            "notes": notes, "priority": round(priority, 1), "see_needed": see,
        })
    rows.sort(key=lambda r: -r["priority"])
    return rows


def suggest_subjects(profile, semester, snapshot):
    """Ask Gemini for the likely subjects of a semester. NEVER saved automatically."""
    examples = sorted({s["subject_code"] for s in snapshot["subjects"]})[:15]
    prompt = f"""A VTU engineering student needs the likely subject list for one semester.

STUDENT (JSON):
{json.dumps({
    "university": (profile or {}).get("university") or "VTU",
    "department": (profile or {}).get("department"),
    "admission_year": (profile or {}).get("admission_year"),
    "semester": semester,
    "subject_codes_from_earlier_semesters_to_identify_the_scheme": examples,
}, default=str)}

Return ONLY JSON: {{"subjects": [{{"subject_code": "BCS501", "subject_name": "Software Engineering",
"credits": 3}}]}}
Rules: use real VTU subject codes and names for that scheme and department only if you are
reasonably sure; if you are unsure about a subject, leave it out. credits may be null.
At most 12 subjects. Do not invent codes."""
    answer = academic_agents.run_agent(
        academic_agents.ACADEMIC_MENTOR, prompt, "Valid JSON with a subjects list.")
    data = llm_service.extract_json(answer)
    items = data.get("subjects") if isinstance(data, dict) else data
    result, seen = [], set()
    for item in items or []:
        if not isinstance(item, dict):
            continue
        code = re.sub(r"\s+", "", str(item.get("subject_code") or "")).upper()
        name = str(item.get("subject_name") or "").strip()
        if not re.fullmatch(r"[A-Z0-9]{3,12}", code) or not name or code in seen:
            continue
        seen.add(code)
        credits = to_float(item.get("credits"))
        result.append({"subject_code": code, "subject_name": name[:100],
                       "credits": credits if credits and 0 < credits <= 30 else None})
    return result[:12]


def generate_current_semester_insights(profile, snapshot, rows, semester):
    if not rows:
        raise ValueError("Add this semester's subjects first.")
    data = {
        "semester": semester,
        "past_cgpa": snapshot["cgpa"], "cgpa_method": snapshot["cgpa_method"],
        "past_sgpa_trend": sgpa_trend(snapshot["sgpa_table"])["direction"],
        "past_backlogs": [s["subject_code"] for s in snapshot["subjects"]
                          if s["status"] == calc.BACKLOG],
        "subjects": [{k: r[k] for k in ("subject_code", "subject_name", "ia_percent",
                                        "ia_count", "level", "confidence", "opinion")}
                     for r in rows],
    }
    task = f"""Write a personalised analysis of this student's CURRENT semester.

DATA (JSON): {json.dumps(data, default=str, indent=1)}

Sections: 1) Overall picture 2) Subjects needing attention first (use ia_percent and
confidence; "ia_percent" null means no IA marks entered) 3) Subjects going well
4) A realistic plan for the next 2 weeks 5) Three tips based on their own opinions.
Max 350 words. Mention only subjects in the data. Do not predict exact final marks."""
    return academic_agents.run_agent(
        academic_agents.PERFORMANCE_ANALYST, task,
        "A clear, encouraging, practical analysis in simple English.")
