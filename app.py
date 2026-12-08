"""
ELEVORA - AI-Powered Student Success Platform

Run with:   streamlit run app.py

NOTE: the page files live in the "ui" folder (NOT a folder called "pages").
Streamlit automatically turns every file inside a folder named "pages" into
a public menu item, which would let people open screens without logging in.
"""

import streamlit as st

st.set_page_config(
    page_title="ELEVORA | Student Success Platform",
    page_icon="🎓",
    layout="wide",
    initial_sidebar_state="expanded",
)

import config  # noqa: E402
from ui import state, styles  # noqa: E402


def show_setup_help(problems):
    styles.inject("Light")
    st.title("ELEVORA needs a quick setup")
    for problem in problems:
        st.error(problem)
    st.markdown("""
**How to fix it**
1. Copy `.env.example` to `.env` (in the same folder as `app.py`).
2. Fill in `SUPABASE_URL` and `SUPABASE_ANON_KEY` from
   *Supabase → Project Settings → API* (use the **anon / public** key).
3. Optional: add `GEMINI_API_KEY` for the AI features.
4. Save the file and restart: `streamlit run app.py`
""")


# --------------------------------------------------
# SIDEBAR
# --------------------------------------------------

def nav_button(label, target, key):
    active = st.session_state.nav == target
    if st.sidebar.button(label, key=key, use_container_width=True,
                         type="primary" if active else "secondary"):
        state.navigate(target)


def render_sidebar():
    profile = st.session_state.profile or {}
    st.sidebar.markdown('<div class="elv-brand">ELEVORA</div>', unsafe_allow_html=True)
    st.sidebar.caption(profile.get("full_name") or st.session_state.user_email or "")
    if profile.get("usn"):
        st.sidebar.caption(f"USN: {profile['usn']}  •  Sem {profile.get('current_semester') or '-'}")
    st.sidebar.divider()

    nav_button("🏠  Home", "home", "nav_home")
    st.sidebar.markdown("**📚 Academic Agent**")
    for page in state.ACADEMIC_PAGES:
        nav_button(f"   {page}", f"academic:{page}", f"nav_{page}")
    st.sidebar.markdown("**💼 Internship Agent**")
    nav_button("   Internship Workspace", "internship", "nav_internship")
    st.sidebar.divider()
    nav_button("⚙️  Settings", "settings", "nav_settings")
    if st.sidebar.button("Logout", key="logout", use_container_width=True):
        state.logout()
        st.rerun()


# --------------------------------------------------
# ROUTING
# --------------------------------------------------

def render_academic(page):
    if not state.is_academic_ready():
        from ui.academic_onboarding import onboarding_page
        onboarding_page()
        return
    if page == "Academic Dashboard":
        from ui.academic_dashboard import academic_dashboard_page as run
    elif page == "Performance Agent":
        from ui.performance_page import performance_page as run
    elif page == "Attendance Agent":
        from ui.attendance_page import attendance_page as run
    elif page == "Assessment Agent":
        from ui.assessment_page import assessment_page as run
    elif page == "Academic AI Mentor":
        from ui.academic_mentor_page import academic_mentor_page as run
    elif page == "Study Planner":
        from ui.study_planner_page import study_planner_page as run
    else:
        state.navigate("academic:Academic Dashboard")
        return
    run()


def route():
    nav = st.session_state.nav
    if nav == "home":
        from ui.home_page import home_page
        home_page()
    elif nav.startswith("academic:"):
        render_academic(nav.split(":", 1)[1])
    elif nav == "internship":
        from ui.internship_page import internship_page
        internship_page()
    elif nav == "settings":
        from ui.settings_page import settings_page
        settings_page()
    else:
        state.navigate("home")


def main():
    problems = config.missing_supabase_settings()
    if problems:
        show_setup_help(problems)
        return

    state.init_state()

    from ui.auth_pages import auth_screen, handle_google_callback
    handle_google_callback()

    if not st.session_state.logged_in:
        styles.inject("Light")
        auth_screen()
        return

    styles.inject(st.session_state.theme)
    render_sidebar()
    try:
        route()
    except Exception as error:  # noqa: BLE001 - never show a raw traceback
        st.error(f"This page could not be displayed: {error}")


main()
