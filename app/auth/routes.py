from authlib.integrations.base_client import OAuthError
from flask import Blueprint, current_app, flash, redirect, render_template, request, session, url_for
from flask_login import current_user, login_required, login_user, logout_user

from app.auth.forms import ForgotPasswordForm, LoginForm, ResetPasswordForm, SignupForm
from app.auth.tokens import generate_reset_token, verify_reset_token
from app.email_utils import send_email
from app.extensions import db, oauth
from app.models.role_permission import ROLE_STUDENT
from app.models.user import User
from app.models.user_session import UserSession
from app.session_security import destroy_session, get_max_sessions, register_session
from app.utils import default_landing_url


auth_bp = Blueprint("auth", __name__, template_folder="../templates/auth")


def _safe_next():
    next_page = request.form.get("next")
    if not next_page or not next_page.startswith("/"):
        return default_landing_url(current_user)
    return next_page


def _flash_if_evicted(evicted):
    if not evicted:
        return
    limit = get_max_sessions()
    flash(
        f"This account is limited to {limit} active device{'s' if limit != 1 else ''} — "
        f"your least-recently-active session was signed out to make room.",
        "info",
    )


@auth_bp.route("/signup", methods=["GET", "POST"])
def signup():
    if current_user.is_authenticated:
        return redirect(default_landing_url(current_user))

    form = SignupForm()
    if form.validate_on_submit():
        user = User(
            first_name=form.first_name.data.strip(),
            last_name=form.last_name.data.strip(),
            email=form.email.data.lower().strip(),
            role_id=ROLE_STUDENT,
        )
        user.set_password(form.password.data)
        db.session.add(user)
        db.session.commit()

        login_user(user)
        register_session(user)
        flash("Welcome! Your account has been created.", "success")
        return redirect(default_landing_url(user))

    return render_template("auth/signup.html", form=form)


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(default_landing_url(current_user))

    form = LoginForm()
    if form.validate_on_submit():
        user = User.query.filter_by(email=form.email.data.lower().strip()).first()
        if user is None or not user.check_password(form.password.data):
            flash("Incorrect email or password.", "danger")
            return render_template("auth/login.html", form=form)

        login_user(user, remember=form.remember_me.data)
        _flash_if_evicted(register_session(user))
        next_page = request.args.get("next")
        if not next_page or not next_page.startswith("/"):
            next_page = default_landing_url(user)
        return redirect(next_page)

    return render_template("auth/login.html", form=form)


@auth_bp.route("/google/login")
def google_login():
    if current_user.is_authenticated:
        return redirect(default_landing_url(current_user))

    if not current_app.config["GOOGLE_CLIENT_ID"]:
        flash("Google sign-in isn't configured on this server yet.", "danger")
        return redirect(url_for("auth.login"))

    redirect_uri = url_for("auth.google_callback", _external=True)
    return oauth.google.authorize_redirect(redirect_uri)


@auth_bp.route("/google/callback")
def google_callback():
    if not current_app.config["GOOGLE_CLIENT_ID"]:
        return redirect(url_for("auth.login"))

    try:
        token = oauth.google.authorize_access_token()
    except OAuthError:
        flash("Google sign-in was cancelled or failed.", "danger")
        return redirect(url_for("auth.login"))

    userinfo = token["userinfo"]
    email = userinfo["email"].lower().strip()
    google_id = userinfo["sub"]

    user = User.query.filter_by(google_id=google_id).first()
    if user is None:
        user = User.query.filter_by(email=email).first()
        if user is None:
            user = User(
                first_name=userinfo.get("given_name") or "",
                last_name=userinfo.get("family_name") or "",
                email=email,
                role_id=ROLE_STUDENT,
                google_id=google_id,
                image=userinfo.get("picture"),
            )
            db.session.add(user)
        else:
            user.google_id = google_id
        db.session.commit()

    login_user(user)
    _flash_if_evicted(register_session(user))
    flash("Signed in with Google.", "success")
    return redirect(default_landing_url(user))


@auth_bp.route("/logout")
@login_required
def logout():
    destroy_session()
    logout_user()
    flash("You've been logged out.", "info")
    return redirect(url_for("main.home"))


@auth_bp.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    form = ForgotPasswordForm()
    if form.validate_on_submit():
        user = User.query.filter_by(email=form.email.data.lower().strip()).first()
        if user:
            token = generate_reset_token(user)
            reset_url = url_for("auth.reset_password", token=token, _external=True)
            send_email(
                subject="Reset your password",
                recipients=[user.email],
                body_html=render_template("auth/email_reset_password.html", reset_url=reset_url, user=user),
            )
        flash("If that email is registered, a reset link has been sent.", "info")
        return redirect(url_for("auth.login"))

    return render_template("auth/forgot_password.html", form=form)


@auth_bp.route("/reset-password/<token>", methods=["GET", "POST"])
def reset_password(token):
    user = verify_reset_token(token)
    if user is None:
        flash("That reset link is invalid or has expired.", "danger")
        return redirect(url_for("auth.forgot_password"))

    form = ResetPasswordForm()
    if form.validate_on_submit():
        user.set_password(form.password.data)
        db.session.commit()
        flash("Your password has been reset. You can log in now.", "success")
        return redirect(url_for("auth.login"))

    return render_template("auth/reset_password.html", form=form)


@auth_bp.route("/sessions/<int:session_id>/revoke", methods=["POST"])
@login_required
def revoke_session(session_id):
    row = UserSession.query.filter_by(id=session_id, user_id=current_user.id).first()
    if row:
        db.session.delete(row)
        db.session.commit()
        flash("That session was signed out.", "success")
    return redirect(_safe_next())


@auth_bp.route("/sessions/revoke-others", methods=["POST"])
@login_required
def revoke_other_sessions():
    current_token = session.get("session_token")
    UserSession.query.filter(
        UserSession.user_id == current_user.id, UserSession.session_token != current_token
    ).delete(synchronize_session=False)
    db.session.commit()
    flash("All other sessions were signed out.", "success")
    return redirect(_safe_next())
