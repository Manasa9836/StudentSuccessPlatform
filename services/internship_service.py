"""
Internship Agent data - kept completely separate from academic data.

Tables:
  internship_profiles       (one row per student, linked by student_id)
  internship_opportunities  (opportunities the student adds manually;
                             needs the created_by column from the migration)
  internship_applications   (the student's own application tracker)

ELEVORA does NOT fetch or scrape live internship listings. Everything shown
here was typed in by the student.
"""

import config
from services import marksheet_storage_service as storage
from services.db import DatabaseError, fetch, fetch_one, table, write, write_one
from utils.helpers import clean_list, clean_text, to_float
from utils.validators import validate_url

APPLICATION_STATUSES = ["Interested", "Applied", "Assessment",
                        "Interview", "Selected", "Rejected"]
WORK_MODES = ["On-site", "Remote", "Hybrid"]
INTERNSHIP_TYPES = ["Internship", "Summer internship", "Research internship",
                    "Internship + PPO"]


# --------------------------------------------------
# PROFILE
# --------------------------------------------------

def get_profile(student_id):
    return fetch_one(
        table("internship_profiles").select("*").eq("student_id", str(student_id)),
        "load your internship profile")


def save_profile(student_id, skills, interests, preferred_roles,
                 preferred_locations, work_mode, graduation_year,
                 portfolio_url, linkedin_url, github_url):
    """skills/interests/... are comma-separated text or lists."""
    as_list = lambda v: v if isinstance(v, list) else clean_list(v)  # noqa: E731
    if work_mode and work_mode not in WORK_MODES:
        raise ValueError("Choose a valid work mode.")
    payload = {
        "skills": as_list(skills),
        "interests": as_list(interests),
        "preferred_roles": as_list(preferred_roles),
        "preferred_locations": as_list(preferred_locations),
        "work_mode": work_mode or None,
        "graduation_year": int(graduation_year) if graduation_year else None,
        "portfolio_url": validate_url(portfolio_url, "Portfolio URL") or None,
        "linkedin_url": validate_url(linkedin_url, "LinkedIn URL") or None,
        "github_url": validate_url(github_url, "GitHub URL") or None,
    }
    existing = get_profile(student_id)
    if existing:
        return write_one(
            table("internship_profiles").update(payload).eq("id", existing["id"]),
            "save your internship profile")
    payload["student_id"] = str(student_id)
    return write_one(table("internship_profiles").insert(payload),
                     "save your internship profile")


def upload_resume(user_id, student_id, file_name, file_bytes):
    """Upload a resume (PDF/DOCX) and store its storage PATH in resume_url."""
    path = storage.upload_file(config.RESUME_BUCKET, user_id, file_name,
                               file_bytes, prefix="resume_",
                               allowed=storage.RESUME_EXTENSIONS)
    profile = get_profile(student_id)
    old_path = (profile or {}).get("resume_url")
    if profile:
        write_one(table("internship_profiles").update({"resume_url": path})
                  .eq("id", profile["id"]), "save the resume link")
    else:
        write_one(table("internship_profiles").insert(
            {"student_id": str(student_id), "resume_url": path}),
            "save the resume link")
    if old_path and not old_path.startswith("http"):
        try:
            storage.remove_file(config.RESUME_BUCKET, old_path)
        except DatabaseError:
            pass
    return path


def download_resume(path):
    return storage.download_file(config.RESUME_BUCKET, path)


def delete_resume(student_id):
    profile = get_profile(student_id)
    if not profile or not profile.get("resume_url"):
        raise DatabaseError("No resume is saved.")
    path = profile["resume_url"]
    if not path.startswith("http"):
        storage.remove_file(config.RESUME_BUCKET, path)
    write_one(table("internship_profiles").update({"resume_url": None})
              .eq("id", profile["id"]), "remove the resume link")


# --------------------------------------------------
# OPPORTUNITIES  (manual entries)
# --------------------------------------------------

def _opportunity_payload(title, company, description, location, work_mode,
                         internship_type, skills_required, stipend_min,
                         stipend_max, application_url, deadline):
    title, company = (title or "").strip(), (company or "").strip()
    if not title or not company:
        raise ValueError("Title and company are required.")
    smin, smax = to_float(stipend_min), to_float(stipend_max)
    if (smin is not None and smin < 0) or (smax is not None and smax < 0):
        raise ValueError("Stipend cannot be negative.")
    if smin is not None and smax is not None and smax < smin:
        raise ValueError("Maximum stipend cannot be below the minimum stipend.")
    if work_mode and work_mode not in WORK_MODES:
        raise ValueError("Choose a valid work mode.")
    return {
        "title": title, "company": company,
        "description": clean_text(description),
        "location": clean_text(location),
        "work_mode": work_mode or None,
        "internship_type": clean_text(internship_type),
        "skills_required": (skills_required if isinstance(skills_required, list)
                            else clean_list(skills_required)),
        "stipend_min": smin, "stipend_max": smax,
        "application_url": validate_url(application_url, "Application URL") or None,
        "deadline": str(deadline) if deadline else None,
    }


def list_opportunities():
    """Visible opportunities (RLS: active ones that are yours or shared)."""
    return fetch(table("internship_opportunities").select("*")
                 .order("created_at", desc=True), "load opportunities")


def create_opportunity(user_id, **fields):
    payload = _opportunity_payload(**fields)
    payload.update({"source": "manual", "is_active": True,
                    "created_by": str(user_id)})
    return write_one(table("internship_opportunities").insert(payload),
                     "save the opportunity (did you run the SQL migration?)")


def update_opportunity(user_id, opportunity_id, **fields):
    payload = _opportunity_payload(**fields)
    return write_one(
        table("internship_opportunities").update(payload)
        .eq("id", str(opportunity_id)).eq("created_by", str(user_id)),
        "update the opportunity")


def delete_opportunity(user_id, opportunity_id):
    return write(table("internship_opportunities").delete()
                 .eq("id", str(opportunity_id)).eq("created_by", str(user_id)),
                 "delete the opportunity")


# --------------------------------------------------
# APPLICATIONS (tracker)
# --------------------------------------------------

def list_applications(student_id):
    return fetch(
        table("internship_applications").select("*")
        .eq("student_id", str(student_id)).order("updated_at", desc=True),
        "load applications")


def _validate_status(status):
    if status not in APPLICATION_STATUSES:
        raise ValueError("Choose a valid application status.")


def add_application(student_id, title, company, status="Interested",
                    application_url=None, applied_date=None, notes=None,
                    opportunity_id=None):
    title, company = (title or "").strip(), (company or "").strip()
    if not title or not company:
        raise ValueError("Role title and company are required.")
    _validate_status(status)
    if opportunity_id:
        dup = fetch_one(
            table("internship_applications").select("id")
            .eq("student_id", str(student_id))
            .eq("opportunity_id", str(opportunity_id)),
            "check for duplicates")
        if dup:
            raise ValueError("You have already saved this opportunity.")
    return write_one(table("internship_applications").insert({
        "student_id": str(student_id), "opportunity_id": opportunity_id,
        "title": title, "company": company,
        "application_url": validate_url(application_url, "Application URL") or None,
        "status": status,
        "applied_date": str(applied_date) if applied_date else None,
        "notes": clean_text(notes),
    }), "save the application")


def save_opportunity_as_interest(student_id, opportunity):
    return add_application(
        student_id, opportunity["title"], opportunity["company"], "Interested",
        opportunity.get("application_url"), None, None, opportunity["id"])


def update_application(student_id, application_id, status, notes=None,
                       applied_date=None, application_url=None):
    _validate_status(status)
    changes = {"status": status, "notes": clean_text(notes),
               "applied_date": str(applied_date) if applied_date else None}
    if application_url is not None:
        changes["application_url"] = validate_url(application_url, "Application URL") or None
    return write_one(
        table("internship_applications").update(changes)
        .eq("id", str(application_id)).eq("student_id", str(student_id)),
        "update the application")


def delete_application(student_id, application_id):
    return write(table("internship_applications").delete()
                 .eq("id", str(application_id)).eq("student_id", str(student_id)),
                 "delete the application")
