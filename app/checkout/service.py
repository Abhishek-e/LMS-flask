from decimal import Decimal

from app.extensions import db
from app.models.commerce import Coupon, Payment
from app.models.content import Settings
from app.models.ebook import EbookPurchase
from app.models.enrollment import Enrol


def _setting_decimal(key, default):
    row = Settings.query.filter_by(key=key).first()
    if not row or row.value in (None, ""):
        return Decimal(default)
    try:
        return Decimal(row.value)
    except Exception:
        return Decimal(default)


def get_revenue_share():
    """Percentage of net revenue (after tax) that goes to the instructor."""
    return _setting_decimal("instructor_revenue_share", "70")


def get_tax_rate():
    return _setting_decimal("tax_rate", "0")


def fulfil_order(user, courses, payment_type, session_id, coupon_code=None):
    """Create one Payment + one Enrol row per course in a completed order.

    Idempotent per (user, course): re-delivering the same gateway success callback
    (e.g. a user refreshing the success page) won't double-enroll or double-record revenue.
    """
    share = get_revenue_share()
    tax_rate = get_tax_rate()

    coupon = Coupon.query.filter_by(code=coupon_code).first() if coupon_code else None

    enrolled = []
    for course in courses:
        if Enrol.query.filter_by(user_id=user.id, course_id=course.id).first():
            continue

        gross = Decimal(str(course.discounted_price if course.discount_flag else (course.price or 0)))
        if coupon:
            gross = gross * (Decimal("100") - Decimal(str(coupon.discount_percentage))) / Decimal("100")
        gross = gross.quantize(Decimal("0.01"))

        tax = (gross * tax_rate / Decimal("100")).quantize(Decimal("0.01"))
        net = gross - tax
        instructor_revenue = (net * share / Decimal("100")).quantize(Decimal("0.01"))
        admin_revenue = net - instructor_revenue

        db.session.add(
            Payment(
                user_id=user.id,
                course_id=course.id,
                payment_type=payment_type,
                amount=gross,
                admin_revenue=admin_revenue,
                instructor_revenue=instructor_revenue,
                tax=tax,
                coupon=coupon_code,
                transaction_id=session_id,
                session_id=session_id,
            )
        )
        db.session.add(Enrol(user_id=user.id, course_id=course.id))
        enrolled.append(course)

    db.session.commit()
    return enrolled


def fulfil_ebook_order(user, ebook, payment_type, session_id):
    """Same accounting as fulfil_order, for a single eBook. No coupon support for eBooks
    (not requested) and always exactly one eBook per order (no eBook cart — see
    app/instructor/routes.py:ebook_buy for why this is a direct buy-now flow instead)."""
    if EbookPurchase.query.filter_by(user_id=user.id, ebook_id=ebook.id).first():
        return None

    share = get_revenue_share()
    tax_rate = get_tax_rate()

    gross = Decimal(str(ebook.discounted_price if ebook.discount_flag else (ebook.price or 0))).quantize(Decimal("0.01"))
    tax = (gross * tax_rate / Decimal("100")).quantize(Decimal("0.01"))
    net = gross - tax
    instructor_revenue = (net * share / Decimal("100")).quantize(Decimal("0.01"))
    admin_revenue = net - instructor_revenue

    db.session.add(
        Payment(
            user_id=user.id,
            ebook_id=ebook.id,
            payment_type=payment_type,
            amount=gross,
            admin_revenue=admin_revenue,
            instructor_revenue=instructor_revenue,
            tax=tax,
            transaction_id=session_id,
            session_id=session_id,
        )
    )
    db.session.add(EbookPurchase(user_id=user.id, ebook_id=ebook.id))
    db.session.commit()
    return ebook
