import uuid
from datetime import datetime, timezone

from flask import flash, request, session
from flask_login import current_user, logout_user

from app.extensions import db
from app.models.content import Settings
from app.models.user_session import UserSession
from app.utils import as_aware_utc

SESSION_STALE_SECONDS = 60


def get_max_sessions():
    """Admin-configured concurrent-session cap per account. 0 (or unset) means unlimited."""
    row = Settings.query.filter_by(key="max_concurrent_sessions").first()
    raw = row.value if row and row.value is not None else "3"
    try:
        return int(raw)
    except (TypeError, ValueError):
        return 3


def parse_device_label(user_agent):
    ua = (user_agent or "").lower()
    if "ipad" in ua:
        os_label = "iPad"
    elif "iphone" in ua:
        os_label = "iPhone"
    elif "android" in ua:
        os_label = "Android"
    elif "mac os" in ua or "macintosh" in ua:
        os_label = "macOS"
    elif "windows" in ua:
        os_label = "Windows"
    elif "linux" in ua:
        os_label = "Linux"
    else:
        os_label = "Unknown device"

    if "edg/" in ua:
        browser = "Edge"
    elif "crios" in ua:
        browser = "Chrome"
    elif "chrome/" in ua and "chromium" not in ua:
        browser = "Chrome"
    elif "firefox/" in ua:
        browser = "Firefox"
    elif "safari/" in ua and "chrome/" not in ua:
        browser = "Safari"
    else:
        browser = "Browser"

    return f"{browser} on {os_label}"


def register_session(user):
    """Call right after login_user(). Mints a session token, records the device, and
    evicts the least-recently-active session(s) if this login pushes the account over
    its configured concurrent-session cap. Returns the number of sessions evicted."""
    token = uuid.uuid4().hex
    session["session_token"] = token

    limit = get_max_sessions()
    evicted = 0
    if limit > 0:
        existing = UserSession.query.filter_by(user_id=user.id).order_by(UserSession.last_seen_at.asc()).all()
        overflow = len(existing) - (limit - 1)
        if overflow > 0:
            for row in existing[:overflow]:
                db.session.delete(row)
                evicted += 1

    user_agent = request.headers.get("User-Agent", "")
    db.session.add(
        UserSession(
            user_id=user.id,
            session_token=token,
            ip_address=request.remote_addr,
            user_agent=user_agent,
            device_label=parse_device_label(user_agent),
        )
    )
    db.session.commit()
    return evicted


def sessions_context(user):
    """Context for the shared active-sessions partial, used by every profile page."""
    return {
        "sessions": UserSession.query.filter_by(user_id=user.id).order_by(UserSession.last_seen_at.desc()).all(),
        "current_session_token": session.get("session_token"),
        "max_sessions": get_max_sessions(),
    }


def destroy_session(session_token=None):
    """Call before logout_user() so a clean logout frees up the device slot immediately."""
    token = session_token or session.get("session_token")
    if not token:
        return
    UserSession.query.filter_by(session_token=token).delete()
    db.session.commit()


def validate_current_session():
    """before_request hook body: force-logout this browser if its session row is gone
    (evicted by a newer login over the cap, or manually revoked from the sessions list)."""
    token = session.get("session_token")
    if not token:
        return

    row = UserSession.query.filter_by(session_token=token, user_id=current_user.id).first()
    if row is None:
        logout_user()
        session.clear()
        flash(
            "You were signed out because this device's session ended — either it was "
            "manually revoked or the account reached its concurrent-session limit.",
            "warning",
        )
        return

    now = datetime.now(timezone.utc)
    last_seen = as_aware_utc(row.last_seen_at)
    if not last_seen or (now - last_seen).total_seconds() > SESSION_STALE_SECONDS:
        row.last_seen_at = now
        row.ip_address = request.remote_addr
        db.session.commit()
