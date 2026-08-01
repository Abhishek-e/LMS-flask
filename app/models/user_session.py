from datetime import datetime, timezone

from app.extensions import db


class UserSession(db.Model):
    """One row per active login (browser/device) — enforces the per-account concurrent-session
    cap and backs the "active sessions" list/revoke UI on each profile page."""

    __tablename__ = "user_session"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    session_token = db.Column(db.String(64), nullable=False, unique=True, index=True)
    ip_address = db.Column(db.String(64))
    user_agent = db.Column(db.String(255))
    device_label = db.Column(db.String(255))
    created_at = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    last_seen_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    user = db.relationship("User", backref=db.backref("sessions", cascade="all, delete-orphan"))
