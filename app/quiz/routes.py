import json
from datetime import datetime, timezone

from flask import Blueprint, abort, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.extensions import db
from app.learn.routes import mark_lesson_complete
from app.models.course import Course
from app.models.curriculum import LESSON_TYPE_QUIZ, Lesson
from app.models.enrollment import Enrol
from app.models.quiz import Question, QuizResult

quiz_bp = Blueprint("quiz", __name__, template_folder="../templates/quiz")


def _require_enrolled_quiz(course_id, lesson_id):
    course = Course.query.get_or_404(course_id)
    lesson = Lesson.query.filter_by(id=lesson_id, course_id=course.id, lesson_type=LESSON_TYPE_QUIZ).first_or_404()
    if not Enrol.query.filter_by(user_id=current_user.id, course_id=course.id).first():
        abort(403)
    return course, lesson


@quiz_bp.route("/learn/<int:course_id>/quiz/<int:lesson_id>")
@login_required
def take(course_id, lesson_id):
    course, lesson = _require_enrolled_quiz(course_id, lesson_id)

    attempts = QuizResult.query.filter_by(user_id=current_user.id, lesson_id=lesson.id, is_submitted=True).order_by(QuizResult.date_added.desc()).all()
    attempts_used = len(attempts)
    max_attempts = lesson.quiz_attempt or 0
    can_attempt = max_attempts == 0 or attempts_used < max_attempts

    questions = Question.query.filter_by(lesson_id=lesson.id).order_by(Question.order).all()

    return render_template(
        "quiz/take.html",
        course=course,
        lesson=lesson,
        questions=questions,
        attempts=attempts,
        attempts_used=attempts_used,
        max_attempts=max_attempts,
        can_attempt=can_attempt,
        best_score=max((a.total_obtained_marks for a in attempts), default=None),
    )


@quiz_bp.route("/learn/<int:course_id>/quiz/<int:lesson_id>/submit", methods=["POST"])
@login_required
def submit(course_id, lesson_id):
    course, lesson = _require_enrolled_quiz(course_id, lesson_id)

    attempts_used = QuizResult.query.filter_by(user_id=current_user.id, lesson_id=lesson.id, is_submitted=True).count()
    if lesson.quiz_attempt and attempts_used >= lesson.quiz_attempt:
        abort(400)

    questions = Question.query.filter_by(lesson_id=lesson.id).order_by(Question.order).all()

    user_answers = {}
    correct_snapshot = {}
    correct_count = 0

    for q in questions:
        selected = request.form.getlist(f"question_{q.id}")
        selected_indexes = sorted(int(i) for i in selected if i.isdigit())
        user_answers[q.id] = selected_indexes

        try:
            correct_indexes = sorted(json.loads(q.correct_answers))
        except (ValueError, TypeError):
            correct_indexes = []
        correct_snapshot[q.id] = correct_indexes

        if selected_indexes == correct_indexes:
            correct_count += 1

    score_percent = round((correct_count / len(questions)) * 100, 2) if questions else 0

    result = QuizResult(
        lesson_id=lesson.id,
        user_id=current_user.id,
        user_answers=json.dumps(user_answers),
        correct_answers=json.dumps(correct_snapshot),
        total_obtained_marks=score_percent,
        is_submitted=True,
    )
    db.session.add(result)
    db.session.commit()

    mark_lesson_complete(current_user, course, lesson)

    return redirect(url_for("quiz.result", course_id=course.id, lesson_id=lesson.id, result_id=result.quiz_result_id))


@quiz_bp.route("/learn/<int:course_id>/quiz/<int:lesson_id>/result/<int:result_id>")
@login_required
def result(course_id, lesson_id, result_id):
    course, lesson = _require_enrolled_quiz(course_id, lesson_id)
    quiz_result = QuizResult.query.filter_by(quiz_result_id=result_id, user_id=current_user.id, lesson_id=lesson.id).first_or_404()

    questions = Question.query.filter_by(lesson_id=lesson.id).order_by(Question.order).all()
    user_answers = json.loads(quiz_result.user_answers)

    graded = []
    for q in questions:
        try:
            options = json.loads(q.options)
        except (ValueError, TypeError):
            options = []
        try:
            correct_indexes = json.loads(q.correct_answers)
        except (ValueError, TypeError):
            correct_indexes = []
        selected = user_answers.get(str(q.id), user_answers.get(q.id, []))
        graded.append(
            {
                "question": q,
                "options": options,
                "correct_indexes": set(correct_indexes),
                "selected_indexes": set(selected),
                "is_correct": sorted(selected) == sorted(correct_indexes),
            }
        )

    attempts_used = QuizResult.query.filter_by(user_id=current_user.id, lesson_id=lesson.id, is_submitted=True).count()
    can_retake = not lesson.quiz_attempt or attempts_used < lesson.quiz_attempt

    return render_template(
        "quiz/result.html",
        course=course,
        lesson=lesson,
        quiz_result=quiz_result,
        graded=graded,
        can_retake=can_retake,
    )
