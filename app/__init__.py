import json
from datetime import datetime, timezone

from flask import Flask
from werkzeug.middleware.proxy_fix import ProxyFix

from app.extensions import csrf, db, jwt, login_manager, mail, migrate, oauth
from app.nav import admin_nav_items, instructor_nav_items, student_nav_items
from app.utils import format_price, merge_query, resolve_active_currency, time_since, vimeo_embed_url, youtube_embed_url


def create_app(config_object="config.Config"):
    app = Flask(__name__)
    app.config.from_object(config_object)

    # Render (and most PaaS hosts) terminate TLS at an edge proxy and forward plain HTTP,
    # so without this Flask sees every request as http:// and generates http:// redirect
    # URIs for Google OAuth, which Google rejects as a mismatch against the https:// URI
    # registered in the Cloud Console. Harmless no-op on cPanel/local where there's no proxy.
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    app.jinja_env.globals["youtube_embed_url"] = youtube_embed_url
    app.jinja_env.globals["vimeo_embed_url"] = vimeo_embed_url
    app.jinja_env.globals["merge_query"] = merge_query
    app.jinja_env.globals["time_since"] = time_since
    app.jinja_env.globals["format_price"] = format_price
    app.jinja_env.globals["student_nav_items"] = student_nav_items
    app.jinja_env.globals["instructor_nav_items"] = instructor_nav_items
    app.jinja_env.globals["admin_nav_items"] = admin_nav_items
    app.jinja_env.filters["from_json"] = lambda raw: json.loads(raw) if raw else []

    @app.context_processor
    def inject_current_year():
        return {"current_year": datetime.now(timezone.utc).year}

    @app.context_processor
    def inject_active_currency():
        from app.models.commerce import Currency

        return {"active_currency": resolve_active_currency(), "all_currencies": Currency.query.order_by(Currency.code).all()}

    @app.context_processor
    def inject_site_settings():
        from flask import url_for

        from app.models.content import Settings

        rows = {row.key: row.value for row in Settings.query.filter(
            Settings.key.in_(
                ["site_name", "site_tagline", "footer_about", "contact_email", "contact_phone", "active_theme",
                 "logo_url", "favicon_url"]
            )
        ).all()}
        return {
            "site_name": rows.get("site_name") or "Academy LMS",
            "site_tagline": rows.get("site_tagline") or "",
            "footer_about": rows.get("footer_about") or "",
            "contact_email": rows.get("contact_email") or "",
            "contact_phone": rows.get("contact_phone") or "",
            "active_theme": rows.get("active_theme") or "theme1",
            "logo_url": rows.get("logo_url") or url_for("static", filename="img/logo-default.svg"),
            "favicon_url": rows.get("favicon_url") or url_for("static", filename="img/favicon-default.svg"),
        }

    @app.context_processor
    def inject_cart_count():
        from app.cart.routes import cart_count

        return {"cart_count": cart_count()}

    @app.context_processor
    def inject_compare_count():
        from flask import session

        return {"compare_count": len(session.get("compare", []))}

    @app.context_processor
    def inject_unread_counts():
        from flask_login import current_user

        if not current_user.is_authenticated:
            return {"unread_message_count": 0, "unread_notification_count": 0}

        from app.models.messaging import Message, Notification

        unread_messages = Message.query.filter_by(receiver=current_user.id, read_status=False).count()
        unread_notifications = Notification.query.filter_by(to_user=current_user.id, status=False).count()
        return {"unread_message_count": unread_messages, "unread_notification_count": unread_notifications}

    @app.before_request
    def enforce_session_validity():
        from flask import request
        from flask_login import current_user

        if request.endpoint in (None, "static") or not current_user.is_authenticated:
            return

        from app.session_security import validate_current_session

        validate_current_session()

    db.init_app(app)
    migrate.init_app(app, db)
    login_manager.init_app(app)
    csrf.init_app(app)
    mail.init_app(app)
    jwt.init_app(app)

    oauth.init_app(app)
    if app.config["GOOGLE_CLIENT_ID"] and app.config["GOOGLE_CLIENT_SECRET"]:
        oauth.register(
            name="google",
            client_id=app.config["GOOGLE_CLIENT_ID"],
            client_secret=app.config["GOOGLE_CLIENT_SECRET"],
            server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
            client_kwargs={"scope": "openid email profile"},
        )

    with app.app_context():
        from app import models  # noqa: F401  (registers models with SQLAlchemy metadata)

    from app.admin.routes import admin_bp
    from app.auth.routes import auth_bp
    from app.blog.routes import blog_bp
    from app.cart.routes import cart_bp
    from app.checkout.routes import checkout_bp
    from app.courses.routes import courses_bp
    from app.dashboard.routes import dashboard_bp
    from app.ebooks.routes import ebooks_bp
    from app.instructor.routes import instructor_bp
    from app.learn.routes import learn_bp
    from app.main.routes import main_bp
    from app.messaging.routes import messaging_bp
    from app.quiz.routes import quiz_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp, url_prefix="/auth")
    app.register_blueprint(blog_bp)
    app.register_blueprint(courses_bp)
    app.register_blueprint(cart_bp)
    app.register_blueprint(checkout_bp)
    app.register_blueprint(learn_bp)
    app.register_blueprint(quiz_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(messaging_bp)
    app.register_blueprint(instructor_bp)
    app.register_blueprint(ebooks_bp)
    app.register_blueprint(admin_bp)

    from app.cli import register_cli

    register_cli(app)

    return app
