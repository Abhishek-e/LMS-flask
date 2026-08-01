from itsdangerous import URLSafeTimedSerializer
from flask import current_app

from app.extensions import db

PASSWORD_RESET_SALT = "password-reset"
PASSWORD_RESET_MAX_AGE = 60 * 60  # 1 hour


def generate_reset_token(user):
    serializer = URLSafeTimedSerializer(current_app.config["SECRET_KEY"])
    # Binding to a fragment of the current password hash makes the token single-use in
    # practice: once the password changes (via this reset or any other path), old tokens
    # stop matching and can't be replayed for the rest of their validity window.
    return serializer.dumps({"user_id": user.id, "pw": user.password[-12:]}, salt=PASSWORD_RESET_SALT)


def verify_reset_token(token):
    serializer = URLSafeTimedSerializer(current_app.config["SECRET_KEY"])
    try:
        data = serializer.loads(token, salt=PASSWORD_RESET_SALT, max_age=PASSWORD_RESET_MAX_AGE)
    except Exception:
        return None

    from app.models.user import User

    user = db.session.get(User, data["user_id"])
    if user is None or user.password[-12:] != data["pw"]:
        return None
    return user
