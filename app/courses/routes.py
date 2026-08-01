import json

from flask import Blueprint, abort, flash, redirect, render_template, request, session, url_for
from flask_login import current_user, login_required
from sqlalchemy import func

from app.courses.queries import LEVEL_OPTIONS, SORT_OPTIONS, available_languages, filter_courses
from app.extensions import db
from app.models.category import Category
from app.models.course import STATUS_ACTIVE, Course
from app.models.enrollment import Enrol
from app.models.review import Rating

courses_bp = Blueprint("courses", __name__, template_folder="../templates/courses")

COMPARE_MAX = 3


def _safe_redirect_back(default_endpoint):
    if request.referrer and request.referrer.startswith(request.host_url):
        return redirect(request.referrer)
    return redirect(url_for(default_endpoint))


def _parse_json_list(raw):
    try:
        data = json.loads(raw) if raw else []
    except (ValueError, TypeError):
        return []
    return data if isinstance(data, list) else []


@courses_bp.route("/courses")
def catalog():
    category_slug = request.args.get("category") or None
    price = request.args.get("price") or None
    level = request.args.get("level") or None
    language = request.args.get("language") or None
    min_rating = request.args.get("rating", type=int)
    q = request.args.get("q") or None
    sort_by = request.args.get("sort_by") or "newest"
    page = request.args.get("page", type=int, default=1)

    cards, pagination, selected_category = filter_courses(
        category_slug=category_slug,
        price=price,
        level=level,
        language=language,
        min_rating=min_rating,
        q=q,
        sort_by=sort_by,
        page=page,
    )

    categories = Category.query.filter_by(parent=None).order_by(Category.name).all()

    return render_template(
        "courses/catalog.html",
        cards=cards,
        pagination=pagination,
        categories=categories,
        selected_category=selected_category,
        languages=available_languages(),
        level_options=LEVEL_OPTIONS,
        sort_options=SORT_OPTIONS,
        filters={
            "category": category_slug,
            "price": price,
            "level": level,
            "language": language,
            "rating": min_rating,
            "q": q,
            "sort_by": sort_by,
        },
    )


@courses_bp.route("/course/<int:course_id>/<slug>")
def detail(course_id, slug):
    course = Course.query.filter_by(id=course_id, status=STATUS_ACTIVE).first_or_404()

    is_enrolled = (
        current_user.is_authenticated
        and Enrol.query.filter_by(user_id=current_user.id, course_id=course.id).first() is not None
    )

    avg_rating, rating_count = (
        db.session.query(func.avg(Rating.rating), func.count(Rating.id))
        .filter(Rating.ratable_type == "course", Rating.ratable_id == course.id, Rating.is_featured.is_(False))
        .first()
    )
    avg_rating = round(avg_rating, 1) if avg_rating else 0

    reviews = (
        Rating.query.filter_by(ratable_type="course", ratable_id=course.id, is_featured=False)
        .order_by(Rating.date_added.desc())
        .limit(10)
        .all()
    )

    lesson_count = sum(len(section.lessons) for section in course.curriculum_sections)

    return render_template(
        "courses/detail.html",
        course=course,
        is_enrolled=is_enrolled,
        avg_rating=avg_rating,
        rating_count=rating_count or 0,
        reviews=reviews,
        outcomes=_parse_json_list(course.outcomes),
        requirements=_parse_json_list(course.requirements),
        faqs=_parse_json_list(course.faqs),
        lesson_count=lesson_count,
    )


@courses_bp.route("/course/<int:course_id>/enroll-free", methods=["POST"])
@login_required
def enroll_free(course_id):
    course = Course.query.filter_by(id=course_id, status=STATUS_ACTIVE).first_or_404()
    if not course.is_free_course:
        abort(400)

    already_enrolled = Enrol.query.filter_by(user_id=current_user.id, course_id=course.id).first()
    if not already_enrolled:
        db.session.add(Enrol(user_id=current_user.id, course_id=course.id))
        db.session.commit()
        flash(f"You're enrolled in {course.title}!", "success")

    return redirect(url_for("courses.detail", course_id=course.id, slug=course.slug))


@courses_bp.route("/compare/add/<int:course_id>", methods=["POST"])
def compare_add(course_id):
    Course.query.filter_by(id=course_id, status=STATUS_ACTIVE).first_or_404()

    ids = session.get("compare", [])
    if course_id not in ids:
        if len(ids) >= COMPARE_MAX:
            flash(f"You can compare up to {COMPARE_MAX} courses at a time — remove one first.", "warning")
        else:
            ids.append(course_id)
            session["compare"] = ids
            flash("Added to comparison.", "success")

    return _safe_redirect_back("courses.catalog")


@courses_bp.route("/compare/remove/<int:course_id>", methods=["POST"])
def compare_remove(course_id):
    session["compare"] = [i for i in session.get("compare", []) if i != course_id]
    return _safe_redirect_back("courses.compare")


@courses_bp.route("/compare")
def compare():
    ids = session.get("compare", [])
    courses = Course.query.filter(Course.id.in_(ids)).all() if ids else []
    courses.sort(key=lambda c: ids.index(c.id))

    rows = []
    for course in courses:
        avg_rating, rating_count = (
            db.session.query(func.avg(Rating.rating), func.count(Rating.id))
            .filter(Rating.ratable_type == "course", Rating.ratable_id == course.id, Rating.is_featured.is_(False))
            .first()
        )
        rows.append(
            {
                "course": course,
                "avg_rating": round(avg_rating, 1) if avg_rating else 0,
                "rating_count": rating_count or 0,
                "lesson_count": sum(len(s.lessons) for s in course.curriculum_sections),
            }
        )

    return render_template("compare/compare.html", rows=rows, compare_max=COMPARE_MAX)
