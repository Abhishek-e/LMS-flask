import os
import re
import uuid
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


def save_uploaded_image(file_storage, subfolder, allowed_ext=("png", "jpg", "jpeg", "svg", "ico", "webp")):
    """Saves an uploaded image under UPLOAD_FOLDER/<subfolder>/ with a generated filename
    (sidesteps collisions and path-traversal from the original name entirely) and returns
    its /static/ URL, or None if no file was given or its extension isn't allowed."""
    if not file_storage or not file_storage.filename:
        return None

    ext = file_storage.filename.rsplit(".", 1)[-1].lower() if "." in file_storage.filename else ""
    if ext not in allowed_ext:
        return None

    from flask import current_app, url_for

    filename = f"{uuid.uuid4().hex}.{ext}"
    folder = os.path.join(current_app.config["UPLOAD_FOLDER"], subfolder)
    os.makedirs(folder, exist_ok=True)
    file_storage.save(os.path.join(folder, filename))

    return url_for("static", filename=f"uploads/{subfolder}/{filename}")


def resolve_active_currency():
    """Session's chosen currency if set, else the site's configured default, else a
    zero-config USD fallback so price rendering never raises. Cached on flask.g so a
    page rendering many prices (course grids) only resolves this once per request."""
    from flask import g, session

    if hasattr(g, "_active_currency"):
        return g._active_currency

    from app.models.commerce import Currency
    from app.models.content import Settings

    currency = None
    code = session.get("currency_code")
    if code:
        currency = Currency.query.filter_by(code=code).first()
    if not currency:
        default_row = Settings.query.filter_by(key="default_currency_code").first()
        currency = Currency.query.filter_by(code=(default_row.value if default_row else "USD")).first()
    if not currency:
        currency = Currency(code="USD", symbol="$", exchange_rate=1)

    g._active_currency = currency
    return currency


def format_price(amount):
    """Renders a USD-priced amount in the visitor's active currency — display-only
    conversion; checkout still charges through whatever currency each gateway uses."""
    currency = resolve_active_currency()
    converted = float(amount or 0) * float(currency.exchange_rate)
    return f"{currency.symbol}{converted:,.2f}"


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
