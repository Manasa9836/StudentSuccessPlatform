"""
Marksheet reading (VTU grade cards) - PDF text first, Gemini for images/scans.

Nothing here saves anything. It only PROPOSES values; the student always
reviews and corrects them on screen before they are saved.

Three ways of reading, in order:
1. PDF with real text      -> pdfplumber + pattern matching (free, no AI).
2. Image or scanned PDF    -> Google Gemini (needs GEMINI_API_KEY).
3. Anything else           -> empty table the student fills in by hand.
"""

import io
import json
import re

from utils.academic_calc import grade_from_marks, normalize_result
from utils.helpers import to_float

USN_PATTERN = re.compile(r"\b([1-4][A-Z]{2}\d{2}[A-Z]{2,3}\d{3})\b", re.IGNORECASE)

# Subject code, e.g. BCS501, BCSL504, BCS515A, 21CS51, 18CS52, BMATS101
CODE = r"(?:[A-Z]{2,6}\d{2,3}[A-Z]{0,2}|\d{2}[A-Z]{2,4}\d{2,3}[A-Z]{0,2})"
MARK = r"(\d{1,3}(?:\.\d+)?|AB|ABS|NE|NA|--|-)"
RESULT = r"(PASS|FAIL|ABSENT|WITHHELD|PENDING|P|F|A|AB|W|X|NE|NA)"

ROW_RE = re.compile(
    rf"^\s*({CODE})\s+(.+?)\s+{MARK}\s+{MARK}\s+{MARK}\s+{RESULT}\b",
    re.IGNORECASE,
)

IMAGE_TYPES = {
    ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
}


def _mark(value):
    """Mark text -> float, or None if absent / not available."""
    if value is None:
        return None
    text = str(value).strip().upper()
    if text in {"AB", "ABS", "NE", "NA", "--", "-", ""}:
        return None
    return to_float(text)


def empty_result(method="manual"):
    return {
        "student": {"full_name": "", "usn": "", "college": "", "department": ""},
        "semester": None,
        "exam_session": "",
        "sgpa": None,
        "cgpa": None,
        "subjects": [],
        "method": method,
        "warnings": [],
        "raw_text": "",
    }


# --------------------------------------------------
# PDF TEXT
# --------------------------------------------------

def extract_pdf_text(file_bytes):
    import pdfplumber

    pages = []
    with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
        for page in pdf.pages:
            text = page.extract_text() or ""
            if text.strip():
                pages.append(text)
    return "\n".join(pages)


def parse_student_details(text):
    details = {"full_name": "", "usn": "", "college": "", "department": ""}
    match = USN_PATTERN.search(text)
    if match:
        details["usn"] = match.group(1).upper()

    def grab(pattern):
        found = re.search(pattern, text, re.IGNORECASE | re.MULTILINE)
        return found.group(1).strip() if found else ""

    name = grab(r"(?:Student\s*Name|Name\s*of\s*the\s*Student|Name)\s*[:\-]\s*([A-Za-z .]+)")
    details["full_name"] = re.sub(r"\s{2,}.*$", "", name).strip()
    details["college"] = grab(r"(?:College\s*Name|College)\s*[:\-]\s*(.+)")
    details["department"] = grab(r"(?:Branch|Department|Programme)\s*[:\-]\s*(.+)")
    return details


def parse_semester_and_session(text):
    semester = None
    found = re.search(r"\bSem(?:ester)?\s*[:\-]?\s*(\d)\b", text, re.IGNORECASE)
    if found and 1 <= int(found.group(1)) <= 8:
        semester = int(found.group(1))
    session = ""
    found = re.search(
        r"((?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|"
        r"Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)"
        r"[\s/\-]*(?:20\d{2}))",
        text, re.IGNORECASE)
    if found:
        session = re.sub(r"[\s/\-]+", " ", found.group(1)).title()
    return semester, session


def parse_gpa_values(text):
    def grab(label):
        found = re.search(rf"\b{label}\b\s*[:\-=]?\s*(\d{{1,2}}(?:\.\d{{1,3}})?)",
                          text, re.IGNORECASE)
        if found:
            value = to_float(found.group(1))
            if value is not None and 0 <= value <= 10:
                return value
        return None
    return grab("SGPA"), grab("CGPA")


def parse_subject_rows(text):
    """Find subject lines like:  BCS501 Software Engineering 38 45 83 P"""
    rows, seen = [], set()
    for line in text.splitlines():
        match = ROW_RE.match(line.strip())
        if not match:
            continue
        code, name, internal, external, total, result = match.groups()
        code = code.upper()
        if code in seen:
            continue
        seen.add(code)
        rows.append(make_subject_row(
            code=code, name=name, internal=_mark(internal),
            external=_mark(external), total=_mark(total), result=result,
        ))
    return rows


def make_subject_row(code, name, internal, external, total, result,
                     credits=None, maximum=100, grade=None, grade_points=None):
    """One row in the exact shape the review table and database use."""
    status = normalize_result(result)
    if total is None and internal is not None and external is not None:
        total = internal + external
    derived_grade, derived_points = (None, None)
    if status == "Passed" or status == "Failed":
        derived_grade, derived_points = grade_from_marks(total, maximum)
    return {
        "subject_code": str(code).strip().upper(),
        "subject_name": re.sub(r"\s+", " ", str(name or "")).strip(),
        "credits": credits,
        "internal_marks": internal,
        "external_marks": external,
        "total_marks": total,
        "maximum_marks": maximum,
        "result_status": status,
        "grade": grade or derived_grade,
        "grade_points": grade_points if grade_points is not None else derived_points,
    }


def parse_text(text):
    result = empty_result("pdf-text")
    result["raw_text"] = text
    result["student"] = parse_student_details(text)
    result["semester"], result["exam_session"] = parse_semester_and_session(text)
    result["sgpa"], result["cgpa"] = parse_gpa_values(text)
    result["subjects"] = parse_subject_rows(text)
    if not result["subjects"]:
        result["warnings"].append(
            "No subject rows were recognised automatically.")
    return result


# --------------------------------------------------
# GEMINI (images / scanned PDFs)
# --------------------------------------------------

GEMINI_PROMPT = """You are reading a VTU (Visvesvaraya Technological University)
student marksheet / grade card. Extract ONLY what is printed. Never guess.
If a value is not visible, use null.

Return ONLY JSON in exactly this shape:
{
  "student": {"full_name": str|null, "usn": str|null, "college": str|null, "department": str|null},
  "semester": int|null,
  "exam_session": str|null,
  "sgpa": number|null,
  "cgpa": number|null,
  "subjects": [
    {"subject_code": str, "subject_name": str|null, "credits": number|null,
     "internal_marks": number|null, "external_marks": number|null,
     "total_marks": number|null, "maximum_marks": number|null,
     "result": "P"|"F"|"A"|"W"|"X"|"NE"|"PENDING"|null, "grade": str|null}
  ]
}
Rules: absent means result "A" with null marks. Do not turn missing marks into 0."""


def parse_with_gemini(file_bytes, mime_type):
    from services import llm_service

    data = llm_service.generate_json_from_file(GEMINI_PROMPT, file_bytes, mime_type)
    if not isinstance(data, dict):
        raise ValueError("Gemini returned an unexpected answer.")

    result = empty_result("gemini")
    student = data.get("student") or {}
    result["student"] = {
        "full_name": (student.get("full_name") or "").strip(),
        "usn": (student.get("usn") or "").strip().upper(),
        "college": (student.get("college") or "").strip(),
        "department": (student.get("department") or "").strip(),
    }
    sem = data.get("semester")
    result["semester"] = int(sem) if isinstance(sem, (int, float)) and 1 <= int(sem) <= 8 else None
    result["exam_session"] = (data.get("exam_session") or "").strip()
    result["sgpa"] = to_float(data.get("sgpa"))
    result["cgpa"] = to_float(data.get("cgpa"))
    for item in data.get("subjects") or []:
        if not isinstance(item, dict) or not item.get("subject_code"):
            continue
        result["subjects"].append(make_subject_row(
            code=item.get("subject_code"),
            name=item.get("subject_name"),
            internal=to_float(item.get("internal_marks")),
            external=to_float(item.get("external_marks")),
            total=to_float(item.get("total_marks")),
            result=item.get("result"),
            credits=to_float(item.get("credits")),
            maximum=to_float(item.get("maximum_marks"), 100),
            grade=(item.get("grade") or None),
        ))
    if not result["subjects"]:
        result["warnings"].append("Gemini could not find any subject rows.")
    result["warnings"].append(
        "Read by AI - please check every value carefully before saving.")
    return result


# --------------------------------------------------
# MAIN ENTRY
# --------------------------------------------------

def parse_marksheet(file_name, file_bytes, use_ai=True):
    """
    Read one uploaded marksheet. Never raises for 'cannot read' situations:
    it returns an empty result with warnings so the student can type values.
    """
    from config import gemini_is_configured

    extension = ("." + file_name.rsplit(".", 1)[-1].lower()) if "." in file_name else ""
    warnings = []

    if extension == ".pdf":
        text = ""
        try:
            text = extract_pdf_text(file_bytes)
        except Exception as error:  # noqa: BLE001
            warnings.append(f"The PDF text could not be read ({error}).")
        if text.strip():
            result = parse_text(text)
            if result["subjects"]:
                result["warnings"] = warnings + result["warnings"]
                return result
            warnings.extend(result["warnings"])
            base = result
        else:
            warnings.append("This PDF has no readable text (it may be a scan).")
            base = empty_result("manual")

        if use_ai and gemini_is_configured():
            try:
                ai = parse_with_gemini(file_bytes, "application/pdf")
                ai["warnings"] = warnings + ai["warnings"]
                return ai
            except Exception as error:  # noqa: BLE001
                warnings.append(f"Gemini reading failed: {error}")
        elif use_ai:
            warnings.append("Add GEMINI_API_KEY to .env to read scanned files with AI.")
        base["warnings"] = warnings
        return base

    if extension in IMAGE_TYPES:
        result = empty_result("manual")
        if use_ai and gemini_is_configured():
            try:
                ai = parse_with_gemini(file_bytes, IMAGE_TYPES[extension])
                return ai
            except Exception as error:  # noqa: BLE001
                warnings.append(f"Gemini reading failed: {error}")
        else:
            warnings.append(
                "Images are read with Gemini. Add GEMINI_API_KEY to .env, "
                "or type the marks in manually below.")
        result["warnings"] = warnings
        return result

    result = empty_result("manual")
    result["warnings"] = ["Unsupported file type. Upload a PDF, PNG or JPG."]
    return result


def result_to_json(result):
    """A small JSON-safe copy (without the big raw text) for storing."""
    return json.loads(json.dumps(
        {k: v for k, v in result.items() if k != "raw_text"}, default=str))
