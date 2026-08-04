import json
import re
import secrets
import string
from datetime import datetime, timedelta, timezone
from functools import wraps

import openpyxl
from flask import Blueprint, abort, current_app, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import extract, func, or_

from app.extensions import db
from app.models.blog import Blog
from app.models.booking import BOOKING_CANCELLED, BOOKING_COMPLETED, BOOKING_CONFIRMED, TutorBooking
from app.models.category import Category
from app.models.commerce import Coupon, Currency, Payment, PaymentGateway, Payout
from app.models.content import Settings
from app.models.course import STATUS_DRAFT, Course
from app.models.ebook import EBOOK_STATUS_ACTIVE, EBOOK_STATUS_DRAFT, Ebook, EbookPurchase
from app.models.enrollment import Enrol
from app.models.live_class import LiveClass
from app.models.review import Rating
from app.models.role_permission import ROLE_ADMIN, ROLE_STUDENT
from app.models.user import User

admin_bp = Blueprint("admin", __name__, template_folder="../templates/admin")


def admin_required(view):
    @wraps(view)
    @login_required
    def wrapped(*args, **kwargs):
        if not current_user.is_admin:
            abort(403)
        return view(*args, **kwargs)

    return wrapped


def _get_setting(key, default=None):
    row = Settings.query.filter_by(key=key).first()
    return row.value if row and row.value is not None else default


def _set_setting(key, value):
    row = Settings.query.filter_by(key=key).first()
    if row:
        row.value = value
    else:
        db.session.add(Settings(key=key, value=value))


# ---------------------------------------------------------------- overview

@admin_bp.route("/admin")
@admin_required
def overview():
    total_courses = Course.query.count()
    total_instructors = User.query.filter_by(is_instructor=True).count()
    total_students = User.query.filter_by(role_id=ROLE_STUDENT, is_instructor=False).count()
    total_ebooks = Ebook.query.count()
    total_live_classes = LiveClass.query.count()
    total_coupons = Coupon.query.count()

    admin_revenue = float(db.session.query(func.coalesce(func.sum(Payment.admin_revenue), 0)).scalar() or 0)
    instructor_revenue = float(db.session.query(func.coalesce(func.sum(Payment.instructor_revenue), 0)).scalar() or 0)

    since = datetime.now(timezone.utc) - timedelta(days=180)
    year_col = extract("year", Payment.date_added)
    month_col = extract("month", Payment.date_added)
    monthly_rows = (
        db.session.query(year_col, month_col, func.coalesce(func.sum(Payment.amount), 0))
        .filter(Payment.date_added >= since)
        .group_by(year_col, month_col)
        .order_by(year_col, month_col)
        .all()
    )
    earnings_series = [
        {"label": datetime(int(yr), int(mo), 1).strftime("%b %Y"), "value": float(total)}
        for yr, mo, total in monthly_rows
    ]
    max_earning = max((row["value"] for row in earnings_series), default=0) or 1

    recent_enrollments = Enrol.query.order_by(Enrol.date_added.desc()).limit(6).all()
    recent_payments = Payment.query.order_by(Payment.date_added.desc()).limit(6).all()

    return render_template(
        "admin/overview.html",
        total_courses=total_courses,
        total_instructors=total_instructors,
        total_students=total_students,
        total_ebooks=total_ebooks,
        total_live_classes=total_live_classes,
        total_coupons=total_coupons,
        admin_revenue=admin_revenue,
        instructor_revenue=instructor_revenue,
        total_revenue=admin_revenue + instructor_revenue,
        earnings_series=earnings_series,
        max_earning=max_earning,
        recent_enrollments=recent_enrollments,
        recent_payments=recent_payments,
    )


# ---------------------------------------------------------------- courses

@admin_bp.route("/admin/courses")
@admin_required
def courses():
    q = request.args.get("q", "").strip()
    instructor_id = request.args.get("instructor_id", type=int)
    category_id = request.args.get("category_id", type=int)
    status = request.args.get("status", "")

    query = Course.query
    if q:
        query = query.filter(Course.title.ilike(f"%{q}%"))
    if instructor_id:
        query = query.filter(Course.creator == instructor_id)
    if category_id:
        query = query.filter(Course.category_id == category_id)
    if status:
        query = query.filter(Course.status == status)

    all_courses = query.order_by(Course.date_added.desc()).all()
    course_ids = [c.id for c in all_courses]
    enrollment_counts = (
        dict(
            db.session.query(Enrol.course_id, func.count(Enrol.id))
            .filter(Enrol.course_id.in_(course_ids))
            .group_by(Enrol.course_id)
            .all()
        )
        if course_ids
        else {}
    )

    instructors = User.query.filter_by(is_instructor=True).order_by(User.first_name).all()
    categories = Category.query.order_by(Category.name).all()

    return render_template(
        "admin/courses.html",
        courses=all_courses,
        enrollment_counts=enrollment_counts,
        instructors=instructors,
        categories=categories,
        filters={"q": q, "instructor_id": instructor_id, "category_id": category_id, "status": status},
    )


@admin_bp.route("/admin/courses/new", methods=["GET", "POST"])
@admin_required
def course_new():
    instructors = User.query.filter_by(is_instructor=True).order_by(User.first_name).all()
    categories = Category.query.filter_by(parent=None).order_by(Category.name).all()

    if request.method == "POST":
        title = request.form.get("title", "").strip()
        if not title:
            flash("Give the course a title first.", "danger")
            return render_template("admin/course_new.html", instructors=instructors, categories=categories)

        course = Course(
            title=title,
            category_id=request.form.get("category_id", type=int),
            level=request.form.get("level") or None,
            language=request.form.get("language") or "English",
            creator=request.form.get("instructor_id", type=int) or current_user.id,
            status=STATUS_DRAFT,
            is_admin=True,
        )
        db.session.add(course)
        db.session.commit()
        flash("Course created — fill in the rest of the details below.", "success")
        return redirect(url_for("instructor.course_edit", course_id=course.id))

    return render_template("admin/course_new.html", instructors=instructors, categories=categories)


@admin_bp.route("/admin/courses/<int:course_id>/feature", methods=["POST"])
@admin_required
def course_feature(course_id):
    course = Course.query.get_or_404(course_id)
    course.is_top_course = not course.is_top_course
    db.session.commit()
    return redirect(url_for("admin.courses"))


@admin_bp.route("/admin/courses/<int:course_id>/delete", methods=["POST"])
@admin_required
def course_delete(course_id):
    course = Course.query.get_or_404(course_id)
    if Enrol.query.filter_by(course_id=course.id).first() or Payment.query.filter_by(course_id=course.id).first():
        flash("Can't delete a course with enrollments or payments on record — unpublish it instead.", "danger")
        return redirect(url_for("admin.courses"))

    db.session.delete(course)
    db.session.commit()
    flash("Course deleted.", "info")
    return redirect(url_for("admin.courses"))


# ---------------------------------------------------------------- categories

@admin_bp.route("/admin/categories")
@admin_required
def categories():
    top_level = Category.query.filter_by(parent=None).order_by(Category.name).all()
    all_categories = Category.query.order_by(Category.name).all()
    return render_template("admin/categories.html", top_level=top_level, all_categories=all_categories)


@admin_bp.route("/admin/categories/add", methods=["POST"])
@admin_required
def category_add():
    name = request.form.get("name", "").strip()
    if not name:
        flash("Give the category a name.", "danger")
        return redirect(url_for("admin.categories"))

    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "category"
    if Category.query.filter_by(slug=slug).first():
        flash("A category with that name already exists.", "danger")
        return redirect(url_for("admin.categories"))

    db.session.add(
        Category(
            name=name,
            slug=slug,
            parent=request.form.get("parent_id", type=int) or None,
            font_awesome_class=request.form.get("icon", "").strip() or None,
            thumbnail=request.form.get("thumbnail", "").strip() or None,
        )
    )
    db.session.commit()
    flash("Category added.", "success")
    return redirect(url_for("admin.categories"))


@admin_bp.route("/admin/categories/<int:category_id>/delete", methods=["POST"])
@admin_required
def category_delete(category_id):
    category = Category.query.get_or_404(category_id)
    in_use = (
        Course.query.filter(or_(Course.category_id == category.id, Course.sub_category_id == category.id)).first()
        or Category.query.filter_by(parent=category.id).first()
        or Ebook.query.filter_by(category_id=category.id).first()
        or Blog.query.filter_by(blog_category_id=category.id).first()
    )
    if in_use:
        flash("Can't delete a category that's in use — reassign its courses/subcategories/eBooks/blog posts first.", "danger")
        return redirect(url_for("admin.categories"))

    db.session.delete(category)
    db.session.commit()
    flash("Category deleted.", "info")
    return redirect(url_for("admin.categories"))


# ---------------------------------------------------------------- coupons

@admin_bp.route("/admin/coupons")
@admin_required
def coupons():
    all_coupons = Coupon.query.order_by(Coupon.created_at.desc()).all()
    return render_template("admin/coupons.html", coupons=all_coupons, now=datetime.now(timezone.utc))


@admin_bp.route("/admin/coupons/add", methods=["POST"])
@admin_required
def coupon_add():
    code = request.form.get("code", "").strip().upper()
    if not code:
        code = "".join(secrets.choice(string.ascii_uppercase + string.digits) for _ in range(8))

    if Coupon.query.filter_by(code=code).first():
        flash("That coupon code already exists.", "danger")
        return redirect(url_for("admin.coupons"))

    discount = request.form.get("discount_percentage", type=float)
    if not discount or discount <= 0 or discount > 100:
        flash("Discount must be a number between 1 and 100.", "danger")
        return redirect(url_for("admin.coupons"))

    days_valid = request.form.get("days_valid", type=int)
    expiry = datetime.now(timezone.utc) + timedelta(days=days_valid) if days_valid else None

    db.session.add(Coupon(code=code, discount_percentage=discount, expiry_date=expiry))
    db.session.commit()
    flash(f"Coupon {code} created.", "success")
    return redirect(url_for("admin.coupons"))


@admin_bp.route("/admin/coupons/<int:coupon_id>/delete", methods=["POST"])
@admin_required
def coupon_delete(coupon_id):
    coupon = Coupon.query.get_or_404(coupon_id)
    db.session.delete(coupon)
    db.session.commit()
    flash("Coupon deleted.", "info")
    return redirect(url_for("admin.coupons"))


# ---------------------------------------------------------------- tutor bookings

@admin_bp.route("/admin/bookings")
@admin_required
def bookings():
    instructor_id = request.args.get("instructor_id", type=int)
    status = request.args.get("status", "")

    query = TutorBooking.query
    if instructor_id:
        query = query.filter_by(instructor_id=instructor_id)
    if status:
        query = query.filter_by(status=status)

    items = query.order_by(TutorBooking.requested_at.desc()).all()
    instructors = User.query.filter_by(is_instructor=True).order_by(User.first_name).all()

    return render_template(
        "admin/bookings.html",
        bookings=items,
        instructors=instructors,
        filters={"instructor_id": instructor_id, "status": status},
    )


@admin_bp.route("/admin/bookings/new", methods=["GET", "POST"])
@admin_required
def booking_add():
    instructors = User.query.filter_by(is_instructor=True).order_by(User.first_name).all()
    students = User.query.filter_by(role_id=ROLE_STUDENT, is_instructor=False).order_by(User.first_name).all()
    categories = Category.query.order_by(Category.name).all()

    if request.method == "POST":
        student = db.session.get(User, request.form.get("student_id", type=int))
        instructor = User.query.filter_by(id=request.form.get("instructor_id", type=int), is_instructor=True).first()
        requested_raw = request.form.get("requested_at")
        try:
            requested_at = datetime.fromisoformat(requested_raw).replace(tzinfo=timezone.utc) if requested_raw else None
        except ValueError:
            requested_at = None

        if not (student and instructor and requested_at):
            flash("Pick a student, an instructor, and a valid date/time.", "danger")
            return render_template("admin/booking_new.html", instructors=instructors, students=students, categories=categories)

        db.session.add(
            TutorBooking(
                student_id=student.id,
                instructor_id=instructor.id,
                category_id=request.form.get("category_id", type=int) or None,
                requested_at=requested_at,
                duration_minutes=request.form.get("duration_minutes", type=int) or 30,
                status=BOOKING_CONFIRMED,
                notes=request.form.get("notes", "").strip() or None,
                join_url=request.form.get("join_url", "").strip() or None,
            )
        )
        db.session.commit()
        flash("Booking created.", "success")
        return redirect(url_for("admin.bookings"))

    return render_template("admin/booking_new.html", instructors=instructors, students=students, categories=categories)


@admin_bp.route("/admin/bookings/<int:booking_id>/cancel", methods=["POST"])
@admin_required
def booking_cancel(booking_id):
    booking = TutorBooking.query.get_or_404(booking_id)
    booking.status = BOOKING_CANCELLED
    db.session.commit()
    flash("Booking cancelled.", "info")
    return redirect(url_for("admin.bookings"))


@admin_bp.route("/admin/bookings/schedule")
@admin_required
def booking_schedule():
    instructor_id = request.args.get("instructor_id", type=int)
    instructors = User.query.filter_by(is_instructor=True).order_by(User.first_name).all()

    selected = db.session.get(User, instructor_id) if instructor_id else None
    items = (
        TutorBooking.query.filter_by(instructor_id=instructor_id)
        .filter(TutorBooking.status.in_([BOOKING_CONFIRMED, BOOKING_COMPLETED]))
        .order_by(TutorBooking.requested_at)
        .all()
        if instructor_id
        else []
    )

    return render_template("admin/booking_schedule.html", instructors=instructors, selected=selected, bookings=items)


# ---------------------------------------------------------------- ebooks

@admin_bp.route("/admin/ebooks")
@admin_required
def ebooks():
    all_ebooks = Ebook.query.order_by(Ebook.date_added.desc()).all()
    ebook_ids = [e.id for e in all_ebooks]
    sales_counts = (
        dict(
            db.session.query(EbookPurchase.ebook_id, func.count(EbookPurchase.id))
            .filter(EbookPurchase.ebook_id.in_(ebook_ids))
            .group_by(EbookPurchase.ebook_id)
            .all()
        )
        if ebook_ids
        else {}
    )
    instructors = User.query.filter_by(is_instructor=True).order_by(User.first_name).all()
    categories = Category.query.order_by(Category.name).all()

    return render_template(
        "admin/ebooks.html", ebooks=all_ebooks, sales_counts=sales_counts, instructors=instructors, categories=categories
    )


@admin_bp.route("/admin/ebooks/add", methods=["POST"])
@admin_required
def ebook_add():
    title = request.form.get("title", "").strip()
    creator_id = request.form.get("instructor_id", type=int)
    if not title or not creator_id:
        flash("Give the eBook a title and a publisher.", "danger")
        return redirect(url_for("admin.ebooks"))

    db.session.add(
        Ebook(
            title=title,
            description=request.form.get("description", "").strip() or None,
            cover_image=request.form.get("cover_image", "").strip() or None,
            file_url=request.form.get("file_url", "").strip() or None,
            price=request.form.get("price", type=float) or 0,
            is_free=request.form.get("is_free") == "on",
            category_id=request.form.get("category_id", type=int),
            creator=creator_id,
            status=EBOOK_STATUS_DRAFT,
        )
    )
    db.session.commit()
    flash("eBook added as a draft.", "success")
    return redirect(url_for("admin.ebooks"))


@admin_bp.route("/admin/ebooks/<int:ebook_id>/publish", methods=["POST"])
@admin_required
def ebook_publish(ebook_id):
    ebook = Ebook.query.get_or_404(ebook_id)
    ebook.status = EBOOK_STATUS_DRAFT if ebook.status == EBOOK_STATUS_ACTIVE else EBOOK_STATUS_ACTIVE
    db.session.commit()
    flash("eBook published." if ebook.status == EBOOK_STATUS_ACTIVE else "eBook unpublished.", "success")
    return redirect(url_for("admin.ebooks"))


@admin_bp.route("/admin/ebooks/<int:ebook_id>/delete", methods=["POST"])
@admin_required
def ebook_delete(ebook_id):
    ebook = Ebook.query.get_or_404(ebook_id)
    if EbookPurchase.query.filter_by(ebook_id=ebook.id).first():
        flash("Can't delete an eBook that's already been purchased — unpublish it instead.", "danger")
        return redirect(url_for("admin.ebooks"))

    db.session.delete(ebook)
    db.session.commit()
    flash("eBook deleted.", "info")
    return redirect(url_for("admin.ebooks"))


@admin_bp.route("/admin/ebooks/purchases")
@admin_required
def ebook_purchases():
    purchases = EbookPurchase.query.order_by(EbookPurchase.date_added.desc()).limit(200).all()
    return render_template("admin/ebook_purchases.html", purchases=purchases)


# ---------------------------------------------------------------- enrollments

@admin_bp.route("/admin/enrollments")
@admin_required
def enrollments():
    q = request.args.get("q", "").strip()
    query = Enrol.query.join(User, Enrol.user_id == User.id).join(Course, Enrol.course_id == Course.id)
    if q:
        query = query.filter(or_(User.email.ilike(f"%{q}%"), Course.title.ilike(f"%{q}%")))

    items = query.order_by(Enrol.date_added.desc()).limit(200).all()
    students = User.query.filter_by(role_id=ROLE_STUDENT, is_instructor=False).order_by(User.first_name).all()
    all_courses = Course.query.order_by(Course.title).all()

    return render_template("admin/enrollments.html", enrollments=items, students=students, courses=all_courses, q=q)


@admin_bp.route("/admin/enrollments/add", methods=["POST"])
@admin_required
def enrollment_add():
    user = db.session.get(User, request.form.get("user_id", type=int))
    course = db.session.get(Course, request.form.get("course_id", type=int))

    if not (user and course):
        flash("Pick a student and a course.", "danger")
        return redirect(url_for("admin.enrollments"))

    if Enrol.query.filter_by(user_id=user.id, course_id=course.id).first():
        flash(f"{user.full_name} is already enrolled in {course.title}.", "warning")
        return redirect(url_for("admin.enrollments"))

    db.session.add(Enrol(user_id=user.id, course_id=course.id))
    db.session.commit()
    flash(f"Enrolled {user.full_name} in {course.title}.", "success")
    return redirect(url_for("admin.enrollments"))


@admin_bp.route("/admin/enrollments/<int:enrol_id>/update", methods=["POST"])
@admin_required
def enrollment_update(enrol_id):
    enrol = Enrol.query.get_or_404(enrol_id)
    expiry_raw = request.form.get("expiry_date", "").strip()
    if expiry_raw:
        try:
            enrol.expiry_date = datetime.fromisoformat(expiry_raw).replace(tzinfo=timezone.utc)
        except ValueError:
            flash("Invalid date.", "danger")
            return redirect(url_for("admin.enrollments"))
    else:
        enrol.expiry_date = None

    db.session.commit()
    flash("Enrollment updated.", "success")
    return redirect(url_for("admin.enrollments"))


@admin_bp.route("/admin/enrollments/<int:enrol_id>/delete", methods=["POST"])
@admin_required
def enrollment_delete(enrol_id):
    enrol = Enrol.query.get_or_404(enrol_id)
    db.session.delete(enrol)
    db.session.commit()
    flash("Enrollment revoked.", "info")
    return redirect(url_for("admin.enrollments"))


# ---------------------------------------------------------------- reports

@admin_bp.route("/admin/reports")
@admin_required
def reports():
    admin_revenue = float(db.session.query(func.coalesce(func.sum(Payment.admin_revenue), 0)).scalar() or 0)

    course_revenue_by_instructor = dict(
        db.session.query(Course.creator, func.coalesce(func.sum(Payment.instructor_revenue), 0))
        .join(Payment, Payment.course_id == Course.id)
        .group_by(Course.creator)
        .all()
    )
    ebook_revenue_by_instructor = dict(
        db.session.query(Ebook.creator, func.coalesce(func.sum(Payment.instructor_revenue), 0))
        .join(Payment, Payment.ebook_id == Ebook.id)
        .group_by(Ebook.creator)
        .all()
    )

    instructor_rows = []
    for inst in User.query.filter_by(is_instructor=True).order_by(User.first_name).all():
        course_rev = float(course_revenue_by_instructor.get(inst.id, 0))
        ebook_rev = float(ebook_revenue_by_instructor.get(inst.id, 0))
        if course_rev or ebook_rev:
            instructor_rows.append({"instructor": inst, "course_revenue": course_rev, "ebook_revenue": ebook_rev, "total": course_rev + ebook_rev})
    instructor_rows.sort(key=lambda r: r["total"], reverse=True)
    total_instructor_revenue = sum(r["total"] for r in instructor_rows)

    payment_type = request.args.get("type", "")
    gateway = request.args.get("gateway", "")
    history_query = Payment.query
    if payment_type == "course":
        history_query = history_query.filter(Payment.course_id.isnot(None))
    elif payment_type == "ebook":
        history_query = history_query.filter(Payment.ebook_id.isnot(None))
    if gateway:
        history_query = history_query.filter(Payment.payment_type == gateway)
    purchase_history = history_query.order_by(Payment.date_added.desc()).limit(200).all()

    pending_payouts = Payout.query.filter_by(status=Payout.STATUS_PENDING).order_by(Payout.date_added.desc()).all()

    return render_template(
        "admin/reports.html",
        admin_revenue=admin_revenue,
        instructor_rows=instructor_rows,
        total_instructor_revenue=total_instructor_revenue,
        purchase_history=purchase_history,
        filters={"type": payment_type, "gateway": gateway},
        pending_payouts=pending_payouts,
    )


@admin_bp.route("/admin/payouts/<int:payout_id>/<action>", methods=["POST"])
@admin_required
def payout_action(payout_id, action):
    if action not in ("approve", "reject"):
        abort(404)

    payout = Payout.query.get_or_404(payout_id)
    payout.status = Payout.STATUS_APPROVED if action == "approve" else Payout.STATUS_REJECTED
    db.session.commit()
    flash("Payout approved." if action == "approve" else "Payout rejected.", "success" if action == "approve" else "info")
    return redirect(url_for("admin.reports"))


# ---------------------------------------------------------------- users

@admin_bp.route("/admin/users")
@admin_required
def users():
    tab = request.args.get("tab", "student")
    q = request.args.get("q", "").strip()

    if tab == "admin":
        query = User.query.filter_by(role_id=ROLE_ADMIN)
    elif tab == "instructor":
        query = User.query.filter_by(is_instructor=True)
    else:
        tab = "student"
        query = User.query.filter_by(role_id=ROLE_STUDENT, is_instructor=False)

    if q:
        query = query.filter(or_(User.email.ilike(f"%{q}%"), User.first_name.ilike(f"%{q}%"), User.last_name.ilike(f"%{q}%")))

    items = query.order_by(User.date_added.desc()).all()
    counts = {
        "admin": User.query.filter_by(role_id=ROLE_ADMIN).count(),
        "instructor": User.query.filter_by(is_instructor=True).count(),
        "student": User.query.filter_by(role_id=ROLE_STUDENT, is_instructor=False).count(),
    }

    return render_template("admin/users.html", users=items, tab=tab, q=q, counts=counts)


@admin_bp.route("/admin/users/new", methods=["GET", "POST"])
@admin_required
def user_new():
    if request.method == "POST":
        email = request.form.get("email", "").lower().strip()
        user_type = request.form.get("user_type", "student")

        if not email:
            flash("Email is required.", "danger")
            return render_template("admin/user_new.html", user_type=user_type)
        if User.query.filter_by(email=email).first():
            flash("That email is already registered.", "danger")
            return render_template("admin/user_new.html", user_type=user_type)

        password = request.form.get("password", "").strip() or secrets.token_urlsafe(9)
        user = User(
            first_name=request.form.get("first_name", "").strip(),
            last_name=request.form.get("last_name", "").strip(),
            email=email,
            role_id=ROLE_ADMIN if user_type == "admin" else ROLE_STUDENT,
            is_instructor=(user_type == "instructor"),
            status=1,
        )
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        flash(f"{user.full_name or user.email} created. Temporary password: {password}", "success")
        return redirect(url_for("admin.users", tab=user_type))

    return render_template("admin/user_new.html", user_type=request.args.get("user_type", "student"))


@admin_bp.route("/admin/users/<int:user_id>/edit", methods=["GET", "POST"])
@admin_required
def user_edit(user_id):
    user = User.query.get_or_404(user_id)

    if request.method == "POST":
        user.first_name = request.form.get("first_name", "").strip()
        user.last_name = request.form.get("last_name", "").strip()
        user.phone = request.form.get("phone", "").strip()
        user.role_id = ROLE_ADMIN if request.form.get("is_admin") == "on" else ROLE_STUDENT
        user.is_instructor = request.form.get("is_instructor") == "on"
        user.status = 1 if request.form.get("status") == "on" else 0

        new_password = request.form.get("new_password", "").strip()
        if new_password:
            user.set_password(new_password)

        db.session.commit()
        flash("User updated.", "success")
        return redirect(url_for("admin.user_edit", user_id=user.id))

    return render_template("admin/user_edit.html", user=user)


@admin_bp.route("/admin/users/<int:user_id>/delete", methods=["POST"])
@admin_required
def user_delete(user_id):
    tab = request.form.get("tab", "student")
    if user_id == current_user.id:
        flash("You can't delete your own account.", "danger")
        return redirect(url_for("admin.users", tab=tab))

    user = User.query.get_or_404(user_id)
    blockers = (
        Course.query.filter_by(creator=user.id).first()
        or Ebook.query.filter_by(creator=user.id).first()
        or Enrol.query.filter_by(user_id=user.id).first()
        or Payment.query.filter_by(user_id=user.id).first()
    )
    if blockers:
        flash("This user has courses, eBooks, enrollments, or payments on record — deactivate them instead of deleting.", "danger")
        return redirect(url_for("admin.users", tab=tab))

    db.session.delete(user)
    db.session.commit()
    flash("User deleted.", "info")
    return redirect(url_for("admin.users", tab=tab))


@admin_bp.route("/admin/users/bulk", methods=["POST"])
@admin_required
def user_bulk_upload():
    user_type = request.form.get("user_type", "student")
    file = request.files.get("file")

    if not file or not file.filename:
        flash("Choose an .xlsx file first.", "danger")
        return redirect(url_for("admin.users", tab=user_type))
    if not file.filename.lower().endswith(".xlsx"):
        flash("Only .xlsx files are supported.", "danger")
        return redirect(url_for("admin.users", tab=user_type))

    try:
        workbook = openpyxl.load_workbook(file.stream, read_only=True, data_only=True)
        rows = list(workbook.active.iter_rows(values_only=True))
    except Exception:
        flash("Couldn't read that file — make sure it's a valid .xlsx export.", "danger")
        return redirect(url_for("admin.users", tab=user_type))

    if not rows:
        flash("That file is empty.", "danger")
        return redirect(url_for("admin.users", tab=user_type))

    header = [str(cell or "").strip().lower() for cell in rows[0]]
    if not {"first_name", "last_name", "email"}.issubset(header):
        flash("Header row must include first_name, last_name, email (password is optional).", "danger")
        return redirect(url_for("admin.users", tab=user_type))

    col = {name: header.index(name) for name in header if name}

    created, skipped = 0, 0
    for row in rows[1:]:
        if not row or not any(row):
            skipped += 1
            continue

        email = str(row[col["email"]] or "").strip().lower()
        if not email or User.query.filter_by(email=email).first():
            skipped += 1
            continue

        password = (str(row[col["password"]] or "").strip() if "password" in col else "") or secrets.token_urlsafe(9)
        user = User(
            first_name=str(row[col["first_name"]] or "").strip(),
            last_name=str(row[col["last_name"]] or "").strip(),
            email=email,
            role_id=ROLE_ADMIN if user_type == "admin" else ROLE_STUDENT,
            is_instructor=(user_type == "instructor"),
            status=1,
        )
        user.set_password(password)
        db.session.add(user)
        created += 1

    db.session.commit()
    flash(f"Bulk upload complete: {created} created, {skipped} skipped (duplicate email or blank row).", "success")
    return redirect(url_for("admin.users", tab=user_type))


# ---------------------------------------------------------------- settings

@admin_bp.route("/admin/settings/system", methods=["GET", "POST"])
@admin_required
def settings_system():
    if request.method == "POST":
        _set_setting("site_name", request.form.get("site_name", "").strip())
        _set_setting("site_tagline", request.form.get("site_tagline", "").strip())
        _set_setting("footer_about", request.form.get("footer_about", "").strip())
        _set_setting("contact_email", request.form.get("contact_email", "").strip())
        _set_setting("contact_phone", request.form.get("contact_phone", "").strip())

        from app.utils import save_uploaded_image

        if request.form.get("remove_logo"):
            _set_setting("logo_url", "")
        else:
            logo_url = save_uploaded_image(request.files.get("logo"), "branding", allowed_ext=("png", "jpg", "jpeg", "svg", "webp"))
            if logo_url:
                _set_setting("logo_url", logo_url)

        if request.form.get("remove_favicon"):
            _set_setting("favicon_url", "")
        else:
            favicon_url = save_uploaded_image(request.files.get("favicon"), "branding", allowed_ext=("png", "ico", "svg"))
            if favicon_url:
                _set_setting("favicon_url", favicon_url)

        db.session.commit()
        flash("System settings saved.", "success")
        return redirect(url_for("admin.settings_system"))

    return render_template(
        "admin/settings_system.html",
        site_name=_get_setting("site_name", "Academy LMS"),
        site_tagline=_get_setting("site_tagline", ""),
        footer_about=_get_setting("footer_about", ""),
        contact_email=_get_setting("contact_email", ""),
        contact_phone=_get_setting("contact_phone", ""),
        logo_url=_get_setting("logo_url", ""),
        favicon_url=_get_setting("favicon_url", ""),
    )


# ---------------------------------------------------------------- homepage builder

@admin_bp.route("/admin/settings/homepage", methods=["GET", "POST"])
@admin_required
def settings_homepage():
    if request.method == "POST":
        _set_setting("homepage_hero_headline", request.form.get("hero_headline", "").strip())
        _set_setting("homepage_hero_highlight", request.form.get("hero_highlight", "").strip())
        _set_setting("homepage_hero_subtext", request.form.get("hero_subtext", "").strip())

        features = []
        for icon, title, description in zip(
            request.form.getlist("feature_icon"), request.form.getlist("feature_title"), request.form.getlist("feature_description")
        ):
            if title.strip():
                features.append({"icon": icon.strip(), "title": title.strip(), "description": description.strip()})
        _set_setting("homepage_features", json.dumps(features))

        slides = []
        for title, subtitle, image in zip(
            request.form.getlist("slide_title"), request.form.getlist("slide_subtitle"), request.form.getlist("slide_image")
        ):
            if title.strip() or image.strip():
                slides.append({"title": title.strip(), "subtitle": subtitle.strip(), "image": image.strip()})
        _set_setting("homepage_slider", json.dumps(slides))

        db.session.commit()
        flash("Homepage settings saved.", "success")
        return redirect(url_for("admin.settings_homepage"))

    return render_template(
        "admin/settings_homepage.html",
        hero_headline=_get_setting("homepage_hero_headline", ""),
        hero_highlight=_get_setting("homepage_hero_highlight", ""),
        hero_subtext=_get_setting("homepage_hero_subtext", ""),
        features=json.loads(_get_setting("homepage_features", "[]") or "[]"),
        slides=json.loads(_get_setting("homepage_slider", "[]") or "[]"),
        testimonials=Rating.query.filter_by(is_featured=True).order_by(Rating.date_added.desc()).all(),
        users=User.query.order_by(User.first_name, User.last_name).all(),
    )


@admin_bp.route("/admin/settings/homepage/testimonials/add", methods=["POST"])
@admin_required
def homepage_testimonial_add():
    user_id = request.form.get("user_id", type=int)
    rating_value = request.form.get("rating", type=float)
    review = request.form.get("review", "").strip()

    if not user_id or not rating_value or not review:
        flash("Pick a user, a rating, and a quote.", "danger")
        return redirect(url_for("admin.settings_homepage"))

    db.session.add(Rating(user_id=user_id, rating=rating_value, review=review, is_featured=True))
    db.session.commit()
    flash("Testimonial added.", "success")
    return redirect(url_for("admin.settings_homepage"))


@admin_bp.route("/admin/settings/homepage/testimonials/<int:rating_id>/delete", methods=["POST"])
@admin_required
def homepage_testimonial_delete(rating_id):
    testimonial = Rating.query.filter_by(id=rating_id, is_featured=True).first_or_404()
    db.session.delete(testimonial)
    db.session.commit()
    flash("Testimonial removed.", "info")
    return redirect(url_for("admin.settings_homepage"))


@admin_bp.route("/admin/settings/website", methods=["GET", "POST"])
@admin_required
def settings_website():
    if request.method == "POST":
        _set_setting("default_currency_code", request.form.get("default_currency_code", "USD"))
        _set_setting("default_language", request.form.get("default_language", "").strip() or "English")
        _set_setting("live_class_provider", request.form.get("live_class_provider", "zoom"))
        _set_setting("live_class_default_duration", str(request.form.get("live_class_default_duration", type=int) or 60))

        for currency in Currency.query.all():
            symbol = request.form.get(f"currency_symbol_{currency.id}", "").strip()
            if symbol:
                currency.symbol = symbol
            rate = request.form.get(f"currency_rate_{currency.id}", type=float)
            if rate and rate > 0:
                currency.exchange_rate = rate
            currency.stripe_supported = bool(request.form.get(f"currency_stripe_{currency.id}"))
            currency.razorpay_supported = bool(request.form.get(f"currency_razorpay_{currency.id}"))

        theme = request.form.get("active_theme")
        _set_setting("active_theme", theme if theme in ("theme1", "theme2") else "theme1")

        max_sessions = request.form.get("max_concurrent_sessions", type=int)
        _set_setting("max_concurrent_sessions", str(max_sessions) if max_sessions is not None and max_sessions >= 0 else "3")

        db.session.commit()
        flash("Website settings saved.", "success")
        return redirect(url_for("admin.settings_website"))

    return render_template(
        "admin/settings_website.html",
        currencies=Currency.query.order_by(Currency.code).all(),
        default_currency_code=_get_setting("default_currency_code", "USD"),
        default_language=_get_setting("default_language", "English"),
        live_class_provider=_get_setting("live_class_provider", "zoom"),
        live_class_default_duration=_get_setting("live_class_default_duration", "60"),
        active_theme=_get_setting("active_theme", "theme1"),
        max_concurrent_sessions=_get_setting("max_concurrent_sessions", "3"),
    )


@admin_bp.route("/admin/settings/payment", methods=["GET", "POST"])
@admin_required
def settings_payment():
    if request.method == "POST":
        for gateway in PaymentGateway.query.all():
            gateway.status = request.form.get(f"status_{gateway.id}") == "on"
            gateway.enabled_test_mode = request.form.get(f"test_mode_{gateway.id}") == "on"
        db.session.commit()
        flash("Payment gateway settings saved.", "success")
        return redirect(url_for("admin.settings_payment"))

    key_status = {
        "stripe": bool(current_app.config.get("STRIPE_SECRET_KEY")),
        "razorpay": bool(current_app.config.get("RAZORPAY_KEY_ID") and current_app.config.get("RAZORPAY_KEY_SECRET")),
    }
    return render_template(
        "admin/settings_payment.html", gateways=PaymentGateway.query.order_by(PaymentGateway.title).all(), key_status=key_status
    )


# ---------------------------------------------------------------- profile

@admin_bp.route("/admin/profile", methods=["GET", "POST"])
@admin_required
def profile():
    if request.method == "POST":
        current_user.first_name = request.form.get("first_name", "").strip()
        current_user.last_name = request.form.get("last_name", "").strip()
        current_user.phone = request.form.get("phone", "").strip()
        current_user.address = request.form.get("address", "").strip()
        current_user.biography = request.form.get("biography", "").strip()
        db.session.commit()
        flash("Profile updated.", "success")
        return redirect(url_for("admin.profile"))

    from app.session_security import sessions_context

    return render_template("admin/profile.html", **sessions_context(current_user))


@admin_bp.route("/admin/profile/password", methods=["POST"])
@admin_required
def change_password():
    current_password = request.form.get("current_password", "")
    new_password = request.form.get("new_password", "")
    confirm_password = request.form.get("confirm_password", "")

    if not current_user.check_password(current_password):
        flash("Current password is incorrect.", "danger")
    elif len(new_password) < 8:
        flash("New password must be at least 8 characters.", "danger")
    elif new_password != confirm_password:
        flash("New passwords don't match.", "danger")
    else:
        current_user.set_password(new_password)
        db.session.commit()
        flash("Password changed.", "success")

    return redirect(url_for("admin.profile"))
