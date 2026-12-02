import time

from sqlalchemy import String, and_, case, cast, func, or_, select

from .models import Job, Review
from .scan_recovery import FAILED_STATUSES, TERMINAL_STATUSES


def utc_window_start(days: int) -> int:
    """Start of the inclusive UTC calendar-day window used by dashboards."""
    return (int(time.time() // 86400) - days + 1) * 86400


def job_scope_filters(actor, scope: str):
    if scope == "personal":
        return [Job.owner_id == actor.id]
    if scope == "review":
        return [Job.id.in_(select(Review.job_id))]
    return []


def failed_engine_filter(dialect, name):
    """Search historical reports in SQL before counting or paging authorized jobs."""
    engines = Job.result.op("->")("engines")
    if dialect == "postgresql":
        array = case((func.json_typeof(engines) == "array", engines), else_=func.json_build_array())
        entries = func.json_array_elements(array).table_valued("value")
        entry = entries.c.value
    else:
        array = case((func.json_type(Job.result, "$.engines") == "array", engines), else_="[]")
        entries = func.json_each(array).table_valued("type", "value")
        # json_each returns unquoted SQL text for strings. Only parse object entries.
        entry = case((entries.c.type == "object", entries.c.value), else_="{}")

    status = entry.op("->>")("status")
    truncated = cast(entry.op("->")("truncated"), String) == "true"
    skipped = entry.op("->")("skipped").op("->")(0).is_not(None)
    matching = (
        select(1)
        .select_from(entries)
        .where(
            entry.op("->>")("name") == name,
            cast(entry.op("->")("required"), String) == "true",
            or_(status.in_(FAILED_STATUSES), and_(status == "completed", or_(skipped, truncated))),
        )
        .correlate(Job)
    )
    return and_(Job.status.in_(TERMINAL_STATUSES), matching.exists())
