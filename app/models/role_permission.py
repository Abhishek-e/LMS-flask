from datetime import datetime, timezone

from app.extensions import db

ROLE_ADMIN = 1
ROLE_STUDENT = 2


class Role(db.Model):
    __tablename__ = "role"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(255), nullable=False, unique=True)
    date_added = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    last_modified = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    users = db.relationship("User", back_populates="role")

    def __repr__(self):
        return f"<Role {self.name}>"


class Permission(db.Model):
    """Grants a sub-admin (role_id=ROLE_ADMIN) access to a restricted set of admin sections."""

    __tablename__ = "permissions"

    id = db.Column(db.BigInteger, primary_key=True)
    admin_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, unique=True)
    permissions = db.Column(db.Text)  # JSON-encoded list of allowed admin section identifiers

    admin = db.relationship("User", back_populates="permission_grant")
