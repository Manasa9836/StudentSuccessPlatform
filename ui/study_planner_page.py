"""Study Planner: manual tasks, AI-generated plans and weekly progress."""

from datetime import time, timedelta

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from agents import performance_agent, study_planner_agent
from services import academic_service, assessment_service
from services import study_planner_service as svc
from ui import state
from ui.academic_dashboard import _layout
from ui.components import ai_warning_if_missing, handle_errors, page_header
from utils.helpers import today_local


def _weekly_tab(student_id):
    today = today_local()
    offset = st.number_input("Week offset (0 = this week, -1 = last week)", -8, 8, 0)
    start, end = svc.week_bounds(today + timedelta(weeks=int(offset)))
    plans = svc.list_plans(student_id, start, end)
    st.caption(f"Week of {start:%d %b} – {end:%d %b %Y}")
    rows = svc.weekly_progress(plans, start)
    total = sum(r["tasks"] for r in rows)
    done = sum(r["tasks_done"] for r in rows)
    c1, c2, c3 = st.columns(3)
    c1.metric("Tasks this week", total)
    c2.metric("Completed", done)
    c3.metric("Pending", total - done)
    if total:
        st.progress(done / total, text=f"{done / total * 100:.0f}% complete")
        fig = go.Figure()
        fig.add_bar(x=[r["day"] for r in rows], y=[r["planned_min"] for r in rows],
                    name="Planned (min)", marker_color="#94A3B8")
        fig.add_bar(x=[r["day"] for r in rows], y=[r["completed_min"] for r in rows],
                    name="Completed (min)", marker_color="#10B981")
        fig.update_layout(barmode="group")
        st.plotly_chart(_layout(fig, "Study minutes per day", 320), use_container_width=True)
    else:
        st.info("No study tasks in this week.")


def _tasks_tab(student_id, subjects):
    st.subheader("Add a study task")
    with st.form("add_plan", clear_on_submit=True):
        c1, c2 = st.columns(2)
        title = c1.text_input("Task", placeholder="e.g. Revise Module 3")
        code = c2.selectbox("Subject", [""] + [s["subject_code"] for s in subjects])
        c3, c4, c5, c6 = st.columns(4)
        day = c3.date_input("Date", value=today_local())
        start = c4.time_input("Start", value=time(18, 0))
        end = c5.time_input("End", value=time(19, 0))
        priority = c6.selectbox("Priority", svc.PRIORITIES, index=1)
        desc = st.text_input("Notes (optional)")
        submitted = st.form_submit_button("Add task", type="primary")
    if submitted:
        with handle_errors():
            svc.add_plan(student_id, title, code, desc, day, start, end, priority)
            st.success("Task added.")
            st.rerun()

    st.subheader("Upcoming and recent tasks")
    plans = svc.list_plans(student_id, today_local() - timedelta(days=7), None)
    if not plans:
        st.info("No tasks yet.")
        return
    for plan in plans:
        done = plan.get("status") == "Completed"
        minutes = svc.duration_minutes(plan.get("start_time"), plan.get("end_time"))
        c1, c2, c3 = st.columns([6, 1.5, 1.2])
        label = (f"{'✅' if done else '⏳'} **{plan['title']}** "
                 f"({plan.get('subject_code') or 'General'}) — {plan['study_date']} "
                 f"{str(plan.get('start_time'))[:5]}–{str(plan.get('end_time'))[:5]} "
                 f"({minutes} min, {plan.get('priority')})")
        c1.markdown(f"~~{label}~~" if done else label)
        if c2.button("Undo" if done else "Complete", key=f"st_{plan['id']}"):
            with handle_errors():
                svc.set_status(student_id, plan["id"], "Pending" if done else "Completed")
                st.rerun()
        if c3.button("Delete", key=f"del_{plan['id']}"):
            with handle_errors():
                svc.delete_plan(student_id, plan["id"])
                st.rerun()


def _ai_tab(student_id, profile, subjects):
    if ai_warning_if_missing():
        return
    with handle_errors():
        snapshot = academic_service.get_academic_snapshot(student_id)
        weak = performance_agent.analyze(snapshot)["weak"]
        assessments = [a for a in assessment_service.list_assessments(student_id)
                       if a.get("status") != "Completed"]
    st.write("Gemini builds a plan from your weak subjects and upcoming deadlines. "
             "You can review it before saving.")
    if weak:
        st.caption("Weak subjects found: " + ", ".join(w["subject_code"] for w in weak))
    c1, c2, c3, c4 = st.columns(4)
    hours = c1.number_input("Hours per day", 1.0, 12.0, 3.0, 0.5)
    days = c2.number_input("Days", 1, study_planner_agent.MAX_DAYS, 7)
    first = c3.date_input("Start date", value=today_local(), key="ai_start")
    earliest = c4.time_input("Earliest start", value=time(17, 0), key="ai_earliest")
    note_text = st.text_input("Anything to focus on? (optional)")
    if not subjects:
        st.warning("Add this semester's subjects in the Attendance Agent first.")
        return
    if st.button("Generate study plan", type="primary"):
        with handle_errors():
            with st.spinner("The Study Planner agent is working..."):
                tasks, dropped = study_planner_agent.generate_plan(
                    profile, weak, subjects, assessments, hours, first, days,
                    earliest, note_text)
            st.session_state["ai_plan"] = (tasks, dropped)
    plan = st.session_state.get("ai_plan")
    if plan:
        tasks, dropped = plan
        if dropped:
            st.caption(f"{dropped} invalid AI task(s) were removed automatically.")
        st.dataframe(pd.DataFrame([{
            "Date": t["study_date"], "Start": t["start_time"].strftime("%H:%M"),
            "End": t["end_time"].strftime("%H:%M"), "Subject": t["subject_code"],
            "Task": t["title"], "Priority": t["priority"]} for t in tasks]),
            use_container_width=True, hide_index=True)
        if st.button("Save this plan to my planner"):
            with handle_errors():
                svc.add_many(student_id, tasks)
                st.session_state.pop("ai_plan", None)
                st.success("Plan saved.")
                st.rerun()


def study_planner_page():
    user_id, student_id, profile = state.ids()
    page_header("🗂️ Study Planner", "Plan, track and review your study time.")
    with handle_errors():
        subjects = academic_service.get_subjects(
            student_id, int(profile.get("current_semester") or 1))
        t1, t2, t3 = st.tabs(["Tasks", "Weekly progress", "AI study plan"])
        with t1:
            _tasks_tab(student_id, subjects)
        with t2:
            _weekly_tab(student_id)
        with t3:
            _ai_tab(student_id, profile, subjects)
