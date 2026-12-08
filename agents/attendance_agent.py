"""
Attendance Agent - transparent rule-based advice (no AI needed).

Risk levels use the student's chosen required percentage (default 75%, the
usual VTU minimum - always confirm your own college's rule):
    below required                -> Critical
    required .. required + 10     -> Warning (thin safety margin)
    above that                    -> Safe
"""

from services import attendance_service as att

SAFE_MARGIN = 10.0


def risk_level(percentage, required):
    if percentage is None:
        return "No data"
    if percentage < required:
        return "Critical"
    if percentage < required + SAFE_MARGIN:
        return "Warning"
    return "Safe"


def advise(rows, required=75.0):
    """Add risk + advice to each subject row from attendance_service.summarize."""
    result = []
    for row in rows:
        percentage = row["percentage"]
        level = risk_level(percentage, required)
        if percentage is None:
            advice = "No classes recorded yet."
        elif level == "Critical":
            needed = att.classes_needed(row["attended"], row["held"], required)
            advice = ("Reaching the target is not possible with future classes alone."
                      if needed is None else
                      f"Attend the next {needed} class(es) in a row to reach {required:g}%.")
        else:
            miss = att.classes_can_miss(row["attended"], row["held"], required)
            advice = (f"You can miss at most {miss} more class(es) and stay at "
                      f"{required:g}%." if level == "Warning" else
                      f"Good. You could miss up to {miss} class(es) and stay at {required:g}%.")
        result.append({**row, "risk": level, "advice": advice})
    return result
