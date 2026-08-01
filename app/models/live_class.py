from datetime import datetime, timezone

from app.extensions import db


class LiveClass(db.Model):
    """A scheduled Zoom session for a course. No Zoom API/OAuth integration exists —
    the instructor pastes their own Zoom join link manually after creating the meeting
    in Zoom themselves."""

    __tablename__ = "live_classes"

    id = db.Column(db.Integer, primary_key=True)
    course_id = db.Column(db.Integer, db.ForeignKey("course.id"), nullable=False)
    instructor_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    title = db.Column(db.String(255), nullable=False)
    scheduled_at = db.Column(db.DateTime(timezone=True), nullable=False)
    duration_minutes = db.Column(db.Integer, nullable=False, default=60)
    join_url = db.Column(db.String(500))
    provider = db.Column(db.String(50), nullable=False, default="zoom")
    created_at = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    course = db.relationship("Course")
    instructor = db.relationship("User")

    def __repr__(self):
        return f"<LiveClass {self.title}>"
