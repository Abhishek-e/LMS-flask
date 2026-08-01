from datetime import datetime, timezone

from app.extensions import db

LESSON_TYPE_VIDEO = "video"
LESSON_TYPE_TEXT = "text"
LESSON_TYPE_QUIZ = "quiz"
LESSON_TYPE_DOCUMENT = "document"


class Section(db.Model):
    """A curriculum grouping of lessons within a course."""

    __tablename__ = "section"

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(255), nullable=False)
    course_id = db.Column(db.Integer, db.ForeignKey("course.id"), nullable=False)
    order = db.Column(db.Integer, nullable=False, default=0)
    start_date = db.Column(db.DateTime(timezone=True))  # study-plan window, independent of drip content
    end_date = db.Column(db.DateTime(timezone=True))
    restricted_by = db.Column(db.String(255))

    course = db.relationship("Course", back_populates="curriculum_sections")
    lessons = db.relationship("Lesson", back_populates="section", order_by="Lesson.order", cascade="all, delete-orphan")


class Lesson(db.Model):
    """A single unit of content within a course: video, text, document, or quiz.

    When lesson_type='quiz', this row IS the quiz — Question.lesson_id and QuizResult.lesson_id
    reference it (the underlying DB column stays quiz_id for schema continuity).
    """

    __tablename__ = "lesson"

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(255), nullable=False)
    course_id = db.Column(db.Integer, db.ForeignKey("course.id"), nullable=False)
    section_id = db.Column(db.Integer, db.ForeignKey("section.id"), nullable=False)
    order = db.Column(db.Integer, nullable=False, default=0)
    lesson_type = db.Column(db.String(255), nullable=False, default=LESSON_TYPE_VIDEO)
    is_free = db.Column(db.Boolean, nullable=False, default=False)  # previewable without enrolling
    duration = db.Column(db.String(255))  # display duration, e.g. "12:34"

    video_type = db.Column(db.String(255))  # youtube / vimeo / upload / cloud
    video_url = db.Column(db.String(255))
    cloud_video_id = db.Column(db.Integer)
    video_type_for_mobile_application = db.Column(db.String(255))
    video_url_for_mobile_application = db.Column(db.String(255))
    duration_for_mobile_application = db.Column(db.String(255))
    audio_url = db.Column(db.String(400))

    attachment = db.Column(db.Text)
    attachment_type = db.Column(db.String(255))
    caption = db.Column(db.String(255))
    summary = db.Column(db.Text)

    quiz_attempt = db.Column(db.Integer, nullable=False, default=0)  # max attempts allowed, 0 = unlimited
    quiz_time_limit = db.Column(db.Integer)  # minutes; null/0 = untimed

    date_added = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    last_modified = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    course = db.relationship("Course", back_populates="lessons")
    section = db.relationship("Section", back_populates="lessons")
    resource_files = db.relationship("ResourceFile", back_populates="lesson", cascade="all, delete-orphan")
    questions = db.relationship(
        "Question", back_populates="quiz_lesson", order_by="Question.order", cascade="all, delete-orphan"
    )

    def __repr__(self):
        return f"<Lesson {self.title} ({self.lesson_type})>"


class ResourceFile(db.Model):
    """A downloadable attachment on a lesson (in addition to its main video/content)."""

    __tablename__ = "resource_files"

    id = db.Column(db.Integer, primary_key=True)
    lesson_id = db.Column(db.Integer, db.ForeignKey("lesson.id"), nullable=False)
    title = db.Column(db.String(255))
    file_name = db.Column(db.String(255), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    lesson = db.relationship("Lesson", back_populates="resource_files")
