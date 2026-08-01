import re
from functools import wraps

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.extensions import db
from app.models.blog import BLOG_STATUS_ACTIVE, BLOG_STATUS_INACTIVE, BLOG_STATUS_PENDING, Blog, BlogCategory, BlogComment
from app.models.messaging import Notification
from app.models.role_permission import ROLE_ADMIN
from app.models.user import User
from app.utils import save_uploaded_image

blog_bp = Blueprint("blog", __name__, template_folder="../templates/blog")


def _admin_required(view):
    @wraps(view)
    @login_required
    def wrapped(*args, **kwargs):
        if not current_user.is_admin:
            abort(403)
        return view(*args, **kwargs)

    return wrapped


def _unique_slug(model, pk_col, text, exclude_id=None):
    base = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "post"
    slug = base
    n = 2
    while True:
        q = model.query.filter_by(slug=slug)
        if exclude_id:
            q = q.filter(pk_col != exclude_id)
        if not q.first():
            return slug
        slug = f"{base}-{n}"
        n += 1


def _notify_admin(from_user_id, title, description):
    admin = User.query.filter_by(role_id=ROLE_ADMIN).first()
    if admin:
        db.session.add(
            Notification(from_user=from_user_id, to_user=admin.id, type="blog", title=title, description=description)
        )


# ---------------------------------------------------------------- public

@blog_bp.route("/blog")
def list_posts():
    page = request.args.get("page", 1, type=int)
    category_slug = request.args.get("category") or None

    query = Blog.query.filter_by(status=BLOG_STATUS_ACTIVE)
    selected_category = None
    if category_slug:
        selected_category = BlogCategory.query.filter_by(slug=category_slug).first()
        if selected_category:
            query = query.filter(Blog.blog_category_id == selected_category.blog_category_id)

    pagination = query.order_by(Blog.added_date.desc()).paginate(page=page, per_page=9, error_out=False)
    categories = BlogCategory.query.order_by(BlogCategory.title).all()

    return render_template(
        "blog/list.html",
        pagination=pagination,
        posts=pagination.items,
        categories=categories,
        selected_category=selected_category,
        filters={"category": category_slug},
    )


@blog_bp.route("/blog/<slug>")
def detail(slug):
    post = Blog.query.filter_by(slug=slug).first_or_404()
    is_owner_or_admin = current_user.is_authenticated and (current_user.id == post.user_id or current_user.is_admin)
    if post.status != BLOG_STATUS_ACTIVE and not is_owner_or_admin:
        abort(404)

    comments = [c for c in post.comments if c.parent_id is None]
    return render_template("blog/detail.html", post=post, comments=comments)


@blog_bp.route("/blog/<slug>/comment", methods=["POST"])
@login_required
def add_comment(slug):
    post = Blog.query.filter_by(slug=slug).first_or_404()
    body = request.form.get("comment", "").strip()
    if body:
        db.session.add(
            BlogComment(
                blog_id=post.blog_id,
                user_id=current_user.id,
                parent_id=request.form.get("parent_id", type=int) or None,
                comment=body,
            )
        )
        db.session.commit()
        flash("Comment posted.", "success")
    return redirect(url_for("blog.detail", slug=post.slug))


# ---------------------------------------------------------------- authoring

@blog_bp.route("/blog/new", methods=["GET", "POST"])
@login_required
def new():
    categories = BlogCategory.query.order_by(BlogCategory.title).all()

    if request.method == "POST":
        title = request.form.get("title", "").strip()
        category_id = request.form.get("blog_category_id", type=int)
        body = request.form.get("description", "").strip()

        if not title or not body or not category_id:
            flash("Title, category, and body are required.", "danger")
            return render_template("blog/form.html", post=None, categories=categories)

        thumbnail = save_uploaded_image(request.files.get("thumbnail"), "blog")
        post = Blog(
            blog_category_id=category_id,
            user_id=current_user.id,
            title=title,
            slug=_unique_slug(Blog, Blog.blog_id, title),
            keywords=request.form.get("keywords", "").strip() or None,
            description=body,
            thumbnail=thumbnail,
            status=BLOG_STATUS_ACTIVE if current_user.is_admin else BLOG_STATUS_PENDING,
        )
        db.session.add(post)
        db.session.flush()

        if not current_user.is_admin:
            _notify_admin(
                current_user.id,
                "New blog post awaiting approval",
                f"{current_user.full_name} submitted “{post.title}” for review.",
            )

        db.session.commit()
        flash("Published." if current_user.is_admin else "Submitted — awaiting admin approval.", "success")
        return redirect(url_for("blog.mine"))

    return render_template("blog/form.html", post=None, categories=categories)


@blog_bp.route("/blog/<int:blog_id>/edit", methods=["GET", "POST"])
@login_required
def edit(blog_id):
    post = Blog.query.get_or_404(blog_id)
    if post.user_id != current_user.id and not current_user.is_admin:
        abort(403)

    categories = BlogCategory.query.order_by(BlogCategory.title).all()

    if request.method == "POST":
        title = request.form.get("title", "").strip()
        category_id = request.form.get("blog_category_id", type=int)
        body = request.form.get("description", "").strip()

        if not title or not body or not category_id:
            flash("Title, category, and body are required.", "danger")
            return render_template("blog/form.html", post=post, categories=categories)

        if title != post.title:
            post.slug = _unique_slug(Blog, Blog.blog_id, title, exclude_id=post.blog_id)
        post.title = title
        post.blog_category_id = category_id
        post.description = body
        post.keywords = request.form.get("keywords", "").strip() or None

        thumbnail = save_uploaded_image(request.files.get("thumbnail"), "blog")
        if thumbnail:
            post.thumbnail = thumbnail

        # Re-editing a rejected/live post as a non-admin author sends it back to the queue —
        # admins editing their own post keep it live, matching the auto-publish rule on create.
        if not current_user.is_admin:
            post.status = BLOG_STATUS_PENDING

        db.session.commit()
        flash("Post updated." if current_user.is_admin else "Updated — awaiting admin approval.", "success")
        return redirect(url_for("blog.mine"))

    return render_template("blog/form.html", post=post, categories=categories)


@blog_bp.route("/blog/mine")
@login_required
def mine():
    posts = Blog.query.filter_by(user_id=current_user.id).order_by(Blog.added_date.desc()).all()
    if current_user.is_admin:
        template = "admin/blog_posts.html"
    elif current_user.is_instructor:
        template = "instructor/blog_posts.html"
    else:
        template = "dashboard/blog_posts.html"
    return render_template(template, posts=posts)


# ---------------------------------------------------------------- admin moderation

@blog_bp.route("/admin/blog")
@_admin_required
def admin_manage():
    status_filter = request.args.get("status") or None
    query = Blog.query
    if status_filter:
        query = query.filter_by(status=status_filter)
    posts = query.order_by(Blog.added_date.desc()).all()
    pending_count = Blog.query.filter_by(status=BLOG_STATUS_PENDING).count()
    return render_template("admin/blog_manage.html", posts=posts, status_filter=status_filter, pending_count=pending_count)


@blog_bp.route("/admin/blog/<int:blog_id>/approve", methods=["POST"])
@_admin_required
def admin_approve(blog_id):
    post = Blog.query.get_or_404(blog_id)
    post.status = BLOG_STATUS_ACTIVE
    db.session.add(
        Notification(
            from_user=current_user.id,
            to_user=post.user_id,
            type="blog",
            title="Your blog post is live",
            description=f"“{post.title}” was approved and is now published.",
        )
    )
    db.session.commit()
    flash("Post approved and published.", "success")
    return redirect(url_for("blog.admin_manage"))


@blog_bp.route("/admin/blog/<int:blog_id>/reject", methods=["POST"])
@_admin_required
def admin_reject(blog_id):
    post = Blog.query.get_or_404(blog_id)
    post.status = BLOG_STATUS_INACTIVE
    db.session.add(
        Notification(
            from_user=current_user.id,
            to_user=post.user_id,
            type="blog",
            title="Your blog post was not approved",
            description=f"“{post.title}” was not approved for publishing. You can edit and resubmit it.",
        )
    )
    db.session.commit()
    flash("Post rejected.", "info")
    return redirect(url_for("blog.admin_manage"))


@blog_bp.route("/admin/blog/categories")
@_admin_required
def admin_categories():
    categories = BlogCategory.query.order_by(BlogCategory.title).all()
    return render_template("admin/blog_categories.html", categories=categories)


@blog_bp.route("/admin/blog/categories/add", methods=["POST"])
@_admin_required
def admin_category_add():
    title = request.form.get("title", "").strip()
    if not title:
        flash("Give the category a name.", "danger")
        return redirect(url_for("blog.admin_categories"))

    db.session.add(
        BlogCategory(
            title=title,
            subtitle=request.form.get("subtitle", "").strip() or None,
            slug=_unique_slug(BlogCategory, BlogCategory.blog_category_id, title),
        )
    )
    db.session.commit()
    flash("Category added.", "success")
    return redirect(url_for("blog.admin_categories"))


@blog_bp.route("/admin/blog/categories/<int:category_id>/delete", methods=["POST"])
@_admin_required
def admin_category_delete(category_id):
    category = BlogCategory.query.get_or_404(category_id)
    if Blog.query.filter_by(blog_category_id=category.blog_category_id).first():
        flash("Can't delete a category that's in use — move its posts first.", "danger")
        return redirect(url_for("blog.admin_categories"))

    db.session.delete(category)
    db.session.commit()
    flash("Category deleted.", "info")
    return redirect(url_for("blog.admin_categories"))
