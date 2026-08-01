import json
from datetime import datetime, timezone

from flask import Blueprint, abort, flash, redirect, render_template, url_for
from flask_login import current_user, login_required

from app.extensions import db
from app.models.course import Course
from app.models.curriculum import Lesson
from app.models.enrollment import Enrol, WatchHistory

learn_bp = Blueprint("learn", __name__, template_folder="../templates/learn")


def _ordered_lessons(course):
    return [lesson for section in course.curriculum_sections for lesson in section.lessons]


def _get_or_create_history(user, course):
    history = WatchHistory.query.filter_by(student_id=user.id, course_id=course.id).first()
    if not history:
        history = WatchHistory(student_id=user.id, course_id=course.id, completed_lesson="[]", course_progress=0)
        db.session.add(history)
        db.session.commit()
    return history


def _completed_ids(history):
    try:
        return set(json.loads(history.completed_lesson or "[]"))
    except (ValueError, TypeError):
        return set()


def _is_unlocked(course, lesson, ordered_lessons, completed_ids):
    """Simplified drip content: with enable_drip_content on, a lesson unlocks once every
    earlier lesson in the course has been marked complete. Free-preview lessons are always open."""
    if lesson.is_free or not course.enable_drip_content:
        return True
    prior = ordered_lessons[: ordered_lessons.index(lesson)]
    return all(p.id in completed_ids for p in prior)


def _is_enrolled(course):
    return current_user.is_authenticated and Enrol.query.filter_by(user_id=current_user.id, course_id=course.id).first() is not None


def mark_lesson_complete(user, course, lesson):
    """Shared by the player's 'mark complete' action and quiz submission — a submitted
    quiz counts as 'complete' the same way finishing a video/text lesson does."""
    history = _get_or_create_history(user, course)
    completed = _completed_ids(history)
    completed.add(lesson.id)
    history.completed_lesson = json.dumps(list(completed))

    ordered = _ordered_lessons(course)
    total = len(ordered)
    ordered_ids = {l.id for l in ordered}
    history.course_progress = int(round(len(completed & ordered_ids) / total * 100)) if total else 0
    if history.course_progress >= 100 and not history.completed_date:
        history.completed_date = datetime.now(timezone.utc)

    db.session.commit()
    return history


@learn_bp.route("/learn/<int:course_id>")
@login_required
def start(course_id):
    course = Course.query.get_or_404(course_id)
    if not _is_enrolled(course):
        flash("Enroll in this course to access the player.", "info")
        return redirect(url_for("courses.detail", course_id=course.id, slug=course.slug))

    ordered = _ordered_lessons(course)
    if not ordered:
        flash("This course doesn't have any lessons yet.", "info")
        return redirect(url_for("courses.detail", course_id=course.id, slug=course.slug))

    history = _get_or_create_history(current_user, course)
    target = history.watching_lesson_id or ordered[0].id
    return redirect(url_for("learn.player", course_id=course.id, lesson_id=target))


@learn_bp.route("/learn/<int:course_id>/lesson/<int:lesson_id>")
@login_required
def player(course_id, lesson_id):
    course = Course.query.get_or_404(course_id)
    lesson = Lesson.query.filter_by(id=lesson_id, course_id=course.id).first_or_404()

    enrolled = _is_enrolled(course)
    if not enrolled and not lesson.is_free:
        flash("Enroll in this course to access this lesson.", "info")
        return redirect(url_for("courses.detail", course_id=course.id, slug=course.slug))

    ordered = _ordered_lessons(course)
    history = _get_or_create_history(current_user, course) if enrolled else None
    completed_ids = _completed_ids(history) if history else set()

    if enrolled and not _is_unlocked(course, lesson, ordered, completed_ids):
        flash("Complete the previous lesson first.", "warning")
        return redirect(url_for("learn.player", course_id=course.id, lesson_id=ordered[0].id))

    if enrolled:
        history.watching_lesson_id = lesson.id
        db.session.commit()

    idx = ordered.index(lesson)
    prev_lesson = ordered[idx - 1] if idx > 0 else None
    next_lesson = ordered[idx + 1] if idx < len(ordered) - 1 else None

    return render_template(
        "learn/player.html",
        course=course,
        lesson=lesson,
        ordered_lessons=ordered,
        completed_ids=completed_ids,
        enrolled=enrolled,
        prev_lesson=prev_lesson,
        next_lesson=next_lesson,
        progress=history.course_progress if history else 0,
    )


@learn_bp.route("/learn/<int:course_id>/lesson/<int:lesson_id>/complete", methods=["POST"])
@login_required
def mark_complete(course_id, lesson_id):
    course = Course.query.get_or_404(course_id)
    lesson = Lesson.query.filter_by(id=lesson_id, course_id=course.id).first_or_404()

    if not _is_enrolled(course):
        abort(403)

    mark_lesson_complete(current_user, course, lesson)

    ordered = _ordered_lessons(course)
    idx = ordered.index(lesson)
    next_lesson = ordered[idx + 1] if idx < len(ordered) - 1 else None
    if next_lesson:
        return redirect(url_for("learn.player", course_id=course.id, lesson_id=next_lesson.id))

    flash("You've completed the course!", "success")
    return redirect(url_for("learn.player", course_id=course.id, lesson_id=lesson.id))
