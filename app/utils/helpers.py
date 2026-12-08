"""General helpers: dates, numbers, text lists."""

import math
from datetime import date, datetime, time, timezone
from zoneinfo import ZoneInfo

import config


def app_tz():
    try:
        return ZoneInfo(config.APP_TIMEZONE)
    except Exception:  # tzdata missing -> fall back to UTC
        return timezone.utc


def now_local():
    return datetime.now(app_tz())


def today_local():
    return now_local().date()


def to_float(value, default=None):
    """Convert to float; return default for None/''/NaN/invalid."""
    if value is None:
        return default
    try:
        if isinstance(value, str):
            value = value.strip()
            if value == "":
                return default
        number = float(value)
    except (TypeError, ValueError):
        return default
    if math.isnan(number) or math.isinf(number):
        return default
    return number


def to_int(value, default=None):
    number = to_float(value, None)
    if number is None:
        return default
    return int(number)


def fmt_number(value, digits=2, empty="N/A"):
    number = to_float(value)
    if number is None:
        return empty
    return f"{number:.{digits}f}"


def parse_datetime(value):
    """Parse an ISO string from Supabase into an aware datetime (local tz)."""
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        dt = value
    else:
        text = str(value).strip().replace("Z", "+00:00")
        try:
            dt = datetime.fromisoformat(text)
        except ValueError:
            try:
                dt = datetime.combine(date.fromisoformat(text[:10]), time(0, 0))
            except ValueError:
                return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=app_tz())
    return dt.astimezone(app_tz())


def parse_date(value):
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def parse_time(value):
    if value is None or value == "":
        return None
    if isinstance(value, time):
        return value
    text = str(value)[:8]
    for fmt in ("%H:%M:%S", "%H:%M"):
        try:
            return datetime.strptime(text, fmt).time()
        except ValueError:
            continue
    return None


def clean_list(text):
    """'python, java ,SQL' -> ['python', 'java', 'SQL'] (no duplicates)."""
    if not text:
        return []
    seen, out = set(), []
    for part in str(text).replace("\n", ",").split(","):
        item = part.strip()
        if item and item.lower() not in seen:
            seen.add(item.lower())
            out.append(item)
    return out


def list_to_text(values):
    return ", ".join(values or [])


def clean_text(value):
    """Strip text; return None for empty (so the database stores NULL)."""
    if value is None:
        return None
    value = str(value).strip()
    return value or None
