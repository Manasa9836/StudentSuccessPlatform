"""Assessment Agent: assignments, internal exams, labs, projects and deadlines."""

from datetime import time

import pandas as pd
import streamlit as st

from agents import assessment_agent
from services import assessment_service as svc
from ui import state
from ui.components import handle_errors, note, page_header
from utils.helpers import parse_datetime, today_local

STATUS_ICON = {"Overdue": "🔴", "Pending": "🟡", "In Progress": "🔵", "Completed": "🟢"}


def _reminder_picker(key, default=None):
    labels = {svc.REMINDER_OPTIONS[d]: d for d in svc.REMINDER_OPTIONS}
    chosen = st.multiselect(
        "Reminder settings", list(labels),
        default=[svc.REMINDER_OPTIONS[d] for d in (default or []) if d in svc.REMINDER_OPTIONS],
        key=key,
        help="These are saved with the assessment. In-app notifications are "
             "created for them when you open ELEVORA.")
    return [labels[c] for c in chosen]


def _form(prefix, existing=None):
    """Draw the assessment fields. Returns a dict of values."""
    existing = existing or {}
    deadline = parse_datetime(existing.get("deadline"))
    c1, c2 = st.columns(2)
    title = c1.text_input("Title", value=existing.get("title", ""), key=f"{prefix}_title")
    code = c2.text_input("Subject code", value=existing.get("subject_code") or "",
                         key=f"{prefix}_code", placeholder="e.g. BCS501")
    c3, c4 = st.columns(2)
    atype = c3.selectbox(
        "Type", svc.ASSESSMENT_TYPES,
        index=svc.ASSESSMENT_TYPES.index(existing["assessment_type"])
        if existing.get("assessment_type") in svc.ASSESSMENT_TYPES else 0,
        key=f"{prefix}_type")
    priority = c4.selectbox(
        "Priority", svc.PRIORITIES,
        index=svc.PRIORITIES.index(existing["priority"])
        if existing.get("priority") in svc.PRIORITIES else 1, key=f"{prefix}_prio")
    c5, c6, c7 = st.columns(3)
    due_date = c5.date_input("Due date", value=deadline.date() if deadline else today_local(),
                             key=f"{prefix}_date")
    due_time = c6.time_input(
        "Due time",
        value=deadline.time().replace(tzinfo=None) if deadline else time(23, 59),
        key=f"{prefix}_time")
    status = c7.selectbox(
        "Status", svc.STATUSES,
        index=svc.STATUSES.index(existing["status"])
        if existing.get("status") in svc.STATUSES else 0, key=f"{prefix}_status")
    description = st.text_area("Description", value=existing.get("description") or "",
                               key=f"{prefix}_desc")
    reminders = _reminder_picker(f"{prefix}_rem", existing.get("reminder_days"))
    return dict(title=title, subject_code=code, assessment_type=atype,
                description=description, due_date=due_date, due_time=due_time,
                priority=priority, status=status, reminder_days=reminders)


def _overview(summary):
    counts = summary["counts"]
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Total", counts["total"])
    c2.metric("Overdue", counts["overdue"])
    c3.metric("Due within 7 days", counts["due_soon"])
    c4.metric("Upcoming", counts["upcoming"])
    c5.metric("Completed", counts["completed"])

    focus = assessment_agent.focus_list(summary)
    if focus:
        st.subheader("Focus now")
        for item in focus:
            left = item["days_left"]
            when = "overdue" if item["effective_status"] == "Overdue" else (
                "due today" if left == 0 else f"{left} day(s) left")
            st.markdown(f"{STATUS_ICON[item['effective_status']]} **{item['title']}** "
                        f"({item.get('subject_code') or 'General'}) — {when}, "
                        f"priority {item.get('priority') or 'Medium'}")
    elif counts["total"]:
        st.success("Nothing overdue or due this week. 🎉")

    everything = (summary["overdue"] + summary["due_soon"] + summary["upcoming"]
                  + summary["completed"])
    if everything:
        st.subheader("All assessments")
        st.dataframe(pd.DataFrame([{
            "Title": a["title"], "Subject": a.get("subject_code"),
            "Type": a.get("assessment_type"), "Priority": a.get("priority"),
            "Due": parse_datetime(a["deadline"]).strftime("%d %b %Y %I:%M %p"),
            "Status": f"{STATUS_ICON[a['effective_status']]} {a['effective_status']}",
            "Reminders": ", ".join(svc.REMINDER_OPTIONS[d] for d in (a.get("reminder_days") or [])
                                   if d in svc.REMINDER_OPTIONS) or "none",
        } for a in everything]), use_container_width=True, hide_index=True)
    else:
        st.info("No assessments yet. Add one in the next tab.")


def _manage(student_id, assessments):
    if not assessments:
        st.info("Nothing to manage yet.")
        return
    labels = {f"{a['title']} • {parse_datetime(a['deadline']).strftime('%d %b %Y')}": a
              for a in assessments}
    chosen = st.selectbox("Choose an assessment", list(labels), key="manage_pick")
    record = labels[chosen]
    with st.form(f"edit_{record['id']}"):
        values = _form(f"edit_{record['id']}", record)
        submitted = st.form_submit_button("Save changes", type="primary")
    if submitted:
        with handle_errors():
            svc.update_assessment(student_id, record["id"], **values)
            st.success("Updated.")
            st.rerun()
    c1, c2 = st.columns(2)
    if record.get("status") != "Completed" and c1.button("✅ Mark as completed"):
        with handle_errors():
            svc.set_status(student_id, record["id"], "Completed")
            st.rerun()
    sure = c2.checkbox("Confirm delete", key=f"del_ok_{record['id']}")
    if c2.button("🗑️ Delete", disabled=not sure):
        with handle_errors():
            svc.delete_assessment(student_id, record["id"])
            st.rerun()


def assessment_page():
    user_id, student_id, profile = state.ids()
    page_header("📝 Assessment Agent",
                "Assignments, internals, labs, projects, records and other deadlines.")
    note("Reminders: the days you pick are saved here. ELEVORA shows them as in-app "
         "notifications when you open the app. It does not send emails or phone alerts.")
    with handle_errors():
        assessments = svc.list_assessments(student_id)
        summary = assessment_agent.summarize(assessments)
        tab1, tab2, tab3 = st.tabs(["Overview", "Add assessment", "Edit / delete"])
        with tab1:
            _overview(summary)
        with tab2:
            with st.form("add_assessment", clear_on_submit=False):
                values = _form("add")
                submitted = st.form_submit_button("Add assessment", type="primary")
            if submitted:
                with handle_errors():
                    svc.create_assessment(student_id, **values)
                    st.session_state["reminders_synced"] = False
                    st.success("Assessment saved.")
                    st.rerun()
        with tab3:
            _manage(student_id, assessments)
