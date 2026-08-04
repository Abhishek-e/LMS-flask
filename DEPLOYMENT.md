# Deploying Academy LMS to cPanel (Python App + MySQL)

This app is a Flask 3.x application (app-factory pattern, entry point `create_app()` in
`app/__init__.py`). Locally it runs against PostgreSQL; in production on cPanel it runs
against MySQL/MariaDB via the `mysql+pymysql://` driver — no application code differs
between the two, only the `DATABASE_URL` value and which pip requirements file you install.

## 0. What changed to make this portable to MySQL

If you're curious why this wasn't a drop-in change: the app used one Postgres-only SQL
function (`date_trunc`, for the admin earnings chart — replaced with the portable
`extract()`) and two date comparisons that assumed the DB driver returns timezone-aware
datetimes (Postgres does; MySQL doesn't — fixed with a small `as_aware_utc()` helper in
`app/utils.py`). Both are already fixed in this codebase. Everything else — all 46 models,
every other query — was already portable SQL.

## 1. Prerequisites

- A cPanel hosting account with **"Setup Python App"** under the Software section (this
  requires CloudLinux + `cagefs`/`alt-python`, which almost all modern cPanel hosts have —
  if you don't see it, ask your host to enable it).
- **MySQL Databases** tool in cPanel (standard on every cPanel account).
- SSH access if possible (Terminal app in cPanel works too if SSH is disabled).
- A domain or subdomain pointed at the account, or you can serve it at a path under an
  existing domain.

## 2. Prepare the code locally

From the project root:

```bash
find . -type d -name "__pycache__" -not -path "./venv/*" -exec rm -rf {} +
find . -type f -name "*.pyc" -not -path "./venv/*" -delete
find . -type f -name ".DS_Store" -delete
```

Then zip the project **excluding** these paths (none of them belong on the server —
`venv/` because cPanel creates its own virtualenv, `.env` because you'll set real secrets
through cPanel's own env var UI instead, and the rest are local-only):

```
venv/
.venv/
.env
.git/
__pycache__/
*.pyc
.DS_Store
app/static/uploads/    (upload folder — starts empty on the server, see step 7)
instance/
*.log
```

```bash
zip -r academy_lms.zip . -x "venv/*" -x ".git/*" -x "__pycache__/*" -x "*.pyc" \
  -x ".DS_Store" -x ".env" -x "app/static/uploads/*" -x "instance/*" -x "*.log"
```

(If you'd rather use cPanel's **Git Version Control** feature instead of a zip upload,
that works too — push this repo to GitHub/GitLab and pull it from there. Skip to step 4b.)

## 3. Create the MySQL database

In cPanel → **MySQL® Databases**:

1. Under "Create New Database", enter a name (e.g. `lms`) → Create. cPanel will prefix it
   with your account username, e.g. `cpaneluser_lms`.
2. Under "MySQL Users → Add New User", create a user + strong password →
   `cpaneluser_lmsuser`.
3. Under "Add User To Database", assign that user to the database with **ALL PRIVILEGES**.
4. Note the three values: full database name, full username, password. You'll build
   `DATABASE_URL` from these in step 6.

## 4a. Create the Python App

cPanel → **Setup Python App** → **Create Application**:

- **Python version**: pick the highest 3.10+ available (Flask 3.x needs 3.8+; newer is
  fine). Don't worry if it's not the same version you use locally.
- **Application root**: a folder name, e.g. `academy_lms` (cPanel creates this outside
  `public_html`, which is correct and expected).
- **Application URL**: your domain/subdomain, or a path if you want it under an existing
  domain — e.g. to install at `illm.online/lms`, pick domain `illm.online` and set the path
  to `/lms`. Nothing else in this guide changes for a path-based install; the app doesn't
  care what URL prefix Passenger puts in front of it.
- **Application startup file**: `passenger_wsgi.py`
- **Application Entry point**: `application`

Click **Create**. cPanel will show you a command like:

```bash
source /home/cpaneluser/virtualenv/academy_lms/3.11/bin/activate && cd /home/cpaneluser/academy_lms
```

Copy that — you'll run it every time you need to work in this app's environment via SSH/Terminal.

## 4b. Upload the code

Into the **Application root** folder cPanel just created (e.g. `/home/cpaneluser/academy_lms`):

- **File Manager**: upload `academy_lms.zip`, then right-click → Extract. Delete the zip afterward.
- or **Git Version Control**: point it at this app's Application root and clone/pull your repo.
- or **SFTP**: same target folder.

## 5. Install dependencies

Via SSH or cPanel's Terminal, run the activation command from step 4a, then:

```bash
cd ~/academy_lms
pip install -r requirements-cpanel.txt
```

Use `requirements-cpanel.txt`, not `requirements.txt` — the cPanel one skips
`psycopg2-binary` (only needed for local Postgres dev) so there's nothing in the install
list that could need a C compiler shared hosting typically doesn't give you.

## 6. Set environment variables

cPanel → **Setup Python App** → click your app → **Environment variables**. Add each of
these (not a `.env` file — cPanel's own env var mechanism is what Passenger actually reads,
and keeps secrets out of anything that could ever be served as a static file by accident):

| Variable | Value |
|---|---|
| `SECRET_KEY` | generate a new random 32+ char string — **don't reuse the dev one** |
| `JWT_SECRET_KEY` | generate a second, different random string |
| `DATABASE_URL` | `mysql+pymysql://cpaneluser_lmsuser:PASSWORD@localhost/cpaneluser_lms` |
| `FLASK_DEBUG` | `0` — **must** be 0 in production (debug mode allows remote code execution if it's ever exposed) |
| `MAIL_SERVER`, `MAIL_PORT`, `MAIL_USE_TLS`, `MAIL_USERNAME`, `MAIL_PASSWORD`, `MAIL_DEFAULT_SENDER` | your SMTP provider's values, or leave blank — the app degrades gracefully (logs instead of sending) when mail isn't configured |
| `STRIPE_PUBLIC_KEY`, `STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET` | from your Stripe dashboard, if you're using Stripe |
| `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET` | from your Razorpay dashboard, if you're using Razorpay |

Generate strong random secrets with:
```bash
python3 -c "import secrets; print(secrets.token_hex(32))"
```

## 7. Create the uploads folder

The `app/static/uploads/` folder is gitignored on purpose (it's user-generated content, not
code) so it won't exist yet on the server — **`flask install` in step 8 creates this for
you**, so you can skip straight there. Only run this manually if you need the folder before
that (or want non-default permissions):

```bash
mkdir -p ~/academy_lms/app/static/uploads
chmod 755 ~/academy_lms/app/static/uploads
```

## 8. Run the one-time install

Still in the activated virtualenv (step 4a's command):

```bash
cd ~/academy_lms
export FLASK_APP=wsgi.py
flask install
```

This one command replaces what used to be three separate manual steps — it runs the DB
migrations (creating all 46 tables from the existing migration history), seeds baseline
data (roles, currencies, payment-gateway rows, and a dev admin account
`admin@academylms.example` / `Admin@12345`), and creates the `app/static/uploads/` folder
(step 7 above is now handled automatically — you don't need to run it separately).

Every step `flask install` runs is idempotent, so it's safe to re-run after a redeploy or
if a step failed partway through — it won't duplicate data or error on things that already
exist.

**Log in as the seeded admin and change that password immediately**, or better, create your
real admin user first and delete the seeded one.

Don't pass `--with-demo-data` in production — that flag seeds sample courses/instructor
content meant for local development only. (Plain `flask seed-demo` still exists too, if you
want to add demo content to an already-installed instance later.)

## 9. Restart and verify

cPanel → **Setup Python App** → your app → **Restart**. This is required any time you
change code or environment variables — Passenger doesn't pick up changes live.

Visit your Application URL. You should see the homepage. Try logging in as the seeded
admin, confirm the dashboard loads, and confirm a page that hits the database (e.g. the
course catalog) renders without a 500 error — that's your signal the `DATABASE_URL` and
migrations are correct.

## 10. Enable HTTPS

cPanel → **SSL/TLS Status** → run **AutoSSL** for the domain (free, and most cPanel hosts
run this automatically already). Once it's on, nothing in the app needs to change — Flask
doesn't need to know about TLS termination, that's handled by Apache/Passenger in front of it.

## 11. Optional: serve static files directly through Apache

By default Flask serves `/static/*` itself, which works fine at moderate traffic. If you
want to skip Passenger for static assets (CSS/JS/images), cPanel's Python App page has a
**Static files** mapping — map URL prefix `/static` to directory `app/static` (relative to
the application root). Not required to get the app running.

## Troubleshooting

- **500 error, blank/generic page**: check the app's log — cPanel → Setup Python App →
  your app → there's a link to `stderr.log` in the application root. Almost always a
  missing/wrong environment variable or a dependency that didn't install.
- **`ModuleNotFoundError`**: you're not in the activated virtualenv, or
  `pip install -r requirements-cpanel.txt` didn't finish — re-run step 5.
- **`(pymysql.err...) Access denied`**: the `DATABASE_URL` user/password/database name
  don't match what you created in step 3, or the user wasn't granted privileges on that
  database.
- **Changed code but nothing happens**: you forgot to Restart the app (step 9) —
  Passenger caches the running process.
- **Upload/course-video pages fail**: check `app/static/uploads` exists and is writable
  (step 7), and that your host's upload size limit (Apache/LiteSpeed-level, not something
  this app controls) is at least as large as you need — the app itself allows up to 512MB.

## Post-deploy checklist

- [ ] Changed/removed the seeded dev admin password
- [ ] `FLASK_DEBUG=0`
- [ ] `SECRET_KEY` / `JWT_SECRET_KEY` are freshly generated, not copied from `.env.example`
- [ ] HTTPS is on (AutoSSL)
- [ ] Real Stripe/Razorpay keys are live-mode, not test-mode, if you're taking real payments
- [ ] Admin → Website Settings → session limit and theme are set the way you want for launch
