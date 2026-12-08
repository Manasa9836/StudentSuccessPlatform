"""
ELEVORA - configuration and Supabase client.

IMPORTANT DESIGN NOTES (explained in simple words)
--------------------------------------------------
1. Nothing in this file crashes when a key is missing. Instead, the app
   shows a friendly message (see app.py).
2. Every browser session gets its OWN Supabase client. The old project used
   one shared client for everybody, which means that if two people used the
   app at once they could end up sharing one login. That is unsafe.
3. Only the public "anon" key is used. The secret "service_role" key must
   never be used in this app. If you paste it by mistake, ELEVORA refuses
   to start.
"""

import base64
import json
import os
import threading
import time
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent
# override=True: the .env file wins over old keys saved in Windows/PyCharm settings.
load_dotenv(dotenv_path=PROJECT_ROOT / ".env", override=True)

# Stop CrewAI from sending usage statistics (keeps the console quiet).
os.environ.setdefault("CREWAI_DISABLE_TELEMETRY", "true")
os.environ.setdefault("OTEL_SDK_DISABLED", "true")


class ConfigError(RuntimeError):
    """Raised when a required setting is missing or unsafe."""


def _env(*names):
    for name in names:
        value = os.getenv(name)
        if value and value.strip():
            return value.strip().strip('"').strip("'")
    return None


SUPABASE_URL = _env("SUPABASE_URL")
# SUPABASE_ANON_KEY is the preferred name. SUPABASE_KEY is accepted because
# your old project used that name.
SUPABASE_ANON_KEY = _env("SUPABASE_ANON_KEY", "SUPABASE_KEY")

GEMINI_API_KEY = _env("GEMINI_API_KEY", "GOOGLE_API_KEY")
GEMINI_MODEL = _env("GEMINI_MODEL") or "gemini-2.5-flash"
# Extra Gemini models to try (in order) if the main one is busy or failing,
# e.g. GEMINI_FALLBACK_MODELS=gemini-3.5-flash,gemini-3.1-flash-lite
GEMINI_FALLBACK_MODELS = [m.strip() for m in (_env("GEMINI_FALLBACK_MODELS") or "").split(",")
                          if m.strip()]

# Groq is the automatic BACKUP used only when every Gemini attempt fails.
GROQ_API_KEY = _env("GROQ_API_KEY")
GROQ_MODEL = _env("GROQ_MODEL") or "llama-3.3-70b-versatile"
GROQ_VISION_MODEL = _env("GROQ_VISION_MODEL") or "meta-llama/llama-4-scout-17b-16e-instruct"
GROQ_BASE_URL = "https://api.groq.com/openai/v1"

# Speed controls: how long to wait for Gemini, and how long to skip it after a failure
# (when Groq is available) so every click does not wait for a broken Gemini first.
GEMINI_TIMEOUT_SECONDS = int(_env("GEMINI_TIMEOUT_SECONDS") or 20)
GEMINI_COOLDOWN_SECONDS = int(_env("GEMINI_COOLDOWN_SECONDS") or 120)
GROQ_TIMEOUT_SECONDS = int(_env("GROQ_TIMEOUT_SECONDS") or 30)

APP_BASE_URL = (_env("APP_BASE_URL") or "http://localhost:8501").rstrip("/")
APP_TIMEZONE = _env("APP_TIMEZONE") or "Asia/Kolkata"

MARKSHEET_BUCKET = "elevora-marksheets"
RESUME_BUCKET = "elevora-resumes"
CERTIFICATE_BUCKET = "elevora-certificates"

MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB


# --------------------------------------------------
# KEY SAFETY CHECK
# --------------------------------------------------

def _key_is_secret(key):
    """True if the key looks like a Supabase service-role / secret key."""
    if not key:
        return False
    if key.startswith("sb_secret_"):
        return True
    parts = key.split(".")
    if len(parts) == 3:
        try:
            payload = parts[1] + "=" * (-len(parts[1]) % 4)
            data = json.loads(base64.urlsafe_b64decode(payload))
            return data.get("role") == "service_role"
        except Exception:
            return False
    return False


def missing_supabase_settings():
    """Return a list of problems with the Supabase settings (empty = OK)."""
    problems = []
    if not SUPABASE_URL:
        problems.append("SUPABASE_URL is missing in your .env file.")
    if not SUPABASE_ANON_KEY:
        problems.append(
            "SUPABASE_ANON_KEY is missing in your .env file "
            "(use the 'anon public' key from Supabase > Project Settings > API)."
        )
    elif _key_is_secret(SUPABASE_ANON_KEY):
        problems.append(
            "Your Supabase key is the SECRET service-role key. "
            "Never use it in this app. Replace it with the 'anon public' key."
        )
    return problems


def gemini_is_configured():
    return bool(GEMINI_API_KEY)


def groq_is_configured():
    return bool(GROQ_API_KEY)


def ai_is_configured():
    """True if at least one AI provider (Gemini or the Groq backup) has a key."""
    return gemini_is_configured() or groq_is_configured()


# --------------------------------------------------
# PER-SESSION SUPABASE CLIENT
# --------------------------------------------------

# When Google login redirects the browser back to ELEVORA, Streamlit starts a
# brand-new session. The "code verifier" created before the redirect must be
# remembered by the server so the login can be completed. We keep the last
# few verifiers in memory (never on disk) for 10 minutes.
_PENDING_VERIFIERS = []
_PENDING_LOCK = threading.Lock()
_VERIFIER_TTL_SECONDS = 600


def remember_verifier(value):
    with _PENDING_LOCK:
        now = time.time()
        _PENDING_VERIFIERS[:] = [
            (t, v) for (t, v) in _PENDING_VERIFIERS
            if now - t < _VERIFIER_TTL_SECONDS
        ]
        _PENDING_VERIFIERS.append((now, value))
        del _PENDING_VERIFIERS[:-20]


def pending_verifiers():
    """Newest first."""
    with _PENDING_LOCK:
        now = time.time()
        return [
            v for (t, v) in reversed(_PENDING_VERIFIERS)
            if now - t < _VERIFIER_TTL_SECONDS
        ]


def forget_verifier(value):
    with _PENDING_LOCK:
        _PENDING_VERIFIERS[:] = [
            (t, v) for (t, v) in _PENDING_VERIFIERS if v != value
        ]


def _make_storage():
    from supabase_auth import SyncSupportedStorage

    class SessionStorage(SyncSupportedStorage):
        """In-memory storage that also remembers PKCE verifiers."""

        def __init__(self):
            self._data = {}

        def get_item(self, key):
            return self._data.get(key)

        def set_item(self, key, value):
            self._data[key] = value
            if key.endswith("-code-verifier") and value:
                remember_verifier(value)

        def remove_item(self, key):
            self._data.pop(key, None)

    return SessionStorage()


_client_factory = None  # tests can replace the client with a fake one


def set_client_factory(factory):
    """Used only by the automated tests."""
    global _client_factory
    _client_factory = factory


def create_new_client():
    problems = missing_supabase_settings()
    if problems:
        raise ConfigError(" ".join(problems))

    from supabase import create_client, ClientOptions

    options = ClientOptions(
        flow_type="pkce",
        storage=_make_storage(),
        auto_refresh_token=True,
        persist_session=True,
    )
    return create_client(SUPABASE_URL, SUPABASE_ANON_KEY, options=options)


def get_supabase():
    """
    Return the Supabase client that belongs to the current browser session.
    After login, this client automatically carries the user's login token,
    so Supabase Row Level Security (RLS) only shows that user's own rows.
    """
    if _client_factory is not None:
        return _client_factory()

    import streamlit as st

    client = st.session_state.get("_supabase_client")
    if client is None:
        client = create_new_client()
        st.session_state["_supabase_client"] = client
    return client


def reset_supabase_client():
    """Forget the current session's client (used on logout)."""
    if _client_factory is not None:
        return
    import streamlit as st

    st.session_state.pop("_supabase_client", None)
