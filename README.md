# Academy LMS

A full-stack learning management system built with Flask — course marketplace, student/instructor/admin dashboards, quizzes, live classes, and payments.

## Features

- **Auth**: email/password + "Sign in with Google" (Authlib), password reset, concurrent-session limiting (cap active devices/IPs per account)
- **Catalog**: course browse/search/filter, course comparison, ratings & reviews
- **Commerce**: cart, wishlist, coupons, Stripe + Razorpay checkout, ebooks
- **Learning**: course player with progress tracking, drip content, multi-attempt quizzes, badges
- **Student dashboard**: my courses, teams, ebooks, messages, badges, account
- **Instructor dashboard**: course authoring (drag-and-drop curriculum), tutor booking, live classes (Zoom), payouts, affiliate program, analytics
- **Admin panel**: course/category/coupon management, enrollments, reports, user management (incl. bulk Excel import), site settings
- **Theming**: two switchable brand themes (admin-controlled) plus an independent light/dark mode toggle (user-controlled)

## Tech stack

Flask 3 (app-factory pattern) · Flask-SQLAlchemy + Flask-Migrate (Alembic) · Flask-Login · Flask-WTF (CSRF) · Flask-JWT-Extended · Flask-Mail · Authlib (Google OAuth) · Bootstrap 5 + vanilla JS · PostgreSQL (dev) / MySQL-MariaDB (production, via PyMySQL)

## Local setup

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

cp .env.example .env
# edit .env: at minimum set SECRET_KEY, JWT_SECRET_KEY, and DATABASE_URL
# (defaults to postgresql://localhost:5432/lms_database)

flask db upgrade
flask seed          # roles, currencies, payment gateways, core settings, a dev admin account
flask seed-demo     # optional: sample categories/courses/lessons for local development

flask run
```

The `flask seed` command prints a dev admin login (`admin@academylms.example` / `Admin@12345`) — change or replace this before going anywhere near production.

Google sign-in is optional locally: leave `GOOGLE_CLIENT_ID`/`GOOGLE_CLIENT_SECRET` blank in `.env` and password login keeps working; the Google button just redirects back with a notice instead of erroring.

## Deployment

Two supported paths, either running against the same SQLAlchemy models — no code differs between them beyond `DATABASE_URL` and which requirements file you install:

- **cPanel (Passenger, MySQL/MariaDB)**: see [DEPLOYMENT.md](DEPLOYMENT.md) for the full walkthrough. Uses `passenger_wsgi.py` and `requirements-cpanel.txt`.
- **Render (gunicorn, managed PostgreSQL)**: connect this repo in Render — it picks up `render.yaml` automatically, including provisioning its own Postgres database (cPanel's shared MySQL blocks external port 3306, so this avoids that entirely rather than fighting it). Uses `wsgi.py` and `requirements-render.txt`.

## Project structure

```
app/
  admin/ auth/ cart/ checkout/ courses/ dashboard/ ebooks/
  instructor/ learn/ main/ messaging/ quiz/          # blueprints
  models/                                            # SQLAlchemy models
  templates/ static/                                 # Jinja2 + CSS/JS
  extensions.py  session_security.py  utils.py
migrations/                                           # Alembic revisions
config.py            # env-driven app config
wsgi.py               # entry point (Render/local: gunicorn wsgi:app)
passenger_wsgi.py     # entry point (cPanel Passenger)
```
