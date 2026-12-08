"""Small shared UI helpers."""

from contextlib import contextmanager
from html import escape

import streamlit as st

from services.auth_service import AuthError
from services.db import DatabaseError
from services.llm_service import AIError


@contextmanager
def handle_errors():
    """Show friendly errors instead of a scary Python traceback."""
    try:
        yield
    except (ValueError, DatabaseError, AIError, AuthError) as error:
        st.error(str(error))
    except Exception as error:  # noqa: BLE001
        st.error(f"Something unexpected went wrong: {error}")


def page_header(title, subtitle=None):
    st.title(title)
    if subtitle:
        st.caption(subtitle)


def note(text):
    st.markdown(f'<div class="elv-note">{escape(text)}</div>',
                unsafe_allow_html=True)


def card(title, body, icon=""):
    """An HTML card. Text is escaped so user data can never inject HTML."""
    st.markdown(
        f'<div class="elv-card elv-agent-card"><h3>{escape(icon)} {escape(title)}</h3>'
        f'<p>{escape(body)}</p></div>',
        unsafe_allow_html=True)


def empty_state(message):
    st.info(message)


def ai_warning_if_missing():
    from services import llm_service
    if not llm_service.is_configured():
        st.warning("AI features are off because GEMINI_API_KEY is missing in "
                   "your .env file. Everything else still works.")
        return True
    return False
