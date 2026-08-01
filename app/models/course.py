from datetime import datetime, timezone

from app.extensions import db

COURSE_TYPE_GENERAL = "general"

STATUS_DRAFT = "draft"
STATUS_PENDING = "pending"
STATUS_ACTIVE = "active"


class Course(db.Model):
    __tablename__ = "course"

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(255), nullable=False)
    short_description = db.Column(db.Text)
    description = db.Column(db.Text)
    outcomes = db.Column(db.Text)  # JSON-encoded list of learning outcomes
    requirements = db.Column(db.Text)  # JSON-encoded list of prerequisites
    faqs = db.Column(db.Text, default="[]")  # JSON-encoded list of {question, answer}
    language = db.Column(db.String(255))
    level = db.Column(db.String(50))  # beginner / intermediate / advanced
    category_id = db.Column(db.Integer, db.ForeignKey("category.id"))
    sub_category_id = db.Column(db.Integer, db.ForeignKey("category.id"))
    section = db.Column(db.Text)  # legacy free-text field, unrelated to the Section (curriculum) table

    price = db.Column(db.Float)
    discount_flag = db.Column(db.Boolean, nullable=False, default=False)
    discounted_price = db.Column(db.Float)
    is_free_course = db.Column(db.Boolean, nullable=False, default=False)

    creator = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    instructor_ids_csv = db.Column("user_id", db.String(255))  # comma-separated co-instructor user ids, used when multi_instructor is set
    multi_instructor = db.Column(db.Boolean, nullable=False, default=False)

    thumbnail = db.Column(db.String(255))
    upcoming_image_thumbnail = db.Column(db.String(255))
    video_url = db.Column(db.String(255))  # promo/overview video
    course_overview_provider = db.Column(db.String(255))  # youtube / vimeo / upload

    course_type = db.Column(db.String(255), nullable=False, default=COURSE_TYPE_GENERAL)
    status = db.Column(db.String(255), nullable=False, default=STATUS_DRAFT)
    is_top_course = db.Column(db.Boolean, nullable=False, default=False)
    is_admin = db.Column(db.Boolean, nullable=False, default=False)  # created directly by an admin, not an instructor

    enable_drip_content = db.Column(db.Boolean, nullable=False, default=False)
    expiry_period = db.Column(db.Integer)  # days the enrollment stays valid; null/0 = lifetime
    publish_date = db.Column(db.DateTime(timezone=True))

    meta_keywords = db.Column(db.Text)
    meta_description = db.Column(db.Text)

    date_added = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    last_modified = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    category = db.relationship("Category", foreign_keys=[category_id])
    sub_category = db.relationship("Category", foreign_keys=[sub_category_id])
    instructor = db.relationship("User", foreign_keys=[creator])
    curriculum_sections = db.relationship("Section", back_populates="course", order_by="Section.order", cascade="all, delete-orphan")
    lessons = db.relationship("Lesson", back_populates="course", cascade="all, delete-orphan")
    custom_fields = db.relationship("CustomField", back_populates="course", order_by="CustomField.sorting", cascade="all, delete-orphan")

    @property
    def slug(self):
        """Cosmetic, SEO-friendly URL segment derived from the title. Not stored or unique —
        `id` is the real lookup key, this just makes the URL readable."""
        import re

        return re.sub(r"[^a-z0-9]+", "-", (self.title or "").lower()).strip("-") or "course"

    def __repr__(self):
        return f"<Course {self.title}>"


class CustomField(db.Model):
    """Extra content blocks on the course detail page's 'Additional Info' tab (text/image/video/gallery/faq)."""

    __tablename__ = "custom_fields"

    id = db.Column(db.Integer, primary_key=True)
    course_id = db.Column(db.Integer, db.ForeignKey("course.id"), nullable=False)
    custom_type = db.Column(db.String(255), nullable=False)
    custom_title = db.Column(db.String(255))
    custom_field = db.Column(db.Text)  # content, shape depends on custom_type
    sorting = db.Column(db.Integer, nullable=False, default=0)
    created_at = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    course = db.relationship("Course", back_populates="custom_fields")


class Tag(db.Model):
    __tablename__ = "tag"

    id = db.Column(db.Integer, primary_key=True)
    tag = db.Column(db.String(255), nullable=False)
    tagable_id = db.Column(db.Integer, nullable=False)
    tagable_type = db.Column(db.String(255), nullable=False)
    date_added = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    last_modified = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )
