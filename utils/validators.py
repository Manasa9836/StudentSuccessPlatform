"""Small input checks used by forms and services."""

import re

EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")

# VTU USN, e.g. 1AB21IS001  (digit, 2 letters, 2 digits, 2-3 letters, 3 digits)
USN_RE = re.compile(r"^[1-4][A-Z]{2}\d{2}[A-Z]{2,3}\d{3}$")

SUBJECT_CODE_RE = re.compile(r"^[A-Z0-9]{3,12}$")


def validate_email(email):
    email = (email or "").strip()
    if not EMAIL_RE.match(email):
        raise ValueError("Please enter a valid email address.")
    return email.lower()


def validate_password(password):
    """Return the password, or raise ValueError with a plain-English reason."""
    password = password or ""
    problems = []
    if len(password) < 8:
        problems.append("at least 8 characters")
    if not re.search(r"[a-z]", password):
        problems.append("a lowercase letter")
    if not re.search(r"[A-Z]", password):
        problems.append("an uppercase letter")
    if not re.search(r"\d", password):
        problems.append("a number")
    if problems:
        raise ValueError("Password must contain " + ", ".join(problems) + ".")
    return password


def normalize_usn(usn):
    return (usn or "").strip().upper().replace(" ", "")


def validate_usn(usn, required=True):
    usn = normalize_usn(usn)
    if not usn:
        if required:
            raise ValueError("USN is required.")
        return ""
    if not USN_RE.match(usn):
        raise ValueError(
            "USN looks incorrect. A VTU USN looks like 1AB21IS001."
        )
    return usn


def normalize_subject_code(code):
    return re.sub(r"\s+", "", (code or "").strip().upper())


def validate_subject_code(code):
    code = normalize_subject_code(code)
    if not SUBJECT_CODE_RE.match(code):
        raise ValueError(
            "Subject code should be 3-12 letters/digits, for example BCS501."
        )
    return code


def validate_phone(phone, required=False):
    phone = re.sub(r"[\s\-]", "", phone or "")
    if not phone:
        if required:
            raise ValueError("Phone number is required.")
        return ""
    if phone.startswith("+91"):
        phone = phone[3:]
    elif phone.startswith("0") and len(phone) == 11:
        phone = phone[1:]
    if not re.fullmatch(r"[6-9]\d{9}", phone):
        raise ValueError("Enter a valid 10-digit Indian mobile number.")
    return phone


def validate_year(value, label="Year", low=2000, high=2100):
    if value in (None, ""):
        return None
    try:
        year = int(value)
    except (TypeError, ValueError):
        raise ValueError(f"{label} must be a number.")
    if not low <= year <= high:
        raise ValueError(f"{label} must be between {low} and {high}.")
    return year


def validate_semester(value):
    try:
        semester = int(value)
    except (TypeError, ValueError):
        raise ValueError("Semester must be a number between 1 and 8.")
    if not 1 <= semester <= 8:
        raise ValueError("Semester must be between 1 and 8.")
    return semester


def validate_url(url, label="URL", required=False):
    url = (url or "").strip()
    if not url:
        if required:
            raise ValueError(f"{label} is required.")
        return ""
    if not re.match(r"^https?://[^\s]+\.[^\s]+$", url, re.IGNORECASE):
        raise ValueError(f"{label} must start with http:// or https://")
    return url
