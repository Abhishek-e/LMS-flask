from datetime import datetime, timezone

from app.extensions import db

BOOKING_PENDING = "pending"
BOOKING_CONFIRMED = "confirmed"
BOOKING_CANCELLED = "cancelled"
BOOKING_COMPLETED = "completed"


class TutorBooking(db.Model):
    """A student's request for a timed 1:1 session with an instructor. The instructor
    confirms and adds a join link; admin is notified when a new request comes in."""

    __tablename__ = "tutor_bookings"

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    instructor_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    course_id = db.Column(db.Integer, db.ForeignKey("course.id"))
    category_id = db.Column(db.Integer, db.ForeignKey("category.id"))  # subject category, independent of course_id

    requested_at = db.Column(db.DateTime(timezone=True), nullable=False)
    duration_minutes = db.Column(db.Integer, nullable=False, default=30)
    status = db.Column(db.String(50), nullable=False, default=BOOKING_PENDING)
    notes = db.Column(db.Text)
    join_url = db.Column(db.String(500))

    created_at = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    student = db.relationship("User", foreign_keys=[student_id])
    instructor = db.relationship("User", foreign_keys=[instructor_id])
    course = db.relationship("Course")
    category = db.relationship("Category")

    def __repr__(self):
        return f"<TutorBooking {self.student_id} -> {self.instructor_id}>"
