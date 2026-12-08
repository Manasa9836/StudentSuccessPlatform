"""Settings: profile, marksheets, preferences, security."""

from datetime import date

import pandas as pd
import streamlit as st

from services import marksheet_storage_service as storage
from services import profile_service, settings_service
from ui import state
from ui.components import handle_errors, page_header
from ui.marksheet_import import marksheet_import_flow, show_last_result
from utils.helpers import parse_datetime


def _profile_tab(student_id, profile):
    with st.form("profile_form"):
        c1, c2 = st.columns(2)
        name = c1.text_input("Full name", value=profile.get("full_name") or "")
        usn = c2.text_input("USN", value=profile.get("usn") or "")
        phone = c1.text_input("Phone number", value=profile.get("phone") or "")
        c2.text_input("Email (cannot be changed here)", value=profile.get("email") or "",
                      disabled=True)
        college = c1.text_input("College", value=profile.get("college_name") or "")
        university = c2.text_input("University", value=profile.get("university") or "")
        department = c1.text_input("Department", value=profile.get("department") or "")
        semester = c2.selectbox("Current semester", list(range(1, 9)),
                                index=int(profile.get("current_semester") or 1) - 1)
        year = date.today().year
        admission = c1.number_input("Admission year", 2000, 2100,
                                    int(profile.get("admission_year") or year - 2))
        graduation = c2.number_input("Graduation year", 2000, 2100,
                                     int(profile.get("graduation_year") or year + 2))
        submitted = st.form_submit_button("Save profile", type="primary")
    if submitted:
        with handle_errors():
            profile_service.update_profile(student_id, {
                "full_name": name, "usn": usn, "phone": phone, "college_name": college,
                "university": university, "department": department,
                "current_semester": semester, "admission_year": admission,
                "graduation_year": graduation})
            state.refresh_profile()
            st.success("Profile updated.")
            st.rerun()


def _marksheets_tab(user_id, student_id, profile):
    show_last_result("settings_ms")
    with handle_errors():
        records = storage.list_marksheets(user_id)
        st.subheader("Uploaded marksheets")
        if not records:
            st.info("No marksheets uploaded yet.")
        for rec in records:
            c1, c2, c3 = st.columns([5, 1.6, 1.4])
            when = parse_datetime(rec.get("created_at"))
            c1.markdown(f"📄 **{rec['source_file_name']}** — semester "
                        f"{rec.get('semester_number') or '?'}, {rec.get('exam_session') or '—'}"
                        f"{' • ' + when.strftime('%d %b %Y') if when else ''}")
            try:
                c2.download_button("Download", storage.download_marksheet(rec),
                                   file_name=rec["source_file_name"],
                                   key=f"dl_{rec['id']}")
            except Exception as error:  # noqa: BLE001
                c2.caption("unavailable")
                st.caption(str(error))
            if c3.button("Delete", key=f"delms_{rec['id']}"):
                st.session_state["confirm_delete_ms"] = rec["id"]
        pending = st.session_state.get("confirm_delete_ms")
        if pending:
            st.warning("Delete this file? Your saved marks and attempts are kept; "
                       "only the stored file is removed.")
            y, n = st.columns(2)
            if y.button("Yes, delete the file", type="primary"):
                storage.delete_marksheet(user_id, pending)
                st.session_state.pop("confirm_delete_ms", None)
                st.rerun()
            if n.button("Cancel"):
                st.session_state.pop("confirm_delete_ms", None)
                st.rerun()
    st.divider()
    st.subheader("Upload additional marksheets")
    marksheet_import_flow("settings_ms", user_id, student_id, profile)


def _preferences_tab(student_id):
    with handle_errors():
        current = settings_service.get_or_create_settings(student_id)
    current = current if isinstance(current, dict) else {}
    with st.form("prefs_form"):
        theme = st.radio("Theme", settings_service.THEMES, horizontal=True,
                         index=settings_service.THEMES.index(current.get("theme"))
                         if current.get("theme") in settings_service.THEMES else 0)
        st.markdown("**Notification preferences**")
        email_n = st.checkbox("Email notifications", value=bool(current.get("email_notifications", True)))
        assess = st.checkbox("Assessment reminders", value=bool(current.get("assessment_reminders", True)))
        attend = st.checkbox("Attendance notifications", value=bool(current.get("attendance_notifications", True)))
        intern = st.checkbox("Internship notifications", value=bool(current.get("internship_notifications", True)))
        daily = st.checkbox("Daily reminder", value=bool(current.get("daily_reminder_enabled", False)))
        when = st.time_input("Daily reminder time",
                             value=settings_service.reminder_time_as_time(current))
        submitted = st.form_submit_button("Save preferences", type="primary")
    st.caption("These choices are saved in your account. ELEVORA currently shows "
               "reminders inside the app only; it does not send emails or push "
               "notifications, so the email and daily-time options are stored for "
               "when a notification service is added.")
    if submitted:
        with handle_errors():
            settings_service.save_settings(student_id, {
                "theme": theme, "email_notifications": email_n,
                "assessment_reminders": assess, "attendance_notifications": attend,
                "internship_notifications": intern, "daily_reminder_enabled": daily,
                "daily_reminder_time": when})
            st.session_state.theme = theme
            st.success("Preferences saved.")
            st.rerun()


def _security_tab(user_id):
    with handle_errors():
        history = settings_service.get_login_history(user_id)
        if not history:
            st.info("No login history is available yet.")
        else:
            st.dataframe(pd.DataFrame([{
                "Login": (parse_datetime(h.get("login_time")) or "").strftime("%d %b %Y %I:%M %p")
                if h.get("login_time") else "",
                "Logout": parse_datetime(h["logout_time"]).strftime("%d %b %Y %I:%M %p")
                if h.get("logout_time") else "—",
                "Method": h.get("login_method"), "Device": h.get("device_info"),
            } for h in history]), use_container_width=True, hide_index=True)
    if st.button("Logout", type="primary"):
        state.logout()
        st.rerun()


def settings_page():
    user_id, student_id, profile = state.ids()
    page_header("⚙️ Settings")
    tabs = st.tabs(["Profile", "Marksheets", "Preferences", "Security"])
    with tabs[0]:
        _profile_tab(student_id, profile)
    with tabs[1]:
        _marksheets_tab(user_id, student_id, profile)
    with tabs[2]:
        _preferences_tab(student_id)
    with tabs[3]:
        _security_tab(user_id)
