import json
import os

import click

from datetime import datetime, timedelta, timezone

from app.extensions import db
from app.main.routes import DEFAULT_HOMEPAGE_FEATURES
from app.models.category import Category
from app.models.commerce import Coupon, Currency, PaymentGateway
from app.models.content import Settings
from app.models.course import Course
from app.models.curriculum import Lesson, Section
from app.models.quiz import Question
from app.models.review import Comment, Rating
from app.models.role_permission import ROLE_ADMIN, ROLE_STUDENT, Role
from app.models.support import Badge
from app.models.user import User

DEV_ADMIN_EMAIL = "admin@academylms.example"
DEV_ADMIN_PASSWORD = "Admin@12345"


def register_cli(app):
    app.cli.add_command(seed)
    app.cli.add_command(seed_demo)
    app.cli.add_command(install)


@click.command("seed")
def seed():
    """Idempotent baseline data: roles, currencies, payment gateways, core settings, a dev admin account."""
    _run_seed()


def _run_seed():
    if not Role.query.get(ROLE_ADMIN):
        db.session.add(Role(id=ROLE_ADMIN, name="Admin"))
    if not Role.query.get(ROLE_STUDENT):
        db.session.add(Role(id=ROLE_STUDENT, name="Student"))
    db.session.commit()

    currencies = [
        ("US Dollar", "USD", "$", True, False),
        ("Euro", "EUR", "€", True, False),
        ("British Pound", "GBP", "£", True, False),
        ("Indian Rupee", "INR", "₹", False, True),
    ]
    for name, code, symbol, stripe_ok, razorpay_ok in currencies:
        if not Currency.query.filter_by(code=code).first():
            db.session.add(
                Currency(name=name, code=code, symbol=symbol, stripe_supported=stripe_ok, razorpay_supported=razorpay_ok)
            )

    gateways = [
        ("stripe", "Stripe", "Pay by card via Stripe."),
        ("razorpay", "Razorpay", "Pay by card, UPI, or wallet via Razorpay."),
    ]
    for identifier, title, description in gateways:
        if not PaymentGateway.query.filter_by(identifier=identifier).first():
            db.session.add(PaymentGateway(identifier=identifier, title=title, description=description))

    settings_defaults = {
        "site_name": "Academy LMS",
        "site_tagline": "Learn without limits",
        "instructor_revenue_share": "70",
    }
    for key, value in settings_defaults.items():
        if not Settings.query.filter_by(key=key).first():
            db.session.add(Settings(key=key, value=value))

    level_badges = [
        ("completed_beginner_course", "Beginner Graduate", "Completed a beginner-level course"),
        ("completed_intermediate_course", "Intermediate Achiever", "Completed an intermediate-level course"),
        ("completed_advanced_course", "Advanced Master", "Completed an advanced-level course"),
    ]
    for badge_type, title, description in level_badges:
        if not Badge.query.filter_by(type=badge_type).first():
            db.session.add(Badge(type=badge_type, title=title, description=description, condition_from=1))

    if not User.query.filter_by(email=DEV_ADMIN_EMAIL).first():
        admin = User(first_name="Academy", last_name="Admin", email=DEV_ADMIN_EMAIL, role_id=ROLE_ADMIN, status=1)
        admin.set_password(DEV_ADMIN_PASSWORD)
        db.session.add(admin)
        click.echo(f"Created dev admin: {DEV_ADMIN_EMAIL} / {DEV_ADMIN_PASSWORD} (change this in production)")

    db.session.commit()
    click.echo("Seed complete.")


@click.command("seed-demo")
def seed_demo():
    """A few sample categories/courses/lessons for local development. Not for production."""
    categories = [
        ("Web Development", "web-development", "bi-code-slash"),
        ("Design", "design", "bi-palette"),
        ("Business", "business", "bi-briefcase"),
    ]
    category_rows = {}
    for name, slug, icon in categories:
        cat = Category.query.filter_by(slug=slug).first()
        if not cat:
            cat = Category(name=name, slug=slug, font_awesome_class=icon)
            db.session.add(cat)
            db.session.flush()
        category_rows[slug] = cat

    instructor = User.query.filter_by(email="demo.instructor@academylms.example").first()
    if not instructor:
        instructor = User(
            first_name="Dana",
            last_name="Instructor",
            email="demo.instructor@academylms.example",
            role_id=ROLE_STUDENT,
            is_instructor=True,
            status=1,
            biography="Demo instructor account seeded for local development.",
        )
        instructor.set_password("Instructor@12345")
        db.session.add(instructor)
        db.session.flush()

    demo_students = {}
    for first, last, email in [
        ("Priya", "Nair", "priya.nair@example.com"),
        ("Marcus", "Webb", "marcus.webb@example.com"),
        ("Elena", "Ortiz", "elena.ortiz@example.com"),
    ]:
        student = User.query.filter_by(email=email).first()
        if not student:
            student = User(first_name=first, last_name=last, email=email, role_id=ROLE_STUDENT, status=1)
            student.set_password("Student@12345")
            db.session.add(student)
            db.session.flush()
        demo_students[email] = student

    demo_courses = [
        {
            "title": "Flask for Beginners",
            "slug": "web-development",
            "short_description": "Build your first web app with Flask.",
            "price": 0,
            "is_free_course": True,
            "level": "beginner",
        },
        {
            "title": "Modern UI Design Principles",
            "slug": "design",
            "short_description": "Learn the fundamentals of clean, usable interface design.",
            "price": 49.99,
            "is_free_course": False,
            "level": "intermediate",
        },
    ]

    for data in demo_courses:
        course = Course.query.filter_by(title=data["title"]).first()
        if not course:
            course = Course(
                title=data["title"],
                short_description=data["short_description"],
                description=data["short_description"],
                outcomes=json.dumps(["Understand the core concepts", "Build a real project", "Practice with quizzes"]),
                requirements=json.dumps(["No prior experience required"]),
                language="English",
                level=data["level"],
                category_id=category_rows[data["slug"]].id,
                price=data["price"],
                is_free_course=data["is_free_course"],
                creator=instructor.id,
                status="active",
            )
            db.session.add(course)
            db.session.flush()

        section = Section.query.filter_by(course_id=course.id, title="Getting Started").first()
        if not section:
            section = Section(title="Getting Started", course_id=course.id, order=1)
            db.session.add(section)
            db.session.flush()

        if not Lesson.query.filter_by(course_id=course.id, title="Welcome").first():
            db.session.add_all(
                [
                    Lesson(title="Welcome", course_id=course.id, section_id=section.id, order=1, lesson_type="text", is_free=True, summary="Introduction to the course."),
                    Lesson(title="Core Concepts", course_id=course.id, section_id=section.id, order=2, lesson_type="video", is_free=False, video_type="youtube", video_url="https://www.youtube.com/watch?v=REPLACE_WITH_REAL_VIDEO_ID"),
                ]
            )
            db.session.flush()

        if not Lesson.query.filter_by(course_id=course.id, title="Course Handbook").first():
            db.session.add(
                Lesson(
                    title="Course Handbook",
                    course_id=course.id,
                    section_id=section.id,
                    order=4,
                    lesson_type="document",
                    is_free=False,
                    attachment="https://example.com/handbook.pdf",
                    attachment_type="pdf",
                    summary="Reference handbook covering everything in this course.",
                )
            )

        if not Comment.query.filter_by(commentable_type="course", commentable_id=course.id).first():
            db.session.add(
                Comment(
                    body="Welcome to the course! Feel free to ask questions here.",
                    user_id=instructor.id,
                    commentable_id=course.id,
                    commentable_type="course",
                )
            )

        quiz_lesson = Lesson.query.filter_by(course_id=course.id, title="Knowledge Check").first()
        if not quiz_lesson:
            quiz_lesson = Lesson(
                title="Knowledge Check",
                course_id=course.id,
                section_id=section.id,
                order=3,
                lesson_type="quiz",
                is_free=False,
                quiz_attempt=3,
                quiz_time_limit=5,
            )
            db.session.add(quiz_lesson)
            db.session.flush()

            db.session.add_all(
                [
                    Question(
                        lesson_id=quiz_lesson.id,
                        title="What language is Flask written in?",
                        type="radio",
                        number_of_options=3,
                        options=json.dumps(["Python", "Ruby", "PHP"]),
                        correct_answers=json.dumps([0]),
                        order=1,
                    ),
                    Question(
                        lesson_id=quiz_lesson.id,
                        title="Which of these are HTTP methods? (select all that apply)",
                        type="checkbox",
                        number_of_options=4,
                        options=json.dumps(["GET", "POST", "FETCH", "DELETE"]),
                        correct_answers=json.dumps([0, 1, 3]),
                        order=2,
                    ),
                ]
            )

    course_two = Course.query.filter_by(title="Modern UI Design Principles").first()
    if course_two and not course_two.discount_flag:
        course_two.discount_flag = True
        course_two.discounted_price = 34.99

    if not Coupon.query.filter_by(code="WELCOME10").first():
        db.session.add(
            Coupon(
                code="WELCOME10",
                discount_percentage=10,
                expiry_date=datetime.now(timezone.utc) + timedelta(days=365),
            )
        )

    # Homepage Builder (app/admin/routes.py:settings_homepage) content — only touches
    # settings that are genuinely unset/empty, so admin edits are never overwritten.
    homepage_hero_defaults = {
        "homepage_hero_headline": "Start learning from the",
        "homepage_hero_highlight": "best platform",
        "homepage_hero_subtext": "Study any topic, at any pace. Build real skills with structured courses, hands-on quizzes, and instructors who actually respond.",
    }
    for key, value in homepage_hero_defaults.items():
        if not Settings.query.filter_by(key=key).first():
            db.session.add(Settings(key=key, value=value))

    features_row = Settings.query.filter_by(key="homepage_features").first()
    if not features_row or not features_row.value or not json.loads(features_row.value):
        if features_row:
            features_row.value = json.dumps(DEFAULT_HOMEPAGE_FEATURES)
        else:
            db.session.add(Settings(key="homepage_features", value=json.dumps(DEFAULT_HOMEPAGE_FEATURES)))

    if not Rating.query.filter_by(is_featured=True).first():
        testimonials = [
            (instructor, 5, "Teaching on Academy LMS is the easiest platform I've used — the analytics and payout "
             "tools just work, and my students actually finish their courses."),
            (demo_students["priya.nair@example.com"], 5, "Flask for Beginners took me from zero to shipping my "
             "first web app in a weekend. The quizzes actually made things stick."),
            (demo_students["marcus.webb@example.com"], 4, "Modern UI Design Principles completely changed how I "
             "think about interfaces. Wish there were more advanced follow-up courses!"),
            (demo_students["elena.ortiz@example.com"], 5, "I love that I can learn at my own pace and pick up "
             "exactly where I left off. The certificate at the end was a nice touch too."),
        ]
        for user, stars, quote in testimonials:
            db.session.add(Rating(user_id=user.id, rating=stars, review=quote, is_featured=True))

    db.session.commit()
    click.echo("Demo data seeded.")


@click.command("install")
@click.option("--with-demo-data", is_flag=True, help="Also run seed-demo (sample courses/instructor) — local/staging only, skip in production.")
def install(with_demo_data):
    """One-time setup for a fresh install: runs the DB migrations, seeds baseline data,
    and creates the uploads folder. Safe to re-run — every step is idempotent."""
    from flask_migrate import upgrade

    click.echo("1/3 Running database migrations (flask db upgrade)...")
    upgrade()

    click.echo("2/3 Seeding baseline data (roles, currencies, payment gateways, settings, dev admin)...")
    _run_seed()
    if with_demo_data:
        click.echo("    Also seeding demo data (--with-demo-data)...")
        seed_demo.callback()

    click.echo("3/3 Creating uploads folder...")
    from flask import current_app

    uploads_dir = os.path.join(current_app.root_path, "static", "uploads")
    os.makedirs(uploads_dir, exist_ok=True)

    click.echo("")
    click.echo("Install complete.")
    click.echo(f"Log in as {DEV_ADMIN_EMAIL} / {DEV_ADMIN_PASSWORD} and change that password immediately"
                " (or create your real admin account first and delete this one) before going live.")
