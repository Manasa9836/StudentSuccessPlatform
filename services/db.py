"""
Tiny database helpers shared by every service.

They do two things:
1. Turn confusing Supabase errors into plain English.
2. Never assume a write worked. An UPDATE or DELETE that matches no row
   (for example because Row Level Security blocked it) returns an empty list
   in Supabase WITHOUT raising an error, so we check for that ourselves.
"""

import config


class DatabaseError(Exception):
    """A database problem with a message that is safe to show to the user."""


def client():
    return config.get_supabase()


def table(name):
    return client().table(name)


def friendly_error(error):
    text = str(error)
    lower = text.lower()
    code = getattr(error, "code", None) or ""
    if isinstance(error, dict):
        code = error.get("code", "")
    if "42501" in text or code == "42501" or "row-level security" in lower:
        return (
            "Permission denied by the database (Row Level Security). "
            "Make sure you are logged in and that the SQL migration "
            "(sql/01_elevora_migration.sql) has been run."
        )
    if "23505" in text or "duplicate key" in lower:
        return "This record already exists."
    if "23503" in text or "foreign key" in lower:
        return "This record is linked to other data and cannot be changed this way."
    if "23514" in text or "check constraint" in lower:
        return (
            "The database rejected this value (check constraint). "
            f"Details: {text[:200]}"
        )
    if "42703" in text or "does not exist" in lower and "column" in lower:
        return (
            "A database column is missing. Run sql/01_elevora_migration.sql "
            f"in the Supabase SQL Editor. Details: {text[:200]}"
        )
    if "pgrst205" in lower or "42p01" in lower or "could not find the table" in lower:
        return "A database table is missing. Check your Supabase schema."
    if "jwt" in lower and "expired" in lower:
        return "Your login session expired. Please log out and log in again."
    if "bucket not found" in lower:
        return (
            "The storage bucket was not found. Run sql/01_elevora_migration.sql "
            "to create the ELEVORA buckets."
        )
    return text[:300]


def fetch(query, action="load data"):
    """Run a SELECT. Returns a list of rows (possibly empty)."""
    try:
        response = query.execute()
    except Exception as error:  # noqa: BLE001
        raise DatabaseError(f"Could not {action}: {friendly_error(error)}") from error
    return (getattr(response, "data", None) or [])


def fetch_one(query, action="load data"):
    rows = fetch(query.limit(1), action)
    return rows[0] if rows else None


def write(query, action="save data", expect_rows=True):
    """
    Run an INSERT / UPDATE / DELETE and return the affected rows.
    If expect_rows is True and nothing changed, raise an error instead of
    silently pretending success.
    """
    try:
        response = query.execute()
    except Exception as error:  # noqa: BLE001
        raise DatabaseError(f"Could not {action}: {friendly_error(error)}") from error
    rows = getattr(response, "data", None) or []
    if expect_rows and not rows:
        raise DatabaseError(
            f"Could not {action}: no record was changed. The record may not "
            "exist, or the database refused the change."
        )
    return rows


def write_one(query, action="save data"):
    return write(query, action, expect_rows=True)[0]
