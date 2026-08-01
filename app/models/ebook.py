from datetime import datetime, timezone

from app.extensions import db

EBOOK_STATUS_DRAFT = "draft"
EBOOK_STATUS_ACTIVE = "active"


class Ebook(db.Model):
    """An instructor-authored eBook sold as its own product, separate from courses."""

    __tablename__ = "ebooks"

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(255), nullable=False)
    description = db.Column(db.Text)
    cover_image = db.Column(db.String(255))
    file_url = db.Column(db.String(255))

    price = db.Column(db.Float, nullable=False, default=0)
    discount_flag = db.Column(db.Boolean, nullable=False, default=False)
    discounted_price = db.Column(db.Float)
    is_free = db.Column(db.Boolean, nullable=False, default=False)

    category_id = db.Column(db.Integer, db.ForeignKey("category.id"))
    creator = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    status = db.Column(db.String(255), nullable=False, default=EBOOK_STATUS_DRAFT)

    date_added = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    last_modified = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    category = db.relationship("Category")
    instructor = db.relationship("User")

    @property
    def slug(self):
        import re

        return re.sub(r"[^a-z0-9]+", "-", (self.title or "").lower()).strip("-") or "ebook"

    def __repr__(self):
        return f"<Ebook {self.title}>"


class EbookPurchase(db.Model):
    """One row per (student, ebook): proof of ownership, mirroring Enrol for courses."""

    __tablename__ = "ebook_purchases"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    ebook_id = db.Column(db.Integer, db.ForeignKey("ebooks.id"), nullable=False)
    date_added = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    __table_args__ = (db.UniqueConstraint("user_id", "ebook_id", name="uq_ebook_purchase_user_ebook"),)

    user = db.relationship("User")
    ebook = db.relationship("Ebook")
