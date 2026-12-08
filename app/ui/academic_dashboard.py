"""Academic Dashboard: CGPA, SGPA trend, credits, subjects and backlogs."""

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from services import academic_service
from ui import state, styles
from ui.components import empty_state, handle_errors, note, page_header
from utils import academic_calc as calc
from utils.helpers import fmt_number

STATUS_COLORS = {
    calc.PASSED: "#10B981", calc.CLEARED_BACKLOG: "#2F6FED",
    calc.BACKLOG: "#EF4444", calc.ABSENT: "#F59E0B",
    calc.WITHHELD: "#8B5CF6", calc.PENDING: "#94A3B8",
    calc.NOT_AVAILABLE: "#CBD5E1",
}


def _layout(fig, title, height=360):
    fig.update_layout(
        title=title, height=height, template=styles.plotly_template(st.session_state.theme),
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        margin=dict(l=10, r=10, t=50, b=10), legend=dict(orientation="h", y=-0.2))
    return fig


def sgpa_chart(snapshot):
    rows = [r for r in snapshot["sgpa_table"] if r["sgpa"] is not None]
    if not rows:
        return None
    fig = go.Figure(go.Scatter(
        x=[f"Sem {r['semester_number']}" for r in rows], y=[r["sgpa"] for r in rows],
        mode="lines+markers+text", text=[f"{r['sgpa']:.2f}" for r in rows],
        textposition="top center", line=dict(color=styles.ACCENT, width=3),
        marker=dict(size=10), name="SGPA",
        customdata=[r["source"] for r in rows],
        hovertemplate="%{x}<br>SGPA %{y:.2f} (%{customdata})<extra></extra>"))
    if snapshot["cgpa"] is not None:
        fig.add_hline(y=snapshot["cgpa"], line_dash="dash", line_color="#F59E0B",
                      annotation_text=f"CGPA {snapshot['cgpa']:.2f}")
    fig.update_yaxes(range=[0, 10.5], title="SGPA")
    return _layout(fig, "SGPA by semester")


def status_chart(stats):
    items = [("Passed", stats["passed"], calc.PASSED),
             ("Cleared backlog", stats["cleared_backlogs"], calc.CLEARED_BACKLOG),
             ("Backlog", stats["backlogs"], calc.BACKLOG),
             ("Absent", stats["absent"], calc.ABSENT),
             ("Withheld", stats["withheld"], calc.WITHHELD),
             ("Pending", stats["pending"], calc.PENDING),
             ("Not available", stats["not_available"], calc.NOT_AVAILABLE)]
    items = [i for i in items if i[1] > 0]
    if not items:
        return None
    fig = go.Figure(go.Bar(
        x=[i[0] for i in items], y=[i[1] for i in items],
        marker_color=[STATUS_COLORS[i[2]] for i in items],
        text=[i[1] for i in items], textposition="outside"))
    fig.update_yaxes(title="Subjects", rangemode="tozero", nticks=6, tickformat="d")
    return _layout(fig, "Subject status", 340)


def subject_chart(subjects):
    rows = [s for s in subjects if s["percentage"] is not None]
    if not rows:
        return None
    fig = go.Figure(go.Bar(
        x=[s["subject_code"] for s in rows], y=[s["percentage"] for s in rows],
        marker_color=[STATUS_COLORS.get(s["status"], "#94A3B8") for s in rows],
        text=[f"{s['percentage']:.0f}%" for s in rows], textposition="outside",
        customdata=[[s["subject_name"], s["status"], s["semester_number"]] for s in rows],
        hovertemplate="%{customdata[0]}<br>Sem %{customdata[2]} • %{customdata[1]}"
                      "<br>%{y:.1f}%<extra></extra>"))
    fig.update_yaxes(range=[0, 110], title="Marks %")
    return _layout(fig, "Subject-wise marks (colour = status)", 380)


def credits_chart(snapshot):
    rows = {}
    for subject in snapshot["subjects"]:
        if subject["credits"] is None:
            continue
        sem = subject["semester_number"]
        bucket = rows.setdefault(sem, {"earned": 0.0, "not_cleared": 0.0})
        key = "earned" if subject["status"] in (calc.PASSED, calc.CLEARED_BACKLOG) \
            else "not_cleared"
        bucket[key] += subject["credits"]
    if not rows:
        return None
    sems = sorted(rows)
    fig = go.Figure()
    fig.add_bar(x=[f"Sem {s}" for s in sems], y=[rows[s]["earned"] for s in sems],
                name="Credits earned", marker_color="#10B981")
    fig.add_bar(x=[f"Sem {s}" for s in sems], y=[rows[s]["not_cleared"] for s in sems],
                name="Not cleared yet", marker_color="#EF4444")
    fig.update_layout(barmode="stack")
    fig.update_yaxes(title="Credits")
    return _layout(fig, "Credits by semester", 340)


def _missing_data_editor(student_id, snapshot):
    no_credits = [s for s in snapshot["subjects"] if s["credits"] is None]
    saved = {r["semester_number"]: r for r in snapshot["semesters"]}
    no_sgpa = sorted({s["semester_number"] for s in snapshot["subjects"]
                      if s["semester_number"] is not None
                      and (saved.get(s["semester_number"]) or {}).get("sgpa") is None})
    if not no_credits and not no_sgpa:
        return
    with st.expander("Fill in missing credits and SGPA (needed for an accurate CGPA)",
                     expanded=snapshot["cgpa_method"].startswith(("not", "ESTIMATE"))):
        st.caption("Copy these from your marksheet or syllabus. Only filled-in values are saved.")
        if no_sgpa:
            sg = st.data_editor(
                pd.DataFrame({"Semester": no_sgpa, "SGPA": [None] * len(no_sgpa)}),
                hide_index=True, disabled=["Semester"], key="fill_sgpa",
                column_config={"SGPA": st.column_config.NumberColumn(min_value=0, max_value=10)})
        if no_credits:
            cr = st.data_editor(
                pd.DataFrame({"Code": [s["subject_code"] for s in no_credits],
                              "Subject": [s["subject_name"] for s in no_credits],
                              "Sem": [s["semester_number"] for s in no_credits],
                              "Credits": [None] * len(no_credits)}),
                hide_index=True, disabled=["Code", "Subject", "Sem"], key="fill_credits",
                column_config={"Credits": st.column_config.NumberColumn(min_value=1, max_value=30)})
        if st.button("Save missing values", type="primary"):
            with handle_errors():
                count = 0
                if no_sgpa:
                    for row in sg.to_dict("records"):
                        if pd.notna(row["SGPA"]):
                            academic_service.set_semester_sgpa(student_id, int(row["Semester"]), row["SGPA"])
                            count += 1
                if no_credits:
                    for row in cr.to_dict("records"):
                        if pd.notna(row["Credits"]):
                            academic_service.set_subject_credits(student_id, row["Code"], row["Credits"])
                            count += 1
                if not count:
                    raise ValueError("Type at least one value first.")
                st.success(f"Saved {count} value(s).")
                st.rerun()


def academic_dashboard_page():
    user_id, student_id, profile = state.ids()
    page_header("📊 Academic Dashboard",
                "Everything below comes from the marksheets and records you saved.")
    with handle_errors():
        snapshot = academic_service.get_academic_snapshot(student_id)
        stats = snapshot["stats"]

        if not snapshot["attempts"] and not snapshot["semesters"]:
            empty_state("No academic records yet. Upload a marksheet in "
                        "**Settings → Marksheets** to see your CGPA and charts.")
            if st.button("Go to Settings"):
                state.navigate("settings")
            return

        c1, c2, c3, c4, c5, c6 = st.columns(6)
        c1.metric("Current semester", profile.get("current_semester") or "N/A")
        c2.metric("Overall CGPA", fmt_number(snapshot["cgpa"]))
        credits_text = (f"{stats['credits_earned']:g} / {stats['credits_known']:g}"
                        if stats["credits_known"] else "N/A")
        c3.metric("Credits earned", credits_text)
        c4.metric("Subjects", stats["subjects"])
        c5.metric("Backlogs", stats["backlogs"])
        c6.metric("Cleared backlogs", stats["cleared_backlogs"])
        st.caption(f"CGPA method: {snapshot['cgpa_method']}. "
                   "This is calculated by ELEVORA from your saved data and may "
                   "differ slightly from the official VTU CGPA.")

        semester = int(profile.get("current_semester") or 1)
        st.progress(min(max((semester - 1) / 8, 0.0), 1.0),
                    text=f"Programme progress: {semester - 1} of 8 semesters completed")

        if stats["absent"] or stats["withheld"] or stats["pending"] or stats["not_available"]:
            note(f"{stats['absent']} absent, {stats['withheld']} withheld, "
                 f"{stats['pending']} pending, {stats['not_available']} not available. "
                 "These are shown separately and are NOT counted as failures.")

        left, right = st.columns(2)
        fig = sgpa_chart(snapshot)
        with left:
            if fig:
                st.plotly_chart(fig, use_container_width=True)
            else:
                st.info("SGPA will appear once a semester has an SGPA or enough "
                        "credits and grades to compute one.")
        fig = status_chart(stats)
        with right:
            if fig:
                st.plotly_chart(fig, use_container_width=True)

        left, right = st.columns([3, 2])
        fig = subject_chart(snapshot["subjects"])
        with left:
            if fig:
                st.plotly_chart(fig, use_container_width=True)
        fig = credits_chart(snapshot)
        with right:
            if fig:
                st.plotly_chart(fig, use_container_width=True)
            else:
                st.info("Add credits to your subjects to see the credits chart.")

        _missing_data_editor(student_id, snapshot)

        st.subheader("Subjects")
        table = pd.DataFrame([{
            "Sem": s["semester_number"], "Code": s["subject_code"],
            "Subject": s["subject_name"], "Credits": s["credits"],
            "Total": s["total_marks"], "Max": s["maximum_marks"],
            "Grade": s["grade"], "Status": s["status"], "Attempts": s["attempts"],
        } for s in snapshot["subjects"]])
        st.dataframe(table, use_container_width=True, hide_index=True)

        with st.expander("All exam attempts (history is never overwritten)"):
            attempts = pd.DataFrame([{
                "Sem": a.get("semester_number"), "Code": a.get("subject_code"),
                "Attempt": a.get("attempt_number"), "Session": a.get("exam_session"),
                "Type": a.get("exam_type"), "Internal": a.get("internal_marks"),
                "External": a.get("external_marks"), "Total": a.get("total_marks"),
                "Result": a.get("result_status"), "Grade": a.get("grade"),
            } for a in snapshot["attempts"]])
            st.dataframe(attempts, use_container_width=True, hide_index=True)

            st.markdown("**Remove a wrong attempt**")
            labels = {
                f"{a.get('subject_code')} • attempt {a.get('attempt_number')} • "
                f"{a.get('exam_session')} • {a.get('result_status')}": a["id"]
                for a in snapshot["attempts"]}
            chosen = st.selectbox("Choose an attempt", [""] + list(labels),
                                  key="attempt_to_delete")
            sure = st.checkbox("I understand this cannot be undone",
                               key="attempt_delete_ok")
            if st.button("Delete this attempt", disabled=not (chosen and sure)):
                academic_service.delete_attempt(student_id, labels[chosen])
                st.success("Attempt deleted.")
                st.rerun()
