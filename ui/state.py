"""Session state helpers (what the app remembers while a student is logged in)."""

import streamlit as st

import config
from services import profile_service, settings_service

DEFAULTS = {
    "logged_in": False,
    "user_id": None,        # Supabase Auth user id  (student_profiles.user_id)
    "user_email": None,
    "student_id": None,     # student_profiles.id    (used by all other tables)
    "profile": None,
    "history_id": None,
    "nav": "home",          # home | academic:<Page> | internship | settings
    "auth_page": "Login",
    "theme": "Light",
}

ACADEMIC_PAGES = [
    "Academic Dashboard", "Performance Agent", "Attendance Agent",
    "Assessment Agent", "Academic AI Mentor", "Study Planner",
]


def init_state():
    for key, value in DEFAULTS.items():
        st.session_state.setdefault(key, value)


def set_logged_in(user, profile, history_id=None):
    st.session_state.logged_in = True
    st.session_state.user_id = str(user.id)
    st.session_state.user_email = getattr(user, "email", None)
    st.session_state.profile = profile
    st.session_state.student_id = str(profile["id"])
    st.session_state.history_id = history_id
    st.session_state.nav = "home"
    load_theme()


def load_theme():
    """Read the saved theme from user_settings (default Light)."""
    theme = "Light"
    try:
        row = settings_service.get_user_settings(st.session_state.student_id)
        if row and row.get("theme") in settings_service.THEMES:
            theme = row["theme"]
    except Exception:  # noqa: BLE001 - theme is cosmetic
        pass
    st.session_state.theme = theme


def refresh_profile():
    """Reload the profile from Supabase (after edits)."""
    profile = profile_service.get_profile_by_user_id(st.session_state.user_id)
    if profile:
        st.session_state.profile = profile
        st.session_state.student_id = str(profile["id"])
    return st.session_state.profile


def clear_session():
    keep = {"auth_page"}
    for key in list(st.session_state.keys()):
        if key not in keep:
            del st.session_state[key]
    init_state()
    st.session_state.auth_page = "Login"


def ids():
    """(user_id, student_id, profile) of the logged-in student."""
    return (st.session_state.user_id, st.session_state.student_id,
            st.session_state.profile or {})


def navigate(target):
    st.session_state.nav = target
    st.rerun()


def is_academic_ready():
    profile = st.session_state.get("profile") or {}
    return bool(profile.get("profile_completed"))


def logout():
    from services import auth_service
    auth_service.logout_user(st.session_state.get("history_id"))
    config.reset_supabase_client()
    clear_session()
