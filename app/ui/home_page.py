"""Main dashboard: welcome, profile summary, the two agents, notifications."""

from html import escape

import streamlit as st

from services import notification_service
from ui import state
from ui.auth_pages import TAGLINE
from ui.components import card, handle_errors


def _profile_card(profile):
    fields = [
        ("Name", profile.get("full_name")),
        ("USN", profile.get("usn")),
        ("College", profile.get("college_name")),
        ("Department", profile.get("department")),
        ("Semester", profile.get("current_semester")),
        ("Email", profile.get("email")),
    ]
    rows = "".join(
        f"<div><span style='color:var(--muted)'>{escape(label)}:</span> "
        f"<b>{escape(str(value)) if value not in (None, '') else '—'}</b></div>"
        for label, value in fields)
    st.markdown(f'<div class="elv-card"><h4 style="margin-top:0">Student profile</h4>'
                f'{rows}</div>', unsafe_allow_html=True)


def _notifications(student_id):
    with handle_errors():
        if not st.session_state.get("reminders_synced"):
            notification_service.sync_assessment_reminders(student_id)
            st.session_state["reminders_synced"] = True
        items = notification_service.get_notifications(student_id, limit=8)
        st.subheader("Notifications")
        st.caption("In-app notices only. ELEVORA creates them when you open the "
                   "app; it does not send emails or phone alerts.")
        if not items:
            st.info("No notifications yet.")
            return
        for item in items:
            icon = "⚪" if item.get("is_read") else "🔵"
            st.markdown(f"{icon} **{item['title']}** — {item['message']}")
        if any(not i.get("is_read") for i in items) and st.button("Mark all as read"):
            notification_service.mark_all_read(student_id)
            st.rerun()


def home_page():
    user_id, student_id, profile = state.ids()
    name = profile.get("full_name") or st.session_state.get("user_email") or "Student"

    st.markdown(
        f'<div class="elv-hero"><h1>Welcome, {escape(name)}</h1>'
        f'<p>{escape(TAGLINE)}</p></div>', unsafe_allow_html=True)

    left, right = st.columns([1, 2])
    with left:
        _profile_card(profile)
    with right:
        st.subheader("Choose your workspace")
        col1, col2 = st.columns(2)
        with col1:
            card("Academic Agent",
                 "Marksheets, CGPA, performance, attendance, assessments, "
                 "AI mentor and study planner.", "📚")
            if st.button("Open Academic Agent", key="open_academic",
                         use_container_width=True, type="primary"):
                state.navigate("academic:Academic Dashboard")
        with col2:
            card("Internship Agent",
                 "Your internship profile, resume, opportunities you add, "
                 "and application tracking.", "💼")
            if st.button("Open Internship Agent", key="open_internship",
                         use_container_width=True, type="primary"):
                state.navigate("internship")
        if not state.is_academic_ready():
            st.info("Tip: finish the quick Academic onboarding the first time you "
                    "open the Academic Agent to see your CGPA and charts.")

    st.divider()
    _notifications(student_id)
