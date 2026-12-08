"""Academic AI Mentor: chat that answers using the student's real records."""

import streamlit as st

from agents import mentor_agent
from services import academic_service, assessment_service, attendance_service as att
from ui import state
from ui.components import ai_warning_if_missing, handle_errors, page_header


def academic_mentor_page():
    user_id, student_id, profile = state.ids()
    page_header("🤖 Academic AI Mentor",
                "Ask about subjects, doubts, exam preparation or your own performance.")
    if ai_warning_if_missing():
        return
    history = st.session_state.setdefault("mentor_history", [])

    for turn in history:
        with st.chat_message("user"):
            st.write(turn["question"])
        with st.chat_message("assistant"):
            st.markdown(turn["answer"])

    if history and st.button("Clear conversation"):
        st.session_state["mentor_history"] = []
        st.rerun()

    question = st.chat_input("Ask your mentor...")
    if question:
        with st.chat_message("user"):
            st.write(question)
        with st.chat_message("assistant"):
            with handle_errors():
                with st.spinner("Thinking..."):
                    snapshot = academic_service.get_academic_snapshot(student_id)
                    subjects = academic_service.get_subjects(student_id)
                    records = att.get_records(student_id)
                    assessments = assessment_service.list_assessments(student_id)
                    answer = mentor_agent.ask(question, profile, snapshot, records,
                                              subjects, assessments, history)
                st.markdown(answer)
                history.append({"question": question, "answer": answer})
