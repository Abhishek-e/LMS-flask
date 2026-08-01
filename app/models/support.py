from datetime import datetime, timezone

from app.extensions import db


class Contact(db.Model):
    """Basic one-way contact-form inbox (not a full support-ticket system)."""

    __tablename__ = "contact"

    id = db.Column(db.Integer, primary_key=True)
    first_name = db.Column(db.String(255))
    last_name = db.Column(db.String(255))
    email = db.Column(db.String(255), nullable=False)
    phone = db.Column(db.String(255))
    address = db.Column(db.Text)
    message = db.Column(db.Text, nullable=False)
    has_read = db.Column(db.Boolean, nullable=False, default=False)
    replied = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )


class Application(db.Model):
    """A student's application to become an instructor."""

    __tablename__ = "applications"

    STATUS_PENDING = 0
    STATUS_APPROVED = 1
    STATUS_REJECTED = 2

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    address = db.Column(db.Text)
    phone = db.Column(db.String(255))
    message = db.Column(db.Text)
    document = db.Column(db.String(255))
    status = db.Column(db.Integer, nullable=False, default=STATUS_PENDING)

    user = db.relationship("User")


class Badge(db.Model):
    """Achievement badge awarded by threshold (condition_from..condition_to) across a metric type."""

    __tablename__ = "badges"

    id = db.Column(db.Integer, primary_key=True)
    type = db.Column(db.String(255), nullable=False)  # course_count, courses_sale, courses_rating, articles, course_completed, certificate
    title = db.Column(db.String(255), nullable=False)
    image = db.Column(db.String(255))
    condition_from = db.Column(db.Integer, nullable=False)
    condition_to = db.Column(db.Integer)
    description = db.Column(db.String(255))
    created_at = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )


class BbbMeeting(db.Model):
    __tablename__ = "bbb_meetings"

    id = db.Column(db.Integer, primary_key=True)
    course_id = db.Column(db.Integer, db.ForeignKey("course.id"), nullable=False)
    meeting_id = db.Column(db.String(255))
    moderator_pw = db.Column(db.String(255))
    viewer_pw = db.Column(db.String(255))
    instructions = db.Column(db.Text)
    created_at = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    course = db.relationship("Course")
