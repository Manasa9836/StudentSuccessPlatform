"""
Assessment Agent - rule-based deadline summary (no AI needed).
Sorts work into Overdue / Due soon / Upcoming / Completed so the student
knows what to do first.
"""

from services import assessment_service as svc
from utils.helpers import now_local

PRIORITY_RANK = {"High": 0, "Medium": 1, "Low": 2}
DUE_SOON_DAYS = 7


def summarize(assessments, now=None):
    now = now or now_local()
    buckets = {"overdue": [], "due_soon": [], "upcoming": [], "completed": []}
    for item in assessments:
        status = svc.effective_status(item, now)
        left = svc.days_left(item, now)
        enriched = {**item, "effective_status": status, "days_left": left}
        if status == "Completed":
            buckets["completed"].append(enriched)
        elif status == "Overdue":
            buckets["overdue"].append(enriched)
        elif left is not None and left <= DUE_SOON_DAYS:
            buckets["due_soon"].append(enriched)
        else:
            buckets["upcoming"].append(enriched)

    sort_key = lambda a: (PRIORITY_RANK.get(a.get("priority"), 1),  # noqa: E731
                          a.get("deadline") or "")
    for name in ("overdue", "due_soon", "upcoming"):
        buckets[name].sort(key=sort_key)
    buckets["counts"] = {
        "total": len(assessments),
        "overdue": len(buckets["overdue"]),
        "due_soon": len(buckets["due_soon"]),
        "upcoming": len(buckets["upcoming"]),
        "completed": len(buckets["completed"]),
    }
    return buckets


def focus_list(summary, limit=5):
    """The next things to work on: overdue first, then due soon."""
    return (summary["overdue"] + summary["due_soon"])[:limit]
