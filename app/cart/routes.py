import json
from datetime import datetime, timezone

from flask import Blueprint, abort, flash, redirect, render_template, request, session, url_for
from flask_login import current_user, login_required

from app.extensions import db
from app.models.commerce import Coupon
from app.models.course import STATUS_ACTIVE, Course
from app.models.enrollment import Enrol
from app.utils import as_aware_utc

cart_bp = Blueprint("cart", __name__, template_folder="../templates/cart")


def cart_course_ids():
    return session.get("cart", [])


def cart_count():
    return len(cart_course_ids())


@cart_bp.route("/cart/add/<int:course_id>", methods=["POST"])
def add(course_id):
    course = Course.query.filter_by(id=course_id, status=STATUS_ACTIVE).first_or_404()
    if course.is_free_course:
        abort(400)

    if current_user.is_authenticated and Enrol.query.filter_by(user_id=current_user.id, course_id=course.id).first():
        flash("You're already enrolled in this course.", "info")
        return redirect(url_for("courses.detail", course_id=course.id, slug=course.slug))

    ids = cart_course_ids()
    if course.id not in ids:
        ids.append(course.id)
        session["cart"] = ids
        flash(f"Added “{course.title}” to your cart.", "success")
    return redirect(url_for("cart.view"))


@cart_bp.route("/cart/remove/<int:course_id>", methods=["POST"])
def remove(course_id):
    ids = [i for i in cart_course_ids() if i != course_id]
    session["cart"] = ids
    if not ids:
        session.pop("coupon_code", None)
    return redirect(url_for("cart.view"))


def cart_totals(courses):
    subtotal = sum((c.discounted_price if c.discount_flag else (c.price or 0)) or 0 for c in courses)

    coupon = None
    discount = 0
    coupon_code = session.get("coupon_code")
    if coupon_code:
        candidate = Coupon.query.filter_by(code=coupon_code).first()
        if candidate and (not candidate.expiry_date or as_aware_utc(candidate.expiry_date) >= datetime.now(timezone.utc)):
            coupon = candidate
            discount = subtotal * float(coupon.discount_percentage) / 100
        else:
            session.pop("coupon_code", None)

    total = max(subtotal - discount, 0)
    return subtotal, coupon, discount, total


@cart_bp.route("/cart")
def view():
    ids = cart_course_ids()
    courses = Course.query.filter(Course.id.in_(ids)).all() if ids else []
    courses.sort(key=lambda c: ids.index(c.id))

    subtotal, coupon, discount, total = cart_totals(courses)

    return render_template("cart/view.html", courses=courses, subtotal=subtotal, coupon=coupon, discount=discount, total=total)


@cart_bp.route("/cart/apply-coupon", methods=["POST"])
def apply_coupon():
    code = request.form.get("coupon_code", "").strip()
    coupon = Coupon.query.filter_by(code=code).first()
    if not coupon:
        flash("That coupon code isn't valid.", "danger")
    elif coupon.expiry_date and as_aware_utc(coupon.expiry_date) < datetime.now(timezone.utc):
        flash("That coupon has expired.", "danger")
    else:
        session["coupon_code"] = coupon.code
        flash(f"Coupon applied: {coupon.discount_percentage}% off.", "success")
    return redirect(url_for("cart.view"))


@cart_bp.route("/wishlist/toggle/<int:course_id>", methods=["POST"])
@login_required
def wishlist_toggle(course_id):
    Course.query.filter_by(id=course_id, status=STATUS_ACTIVE).first_or_404()

    ids = json.loads(current_user.wishlist) if current_user.wishlist else []
    if course_id in ids:
        ids.remove(course_id)
        flash("Removed from wishlist.", "info")
    else:
        ids.append(course_id)
        flash("Added to wishlist.", "success")
    current_user.wishlist = json.dumps(ids)
    db.session.commit()

    next_url = request.referrer if request.referrer and request.referrer.startswith(request.host_url) else None
    return redirect(next_url or url_for("courses.catalog"))


@cart_bp.route("/wishlist")
@login_required
def wishlist():
    ids = json.loads(current_user.wishlist) if current_user.wishlist else []
    courses = Course.query.filter(Course.id.in_(ids)).all() if ids else []
    return render_template("cart/wishlist.html", courses=courses)
