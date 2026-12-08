"""Attendance Agent: subjects, mark classes, report and target calculator."""

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from agents import attendance_agent
from services import academic_service, attendance_service as att
from ui import state, styles
from ui.academic_dashboard import _layout
from ui.components import handle_errors, note, page_header
from utils.helpers import today_local

RISK_ICON = {"Critical": "🔴", "Warning": "🟠", "Safe": "🟢", "No data": "⚪"}


def _subjects_tab(student_id, semester, subjects):
    st.subheader(f"Subjects for semester {semester}")
    if subjects:
        st.dataframe(pd.DataFrame([{
            "Code": s["subject_code"], "Subject": s["subject_name"],
            "Credits": s.get("credits"),
            "Total classes planned": s.get("planned_total_classes"),
        } for s in subjects]), use_container_width=True, hide_index=True)
    else:
        st.info("No subjects for this semester yet. Add them below.")

    with st.form("add_subject_form", clear_on_submit=True):
        c1, c2 = st.columns(2)
        code = c1.text_input("Subject code", placeholder="e.g. BCS501")
        name = c2.text_input("Subject name")
        c3, c4 = st.columns(2)
        credits = c3.number_input("Credits (optional)", min_value=0.0, max_value=30.0,
                                  step=1.0, value=0.0)
        planned = c4.number_input("Total classes planned this semester (0 = not set)",
                                  min_value=0, max_value=500, step=1, value=0)
        submitted = st.form_submit_button("Add subject", type="primary")
    if submitted:
        with handle_errors():
            att.add_subject(student_id, semester, code, name,
                            credits or None, planned or None)
            st.success("Subject saved.")
            st.rerun()

    if subjects:
        st.markdown("**Update total classes for a subject**")
        labels = {f"{s['subject_code']} - {s['subject_name']}": s for s in subjects}
        chosen = st.selectbox("Subject", list(labels), key="planned_subject")
        current = labels[chosen].get("planned_total_classes") or 0
        value = st.number_input("Total classes planned", 0, 500, int(current),
                                key=f"planned_value_{labels[chosen]['id']}")
        if st.button("Save total classes"):
            with handle_errors():
                att.set_planned_total(student_id, labels[chosen]["id"], value or None)
                st.success("Saved.")
                st.rerun()


def _mark_tab(student_id, subjects):
    if not subjects:
        st.info("Add your subjects first (Subjects tab).")
        return
    st.subheader("Mark attendance for a day")
    note("Only mark classes that really happened. ELEVORA never creates attendance for you.")
    day = st.date_input("Class date", value=today_local(), max_value=today_local(),
                        key="att_date")
    with st.form("mark_form"):
        choices = {}
        for subject in subjects:
            choices[subject["subject_code"]] = st.radio(
                f"{subject['subject_code']} - {subject['subject_name']}",
                ["No class", "Present", "Absent"], horizontal=True,
                key=f"mark_{subject['subject_code']}")
        extra = st.checkbox("Allow a second class for the same subject on this date",
                            help="Use for labs or double periods.")
        submitted = st.form_submit_button("Save attendance", type="primary")
    if submitted:
        with handle_errors():
            entries = {c: s for c, s in choices.items() if s != "No class"}
            if not entries:
                raise ValueError("Choose Present or Absent for at least one subject.")
            result = att.mark_attendance(student_id, day, entries, allow_extra=extra)
            if result["saved"]:
                st.success(f"Saved {result['saved']} record(s).")
            if result["skipped"]:
                st.warning("Already recorded for this date (skipped): "
                           + ", ".join(result["skipped"]))


def _report_tab(student_id, subjects, records):
    required = st.number_input("Required attendance (%)", 1.0, 100.0, 75.0, 1.0,
                               key="required_att",
                               help="VTU usually needs 75%. Check your college rule.")
    rows, overall = att.summarize(records, subjects)
    advised = attendance_agent.advise(rows, required)

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Overall attendance",
              "N/A" if overall["percentage"] is None else f"{overall['percentage']:.2f}%")
    c2.metric("Classes held", overall["held"])
    c3.metric("Attended", overall["attended"])
    c4.metric("Missed", overall["absent"])

    if not records:
        st.info("No classes recorded yet.")
        return

    st.dataframe(pd.DataFrame([{
        "Code": r["subject_code"], "Subject": r["subject_name"], "Held": r["held"],
        "Attended": r["attended"], "Missed": r["absent"],
        "Attendance %": r["percentage"],
        "Status": f"{RISK_ICON[r['risk']]} {r['risk']}", "Advice": r["advice"],
    } for r in advised]), use_container_width=True, hide_index=True)

    plotted = [r for r in advised if r["percentage"] is not None]
    if plotted:
        fig = go.Figure(go.Bar(
            x=[r["subject_code"] for r in plotted], y=[r["percentage"] for r in plotted],
            text=[f"{r['percentage']:.0f}%" for r in plotted], textposition="outside",
            marker_color=[{"Critical": "#EF4444", "Warning": "#F59E0B",
                           "Safe": "#10B981"}[r["risk"]] for r in plotted]))
        fig.add_hline(y=required, line_dash="dash", line_color=styles.ACCENT,
                      annotation_text=f"Required {required:g}%")
        fig.update_yaxes(range=[0, 110], title="Attendance %")
        st.plotly_chart(_layout(fig, "Subject-wise attendance", 340),
                        use_container_width=True)

    st.subheader("Attendance target calculator")
    options = ["Overall"] + [r["subject_code"] for r in rows]
    pick = st.selectbox("Calculate for", options, key="calc_pick")
    if pick == "Overall":
        attended, held, planned = overall["attended"], overall["held"], None
    else:
        row = next(r for r in rows if r["subject_code"] == pick)
        attended, held, planned = row["attended"], row["held"], row["planned_total"]
    target = st.number_input("Target (%)", 1.0, 100.0, float(required), 1.0, key="calc_target")
    if held == 0:
        st.info("No classes recorded for this selection yet.")
        return
    with handle_errors():
        current = att.attendance_percentage(attended, held)
        st.write(f"Current: **{attended}/{held} = {current:.2f}%**")
        needed = att.classes_needed(attended, held, target)
        if needed == 0:
            st.success(f"You already meet {target:g}%. You can miss up to "
                       f"**{att.classes_can_miss(attended, held, target)}** more "
                       "class(es) and stay at the target.")
        elif needed is None:
            st.error("100% is no longer possible because you have already missed a class.")
        else:
            st.warning(f"Attend the next **{needed}** class(es) in a row to reach "
                       f"{target:g}%.")
            st.caption(f"Formula: ceil(({target:g} × {held} − 100 × {attended}) / "
                       f"(100 − {target:g}))")
        if planned:
            plan = att.plan_with_total(attended, held, target, planned)
            st.info(f"Using your planned total of {planned} classes: {plan['message']}")


def _history_tab(student_id, records):
    if not records:
        st.info("No records yet.")
        return
    codes = sorted({r["subject_code"] for r in records})
    pick = st.selectbox("Filter by subject", ["All"] + codes, key="hist_pick")
    shown = [r for r in records if pick == "All" or r["subject_code"] == pick]
    st.dataframe(pd.DataFrame([{
        "Date": r["class_date"], "Subject": r["subject_code"],
        "Status": r["attendance_status"]} for r in shown]),
        use_container_width=True, hide_index=True)

    labels = {f"{r['class_date']} • {r['subject_code']} • {r['attendance_status']}": r
              for r in shown[:200]}
    chosen = st.selectbox("Correct or delete a record", [""] + list(labels), key="hist_edit")
    if chosen:
        record = labels[chosen]
        new_status = "Absent" if record["attendance_status"] == "Present" else "Present"
        c1, c2 = st.columns(2)
        if c1.button(f"Change to {new_status}"):
            with handle_errors():
                att.update_record(student_id, record["id"], new_status)
                st.rerun()
        if c2.button("Delete this record"):
            with handle_errors():
                att.delete_record(student_id, record["id"])
                st.rerun()


def attendance_page():
    user_id, student_id, profile = state.ids()
    semester = int(profile.get("current_semester") or 1)
    page_header("🗓️ Attendance Agent", "Track every class and stay above the required percentage.")
    with handle_errors():
        subjects = academic_service.get_subjects(student_id, semester)
        records = att.get_records(student_id)
        tabs = st.tabs(["Report & calculator", "Mark attendance", "Subjects", "History"])
        with tabs[0]:
            _report_tab(student_id, subjects, records)
        with tabs[1]:
            _mark_tab(student_id, subjects)
        with tabs[2]:
            _subjects_tab(student_id, semester, subjects)
        with tabs[3]:
            _history_tab(student_id, records)
