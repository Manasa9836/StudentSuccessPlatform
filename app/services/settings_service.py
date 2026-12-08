"""User settings (table: user_settings) and login history (table: login_history)."""

from datetime import time

from services.db import fetch, fetch_one, table, write_one
from utils.helpers import parse_time, now_local

DEFAULT_SETTINGS = {
    "theme": "Light",
    "email_notifications": True,
    "assessment_reminders": True,
    "attendance_notifications": True,
    "internship_notifications": True,
    "daily_reminder_enabled": False,
    "daily_reminder_time": "20:00:00",
}

THEMES = ["Light", "Dark"]


def get_user_settings(student_id):
    """Return the saved settings row or None."""
    return fetch_one(
        table("user_settings").select("*").eq("student_id", str(student_id)),
        "load your settings",
    )


def get_or_create_settings(student_id):
    row = get_user_settings(student_id)
    if row:
        return row
    payload = {"student_id": str(student_id), **DEFAULT_SETTINGS}
    return write_one(table("user_settings").insert(payload),
                     "create your default settings")


def save_settings(student_id, values):
    """Save preference values, creating the row if it does not exist."""
    allowed = set(DEFAULT_SETTINGS)
    clean = {k: v for k, v in (values or {}).items() if k in allowed}
    if "theme" in clean and clean["theme"] not in THEMES:
        raise ValueError("Theme must be Light or Dark.")
    if isinstance(clean.get("daily_reminder_time"), time):
        clean["daily_reminder_time"] = clean["daily_reminder_time"].strftime("%H:%M:%S")
    existing = get_user_settings(student_id)
    if existing:
        return write_one(
            table("user_settings").update(clean).eq("id", existing["id"]),
            "save your settings",
        )
    payload = {"student_id": str(student_id), **DEFAULT_SETTINGS, **clean}
    return write_one(table("user_settings").insert(payload), "save your settings")


def reminder_time_as_time(settings):
    return parse_time((settings or {}).get("daily_reminder_time")) or time(20, 0)


# --------------------------------------------------
# LOGIN HISTORY  (best effort: never blocks login/logout)
# --------------------------------------------------

def record_login(user_id, method="password"):
    """Insert a login_history row. Returns its id, or None if unsupported."""
    try:
        row = write_one(
            table("login_history").insert({
                "user_id": str(user_id),
                "login_time": now_local().isoformat(),
                "login_method": method,
                "device_info": "ELEVORA web session",
            }),
            "record login",
        )
        return row.get("id")
    except Exception:  # noqa: BLE001 - history is optional
        return None


def record_logout(history_id):
    if not history_id:
        return False
    try:
        write_one(
            table("login_history")
            .update({"logout_time": now_local().isoformat()})
            .eq("id", str(history_id)),
            "record logout",
        )
        return True
    except Exception:  # noqa: BLE001
        return False


def get_login_history(user_id, limit=20):
    return fetch(
        table("login_history").select("*").eq("user_id", str(user_id))
        .order("login_time", desc=True).limit(limit),
        "load login history",
    )
