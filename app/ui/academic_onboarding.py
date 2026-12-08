"""First-time Academic Agent onboarding (profile details, then marksheets)."""

from datetime import date

import streamlit as st

from services import profile_service
from ui import state
from ui.components import handle_errors, page_header
from ui.marksheet_import import marksheet_import_flow, show_last_result

PREFIX = "onboard"


def _details_form(student_id, profile):
    st.subheader("Step 1 of 2: Your academic details")
    this_year = date.today().year
    with st.form("onboarding_details"):
        c1, c2 = st.columns(2)
        name = c1.text_input("Full name", value=profile.get("full_name") or "")
        usn = c2.text_input("USN", value=profile.get("usn") or "",
                            placeholder="e.g. 1AB21IS001")
        college = c1.text_input("College", value=profile.get("college_name") or "")
        university = c2.text_input("University",
                                   value=profile.get("university") or "Visvesvaraya Technological University")
        department = c1.text_input("Department", value=profile.get("department") or "",
                                   placeholder="e.g. Information Science and Engineering")
        semester = c2.selectbox("Current semester", list(range(1, 9)),
                                index=int(profile.get("current_semester") or 1) - 1)
        admission = c1.number_input("Admission year", 2000, 2100,
                                    value=int(profile.get("admission_year") or this_year - 2))
        graduation = c2.number_input("Graduation year", 2000, 2100,
                                     value=int(profile.get("graduation_year") or this_year + 2))
        submitted = st.form_submit_button("Save and continue", type="primary",
                                          use_container_width=True)
    if submitted:
        with handle_errors():
            if not name.strip():
                raise ValueError("Full name is required.")
            profile_service.update_profile(student_id, {
                "full_name": name, "usn": usn, "college_name": college,
                "university": university, "department": department,
                "current_semester": semester, "admission_year": admission,
                "graduation_year": graduation})
            state.refresh_profile()
            st.session_state["onb_step"] = 2
            st.rerun()


def onboarding_page():
    user_id, student_id, profile = state.ids()
    page_header("🎓 Academic onboarding",
                "A one-time setup so ELEVORA can show your real results.")
    step = st.session_state.get("onb_step", 1)

    if step == 1:
        _details_form(student_id, profile)
        return

    st.subheader("Step 2 of 2: Your marksheets")
    st.write("Upload your VTU marksheets so ELEVORA can build your dashboard. "
             "Freshers or students without marksheets can skip this step and "
             "add them later in **Settings → Marksheets**.")

    if show_last_result(PREFIX):
        with handle_errors():
            profile_service.mark_onboarding_complete(student_id)
            state.refresh_profile()
        st.success("Onboarding complete!")
        if st.button("Go to my Academic Dashboard", type="primary"):
            st.session_state.pop("onb_step", None)
            state.navigate("academic:Academic Dashboard")
        return

    marksheet_import_flow(PREFIX, user_id, student_id, profile)

    st.divider()
    col1, col2 = st.columns(2)
    if col1.button("← Back to details", use_container_width=True):
        st.session_state["onb_step"] = 1
        st.rerun()
    if col2.button("Skip marksheets for now", use_container_width=True):
        with handle_errors():
            profile_service.mark_onboarding_complete(student_id)
            state.refresh_profile()
            st.session_state.pop("onb_step", None)
            state.navigate("academic:Academic Dashboard")
