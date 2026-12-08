"""Performance Agent: rule-based analysis plus Gemini insights."""

import pandas as pd
import streamlit as st

from agents import performance_agent
from services import academic_service
from ui import state
from ui.performance_current import current_semester_tab
from ui.academic_dashboard import sgpa_chart
from ui.components import ai_warning_if_missing, empty_state, handle_errors, page_header
from utils.helpers import fmt_number, today_local


def _subject_list(title, rows, empty_text):
    st.markdown(f"**{title}**")
    if not rows:
        st.caption(empty_text)
        return
    st.dataframe(pd.DataFrame([{
        "Code": r["subject_code"], "Subject": r["subject_name"],
        "Sem": r["semester_number"],
        "Marks %": r["percentage"], "Grade": r["grade"], "Status": r["status"],
    } for r in rows]), use_container_width=True, hide_index=True)


def _internal_marks_tab(student_id, snapshot):
    st.caption("Internal assessment marks you enter here are separate from your "
               "VTU exam results.")
    with st.form("internal_form", clear_on_submit=True):
        c1, c2 = st.columns(2)
        code = c1.text_input("Subject code", placeholder="e.g. BCS501")
        title = c2.text_input("Assessment title", placeholder="e.g. IA-1")
        c3, c4, c5 = st.columns(3)
        obtained = c3.number_input("Marks obtained", min_value=0.0, step=0.5)
        maximum = c4.number_input("Maximum marks", min_value=1.0, value=25.0, step=1.0)
        when = c5.date_input("Date", value=today_local())
        remarks = st.text_input("Remarks (optional)")
        submitted = st.form_submit_button("Save internal marks", type="primary")
    if submitted:
        with handle_errors():
            academic_service.add_internal_mark(student_id, code, title, obtained,
                                               maximum, when, remarks)
            st.success("Saved.")
            st.rerun()
    with handle_errors():
        marks = academic_service.get_internal_marks(student_id)
        if not marks:
            st.info("No internal marks saved yet.")
            return
        st.dataframe(pd.DataFrame([{
            "Code": m["subject_code"], "Title": m["assessment_title"],
            "Obtained": m["obtained_marks"], "Max": m["maximum_marks"],
            "%": round(float(m["obtained_marks"]) / float(m["maximum_marks"]) * 100, 1),
            "Date": m.get("assessment_date"), "Remarks": m.get("remarks"),
        } for m in marks]), use_container_width=True, hide_index=True)
        labels = {f"{m['subject_code']} • {m['assessment_title']} • {m['obtained_marks']}/"
                  f"{m['maximum_marks']}": m["id"] for m in marks}
        chosen = st.selectbox("Delete an entry", [""] + list(labels), key="im_del")
        if st.button("Delete selected entry", disabled=not chosen):
            academic_service.delete_internal_mark(student_id, labels[chosen])
            st.rerun()


def performance_page():
    user_id, student_id, profile = state.ids()
    page_header("📈 Performance Agent",
                "Understand your results, strengths and weak spots.")
    with handle_errors():
        snapshot = academic_service.get_academic_snapshot(student_id)
        internal = academic_service.get_internal_marks(student_id)
        analysis = performance_agent.analyze(snapshot)

        tab_current, tab_overview, tab_ai, tab_internal = st.tabs(
            ["Current semester", "Past results", "AI insights (past results)",
             "All internal marks"])

        with tab_current:
            current_semester_tab(student_id, profile)

        with tab_overview:
            if not snapshot["subjects"]:
                empty_state("No exam results saved yet. Add a marksheet in "
                            "Settings → Marksheets.")
            else:
                c1, c2, c3, c4 = st.columns(4)
                c1.metric("Overall CGPA", fmt_number(analysis["cgpa"]))
                c2.metric("SGPA trend", analysis["trend"]["direction"].title())
                c3.metric("Backlogs", len(analysis["backlogs"]))
                c4.metric("Cleared backlogs", len(analysis["cleared"]))
                fig = sgpa_chart(snapshot)
                if fig:
                    st.plotly_chart(fig, use_container_width=True)
                left, right = st.columns(2)
                with left:
                    _subject_list("💪 Strong subjects (75%+ or grade points 9+)",
                                  analysis["strong"], "None identified yet.")
                with right:
                    _subject_list("⚠️ Needs attention (under 55%, or backlog)",
                                  analysis["weak"], "None identified.")
                if analysis["unknown"]:
                    _subject_list("ℹ️ Not counted (absent / withheld / pending / no data)",
                                  analysis["unknown"], "")
                st.subheader("Suggestions")
                for tip in performance_agent.suggestions(analysis):
                    st.markdown(f"- {tip}")

        with tab_ai:
            if not ai_warning_if_missing():
                st.write("Gemini will write a personalised report from your saved "
                         "records. It only uses the data shown on your dashboard.")
                if st.button("Generate AI performance insights", type="primary"):
                    with handle_errors():
                        with st.spinner("The Performance Agent is analysing your results..."):
                            st.session_state["perf_ai"] = performance_agent.generate_ai_insights(
                                snapshot, analysis, profile, internal)
                if st.session_state.get("perf_ai"):
                    st.markdown(st.session_state["perf_ai"])

        with tab_internal:
            _internal_marks_tab(student_id, snapshot)
