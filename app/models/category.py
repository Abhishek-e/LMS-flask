from datetime import datetime, timezone

from app.extensions import db


class Category(db.Model):
    __tablename__ = "category"

    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(255))
    name = db.Column(db.String(255), nullable=False)
    parent = db.Column(db.Integer, db.ForeignKey("category.id"))
    slug = db.Column(db.String(255), nullable=False, unique=True)
    font_awesome_class = db.Column(db.String(255))
    thumbnail = db.Column(db.String(255))
    sub_category_thumbnail = db.Column(db.String(255))
    date_added = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    last_modified = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    subcategories = db.relationship("Category", backref=db.backref("parent_category", remote_side=[id]))

    def __repr__(self):
        return f"<Category {self.name}>"
