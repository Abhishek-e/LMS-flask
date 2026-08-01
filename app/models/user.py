from datetime import datetime, timezone

from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from app.extensions import db, login_manager
from app.models.role_permission import ROLE_ADMIN


class User(UserMixin, db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    first_name = db.Column(db.String(255))
    last_name = db.Column(db.String(255))
    email = db.Column(db.String(255), nullable=False, unique=True, index=True)
    phone = db.Column(db.String(255))
    address = db.Column(db.String(255))
    password = db.Column(db.String(255), nullable=True)  # null for Google-only accounts
    google_id = db.Column(db.String(255), unique=True, index=True, nullable=True)
    skills = db.Column(db.Text, default="")
    social_links = db.Column(db.Text)  # JSON-encoded {platform: url}
    biography = db.Column(db.Text)
    role_id = db.Column(db.Integer, db.ForeignKey("role.id"), nullable=False)
    wishlist = db.Column(db.Text)  # JSON-encoded list of course ids
    title = db.Column(db.Text)  # instructor headline, e.g. "Senior Web Developer"
    payment_keys = db.Column(db.Text, default="")  # JSON-encoded payout account details
    verification_code = db.Column(db.String(255))  # email verification / password reset token
    status = db.Column(db.Integer, nullable=False, default=1)  # 1=active, 0=inactive
    is_instructor = db.Column(db.Boolean, nullable=False, default=False)
    is_affiliate = db.Column(db.Boolean, nullable=False, default=False)
    affiliate_code = db.Column(db.String(20), unique=True)
    image = db.Column(db.String(255))
    date_added = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    last_modified = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    role = db.relationship("Role", back_populates="users")
    permission_grant = db.relationship("Permission", back_populates="admin", uselist=False)

    def set_password(self, raw_password):
        self.password = generate_password_hash(raw_password)

    def check_password(self, raw_password):
        if not self.password:
            return False
        return check_password_hash(self.password, raw_password)

    @property
    def full_name(self):
        return f"{self.first_name or ''} {self.last_name or ''}".strip()

    @property
    def is_admin(self):
        return self.role_id == ROLE_ADMIN

    def __repr__(self):
        return f"<User {self.email}>"


@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))
