from datetime import datetime, timezone

from app.extensions import db


class CustomPage(db.Model):
    """Static CMS page (About, Terms, Privacy, ...)."""

    __tablename__ = "custom_page"

    custom_page_id = db.Column(db.Integer, primary_key=True)
    page_title = db.Column(db.String(255), nullable=False)
    page_content = db.Column(db.Text, nullable=False)
    page_url = db.Column(db.String(255), nullable=False, unique=True)
    button_title = db.Column(db.String(255))
    button_position = db.Column(db.String(255))
    status = db.Column(db.Boolean, nullable=False, default=True)


class SeoField(db.Model):
    """Meta tags for a fixed set of static routes (home, courses, blog, ...). Not per-post SEO."""

    __tablename__ = "seo_fields"

    id = db.Column(db.Integer, primary_key=True)
    route = db.Column(db.String(255), nullable=False, unique=True)
    url = db.Column(db.String(255))
    meta_title = db.Column(db.String(255))
    meta_keywords = db.Column(db.Text)
    meta_description = db.Column(db.Text)
    meta_robot = db.Column(db.Text)
    canonical_url = db.Column(db.String(255))
    custom_url = db.Column(db.String(255))
    og_title = db.Column(db.String(255))
    og_description = db.Column(db.Text)
    og_image = db.Column(db.String(255))
    json_ld = db.Column(db.Text)


class Settings(db.Model):
    """General/system key-value settings (site name, drip-content defaults, device-login cap, ...)."""

    __tablename__ = "settings"

    id = db.Column(db.Integer, primary_key=True)
    key = db.Column(db.String(255), nullable=False, unique=True)
    value = db.Column(db.Text)


class FrontendSettings(db.Model):
    """Display-oriented key-value settings scoped to the public frontend (page titles/subtitles, feature toggles)."""

    __tablename__ = "frontend_settings"

    id = db.Column(db.Integer, primary_key=True)
    key = db.Column(db.String(255), nullable=False, unique=True)
    value = db.Column(db.Text)
