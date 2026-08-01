from datetime import datetime, timezone

from app.extensions import db


class MessageThread(db.Model):
    __tablename__ = "message_thread"

    message_thread_id = db.Column(db.Integer, primary_key=True)
    message_thread_code = db.Column(db.String(255), nullable=False, unique=True, index=True)
    sender = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    receiver = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    last_message_timestamp = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    __table_args__ = (db.UniqueConstraint("sender", "receiver", name="uq_message_thread_participants"),)

    sender_user = db.relationship("User", foreign_keys=[sender])
    receiver_user = db.relationship("User", foreign_keys=[receiver])
    messages = db.relationship(
        "Message",
        primaryjoin="MessageThread.message_thread_code == foreign(Message.message_thread_code)",
        order_by="Message.timestamp",
        viewonly=True,
    )


class Message(db.Model):
    __tablename__ = "message"

    message_id = db.Column(db.Integer, primary_key=True)
    message_thread_code = db.Column(
        db.String(255), db.ForeignKey("message_thread.message_thread_code"), nullable=False, index=True
    )
    message = db.Column(db.Text, nullable=False)
    sender = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    receiver = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    read_status = db.Column(db.Boolean, nullable=False, default=False)
    timestamp = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    sender_user = db.relationship("User", foreign_keys=[sender])
    receiver_user = db.relationship("User", foreign_keys=[receiver])


class Notification(db.Model):
    __tablename__ = "notifications"

    id = db.Column(db.BigInteger, primary_key=True)
    from_user = db.Column(db.Integer, db.ForeignKey("users.id"))  # null = system notification
    to_user = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    type = db.Column(db.String(255), nullable=False)
    title = db.Column(db.String(255), nullable=False)
    description = db.Column(db.Text)
    status = db.Column(db.Boolean, nullable=False, default=False)  # read/unread
    created_at = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    sender = db.relationship("User", foreign_keys=[from_user])
    recipient = db.relationship("User", foreign_keys=[to_user])


class NotificationSettings(db.Model):
    """Admin-editable template + delivery toggles for a system notification type (e.g. new enrollment)."""

    __tablename__ = "notification_settings"

    id = db.Column(db.Integer, primary_key=True)
    type = db.Column(db.String(255), nullable=False, unique=True)
    is_editable = db.Column(db.Boolean, nullable=False, default=True)
    user_types = db.Column(db.String(400))  # e.g. "student,instructor"
    system_notification = db.Column(db.Boolean, nullable=False, default=True)
    email_notification = db.Column(db.Boolean, nullable=False, default=True)
    subject = db.Column(db.String(255))
    template = db.Column(db.Text)
    setting_title = db.Column(db.String(255))
    setting_sub_title = db.Column(db.String(255))
    date_updated = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )
