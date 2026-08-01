from sqlalchemy import case, func, or_

from app.extensions import db
from app.models.category import Category
from app.models.course import COURSE_TYPE_GENERAL, STATUS_ACTIVE, Course
from app.models.curriculum import Lesson
from app.models.review import Rating

PER_PAGE = 12

LEVEL_OPTIONS = ["beginner", "intermediate", "advanced"]

SORT_OPTIONS = [
    ("newest", "Newest"),
    ("lowest-price", "Price: Low to High"),
    ("highest-price", "Price: High to Low"),
    ("discounted", "On Sale"),
    ("highest-rating", "Highest Rated"),
]


def rating_subquery():
    """Per-course average rating + review count, excluding curated homepage testimonials."""
    return (
        db.session.query(
            Rating.ratable_id.label("course_id"),
            func.avg(Rating.rating).label("avg_rating"),
            func.count(Rating.id).label("rating_count"),
        )
        .filter(Rating.ratable_type == "course", Rating.is_featured.is_(False))
        .group_by(Rating.ratable_id)
        .subquery()
    )


def effective_price_expr():
    """The price a buyer actually pays: discounted_price when a discount is active, else price."""
    return case((Course.discount_flag.is_(True), Course.discounted_price), else_=Course.price)


def available_languages():
    rows = (
        db.session.query(Course.language)
        .filter(Course.status == STATUS_ACTIVE, Course.language.isnot(None), Course.language != "")
        .distinct()
        .order_by(Course.language)
        .all()
    )
    return [r[0] for r in rows]


def filter_courses(*, category_slug=None, price=None, level=None, language=None, min_rating=None, q=None, sort_by=None, page=1):
    """Single-query catalog filter/sort/paginate. Returns (cards, pagination, selected_category)."""
    ratings = rating_subquery()

    query = Course.query.filter(Course.status == STATUS_ACTIVE, Course.course_type == COURSE_TYPE_GENERAL).outerjoin(
        ratings, Course.id == ratings.c.course_id
    )

    selected_category = None
    if category_slug:
        selected_category = Category.query.filter_by(slug=category_slug).first()
        if selected_category:
            if selected_category.parent:
                query = query.filter(Course.sub_category_id == selected_category.id)
            else:
                query = query.filter(Course.category_id == selected_category.id)

    if price == "free":
        query = query.filter(Course.is_free_course.is_(True))
    elif price == "paid":
        query = query.filter(Course.is_free_course.is_(False))

    if level in LEVEL_OPTIONS:
        query = query.filter(Course.level == level)

    if language:
        query = query.filter(Course.language == language)

    if min_rating:
        query = query.filter(ratings.c.avg_rating >= min_rating)

    if q:
        like = f"%{q.strip()}%"
        query = query.filter(
            or_(
                Course.title.ilike(like),
                Course.short_description.ilike(like),
                Course.description.ilike(like),
                Course.language.ilike(like),
            )
        )

    if sort_by == "lowest-price":
        query = query.order_by(effective_price_expr().asc())
    elif sort_by == "highest-price":
        query = query.order_by(effective_price_expr().desc())
    elif sort_by == "discounted":
        query = query.filter(Course.discount_flag.is_(True)).order_by(Course.date_added.desc())
    elif sort_by == "highest-rating":
        query = query.order_by(func.coalesce(ratings.c.avg_rating, 0).desc())
    else:
        sort_by = "newest"
        query = query.order_by(Course.date_added.desc())

    query = query.add_columns(ratings.c.avg_rating, ratings.c.rating_count)

    pagination = query.paginate(page=page, per_page=PER_PAGE, error_out=False)

    course_ids = [row[0].id for row in pagination.items]
    lesson_counts = (
        dict(
            db.session.query(Lesson.course_id, func.count(Lesson.id))
            .filter(Lesson.course_id.in_(course_ids))
            .group_by(Lesson.course_id)
            .all()
        )
        if course_ids
        else {}
    )

    cards = [to_card(course, avg_rating, rating_count, lesson_counts.get(course.id, 0)) for course, avg_rating, rating_count in pagination.items]

    return cards, pagination, selected_category


def to_card(course, avg_rating, rating_count, lesson_count):
    return {
        "course": course,
        "avg_rating": round(avg_rating, 1) if avg_rating else 0,
        "rating_count": rating_count or 0,
        "lesson_count": lesson_count,
        "effective_price": course.discounted_price if course.discount_flag else course.price,
    }
