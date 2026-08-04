import json

from flask import Blueprint, redirect, render_template, request, session, url_for

from app.models.content import Settings

main_bp = Blueprint("main", __name__, template_folder="../templates/main")

# Shown when the admin hasn't configured any homepage feature cards yet (Homepage
# Builder, app/admin/routes.py:settings_homepage) — one shared list drives both
# home.html's card grid and home_theme2.html's bento grid.
DEFAULT_HOMEPAGE_FEATURES = [
    {"icon": "bi-clock-history", "title": "Learn at your pace",
     "description": "Lifetime access to every course you enroll in — pause, rewind, and pick up whenever you're ready."},
    {"icon": "bi-person-video3", "title": "Expert instructors",
     "description": "Courses built and taught by working practitioners, not just readers of a script."},
    {"icon": "bi-camera-video", "title": "Live classes",
     "description": "Real-time sessions with Q&A, not just pre-recorded video."},
    {"icon": "bi-patch-check", "title": "Quizzes, badges & certificates",
     "description": "Track real progress with graded quizzes, completion badges, and a shareable certificate at the finish line."},
    {"icon": "bi-book", "title": "eBooks included",
     "description": "Read alongside your courses, no extra purchase needed."},
    {"icon": "bi-calendar-check", "title": "1:1 tutor bookings",
     "description": "Book time directly with instructors when you're stuck."},
]


@main_bp.route("/currency/switch", methods=["POST"])
def switch_currency():
    from app.models.commerce import Currency

    code = request.form.get("currency_code")
    if code and Currency.query.filter_by(code=code).first():
        session["currency_code"] = code
    return redirect(request.referrer or url_for("main.home"))


def _setting(key, default=""):
    row = Settings.query.filter_by(key=key).first()
    return row.value if row and row.value else default


@main_bp.route("/")
def home():
    from app.models.review import Rating

    row = Settings.query.filter_by(key="homepage_slider").first()
    slides = json.loads(row.value) if row and row.value else []

    theme_row = Settings.query.filter_by(key="active_theme").first()
    active_theme = theme_row.value if theme_row and theme_row.value else "theme1"

    features_row = Settings.query.filter_by(key="homepage_features").first()
    features = json.loads(features_row.value) if features_row and features_row.value else []

    context = {
        "slides": slides,
        "hero_headline": _setting("homepage_hero_headline", "Start learning from the"),
        "hero_highlight": _setting("homepage_hero_highlight", "best platform"),
        "hero_subtext": _setting(
            "homepage_hero_subtext",
            "Study any topic, at any pace. Build real skills with structured courses, hands-on quizzes, and instructors who actually respond.",
        ),
        "features": features or DEFAULT_HOMEPAGE_FEATURES,
        "testimonials": Rating.query.filter_by(is_featured=True).order_by(Rating.date_added.desc()).all(),
        **_home_stats(),
    }

    template = "main/home_theme2.html" if active_theme == "theme2" else "main/home.html"
    return render_template(template, **context)


def _home_stats():
    from sqlalchemy import func

    from app.extensions import db
    from app.models.category import Category
    from app.models.course import Course
    from app.models.ebook import Ebook
    from app.models.role_permission import ROLE_STUDENT
    from app.models.user import User

    total_courses = Course.query.count()
    total_instructors = User.query.filter_by(is_instructor=True).count()
    total_students = User.query.filter_by(role_id=ROLE_STUDENT, is_instructor=False).count()
    total_ebooks = Ebook.query.count()

    category_counts = (
        db.session.query(Category, func.count(Course.id))
        .outerjoin(Course, Course.category_id == Category.id)
        .filter(Category.parent.is_(None))
        .group_by(Category.id)
        .order_by(func.count(Course.id).desc())
        .limit(6)
        .all()
    )

    return {
        "total_courses": total_courses,
        "total_instructors": total_instructors,
        "total_students": total_students,
        "total_ebooks": total_ebooks,
        "category_counts": category_counts,
    }
