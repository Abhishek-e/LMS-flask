from flask import Blueprint, current_app, flash, redirect, render_template, request, session, url_for
from flask_login import current_user, login_required

from app.cart.routes import cart_course_ids, cart_totals
from app.checkout.service import fulfil_order
from app.models.course import Course

checkout_bp = Blueprint("checkout", __name__, template_folder="../templates/checkout")


def _cart_courses():
    ids = cart_course_ids()
    courses = Course.query.filter(Course.id.in_(ids)).all() if ids else []
    courses.sort(key=lambda c: ids.index(c.id))
    return courses


def _clear_cart():
    session.pop("cart", None)
    session.pop("coupon_code", None)


@checkout_bp.route("/checkout")
@login_required
def checkout():
    courses = _cart_courses()
    if not courses:
        flash("Your cart is empty.", "info")
        return redirect(url_for("cart.view"))

    subtotal, coupon, discount, total = cart_totals(courses)

    return render_template(
        "checkout/checkout.html",
        courses=courses,
        subtotal=subtotal,
        coupon=coupon,
        discount=discount,
        total=total,
        stripe_enabled=bool(current_app.config.get("STRIPE_SECRET_KEY")),
        razorpay_enabled=bool(current_app.config.get("RAZORPAY_KEY_ID")),
    )


def _fulfil_and_redirect(payment_type, session_id, courses, coupon):
    fulfil_order(current_user, courses, payment_type, session_id=session_id, coupon_code=coupon.code if coupon else None)
    _clear_cart()
    flash("Payment successful — you're enrolled!", "success")
    return redirect(url_for("dashboard.my_courses"))


@checkout_bp.route("/checkout/stripe", methods=["POST"])
@login_required
def stripe_start():
    import stripe

    courses = _cart_courses()
    if not courses:
        return redirect(url_for("cart.view"))

    stripe.api_key = current_app.config.get("STRIPE_SECRET_KEY")
    if not stripe.api_key:
        flash("Stripe isn't configured on this server yet.", "danger")
        return redirect(url_for("checkout.checkout"))

    subtotal, coupon, discount, total = cart_totals(courses)
    if total <= 0:
        return _fulfil_and_redirect("stripe", session_id=f"free-{current_user.id}-{'-'.join(str(c.id) for c in courses)}", courses=courses, coupon=coupon)

    per_course_amount = total / len(courses)
    line_items = [
        {
            "price_data": {
                "currency": "usd",
                "product_data": {"name": course.title},
                "unit_amount": int(round(per_course_amount * 100)),
            },
            "quantity": 1,
        }
        for course in courses
    ]

    try:
        checkout_session = stripe.checkout.Session.create(
            mode="payment",
            line_items=line_items,
            customer_email=current_user.email,
            success_url=url_for("checkout.stripe_success", _external=True) + "?session_id={CHECKOUT_SESSION_ID}",
            cancel_url=url_for("checkout.checkout", _external=True),
            metadata={
                "user_id": current_user.id,
                "course_ids": ",".join(str(c.id) for c in courses),
                "coupon_code": coupon.code if coupon else "",
            },
        )
    except Exception:
        current_app.logger.exception("Stripe checkout session creation failed")
        flash("Couldn't start Stripe checkout. Please try again.", "danger")
        return redirect(url_for("checkout.checkout"))

    return redirect(checkout_session.url, code=303)


@checkout_bp.route("/checkout/stripe/success")
@login_required
def stripe_success():
    import stripe

    stripe.api_key = current_app.config.get("STRIPE_SECRET_KEY")
    session_id = request.args.get("session_id")
    if not session_id:
        return redirect(url_for("checkout.checkout"))

    try:
        checkout_session = stripe.checkout.Session.retrieve(session_id)
    except Exception:
        current_app.logger.exception("Stripe session retrieval failed")
        flash("Couldn't verify that payment. Contact support if you were charged.", "danger")
        return redirect(url_for("checkout.checkout"))

    if checkout_session.payment_status != "paid":
        flash("That payment hasn't completed yet.", "warning")
        return redirect(url_for("checkout.checkout"))

    course_ids = [int(i) for i in checkout_session.metadata.get("course_ids", "").split(",") if i]
    courses = Course.query.filter(Course.id.in_(course_ids)).all()
    from app.models.commerce import Coupon

    coupon_code = checkout_session.metadata.get("coupon_code") or None
    coupon = Coupon.query.filter_by(code=coupon_code).first() if coupon_code else None

    return _fulfil_and_redirect("stripe", session_id=session_id, courses=courses, coupon=coupon)


@checkout_bp.route("/checkout/razorpay", methods=["POST"])
@login_required
def razorpay_start():
    import razorpay

    courses = _cart_courses()
    if not courses:
        return redirect(url_for("cart.view"))

    key_id = current_app.config.get("RAZORPAY_KEY_ID")
    key_secret = current_app.config.get("RAZORPAY_KEY_SECRET")
    if not key_id or not key_secret:
        flash("Razorpay isn't configured on this server yet.", "danger")
        return redirect(url_for("checkout.checkout"))

    subtotal, coupon, discount, total = cart_totals(courses)
    if total <= 0:
        return _fulfil_and_redirect("razorpay", session_id=f"free-{current_user.id}-{'-'.join(str(c.id) for c in courses)}", courses=courses, coupon=coupon)

    client = razorpay.Client(auth=(key_id, key_secret))
    try:
        order = client.order.create(
            {
                "amount": int(round(total * 100)),
                "currency": "INR",
                "notes": {
                    "user_id": str(current_user.id),
                    "course_ids": ",".join(str(c.id) for c in courses),
                    "coupon_code": coupon.code if coupon else "",
                },
            }
        )
    except Exception:
        current_app.logger.exception("Razorpay order creation failed")
        flash("Couldn't start Razorpay checkout. Please try again.", "danger")
        return redirect(url_for("checkout.checkout"))

    return render_template(
        "checkout/razorpay_pay.html",
        order=order,
        key_id=key_id,
        amount=total,
        courses=courses,
    )


@checkout_bp.route("/checkout/razorpay/verify", methods=["POST"])
@login_required
def razorpay_verify():
    import razorpay

    key_id = current_app.config.get("RAZORPAY_KEY_ID")
    key_secret = current_app.config.get("RAZORPAY_KEY_SECRET")
    client = razorpay.Client(auth=(key_id, key_secret))

    params = {
        "razorpay_order_id": request.form.get("razorpay_order_id"),
        "razorpay_payment_id": request.form.get("razorpay_payment_id"),
        "razorpay_signature": request.form.get("razorpay_signature"),
    }

    try:
        client.utility.verify_payment_signature(params)
    except razorpay.errors.SignatureVerificationError:
        flash("Payment verification failed. Contact support if you were charged.", "danger")
        return redirect(url_for("checkout.checkout"))

    order = client.order.fetch(params["razorpay_order_id"])
    notes = order.get("notes", {})
    course_ids = [int(i) for i in notes.get("course_ids", "").split(",") if i]
    courses = Course.query.filter(Course.id.in_(course_ids)).all()
    from app.models.commerce import Coupon

    coupon_code = notes.get("coupon_code") or None
    coupon = Coupon.query.filter_by(code=coupon_code).first() if coupon_code else None

    return _fulfil_and_redirect("razorpay", session_id=params["razorpay_order_id"], courses=courses, coupon=coupon)
