"""
Authentication: register, login, Google login, logout (Supabase Auth).

Every function returns a clear result or raises AuthError with a message
that is safe to show on screen.
"""

import config
from services.profile_service import ensure_profile
from services.settings_service import record_login, record_logout
from utils import validators


class AuthError(Exception):
    """A login/registration problem with a user-friendly message."""


def _client():
    return config.get_supabase()


def _friendly(error):
    text = str(error)
    lower = text.lower()
    if "invalid login credentials" in lower:
        return "Incorrect email or password."
    if "email not confirmed" in lower:
        return "Please confirm your email first (check your inbox), then log in."
    if "already registered" in lower or "already been registered" in lower:
        return "An account with this email already exists. Please log in instead."
    if "rate limit" in lower or "too many" in lower:
        return "Too many attempts. Please wait a minute and try again."
    if "network" in lower or "connection" in lower or "timed out" in lower:
        return "Could not reach Supabase. Check your internet connection."
    if "provider is not enabled" in lower or "unsupported provider" in lower:
        return ("Google login is not enabled in your Supabase project "
                "(Authentication > Providers > Google).")
    return text[:250]


# --------------------------------------------------
# REGISTER
# --------------------------------------------------

def register_user(email, password, full_name):
    """
    Create an account.
    Returns {"status": "signed_in", "user": user}
         or {"status": "confirm_email", "user": user}.
    """
    full_name = (full_name or "").strip()
    if not full_name:
        raise AuthError("Please enter your full name.")
    try:
        email = validators.validate_email(email)
        validators.validate_password(password)
    except ValueError as error:
        raise AuthError(str(error)) from error

    try:
        response = _client().auth.sign_up({
            "email": email,
            "password": password,
            "options": {"data": {"full_name": full_name}},
        })
    except Exception as error:  # noqa: BLE001
        raise AuthError(_friendly(error)) from error

    user = getattr(response, "user", None)
    if not user:
        raise AuthError("Registration failed. Supabase did not return a user.")

    # When email confirmation is ON, Supabase hides "already registered"
    # by returning a user with an EMPTY identities list.
    identities = getattr(user, "identities", None)
    if identities is not None and len(identities) == 0:
        raise AuthError(
            "An account with this email already exists. Please log in instead."
        )

    if getattr(response, "session", None):
        ensure_profile(user)
        return {"status": "signed_in", "user": user}
    return {"status": "confirm_email", "user": user}


# --------------------------------------------------
# LOGIN
# --------------------------------------------------

def login_user(email, password):
    if not email or not password:
        raise AuthError("Please enter your email and password.")
    try:
        email = validators.validate_email(email)
    except ValueError as error:
        raise AuthError(str(error)) from error

    try:
        response = _client().auth.sign_in_with_password(
            {"email": email, "password": password}
        )
    except Exception as error:  # noqa: BLE001
        raise AuthError(_friendly(error)) from error

    user = getattr(response, "user", None)
    if not user:
        raise AuthError("Login failed. Please check your credentials.")
    return user


# --------------------------------------------------
# GOOGLE LOGIN (OAuth with PKCE)
# --------------------------------------------------

def get_google_login_url():
    try:
        response = _client().auth.sign_in_with_oauth({
            "provider": "google",
            "options": {"redirect_to": config.APP_BASE_URL},
        })
    except Exception as error:  # noqa: BLE001
        raise AuthError(_friendly(error)) from error
    url = getattr(response, "url", None)
    if not url:
        raise AuthError("Could not create the Google sign-in link.")
    return url


def complete_google_login(code):
    """
    Finish Google login after Google sends the browser back with ?code=...
    The matching "code verifier" was created before the redirect and is
    kept in server memory for 10 minutes (see config.py).
    """
    if not code:
        raise AuthError("Google login did not return a code.")
    last_error = None
    for verifier in config.pending_verifiers():
        try:
            response = _client().auth.exchange_code_for_session(
                {"auth_code": code, "code_verifier": verifier}
            )
        except Exception as error:  # noqa: BLE001
            last_error = error
            continue
        user = getattr(response, "user", None)
        if user:
            config.forget_verifier(verifier)
            return user
    if last_error:
        raise AuthError(
            "Google login could not be completed. Please click "
            "'Continue with Google' again. "
            f"({_friendly(last_error)})"
        )
    raise AuthError(
        "Google login expired or the app was restarted. "
        "Please click 'Continue with Google' again."
    )


# --------------------------------------------------
# AFTER LOGIN
# --------------------------------------------------

def finish_login(user, method="password"):
    """Load/create the student profile and log the login. Returns profile."""
    profile = ensure_profile(user)
    history_id = record_login(user.id, method)
    return profile, history_id


# --------------------------------------------------
# LOGOUT
# --------------------------------------------------

def logout_user(history_id=None):
    record_logout(history_id)
    try:
        _client().auth.sign_out()
    except Exception:  # noqa: BLE001 - local logout must still succeed
        pass
    config.reset_supabase_client()
    return True
