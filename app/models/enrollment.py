from datetime import datetime, timezone

from app.extensions import db


class Enrol(db.Model):
    __tablename__ = "enrol"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    course_id = db.Column(db.Integer, db.ForeignKey("course.id"), nullable=False)
    gifted_by = db.Column(db.Integer, db.ForeignKey("users.id"))  # null = self-purchased or admin-enrolled
    expiry_date = db.Column(db.DateTime(timezone=True))  # null = lifetime access
    date_added = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    last_modified = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    __table_args__ = (db.UniqueConstraint("user_id", "course_id", name="uq_enrol_user_course"),)

    user = db.relationship("User", foreign_keys=[user_id])
    course = db.relationship("Course")
    gifter = db.relationship("User", foreign_keys=[gifted_by])


class WatchHistory(db.Model):
    """One row per (student, course): rolled-up progress across the whole course."""

    __tablename__ = "watch_histories"

    watch_history_id = db.Column(db.Integer, primary_key=True)
    course_id = db.Column(db.Integer, db.ForeignKey("course.id"), nullable=False)
    student_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    completed_lesson = db.Column(db.Text, default="[]")  # JSON-encoded list of completed lesson ids
    course_progress = db.Column(db.Integer, nullable=False, default=0)  # percent, 0-100
    watching_lesson_id = db.Column(db.Integer, db.ForeignKey("lesson.id"))  # last-viewed lesson
    quiz_result = db.Column(db.Text)  # JSON-encoded {lesson_id: best_score}
    completed_date = db.Column(db.DateTime(timezone=True))
    date_added = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    date_updated = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    __table_args__ = (db.UniqueConstraint("student_id", "course_id", name="uq_watch_history_student_course"),)

    course = db.relationship("Course")
    student = db.relationship("User", foreign_keys=[student_id])
    watching_lesson = db.relationship("Lesson")


class WatchedDuration(db.Model):
    """Playback-position tracking for a single (student, lesson) pair."""

    __tablename__ = "watched_duration"

    watched_id = db.Column(db.Integer, primary_key=True)
    watched_student_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    watched_course_id = db.Column(db.Integer, db.ForeignKey("course.id"), nullable=False)
    watched_lesson_id = db.Column(db.Integer, db.ForeignKey("lesson.id"), nullable=False)
    current_duration = db.Column(db.Integer, nullable=False, default=0)  # seconds
    watched_counter = db.Column(db.Text)  # JSON-encoded watched segment ranges

    __table_args__ = (
        db.UniqueConstraint("watched_student_id", "watched_lesson_id", name="uq_watched_duration_student_lesson"),
    )

    student = db.relationship("User")
    course = db.relationship("Course")
    lesson = db.relationship("Lesson")
