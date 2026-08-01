from flask import Blueprint, current_app, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.checkout.service import fulfil_ebook_order
from app.models.ebook import EBOOK_STATUS_ACTIVE, Ebook, EbookPurchase

ebooks_bp = Blueprint("ebooks", __name__, template_folder="../templates/ebooks")


@ebooks_bp.route("/ebooks")
def catalog():
    items = Ebook.query.filter_by(status=EBOOK_STATUS_ACTIVE).order_by(Ebook.date_added.desc()).all()
    return render_template("ebooks/catalog.html", ebooks=items)


@ebooks_bp.route("/ebook/<int:ebook_id>/<slug>")
def detail(ebook_id, slug):
    ebook = Ebook.query.filter_by(id=ebook_id, status=EBOOK_STATUS_ACTIVE).first_or_404()
    owned = current_user.is_authenticated and EbookPurchase.query.filter_by(user_id=current_user.id, ebook_id=ebook.id).first() is not None
    return render_template("ebooks/detail.html", ebook=ebook, owned=owned)


@ebooks_bp.route("/ebook/<int:ebook_id>/buy-free", methods=["POST"])
@login_required
def buy_free(ebook_id):
    ebook = Ebook.query.filter_by(id=ebook_id, status=EBOOK_STATUS_ACTIVE).first_or_404()
    if not ebook.is_free:
        return redirect(url_for("ebooks.detail", ebook_id=ebook.id, slug=ebook.slug))

    if not EbookPurchase.query.filter_by(user_id=current_user.id, ebook_id=ebook.id).first():
        fulfil_ebook_order(current_user, ebook, "free", session_id=f"free-{current_user.id}-{ebook.id}")
        flash(f"“{ebook.title}” added to your library!", "success")

    return redirect(url_for("ebooks.detail", ebook_id=ebook.id, slug=ebook.slug))


@ebooks_bp.route("/ebook/<int:ebook_id>/stripe", methods=["POST"])
@login_required
def stripe_start(ebook_id):
    import stripe

    ebook = Ebook.query.filter_by(id=ebook_id, status=EBOOK_STATUS_ACTIVE).first_or_404()
    stripe.api_key = current_app.config.get("STRIPE_SECRET_KEY")
    if not stripe.api_key:
        flash("Stripe isn't configured on this server yet.", "danger")
        return redirect(url_for("ebooks.detail", ebook_id=ebook.id, slug=ebook.slug))

    amount = ebook.discounted_price if ebook.discount_flag else ebook.price
    try:
        checkout_session = stripe.checkout.Session.create(
            mode="payment",
            line_items=[{"price_data": {"currency": "usd", "product_data": {"name": ebook.title}, "unit_amount": int(round(amount * 100))}, "quantity": 1}],
            customer_email=current_user.email,
            success_url=url_for("ebooks.stripe_success", ebook_id=ebook.id, _external=True) + "?session_id={CHECKOUT_SESSION_ID}",
            cancel_url=url_for("ebooks.detail", ebook_id=ebook.id, slug=ebook.slug, _external=True),
        )
    except Exception:
        current_app.logger.exception("Stripe eBook checkout session creation failed")
        flash("Couldn't start Stripe checkout. Please try again.", "danger")
        return redirect(url_for("ebooks.detail", ebook_id=ebook.id, slug=ebook.slug))

    return redirect(checkout_session.url, code=303)


@ebooks_bp.route("/ebook/<int:ebook_id>/stripe/success")
@login_required
def stripe_success(ebook_id):
    import stripe

    ebook = Ebook.query.filter_by(id=ebook_id, status=EBOOK_STATUS_ACTIVE).first_or_404()
    stripe.api_key = current_app.config.get("STRIPE_SECRET_KEY")
    session_id = request.args.get("session_id")
    if not session_id:
        return redirect(url_for("ebooks.detail", ebook_id=ebook.id, slug=ebook.slug))

    try:
        checkout_session = stripe.checkout.Session.retrieve(session_id)
    except Exception:
        current_app.logger.exception("Stripe eBook session retrieval failed")
        flash("Couldn't verify that payment. Contact support if you were charged.", "danger")
        return redirect(url_for("ebooks.detail", ebook_id=ebook.id, slug=ebook.slug))

    if checkout_session.payment_status != "paid":
        flash("That payment hasn't completed yet.", "warning")
        return redirect(url_for("ebooks.detail", ebook_id=ebook.id, slug=ebook.slug))

    fulfil_ebook_order(current_user, ebook, "stripe", session_id=session_id)
    flash(f"“{ebook.title}” added to your library!", "success")
    return redirect(url_for("ebooks.detail", ebook_id=ebook.id, slug=ebook.slug))


@ebooks_bp.route("/ebook/<int:ebook_id>/razorpay", methods=["POST"])
@login_required
def razorpay_start(ebook_id):
    import razorpay

    ebook = Ebook.query.filter_by(id=ebook_id, status=EBOOK_STATUS_ACTIVE).first_or_404()
    key_id = current_app.config.get("RAZORPAY_KEY_ID")
    key_secret = current_app.config.get("RAZORPAY_KEY_SECRET")
    if not key_id or not key_secret:
        flash("Razorpay isn't configured on this server yet.", "danger")
        return redirect(url_for("ebooks.detail", ebook_id=ebook.id, slug=ebook.slug))

    amount = ebook.discounted_price if ebook.discount_flag else ebook.price
    client = razorpay.Client(auth=(key_id, key_secret))
    try:
        order = client.order.create({"amount": int(round(amount * 100)), "currency": "INR", "notes": {"user_id": str(current_user.id), "ebook_id": str(ebook.id)}})
    except Exception:
        current_app.logger.exception("Razorpay eBook order creation failed")
        flash("Couldn't start Razorpay checkout. Please try again.", "danger")
        return redirect(url_for("ebooks.detail", ebook_id=ebook.id, slug=ebook.slug))

    return render_template("ebooks/razorpay_pay.html", order=order, key_id=key_id, amount=amount, ebook=ebook)


@ebooks_bp.route("/ebook/<int:ebook_id>/razorpay/verify", methods=["POST"])
@login_required
def razorpay_verify(ebook_id):
    import razorpay

    ebook = Ebook.query.filter_by(id=ebook_id, status=EBOOK_STATUS_ACTIVE).first_or_404()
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
        return redirect(url_for("ebooks.detail", ebook_id=ebook.id, slug=ebook.slug))

    fulfil_ebook_order(current_user, ebook, "razorpay", session_id=params["razorpay_order_id"])
    flash(f"“{ebook.title}” added to your library!", "success")
    return redirect(url_for("ebooks.detail", ebook_id=ebook.id, slug=ebook.slug))
