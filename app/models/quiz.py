from datetime import datetime, timezone

from app.extensions import db


class Question(db.Model):
    __tablename__ = "question"

    id = db.Column(db.Integer, primary_key=True)
    lesson_id = db.Column("quiz_id", db.Integer, db.ForeignKey("lesson.id"), nullable=False)
    title = db.Column(db.Text, nullable=False)
    type = db.Column(db.String(255), nullable=False, default="radio")  # radio (single) / checkbox (multi)
    number_of_options = db.Column(db.Integer, nullable=False, default=4)
    options = db.Column(db.Text, nullable=False)  # JSON-encoded list of option strings
    correct_answers = db.Column(db.Text, nullable=False)  # JSON-encoded list of correct option indexes
    order = db.Column(db.Integer, nullable=False, default=0)

    quiz_lesson = db.relationship("Lesson", back_populates="questions")


class QuizResult(db.Model):
    __tablename__ = "quiz_results"

    quiz_result_id = db.Column(db.Integer, primary_key=True)
    lesson_id = db.Column("quiz_id", db.Integer, db.ForeignKey("lesson.id"), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    user_answers = db.Column(db.Text, nullable=False)  # JSON-encoded {question_id: [selected_indexes]}
    correct_answers = db.Column(db.Text, nullable=False)  # JSON-encoded snapshot at attempt time
    total_obtained_marks = db.Column(db.Float, nullable=False, default=0)
    is_submitted = db.Column(db.Boolean, nullable=False, default=False)
    date_added = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    date_updated = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    quiz_lesson = db.relationship("Lesson")
    user = db.relationship("User")
