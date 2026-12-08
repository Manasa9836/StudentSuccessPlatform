"""Login, registration and Google sign-in screens."""

import streamlit as st

import config
from services import auth_service
from ui import state
from ui.components import handle_errors

TAGLINE = ("Your AI-powered partner for Academic, Internship, "
           "Placement, and Career Success.")


def _brand():
    st.markdown(
        '<div style="text-align:center;margin-top:10px">'
        '<div class="elv-brand" style="color:#2F6FED">ELEVORA</div>'
        f'<div style="color:#64748B;margin-top:6px">{TAGLINE}</div></div>',
        unsafe_allow_html=True)
    st.write("")


def _finish(user, method):
    profile, history_id = auth_service.finish_login(user, method)
    state.set_logged_in(user, profile, history_id)
    st.rerun()


def handle_google_callback():
    """Call at the top of the app: finishes Google login when ?code= is present."""
    params = st.query_params
    if st.session_state.get("logged_in"):
        if "code" in params:
            st.query_params.clear()
        return
    if "error_description" in params or "error" in params:
        message = params.get("error_description") or params.get("error")
        st.query_params.clear()
        st.session_state["auth_notice"] = f"Google sign-in failed: {message}"
        return
    code = params.get("code")
    if not code:
        return
    st.query_params.clear()
    try:
        user = auth_service.complete_google_login(code)
        _finish(user, "google")
    except auth_service.AuthError as error:
        st.session_state["auth_notice"] = str(error)


def _login_form():
    with st.form("login_form"):
        email = st.text_input("Email address", key="login_email")
        password = st.text_input("Password", type="password", key="login_password")
        submitted = st.form_submit_button("Login", use_container_width=True,
                                          type="primary")
    if submitted:
        with handle_errors():
            user = auth_service.login_user(email, password)
            _finish(user, "password")


def _register_form():
    with st.form("register_form"):
        name = st.text_input("Full name")
        email = st.text_input("Email address")
        password = st.text_input("Password", type="password",
                                 help="At least 8 characters with upper-case, "
                                      "lower-case and a number.")
        confirm = st.text_input("Confirm password", type="password")
        submitted = st.form_submit_button("Create account",
                                          use_container_width=True, type="primary")
    if submitted:
        with handle_errors():
            if password != confirm:
                raise ValueError("The two passwords do not match.")
            result = auth_service.register_user(email, password, name)
            if result["status"] == "signed_in":
                _finish(result["user"], "password")
            else:
                st.success("Account created! Please open the confirmation email "
                           "we sent you, then come back and log in.")


def _google_button():
    st.write("")
    st.caption("or")
    if st.button("Continue with Google", use_container_width=True):
        with handle_errors():
            st.session_state["google_url"] = auth_service.get_google_login_url()
    url = st.session_state.get("google_url")
    if url:
        st.link_button("Open Google sign-in", url, use_container_width=True)
        st.caption(f"After signing in with Google you will return to "
                   f"{config.APP_BASE_URL}.")


def auth_screen():
    _brand()
    notice = st.session_state.pop("auth_notice", None)
    left, middle, right = st.columns([1, 1.5, 1])
    with middle:
        if notice:
            st.error(notice)
        login_tab, register_tab = st.tabs(["Login", "Create account"])
        with login_tab:
            _login_form()
        with register_tab:
            _register_form()
        _google_button()
