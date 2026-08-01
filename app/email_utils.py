from flask import current_app
from flask_mail import Message

from app.extensions import mail


def send_email(subject, recipients, body_html):
    """Send an email if SMTP is configured; otherwise log it so local dev isn't blocked on real credentials."""
    if not current_app.config.get("MAIL_USERNAME"):
        current_app.logger.info("MAIL not configured — skipping send. Subject: %s To: %s", subject, recipients)
        return
    msg = Message(subject=subject, recipients=recipients, html=body_html)
    mail.send(msg)
