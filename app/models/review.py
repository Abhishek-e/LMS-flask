from datetime import datetime, timezone

from app.extensions import db


class Rating(db.Model):
    """A course rating+review (ratable_type='course'), or an admin-curated homepage
    testimonial when is_featured=True (in which case ratable_id/ratable_type are unset).
    """

    __tablename__ = "rating"

    id = db.Column(db.Integer, primary_key=True)
    rating = db.Column(db.Float, nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    review = db.Column(db.Text)
    ratable_id = db.Column(db.Integer)
    ratable_type = db.Column(db.String(50))
    is_featured = db.Column(db.Boolean, nullable=False, default=False)  # shown as a curated homepage testimonial
    date_added = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    last_modified = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    user = db.relationship("User")


class Comment(db.Model):
    """Generic polymorphic comment table, kept for schema completeness (unused by any
    current feature — blog posts use the separate BlogComment table instead)."""

    __tablename__ = "comment"

    id = db.Column(db.Integer, primary_key=True)
    body = db.Column(db.Text, nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    commentable_id = db.Column(db.Integer)
    commentable_type = db.Column(db.String(50))
    date_added = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    last_modified = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    user = db.relationship("User")


class InstructorFollowing(db.Model):
    """A student following an instructor. Row existence == following; unfollow deletes the row."""

    __tablename__ = "instructor_followings"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    instructor_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    __table_args__ = (db.UniqueConstraint("user_id", "instructor_id", name="uq_following_user_instructor"),)

    user = db.relationship("User", foreign_keys=[user_id])
    instructor = db.relationship("User", foreign_keys=[instructor_id])
