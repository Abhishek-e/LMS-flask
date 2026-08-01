import json

from flask import Blueprint, redirect, render_template, request, session, url_for

from app.models.content import Settings

main_bp = Blueprint("main", __name__, template_folder="../templates/main")


@main_bp.route("/currency/switch", methods=["POST"])
def switch_currency():
    from app.models.commerce import Currency

    code = request.form.get("currency_code")
    if code and Currency.query.filter_by(code=code).first():
        session["currency_code"] = code
    return redirect(request.referrer or url_for("main.home"))


@main_bp.route("/")
def home():
    row = Settings.query.filter_by(key="homepage_slider").first()
    slides = json.loads(row.value) if row and row.value else []

    theme_row = Settings.query.filter_by(key="active_theme").first()
    active_theme = theme_row.value if theme_row and theme_row.value else "theme1"

    if active_theme == "theme2":
        return render_template("main/home_theme2.html", slides=slides, **_home_stats())
    return render_template("main/home.html", slides=slides)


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
