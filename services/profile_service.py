"""
Student profile operations (table: student_profiles).

REMEMBER the two different identifiers:
    student_profiles.user_id  -> the Supabase Auth user (auth.uid()).
    student_profiles.id       -> the student's profile id. EVERY other table
                                 (attendance, assessments, ...) links to THIS.
"""

from services.db import fetch_one, table, write_one, DatabaseError
from utils.helpers import clean_text
from utils import validators

EDITABLE_FIELDS = {
    "full_name", "phone", "college_name", "university", "department",
    "usn", "admission_year", "graduation_year", "current_semester",
    "date_of_birth", "profile_completed",
}


def get_profile_by_user_id(user_id):
    if not user_id:
        raise ValueError("User ID is required.")
    return fetch_one(
        table("student_profiles").select("*").eq("user_id", str(user_id)),
        "load your profile",
    )


def get_profile_by_id(student_id):
    if not student_id:
        raise ValueError("Student ID is required.")
    return fetch_one(
        table("student_profiles").select("*").eq("id", str(student_id)),
        "load your profile",
    )


def create_profile(user_id, email, full_name=None):
    """Create the profile row for a new auth user (or return the existing one)."""
    if not user_id:
        raise ValueError("User ID is required.")
    existing = get_profile_by_user_id(user_id)
    if existing:
        return existing
    payload = {
        "user_id": str(user_id),
        "email": (email or "").strip().lower() or None,
        "full_name": clean_text(full_name),
        "current_semester": 1,
        "profile_completed": False,
    }
    try:
        return write_one(table("student_profiles").insert(payload),
                         "create your student profile")
    except DatabaseError:
        # Another browser tab may have created it a moment ago.
        existing = get_profile_by_user_id(user_id)
        if existing:
            return existing
        raise


def ensure_profile(user):
    """Get the profile for an authenticated user, creating it if needed."""
    profile = get_profile_by_user_id(user.id)
    if profile:
        return profile
    metadata = getattr(user, "user_metadata", None) or {}
    name = metadata.get("full_name") or metadata.get("name")
    return create_profile(user.id, getattr(user, "email", None), name)


def clean_profile_updates(updates):
    """Validate and normalise profile fields. Raises ValueError on bad input."""
    clean = {}
    for key, value in (updates or {}).items():
        if key not in EDITABLE_FIELDS:
            continue
        if key == "usn":
            clean[key] = validators.validate_usn(value, required=False) or None
        elif key == "phone":
            clean[key] = validators.validate_phone(value) or None
        elif key == "current_semester":
            clean[key] = validators.validate_semester(value)
        elif key == "admission_year":
            clean[key] = validators.validate_year(value, "Admission year", 2000, 2100)
        elif key == "graduation_year":
            clean[key] = validators.validate_year(value, "Graduation year", 2000, 2100)
        elif key == "profile_completed":
            clean[key] = bool(value)
        elif key == "date_of_birth":
            clean[key] = str(value) if value else None
        else:
            clean[key] = clean_text(value)
    admission = clean.get("admission_year")
    graduation = clean.get("graduation_year")
    if admission and graduation and graduation < admission:
        raise ValueError("Graduation year cannot be before the admission year.")
    return clean


def update_profile(student_id, updates):
    """Update the profile identified by student_profiles.id."""
    if not student_id:
        raise ValueError("Student ID is required.")
    clean = clean_profile_updates(updates)
    if not clean:
        raise ValueError("No valid profile information was provided.")
    return write_one(
        table("student_profiles").update(clean).eq("id", str(student_id)),
        "update your profile",
    )


def mark_onboarding_complete(student_id):
    return update_profile(student_id, {"profile_completed": True})
