from datetime import datetime, timezone

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import or_

from app.extensions import db
from app.models.booking import BOOKING_PENDING, TutorBooking
from app.models.course import Course
from app.models.enrollment import Enrol
from app.models.messaging import Message, MessageThread, Notification
from app.models.review import Comment
from app.models.role_permission import ROLE_ADMIN
from app.models.user import User

messaging_bp = Blueprint("messaging", __name__, template_folder="../templates/messaging")


def _thread_code(user_a_id, user_b_id):
    lo, hi = sorted([user_a_id, user_b_id])
    return f"dm-{lo}-{hi}"


def _get_or_create_thread(user_a_id, user_b_id):
    """MessageThread's unique constraint is on the literal (sender, receiver) pair, which
    would let A-messages-B and B-messages-A become two different threads. Normalizing to a
    sorted (lo, hi) pair for both the code and the stored sender/receiver keeps it to one
    thread per pair regardless of who sends first."""
    code = _thread_code(user_a_id, user_b_id)
    thread = MessageThread.query.filter_by(message_thread_code=code).first()
    if not thread:
        lo, hi = sorted([user_a_id, user_b_id])
        thread = MessageThread(message_thread_code=code, sender=lo, receiver=hi)
        db.session.add(thread)
        db.session.commit()
    return thread


@messaging_bp.route("/messages")
@login_required
def inbox():
    threads = (
        MessageThread.query.filter(or_(MessageThread.sender == current_user.id, MessageThread.receiver == current_user.id))
        .order_by(MessageThread.last_message_timestamp.desc())
        .all()
    )

    thread_rows = []
    for t in threads:
        other_id = t.receiver if t.sender == current_user.id else t.sender
        other = db.session.get(User, other_id)
        last_message = Message.query.filter_by(message_thread_code=t.message_thread_code).order_by(Message.timestamp.desc()).first()
        unread = Message.query.filter_by(message_thread_code=t.message_thread_code, receiver=current_user.id, read_status=False).count()
        thread_rows.append({"thread": t, "other": other, "last_message": last_message, "unread": unread})

    admin = User.query.filter_by(role_id=ROLE_ADMIN).first()
    enrolled_courses = [e.course for e in Enrol.query.filter_by(user_id=current_user.id).all()]

    return render_template("messaging/inbox.html", thread_rows=thread_rows, admin=admin, enrolled_courses=enrolled_courses)


@messaging_bp.route("/messages/thread/<int:user_id>", methods=["GET", "POST"])
@login_required
def thread(user_id):
    other = db.session.get(User, user_id)
    if other is None or other.id == current_user.id:
        abort(404)

    t = _get_or_create_thread(current_user.id, other.id)

    if request.method == "POST":
        body = request.form.get("message", "").strip()
        if body:
            db.session.add(
                Message(message_thread_code=t.message_thread_code, message=body, sender=current_user.id, receiver=other.id)
            )
            t.last_message_timestamp = datetime.now(timezone.utc)
            db.session.commit()
        return redirect(url_for("messaging.thread", user_id=other.id))

    messages = Message.query.filter_by(message_thread_code=t.message_thread_code).order_by(Message.timestamp).all()
    unread_ids = [m.message_id for m in messages if m.receiver == current_user.id and not m.read_status]
    if unread_ids:
        Message.query.filter(Message.message_id.in_(unread_ids)).update({"read_status": True}, synchronize_session=False)
        db.session.commit()

    return render_template("messaging/thread.html", other=other, messages=messages)


@messaging_bp.route("/messages/course/<int:course_id>", methods=["GET", "POST"])
@login_required
def discussion(course_id):
    course = Course.query.get_or_404(course_id)
    if not Enrol.query.filter_by(user_id=current_user.id, course_id=course.id).first():
        abort(403)

    if request.method == "POST":
        body = request.form.get("body", "").strip()
        if body:
            db.session.add(Comment(body=body, user_id=current_user.id, commentable_id=course.id, commentable_type="course"))
            db.session.commit()
        return redirect(url_for("messaging.discussion", course_id=course.id))

    posts = Comment.query.filter_by(commentable_type="course", commentable_id=course.id).order_by(Comment.date_added.desc()).all()
    return render_template("messaging/discussion.html", course=course, posts=posts)


@messaging_bp.route("/book/<int:instructor_id>", methods=["GET", "POST"])
@login_required
def book_instructor(instructor_id):
    instructor = User.query.filter_by(id=instructor_id, is_instructor=True).first()
    if instructor is None or instructor.id == current_user.id:
        abort(404)

    if request.method == "POST":
        requested_raw = request.form.get("requested_at")
        try:
            requested_at = datetime.fromisoformat(requested_raw).replace(tzinfo=timezone.utc)
        except (TypeError, ValueError):
            requested_at = None

        if not requested_at:
            return render_template("messaging/book_instructor.html", instructor=instructor, error="Pick a valid date and time.")

        booking = TutorBooking(
            student_id=current_user.id,
            instructor_id=instructor.id,
            course_id=request.form.get("course_id", type=int) or None,
            requested_at=requested_at,
            duration_minutes=request.form.get("duration_minutes", type=int) or 30,
            status=BOOKING_PENDING,
            notes=request.form.get("notes", "").strip() or None,
        )
        db.session.add(booking)

        admin = User.query.filter_by(role_id=ROLE_ADMIN).first()
        if admin:
            db.session.add(
                Notification(
                    from_user=current_user.id,
                    to_user=admin.id,
                    type="tutor_booking",
                    title="New tutor booking request",
                    description=f"{current_user.full_name} requested a session with {instructor.full_name}.",
                )
            )

        db.session.commit()
        flash("Booking requested — the instructor will confirm it soon.", "success")
        return redirect(url_for("messaging.book_instructor", instructor_id=instructor.id))

    instructor_courses = Course.query.filter_by(creator=instructor.id).all()
    return render_template("messaging/book_instructor.html", instructor=instructor, courses=instructor_courses)
