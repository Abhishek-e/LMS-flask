from datetime import datetime, timezone

from app.extensions import db


class Payment(db.Model):
    __tablename__ = "payment"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    course_id = db.Column(db.Integer, db.ForeignKey("course.id"))  # exactly one of course_id/ebook_id is set
    ebook_id = db.Column(db.Integer, db.ForeignKey("ebooks.id"))
    payment_type = db.Column(db.String(50), nullable=False)  # stripe / razorpay / free
    amount = db.Column(db.Numeric(10, 2), nullable=False)
    admin_revenue = db.Column(db.Numeric(10, 2), nullable=False, default=0)
    instructor_revenue = db.Column(db.Numeric(10, 2), nullable=False, default=0)
    tax = db.Column(db.Numeric(10, 2), nullable=False, default=0)
    coupon = db.Column(db.String(255))
    instructor_payment_status = db.Column(db.Boolean, nullable=False, default=False)  # payout already issued
    transaction_id = db.Column(db.String(255))
    session_id = db.Column(db.String(255))  # gateway checkout session id
    date_added = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    last_modified = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    __table_args__ = (
        db.CheckConstraint(
            "(course_id IS NOT NULL AND ebook_id IS NULL) OR (course_id IS NULL AND ebook_id IS NOT NULL)",
            name="ck_payment_exactly_one_product",
        ),
    )

    user = db.relationship("User")
    course = db.relationship("Course")
    ebook = db.relationship("Ebook")


class Coupon(db.Model):
    __tablename__ = "coupons"

    id = db.Column(db.BigInteger, primary_key=True)
    code = db.Column(db.String(255), nullable=False, unique=True)
    discount_percentage = db.Column(db.Numeric(5, 2), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    expiry_date = db.Column(db.DateTime(timezone=True))


class Currency(db.Model):
    __tablename__ = "currency"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(255), nullable=False)
    code = db.Column(db.String(255), nullable=False, unique=True)
    symbol = db.Column(db.String(255), nullable=False)
    # Relative to the base currency courses are priced in (USD) — display-only conversion,
    # not what Stripe/Razorpay actually charge.
    exchange_rate = db.Column(db.Numeric(10, 4), nullable=False, default=1)
    stripe_supported = db.Column(db.Boolean, nullable=False, default=False)
    razorpay_supported = db.Column(db.Boolean, nullable=False, default=False)


class PaymentGateway(db.Model):
    """Admin on/off + test-mode toggle for a gateway. Actual API keys live in .env, never here."""

    __tablename__ = "payment_gateways"

    id = db.Column(db.Integer, primary_key=True)
    identifier = db.Column(db.String(255), nullable=False, unique=True)  # 'stripe' / 'razorpay'
    title = db.Column(db.String(255), nullable=False)
    description = db.Column(db.Text)
    enabled_test_mode = db.Column(db.Boolean, nullable=False, default=True)
    status = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )


class Payout(db.Model):
    __tablename__ = "payout"

    STATUS_PENDING = 0
    STATUS_APPROVED = 1
    STATUS_REJECTED = 2

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    payment_type = db.Column(db.String(255), nullable=False)  # payout method, e.g. bank_transfer
    amount = db.Column(db.Numeric(10, 2), nullable=False)
    status = db.Column(db.Integer, nullable=False, default=STATUS_PENDING)
    date_added = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    last_modified = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    user = db.relationship("User")
