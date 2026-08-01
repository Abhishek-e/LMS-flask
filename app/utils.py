import re
from datetime import datetime, timezone


def as_aware_utc(dt):
    """Normalize a datetime that may come back tz-naive from the DB driver — MySQL has no
    timezone-aware column type (unlike Postgres' TIMESTAMPTZ), so datetimes read through
    PyMySQL lose their tzinfo even though every value in this app is stored as UTC. Every
    comparison/subtraction against datetime.now(timezone.utc) should go through this first,
    or it'll raise TypeError on MySQL while working fine on Postgres."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def time_since(dt):
    """Relative time string ("3 minutes ago") for the active-sessions list."""
    if not dt:
        return ""
    dt = as_aware_utc(dt)
    seconds = (datetime.now(timezone.utc) - dt).total_seconds()

    def fmt(value, unit):
        value = int(value)
        return f"{value} {unit}{'s' if value != 1 else ''} ago"

    if seconds < 60:
        return "just now"
    if seconds < 3600:
        return fmt(seconds / 60, "minute")
    if seconds < 86400:
        return fmt(seconds / 3600, "hour")
    if seconds < 2592000:
        return fmt(seconds / 86400, "day")
    if seconds < 31536000:
        return fmt(seconds / 2592000, "month")
    return fmt(seconds / 31536000, "year")


def youtube_embed_url(url):
    if not url:
        return None
    match = re.search(r"(?:v=|youtu\.be/|embed/)([A-Za-z0-9_-]{11})", url)
    return f"https://www.youtube.com/embed/{match.group(1)}" if match else None


def vimeo_embed_url(url):
    if not url:
        return None
    match = re.search(r"vimeo\.com/(?:.*/)?(\d+)", url)
    return f"https://player.vimeo.com/video/{match.group(1)}" if match else None


def merge_query(base, **overrides):
    """Jinja can't do Python's `{**d, 'k': v}` dict-merge syntax, so templates call this
    instead to build a modified copy of a filters dict for a link (e.g. clear one filter,
    or change the page number) while keeping the rest."""
    merged = dict(base)
    merged.update(overrides)
    return {k: v for k, v in merged.items() if v not in (None, "")}


def default_landing_url(user):
    """Same login URL for everyone — this decides where a given user lands afterward.
    Checked in priority order: admin first (role_id, not a flag), then instructor
    (a flag on a student account, not a separate role), then plain student dashboard."""
    from flask import url_for

    from app.models.role_permission import ROLE_ADMIN

    if user.role_id == ROLE_ADMIN:
        return url_for("admin.overview")
    if user.is_instructor:
        return url_for("instructor.overview")
    return url_for("dashboard.my_courses")
