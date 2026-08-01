from datetime import datetime, timezone

from app.extensions import db

BLOG_STATUS_PENDING = "pending"
BLOG_STATUS_ACTIVE = "active"
BLOG_STATUS_INACTIVE = "inactive"


class Blog(db.Model):
    __tablename__ = "blogs"

    blog_id = db.Column(db.Integer, primary_key=True)
    blog_category_id = db.Column(db.Integer, db.ForeignKey("category.id"), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    title = db.Column(db.String(255), nullable=False)
    slug = db.Column(db.String(255), nullable=False, unique=True)
    keywords = db.Column(db.Text)  # SEO keywords
    description = db.Column(db.Text, nullable=False)  # HTML body
    thumbnail = db.Column(db.String(100))
    banner = db.Column(db.String(100))
    is_popular = db.Column(db.Boolean, nullable=False, default=False)
    status = db.Column(db.String(50), nullable=False, default=BLOG_STATUS_PENDING)
    added_date = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_date = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    # Blog posts share the site's one category tree (also used by courses and tutor
    # bookings) instead of keeping a separate blog-only taxonomy — see app/models/category.py.
    category = db.relationship("Category")
    author = db.relationship("User")
    comments = db.relationship("BlogComment", back_populates="blog", cascade="all, delete-orphan")


class BlogComment(db.Model):
    __tablename__ = "blog_comments"

    blog_comment_id = db.Column(db.Integer, primary_key=True)
    blog_id = db.Column(db.Integer, db.ForeignKey("blogs.blog_id"), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    parent_id = db.Column(db.Integer, db.ForeignKey("blog_comments.blog_comment_id"))  # threaded replies
    comment = db.Column(db.Text, nullable=False)
    added_date = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_date = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    blog = db.relationship("Blog", back_populates="comments")
    user = db.relationship("User")
    replies = db.relationship("BlogComment", backref=db.backref("parent", remote_side=[blog_comment_id]))
