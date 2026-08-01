import json

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.extensions import db
from app.models.commerce import Payment
from app.models.course import Course
from app.models.curriculum import Lesson
from app.models.ebook import EbookPurchase
from app.models.enrollment import Enrol, WatchHistory
from app.models.messaging import Notification
from app.models.support import Badge

dashboard_bp = Blueprint("dashboard", __name__, template_folder="../templates/dashboard")

SOCIAL_PLATFORMS = ["website", "linkedin", "twitter", "github"]


@dashboard_bp.route("/dashboard/my-courses")
@login_required
def my_courses():
    enrollments = Enrol.query.filter_by(user_id=current_user.id).order_by(Enrol.date_added.desc()).all()
    course_ids = [e.course_id for e in enrollments]
    histories = (
        {h.course_id: h for h in WatchHistory.query.filter(WatchHistory.student_id == current_user.id, WatchHistory.course_id.in_(course_ids)).all()}
        if course_ids
        else {}
    )

    items = [
        {"course": e.course, "progress": histories[e.course_id].course_progress if e.course_id in histories else 0, "enrolled_at": e.date_added}
        for e in enrollments
    ]

    return render_template("dashboard/my_courses.html", items=items)


@dashboard_bp.route("/dashboard/ebooks")
@login_required
def ebooks():
    course_ids = [e.course_id for e in Enrol.query.filter_by(user_id=current_user.id).all()]

    lessons = (
        Lesson.query.filter(Lesson.course_id.in_(course_ids), Lesson.lesson_type == "document").order_by(Lesson.course_id, Lesson.order).all()
        if course_ids
        else []
    )

    by_course = {}
    for lesson in lessons:
        by_course.setdefault(lesson.course, []).append(lesson)

    purchased_ebooks = [p.ebook for p in EbookPurchase.query.filter_by(user_id=current_user.id).all()]

    return render_template("dashboard/ebooks.html", by_course=by_course, purchased_ebooks=purchased_ebooks)


@dashboard_bp.route("/dashboard/purchases")
@login_required
def purchases():
    payments = Payment.query.filter_by(user_id=current_user.id).order_by(Payment.date_added.desc()).all()
    return render_template("dashboard/purchases.html", payments=payments)


LEVEL_BADGE_TYPES = {
    "beginner": "completed_beginner_course",
    "intermediate": "completed_intermediate_course",
    "advanced": "completed_advanced_course",
}


@dashboard_bp.route("/dashboard/badges")
@login_required
def badges():
    completed_course_ids = [
        h.course_id for h in WatchHistory.query.filter_by(student_id=current_user.id).filter(WatchHistory.completed_date.isnot(None)).all()
    ]
    completed_levels = {c.level for c in Course.query.filter(Course.id.in_(completed_course_ids)).all()} if completed_course_ids else set()

    all_badges = Badge.query.filter(Badge.type.in_(LEVEL_BADGE_TYPES.values())).all()
    badges_by_type = {b.type: b for b in all_badges}

    rows = []
    for level, badge_type in LEVEL_BADGE_TYPES.items():
        badge = badges_by_type.get(badge_type)
        if not badge:
            continue
        rows.append({"badge": badge, "level": level, "earned": level in completed_levels})

    return render_template("dashboard/badges.html", rows=rows)


@dashboard_bp.route("/dashboard/account", methods=["GET", "POST"])
@login_required
def account():
    if request.method == "POST":
        current_user.first_name = request.form.get("first_name", "").strip()
        current_user.last_name = request.form.get("last_name", "").strip()
        current_user.phone = request.form.get("phone", "").strip()
        current_user.address = request.form.get("address", "").strip()
        current_user.biography = request.form.get("biography", "").strip()

        links = {}
        for platform in SOCIAL_PLATFORMS:
            value = request.form.get(f"social_{platform}", "").strip()
            if value:
                links[platform] = value
        current_user.social_links = json.dumps(links)

        db.session.commit()
        flash("Account updated.", "success")
        return redirect(url_for("dashboard.account"))

    try:
        social_links = json.loads(current_user.social_links) if current_user.social_links else {}
    except (ValueError, TypeError):
        social_links = {}

    from app.session_security import sessions_context

    return render_template(
        "dashboard/account.html", social_links=social_links, social_platforms=SOCIAL_PLATFORMS, **sessions_context(current_user)
    )


@dashboard_bp.route("/dashboard/account/password", methods=["POST"])
@login_required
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

    return redirect(url_for("dashboard.account"))


@dashboard_bp.route("/dashboard/notifications")
@login_required
def notifications():
    items = Notification.query.filter_by(to_user=current_user.id).order_by(Notification.created_at.desc()).limit(50).all()
    unread_ids = [n.id for n in items if not n.status]
    if unread_ids:
        Notification.query.filter(Notification.id.in_(unread_ids)).update({"status": True}, synchronize_session=False)
        db.session.commit()
    return render_template("dashboard/notifications.html", items=items)
