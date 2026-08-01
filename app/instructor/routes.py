import json
from datetime import datetime, timezone
from functools import wraps

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import func

from app.extensions import db
from app.models.booking import BOOKING_CANCELLED, BOOKING_CONFIRMED, BOOKING_PENDING, TutorBooking
from app.models.category import Category
from app.models.commerce import Payment, Payout
from app.models.course import STATUS_ACTIVE, STATUS_DRAFT, Course
from app.models.curriculum import Lesson, Section
from app.models.ebook import EBOOK_STATUS_ACTIVE, EBOOK_STATUS_DRAFT, Ebook, EbookPurchase
from app.models.enrollment import Enrol
from app.models.live_class import LiveClass
from app.models.quiz import Question
from app.models.review import Rating

instructor_bp = Blueprint("instructor", __name__, template_folder="../templates/instructor")


def instructor_required(view):
    @wraps(view)
    @login_required
    def wrapped(*args, **kwargs):
        if not current_user.is_instructor:
            abort(403)
        return view(*args, **kwargs)

    return wrapped


def course_manager_required(view):
    """Like instructor_required, but also lets an admin through — admins author/edit
    courses through this same curriculum editor rather than a duplicate one (see
    _own_course_or_404, which allows admin past the ownership check below)."""

    @wraps(view)
    @login_required
    def wrapped(*args, **kwargs):
        if not (current_user.is_instructor or current_user.is_admin):
            abort(403)
        return view(*args, **kwargs)

    return wrapped


def _instructor_course_ids():
    return [c.id for c in Course.query.filter_by(creator=current_user.id).all()]


def _instructor_ebook_ids():
    return [e.id for e in Ebook.query.filter_by(creator=current_user.id).all()]


@instructor_bp.route("/instructor")
@instructor_required
def overview():
    course_ids = _instructor_course_ids()
    ebook_ids = _instructor_ebook_ids()

    total_courses = len(course_ids)
    total_ebooks = len(ebook_ids)

    total_students = (
        db.session.query(func.count(func.distinct(Enrol.user_id))).filter(Enrol.course_id.in_(course_ids)).scalar()
        if course_ids
        else 0
    )

    course_revenue = (
        db.session.query(func.coalesce(func.sum(Payment.instructor_revenue), 0)).filter(Payment.course_id.in_(course_ids)).scalar()
        if course_ids
        else 0
    )
    ebook_revenue = (
        db.session.query(func.coalesce(func.sum(Payment.instructor_revenue), 0)).filter(Payment.ebook_id.in_(ebook_ids)).scalar()
        if ebook_ids
        else 0
    )
    total_revenue = float(course_revenue) + float(ebook_revenue)

    avg_rating = (
        db.session.query(func.avg(Rating.rating))
        .filter(Rating.ratable_type == "course", Rating.ratable_id.in_(course_ids), Rating.is_featured.is_(False))
        .scalar()
        if course_ids
        else None
    )

    recent_enrollments = (
        Enrol.query.filter(Enrol.course_id.in_(course_ids)).order_by(Enrol.date_added.desc()).limit(8).all()
        if course_ids
        else []
    )

    return render_template(
        "instructor/overview.html",
        total_courses=total_courses,
        total_ebooks=total_ebooks,
        total_students=total_students or 0,
        total_revenue=total_revenue,
        avg_rating=round(avg_rating, 1) if avg_rating else 0,
        recent_enrollments=recent_enrollments,
    )


@instructor_bp.route("/instructor/courses")
@instructor_required
def courses():
    my_courses = Course.query.filter_by(creator=current_user.id).order_by(Course.date_added.desc()).all()

    course_ids = [c.id for c in my_courses]
    enrollment_counts = (
        dict(db.session.query(Enrol.course_id, func.count(Enrol.id)).filter(Enrol.course_id.in_(course_ids)).group_by(Enrol.course_id).all())
        if course_ids
        else {}
    )

    return render_template(
        "instructor/courses.html",
        courses=my_courses,
        enrollment_counts=enrollment_counts,
    )


def _own_course_or_404(course_id):
    course = Course.query.filter_by(id=course_id).first()
    if course is None or not (course.creator == current_user.id or current_user.is_admin):
        abort(404)
    return course


def _lines(raw):
    return [line.strip() for line in (raw or "").splitlines() if line.strip()]


@instructor_bp.route("/instructor/courses/new", methods=["GET", "POST"])
@instructor_required
def course_new():
    categories = Category.query.filter_by(parent=None).order_by(Category.name).all()

    if request.method == "POST":
        title = request.form.get("title", "").strip()
        if not title:
            flash("Give the course a title first.", "danger")
            return render_template("instructor/course_new.html", categories=categories)

        course = Course(
            title=title,
            category_id=request.form.get("category_id", type=int),
            level=request.form.get("level") or None,
            language=request.form.get("language") or "English",
            creator=current_user.id,
            status=STATUS_DRAFT,
        )
        db.session.add(course)
        db.session.commit()
        flash("Course created — fill in the rest of the details below.", "success")
        return redirect(url_for("instructor.course_edit", course_id=course.id))

    return render_template("instructor/course_new.html", categories=categories)


@instructor_bp.route("/instructor/courses/<int:course_id>")
@course_manager_required
def course_edit(course_id):
    course = _own_course_or_404(course_id)
    categories = Category.query.filter_by(parent=None).order_by(Category.name).all()
    subcategories = Category.query.filter(Category.parent.isnot(None)).order_by(Category.name).all()

    outcomes = "\n".join(json.loads(course.outcomes)) if course.outcomes else ""
    requirements = "\n".join(json.loads(course.requirements)) if course.requirements else ""
    faqs = json.loads(course.faqs) if course.faqs else []
    faq_lines = "\n".join(f"{f.get('question', '')}\n{f.get('answer', '')}" for f in faqs)

    tab = request.args.get("tab", "basic")

    return render_template(
        "instructor/course_edit.html",
        course=course,
        categories=categories,
        subcategories=subcategories,
        outcomes_text=outcomes,
        requirements_text=requirements,
        faq_text=faq_lines,
        tab=tab,
    )


@instructor_bp.route("/instructor/courses/<int:course_id>/basic", methods=["POST"])
@course_manager_required
def course_update_basic(course_id):
    course = _own_course_or_404(course_id)

    course.title = request.form.get("title", "").strip() or course.title
    course.category_id = request.form.get("category_id", type=int)
    course.sub_category_id = request.form.get("sub_category_id", type=int)
    course.level = request.form.get("level") or None
    course.language = request.form.get("language") or None
    course.short_description = request.form.get("short_description", "").strip()
    course.description = request.form.get("description", "").strip()
    course.thumbnail = request.form.get("thumbnail", "").strip() or None
    course.video_url = request.form.get("video_url", "").strip() or None
    if course.video_url:
        course.course_overview_provider = request.form.get("course_overview_provider") or "youtube"

    db.session.commit()
    flash("Basic info saved.", "success")
    return redirect(url_for("instructor.course_edit", course_id=course.id, tab="basic"))


@instructor_bp.route("/instructor/courses/<int:course_id>/pricing", methods=["POST"])
@course_manager_required
def course_update_pricing(course_id):
    course = _own_course_or_404(course_id)

    course.is_free_course = request.form.get("is_free_course") == "on"
    course.price = request.form.get("price", type=float) or 0
    course.discount_flag = request.form.get("discount_flag") == "on"
    course.discounted_price = request.form.get("discounted_price", type=float) if course.discount_flag else None
    course.expiry_period = request.form.get("expiry_period", type=int) or None
    course.enable_drip_content = request.form.get("enable_drip_content") == "on"

    db.session.commit()
    flash("Pricing saved.", "success")
    return redirect(url_for("instructor.course_edit", course_id=course.id, tab="pricing"))


@instructor_bp.route("/instructor/courses/<int:course_id>/extra", methods=["POST"])
@course_manager_required
def course_update_extra(course_id):
    course = _own_course_or_404(course_id)

    course.outcomes = json.dumps(_lines(request.form.get("outcomes")))
    course.requirements = json.dumps(_lines(request.form.get("requirements")))

    faq_lines = _lines(request.form.get("faqs"))
    faqs = [{"question": faq_lines[i], "answer": faq_lines[i + 1]} for i in range(0, len(faq_lines) - 1, 2)]
    course.faqs = json.dumps(faqs)

    course.meta_keywords = request.form.get("meta_keywords", "").strip() or None
    course.meta_description = request.form.get("meta_description", "").strip() or None

    db.session.commit()
    flash("Additional info saved.", "success")
    return redirect(url_for("instructor.course_edit", course_id=course.id, tab="extra"))


@instructor_bp.route("/instructor/courses/<int:course_id>/publish", methods=["POST"])
@course_manager_required
def course_publish(course_id):
    course = _own_course_or_404(course_id)

    action = request.form.get("action")
    if action == "publish":
        if not course.curriculum_sections:
            flash("Add at least one section with a lesson before publishing.", "warning")
        else:
            course.status = STATUS_ACTIVE
            db.session.commit()
            flash("Course published — it's now visible in the catalog.", "success")
    elif action == "unpublish":
        course.status = STATUS_DRAFT
        db.session.commit()
        flash("Course unpublished — it's hidden from the catalog again.", "info")

    return redirect(url_for("instructor.course_edit", course_id=course.id, tab="publish"))


@instructor_bp.route("/instructor/courses/<int:course_id>/sections", methods=["POST"])
@course_manager_required
def section_add(course_id):
    course = _own_course_or_404(course_id)
    title = request.form.get("title", "").strip()
    if title:
        next_order = (max((s.order for s in course.curriculum_sections), default=0)) + 1
        db.session.add(Section(title=title, course_id=course.id, order=next_order))
        db.session.commit()
    return redirect(url_for("instructor.course_edit", course_id=course.id, tab="curriculum"))


@instructor_bp.route("/instructor/sections/<int:section_id>/delete", methods=["POST"])
@course_manager_required
def section_delete(section_id):
    section = Section.query.get_or_404(section_id)
    course = _own_course_or_404(section.course_id)
    db.session.delete(section)
    db.session.commit()
    flash("Section deleted.", "info")
    return redirect(url_for("instructor.course_edit", course_id=course.id, tab="curriculum"))


@instructor_bp.route("/instructor/sections/<int:section_id>/lessons", methods=["POST"])
@course_manager_required
def lesson_add(section_id):
    section = Section.query.get_or_404(section_id)
    course = _own_course_or_404(section.course_id)

    title = request.form.get("title", "").strip()
    lesson_type = request.form.get("lesson_type", "video")
    if not title:
        flash("Give the lesson a title.", "danger")
        return redirect(url_for("instructor.course_edit", course_id=course.id, tab="curriculum"))

    next_order = (max((l.order for l in section.lessons), default=0)) + 1
    lesson = Lesson(
        title=title,
        course_id=course.id,
        section_id=section.id,
        order=next_order,
        lesson_type=lesson_type,
        is_free=request.form.get("is_free") == "on",
        duration=request.form.get("duration", "").strip() or None,
        summary=request.form.get("summary", "").strip() or None,
    )

    if lesson_type == "video":
        lesson.video_type = request.form.get("video_type") or "youtube"
        lesson.video_url = request.form.get("video_url", "").strip() or None
    elif lesson_type == "document":
        lesson.attachment = request.form.get("attachment", "").strip() or None
        lesson.attachment_type = request.form.get("attachment_type") or "pdf"
    elif lesson_type == "quiz":
        lesson.quiz_attempt = request.form.get("quiz_attempt", type=int) or 0
        lesson.quiz_time_limit = request.form.get("quiz_time_limit", type=int) or None

    db.session.add(lesson)
    db.session.commit()
    flash("Lesson added.", "success")
    return redirect(url_for("instructor.course_edit", course_id=course.id, tab="curriculum"))


@instructor_bp.route("/instructor/lessons/<int:lesson_id>/delete", methods=["POST"])
@course_manager_required
def lesson_delete(lesson_id):
    lesson = Lesson.query.get_or_404(lesson_id)
    course = _own_course_or_404(lesson.course_id)
    db.session.delete(lesson)
    db.session.commit()
    flash("Lesson deleted.", "info")
    return redirect(url_for("instructor.course_edit", course_id=course.id, tab="curriculum"))


@instructor_bp.route("/instructor/lessons/<int:lesson_id>/questions", methods=["POST"])
@course_manager_required
def question_add(lesson_id):
    lesson = Lesson.query.get_or_404(lesson_id)
    course = _own_course_or_404(lesson.course_id)

    title = request.form.get("title", "").strip()
    options = _lines(request.form.get("options"))
    correct_raw = request.form.get("correct_answers", "").strip()
    try:
        correct_indexes = [int(i.strip()) - 1 for i in correct_raw.split(",") if i.strip()]
    except ValueError:
        correct_indexes = []

    if not title or len(options) < 2 or not correct_indexes:
        flash("A question needs a title, at least 2 options, and at least 1 correct answer number.", "danger")
        return redirect(url_for("instructor.course_edit", course_id=course.id, tab="curriculum"))

    next_order = (max((q.order for q in lesson.questions), default=0)) + 1
    db.session.add(
        Question(
            lesson_id=lesson.id,
            title=title,
            type="checkbox" if len(correct_indexes) > 1 else "radio",
            number_of_options=len(options),
            options=json.dumps(options),
            correct_answers=json.dumps(correct_indexes),
            order=next_order,
        )
    )
    db.session.commit()
    flash("Question added.", "success")
    return redirect(url_for("instructor.course_edit", course_id=course.id, tab="curriculum"))


@instructor_bp.route("/instructor/questions/<int:question_id>/delete", methods=["POST"])
@course_manager_required
def question_delete(question_id):
    question = Question.query.get_or_404(question_id)
    course = _own_course_or_404(question.quiz_lesson.course_id)
    db.session.delete(question)
    db.session.commit()
    return redirect(url_for("instructor.course_edit", course_id=course.id, tab="curriculum"))


@instructor_bp.route("/instructor/ebooks")
@instructor_required
def ebooks():
    my_ebooks = Ebook.query.filter_by(creator=current_user.id).order_by(Ebook.date_added.desc()).all()

    ebook_ids = [e.id for e in my_ebooks]
    sales_counts = (
        dict(db.session.query(EbookPurchase.ebook_id, func.count(EbookPurchase.id)).filter(EbookPurchase.ebook_id.in_(ebook_ids)).group_by(EbookPurchase.ebook_id).all())
        if ebook_ids
        else {}
    )
    earnings = (
        dict(
            db.session.query(Payment.ebook_id, func.coalesce(func.sum(Payment.instructor_revenue), 0))
            .filter(Payment.ebook_id.in_(ebook_ids))
            .group_by(Payment.ebook_id)
            .all()
        )
        if ebook_ids
        else {}
    )
    total_earnings = sum(float(v) for v in earnings.values())

    categories = Category.query.filter_by(parent=None).order_by(Category.name).all()

    return render_template(
        "instructor/ebooks.html",
        ebooks=my_ebooks,
        sales_counts=sales_counts,
        earnings=earnings,
        total_earnings=total_earnings,
        categories=categories,
    )


@instructor_bp.route("/instructor/ebooks/new", methods=["POST"])
@instructor_required
def ebook_new():
    title = request.form.get("title", "").strip()
    if not title:
        flash("Give the eBook a title.", "danger")
        return redirect(url_for("instructor.ebooks"))

    is_free = request.form.get("is_free") == "on"
    ebook = Ebook(
        title=title,
        description=request.form.get("description", "").strip() or None,
        cover_image=request.form.get("cover_image", "").strip() or None,
        file_url=request.form.get("file_url", "").strip() or None,
        price=request.form.get("price", type=float) or 0,
        is_free=is_free,
        category_id=request.form.get("category_id", type=int),
        creator=current_user.id,
        status=EBOOK_STATUS_DRAFT,
    )
    db.session.add(ebook)
    db.session.commit()
    flash("eBook added as a draft.", "success")
    return redirect(url_for("instructor.ebooks"))


@instructor_bp.route("/instructor/ebooks/<int:ebook_id>/publish", methods=["POST"])
@instructor_required
def ebook_publish(ebook_id):
    ebook = Ebook.query.filter_by(id=ebook_id, creator=current_user.id).first_or_404()
    if not ebook.file_url:
        flash("Add a file URL before publishing.", "warning")
        return redirect(url_for("instructor.ebooks"))

    ebook.status = EBOOK_STATUS_DRAFT if ebook.status == EBOOK_STATUS_ACTIVE else EBOOK_STATUS_ACTIVE
    db.session.commit()
    flash("eBook published." if ebook.status == EBOOK_STATUS_ACTIVE else "eBook unpublished.", "success")
    return redirect(url_for("instructor.ebooks"))


@instructor_bp.route("/instructor/ebooks/<int:ebook_id>/delete", methods=["POST"])
@instructor_required
def ebook_delete(ebook_id):
    ebook = Ebook.query.filter_by(id=ebook_id, creator=current_user.id).first_or_404()
    if EbookPurchase.query.filter_by(ebook_id=ebook.id).first():
        flash("Can't delete an eBook that's already been purchased — unpublish it instead.", "danger")
        return redirect(url_for("instructor.ebooks"))

    db.session.delete(ebook)
    db.session.commit()
    flash("eBook deleted.", "info")
    return redirect(url_for("instructor.ebooks"))


@instructor_bp.route("/instructor/bookings")
@instructor_required
def bookings():
    items = TutorBooking.query.filter_by(instructor_id=current_user.id).order_by(TutorBooking.requested_at.desc()).all()
    return render_template("instructor/bookings.html", bookings=items)


@instructor_bp.route("/instructor/bookings/<int:booking_id>/confirm", methods=["POST"])
@instructor_required
def booking_confirm(booking_id):
    booking = TutorBooking.query.filter_by(id=booking_id, instructor_id=current_user.id).first_or_404()
    booking.status = BOOKING_CONFIRMED
    booking.join_url = request.form.get("join_url", "").strip() or booking.join_url
    db.session.commit()
    flash("Booking confirmed.", "success")
    return redirect(url_for("instructor.bookings"))


@instructor_bp.route("/instructor/bookings/<int:booking_id>/cancel", methods=["POST"])
@instructor_required
def booking_cancel(booking_id):
    booking = TutorBooking.query.filter_by(id=booking_id, instructor_id=current_user.id).first_or_404()
    booking.status = BOOKING_CANCELLED
    db.session.commit()
    flash("Booking cancelled.", "info")
    return redirect(url_for("instructor.bookings"))


@instructor_bp.route("/instructor/payouts", methods=["GET", "POST"])
@instructor_required
def payouts():
    course_ids = _instructor_course_ids()
    ebook_ids = _instructor_ebook_ids()

    if request.method == "POST":
        amount = request.form.get("amount", type=float)
        if amount and amount > 0:
            db.session.add(Payout(user_id=current_user.id, payment_type=request.form.get("payment_type") or "bank_transfer", amount=amount))
            db.session.commit()
            flash("Payout requested — an admin will review it.", "success")
        return redirect(url_for("instructor.payouts"))

    course_payments = Payment.query.filter(Payment.course_id.in_(course_ids)).order_by(Payment.date_added.desc()).all() if course_ids else []
    ebook_payments = Payment.query.filter(Payment.ebook_id.in_(ebook_ids)).order_by(Payment.date_added.desc()).all() if ebook_ids else []

    total_course_revenue = sum(float(p.instructor_revenue) for p in course_payments)
    total_ebook_revenue = sum(float(p.instructor_revenue) for p in ebook_payments)

    already_paid_out = sum(
        float(p.amount) for p in Payout.query.filter_by(user_id=current_user.id, status=Payout.STATUS_APPROVED).all()
    )
    available_balance = total_course_revenue + total_ebook_revenue - already_paid_out

    payout_history = Payout.query.filter_by(user_id=current_user.id).order_by(Payout.date_added.desc()).all()

    return render_template(
        "instructor/payouts.html",
        course_payments=course_payments[:20],
        ebook_payments=ebook_payments[:20],
        total_course_revenue=total_course_revenue,
        total_ebook_revenue=total_ebook_revenue,
        available_balance=available_balance,
        payout_history=payout_history,
    )


@instructor_bp.route("/instructor/zoom", methods=["GET", "POST"])
@instructor_required
def zoom_settings():
    my_courses = Course.query.filter_by(creator=current_user.id).order_by(Course.title).all()

    if request.method == "POST":
        course = Course.query.filter_by(id=request.form.get("course_id", type=int), creator=current_user.id).first()
        title = request.form.get("title", "").strip()
        scheduled_raw = request.form.get("scheduled_at")

        scheduled_at = None
        if scheduled_raw:
            try:
                scheduled_at = datetime.fromisoformat(scheduled_raw).replace(tzinfo=timezone.utc)
            except ValueError:
                scheduled_at = None

        if course and title and scheduled_at:
            db.session.add(
                LiveClass(
                    course_id=course.id,
                    instructor_id=current_user.id,
                    title=title,
                    scheduled_at=scheduled_at,
                    duration_minutes=request.form.get("duration_minutes", type=int) or 60,
                    join_url=request.form.get("join_url", "").strip() or None,
                )
            )
            db.session.commit()
            flash("Live class scheduled (times are UTC).", "success")
        else:
            flash("Pick a course, title, and date/time.", "danger")

        return redirect(url_for("instructor.zoom_settings"))

    classes = LiveClass.query.filter_by(instructor_id=current_user.id).order_by(LiveClass.scheduled_at.desc()).all()
    return render_template("instructor/zoom_settings.html", courses=my_courses, classes=classes)


@instructor_bp.route("/instructor/zoom/<int:class_id>/delete", methods=["POST"])
@instructor_required
def zoom_class_delete(class_id):
    live_class = LiveClass.query.filter_by(id=class_id, instructor_id=current_user.id).first_or_404()
    db.session.delete(live_class)
    db.session.commit()
    return redirect(url_for("instructor.zoom_settings"))


@instructor_bp.route("/instructor/affiliate", methods=["GET", "POST"])
@instructor_required
def affiliate():
    if request.method == "POST" and not current_user.is_affiliate:
        import secrets
        import string

        current_user.is_affiliate = True
        current_user.affiliate_code = "".join(secrets.choice(string.ascii_uppercase + string.digits) for _ in range(8))
        db.session.commit()
        flash("You're now an affiliate!", "success")
        return redirect(url_for("instructor.affiliate"))

    referral_url = url_for("auth.signup", ref=current_user.affiliate_code, _external=True) if current_user.affiliate_code else None
    return render_template("instructor/affiliate.html", referral_url=referral_url)


@instructor_bp.route("/instructor/profile", methods=["GET", "POST"])
@instructor_required
def profile():
    if request.method == "POST":
        current_user.first_name = request.form.get("first_name", "").strip()
        current_user.last_name = request.form.get("last_name", "").strip()
        current_user.title = request.form.get("title", "").strip() or None
        current_user.phone = request.form.get("phone", "").strip()
        current_user.address = request.form.get("address", "").strip()
        current_user.biography = request.form.get("biography", "").strip()

        links = {}
        for platform in ["website", "linkedin", "twitter", "github"]:
            value = request.form.get(f"social_{platform}", "").strip()
            if value:
                links[platform] = value
        current_user.social_links = json.dumps(links)

        db.session.commit()
        flash("Profile updated.", "success")
        return redirect(url_for("instructor.profile"))

    try:
        social_links = json.loads(current_user.social_links) if current_user.social_links else {}
    except (ValueError, TypeError):
        social_links = {}

    from app.session_security import sessions_context

    return render_template("instructor/profile.html", social_links=social_links, **sessions_context(current_user))


@instructor_bp.route("/instructor/profile/password", methods=["POST"])
@instructor_required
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

    return redirect(url_for("instructor.profile"))
