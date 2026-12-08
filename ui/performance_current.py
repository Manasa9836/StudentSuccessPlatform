"""Performance Agent - 'Current semester' tab.

Flow: detect semester from marksheets -> show/add that semester's subjects ->
student enters IA marks and their own opinion -> analysis + SEE targets + AI report.
"""

import pandas as pd
import streamlit as st

from agents import performance_agent as pa
from services import academic_service as ac
from services import profile_service
from ui import state
from ui.components import ai_warning_if_missing, handle_errors, note
from utils.helpers import today_local

IA_TITLES = ["IA 1", "IA 2", "IA 3", "Assignment", "Lab internal", "Other"]
LEVEL_ICON = {"At risk": "🔴", "Needs attention": "🟠", "Okay": "🟡",
              "Strong": "🟢", "No IA marks yet": "⚪"}


def _semester_banner(student_id, profile, snapshot):
    saved = int(profile.get("current_semester") or 1)
    found = pa.infer_current_semester(snapshot["attempts"])
    if not found:
        st.info("No marksheets are saved yet, so ELEVORA is using the semester "
                f"from your profile (semester {saved}). Upload marksheets in "
                "Settings → Marksheets to detect it automatically.")
    elif found["all_done"]:
        st.success("Your marksheets cover all 8 semesters. 🎓")
    else:
        st.info(f"Your marksheets show semesters up to **{found['last_completed']}** "
                f"are completed, so you are most likely in **semester {found['current']}**.")
        if found["current"] != saved:
            st.warning(f"Your profile says semester {saved}.")
            if st.button(f"Set my semester to {found['current']}", type="primary"):
                with handle_errors():
                    profile_service.update_profile(student_id,
                                                   {"current_semester": found["current"]})
                    state.refresh_profile()
                    st.rerun()
    default = found["current"] if found and not found["all_done"] else saved
    return st.selectbox("Semester to analyse", list(range(1, 9)),
                        index=min(default, 8) - 1, key="perf_sem")


def _add_subjects(student_id, profile, snapshot, semester, subjects):
    box = st.expander("➕ Add or suggest subjects", expanded=not subjects)
    with box:
        with st.form(f"perf_add_subject_{semester}", clear_on_submit=True):
            c1, c2, c3 = st.columns([1, 2, 1])
            code = c1.text_input("Code", placeholder="e.g. BCS501")
            name = c2.text_input("Subject name")
            credits = c3.number_input("Credits", 0.0, 30.0, 0.0, 1.0)
            if st.form_submit_button("Add subject", type="primary"):
                with handle_errors():
                    ac.ensure_subject(student_id, semester, code, name, credits or None)
                    st.rerun()

        st.markdown("**Or let Gemini suggest this semester's subjects**")
        st.caption("This is an AI suggestion. Nothing is saved until you tick the "
                   "subjects and confirm. Always check against your college's "
                   "syllabus and timetable.")
        if not ai_warning_if_missing() and st.button(
                "Suggest subjects with Gemini", key=f"suggest_{semester}"):
            with handle_errors():
                with st.spinner("Asking Gemini..."):
                    st.session_state[f"suggest_{semester}"] = pa.suggest_subjects(
                        profile, semester, snapshot)
        found = st.session_state.get(f"suggest_{semester}")
        if found:
            have = {s["subject_code"] for s in subjects}
            table = pd.DataFrame([{"Add": r["subject_code"] not in have, **r}
                                  for r in found])
            edited = st.data_editor(table, hide_index=True, key=f"sug_edit_{semester}",
                                    disabled=["subject_code", "subject_name", "credits"])
            if st.button("Add ticked subjects", key=f"sug_save_{semester}"):
                with handle_errors():
                    count = 0
                    for row in edited.to_dict("records"):
                        if row["Add"] and row["subject_code"] not in have:
                            ac.ensure_subject(student_id, semester, row["subject_code"],
                                              row["subject_name"], row["credits"])
                            count += 1
                    st.session_state.pop(f"suggest_{semester}", None)
                    st.success(f"Added {count} subject(s).")
                    st.rerun()


def _subject_inputs(student_id, semester, subjects, internal, ratings):
    st.subheader("Your IA marks and opinion")
    rating_by = {r["subject_code"].upper(): r for r in ratings}
    for subject in subjects:
        code = subject["subject_code"]
        mine = [m for m in internal if (m.get("subject_code") or "").upper() == code.upper()]
        got = sum(float(m["obtained_marks"]) for m in mine)
        top = sum(float(m["maximum_marks"]) for m in mine)
        label = f"{code} — {subject['subject_name']}"
        label += f"   |   IA: {got:g}/{top:g} ({got / top * 100:.0f}%)" if top else "   |   no IA marks yet"
        with st.expander(label):
            if mine:
                st.dataframe(pd.DataFrame([{
                    "Test": m["assessment_title"], "Obtained": m["obtained_marks"],
                    "Max": m["maximum_marks"], "Date": m.get("assessment_date")}
                    for m in mine]), hide_index=True, use_container_width=True)
            with st.form(f"ia_{semester}_{code}", clear_on_submit=True):
                c1, c2, c3, c4 = st.columns(4)
                title = c1.selectbox("Test", IA_TITLES)
                obtained = c2.number_input("Marks obtained", 0.0, 200.0, 0.0, 0.5)
                maximum = c3.number_input("Maximum marks", 1.0, 200.0, 25.0, 1.0)
                when = c4.date_input("Date", today_local())
                if st.form_submit_button("Save IA marks"):
                    with handle_errors():
                        ac.add_internal_mark(student_id, code, title, obtained,
                                             maximum, when)
                        st.rerun()
            if mine:
                pick = st.selectbox("Delete an entry", [""] + [
                    f"{m['assessment_title']} ({m['obtained_marks']}/{m['maximum_marks']})"
                    for m in mine], key=f"iadel_{code}")
                if pick and st.button("Delete", key=f"iadelb_{code}"):
                    with handle_errors():
                        idx = [f"{m['assessment_title']} ({m['obtained_marks']}/{m['maximum_marks']})"
                               for m in mine].index(pick)
                        ac.delete_internal_mark(student_id, mine[idx]["id"])
                        st.rerun()

            st.markdown("**Your opinion about this subject**")
            current = rating_by.get(code.upper(), {})
            with st.form(f"rate_{semester}_{code}"):
                confidence = st.slider("How confident do you feel? (1 = lost, 5 = very confident)",
                                       1, 5, int(current.get("confidence") or 3))
                opinion = st.text_area("Anything to add? (hard topics, teacher pace, doubts...)",
                                       value=current.get("opinion") or "")
                if st.form_submit_button("Save my opinion"):
                    with handle_errors():
                        ac.save_self_rating(student_id, semester, code, confidence, opinion)
                        st.rerun()


def _analysis(profile, snapshot, semester, rows):
    st.subheader("Performance analysis")
    entered = [r for r in rows if r["ia_percent"] is not None]
    if not entered and not any(r["confidence"] for r in rows):
        st.info("Enter IA marks or your opinion for at least one subject to see the analysis.")
        return
    st.dataframe(pd.DataFrame([{
        "Priority": i + 1, "Code": r["subject_code"], "Subject": r["subject_name"],
        "IA %": r["ia_percent"], "Tests": r["ia_count"],
        "Confidence": r["confidence"],
        "Status": f"{LEVEL_ICON[r['level']]} {r['level']}"}
        for i, r in enumerate(rows)]), hide_index=True, use_container_width=True)
    st.caption("Priority 1 = work on this first (low IA marks and low confidence rank highest).")

    for r in rows:
        for text in r["notes"]:
            st.markdown(f"- **{r['subject_code']}**: {text}")

    if entered:
        st.markdown("**SEE marks you would need (scaled to 50)**")
        note("Assumes VTU's 50 CIE + 50 SEE split for theory subjects. Your IA % is "
             "scaled to 50 for CIE. Passing needs at least 35/100 in SEE (17.5 here) "
             "and 40 in total. Check your college circular; labs and projects differ.")
        grid = []
        for r in entered:
            row = {"Subject": r["subject_code"]}
            for label, need in r["see_needed"].items():
                row[label] = "not reachable" if need is None else f"{need:g}/50"
            grid.append(row)
        st.dataframe(pd.DataFrame(grid), hide_index=True, use_container_width=True)

    st.markdown("**Gemini analysis**")
    if not ai_warning_if_missing():
        if st.button("Generate AI analysis for this semester", type="primary"):
            with handle_errors():
                with st.spinner("The Performance Agent is analysing..."):
                    st.session_state[f"cur_ai_{semester}"] = \
                        pa.generate_current_semester_insights(profile, snapshot, rows, semester)
        if st.session_state.get(f"cur_ai_{semester}"):
            st.markdown(st.session_state[f"cur_ai_{semester}"])


def current_semester_tab(student_id, profile):
    with handle_errors():
        snapshot = ac.get_academic_snapshot(student_id)
        semester = _semester_banner(student_id, profile, snapshot)
        subjects = ac.get_subjects(student_id, semester)
        _add_subjects(student_id, profile, snapshot, semester, subjects)
        if not subjects:
            st.info(f"No subjects saved for semester {semester} yet. Add them above.")
            return
        internal = ac.get_internal_marks(student_id)
        ratings = ac.get_self_ratings(student_id, semester)
        _subject_inputs(student_id, semester, subjects, internal, ratings)
        rows = pa.analyze_current_semester(subjects, internal, ratings)
        _analysis(profile, snapshot, semester, rows)
