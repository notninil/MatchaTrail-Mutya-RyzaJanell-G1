# MatchaTrail

MatchaTrail is a Django web app for Cebu matcha lovers. Explorers log the cafés they visit and the drinks they try, and Café Owners see the check-ins left at their cafés. It uses Django templates, Django authentication, and PostgreSQL (Supabase).

**Standard features:** Explorer registration, login/logout, role-based dashboards, and user profiles.
**Core feature:** Café check-ins (see [Core feature: Café check-ins](#core-feature-café-check-ins)).

## Local setup

For local development without PostgreSQL credentials, set `DJANGO_USE_SQLITE=1` in `.env`, together with a generated `DJANGO_SECRET_KEY` and `DJANGO_DEBUG=1`. This uses an ignored local `db.sqlite3` file. Install dependencies, then run `python manage.py migrate` and `python manage.py runserver`. Set `DJANGO_USE_SQLITE=0` to use the PostgreSQL configuration below; the two databases keep separate data.

1. Install Python 3.10+. If you use Supabase, get the PostgreSQL URI from the project's **Connect** panel and continue to step 2. If you run PostgreSQL 14+ locally, configure it to accept TLS connections and create a database and a login role that owns it. For example, in `psql` as a PostgreSQL administrator:

   ```sql
   CREATE ROLE matchatrail LOGIN;
   \password matchatrail
   CREATE DATABASE matchatrail OWNER matchatrail;
   ```

2. Open the extracted `MatchaTrail` directory and create a virtual environment.

   ```text
   python -m venv .venv
   ```

   Activate it with `.venv\Scripts\Activate.ps1` in PowerShell or `source .venv/bin/activate` in Bash. Then run:

   ```text
   python -m pip install -r requirements.txt
   python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
   ```

3. Place the evaluation `.env` in the project root next to `manage.py`. If you are setting up your own file, copy `.env.example` to `.env` and set the generated value as a double-quoted `DJANGO_SECRET_KEY`. Keep `.env` private.

4. Run `python manage.py migrate` and `python manage.py runserver`.
5. Open http://127.0.0.1:8000/register/ and create an Explorer account.

### Database configuration

Django loads the project-root `.env` independently of the terminal's working directory. Existing process environment values take precedence over file values. Database selection happens when Django loads settings.

1. Locally, `DJANGO_USE_SQLITE=1` selects the ignored `db.sqlite3` file. If PostgreSQL is unavailable, select SQLite explicitly and restart Django. SQLite and PostgreSQL keep separate data.
2. Otherwise, Django uses the process PostgreSQL variables as a group if any are set. Local runs use the file's PostgreSQL variables when the process supplies none. Within that source, a non-empty `DATABASE_URL` wins. Use a PostgreSQL URI with host, user and database, and percent-encode reserved characters in credentials.
3. Without a URL, set `DB_NAME`, `DB_USER`, `DB_PASSWORD` and `DB_HOST` together. `DB_PORT` defaults to `5432`. Use the literal password for `DB_PASSWORD`. Both PostgreSQL methods require TLS.
4. Render is detected by the process variables `RENDER=true` or `RENDER_EXTERNAL_HOSTNAME`. Render requires PostgreSQL configuration from its process environment and rejects `DJANGO_USE_SQLITE=1`.

### Automated tests

Run `python manage.py test -v 2` for the full suite or `python manage.py test checkins -v 2` for check-ins. With SQLite selected, Django uses a disposable in-memory test database. For PostgreSQL, use an isolated TLS-enabled server with a role that can create test databases. Never point tests at a production, shared Supabase, or grading database. Both backends exercise the duplicate-write handlers.

Disposable PostgreSQL 18 is the verified test environment. A read-only probe through the Supabase session pooler connected in 0.729 seconds and three `SELECT 1` queries took 89–103 ms each. The original Supabase test hang has not been reproduced or conclusively resolved. Use Supabase for manual browser verification with designated demo records and disposable PostgreSQL for automated tests.

## Role-based dashboards

Visit `/login/` after registering. Login always redirects to `/dashboard/`, which sends Explorers to `/dashboard/explorer/` and Café Owners to `/dashboard/owner/` based on their stored account role. Each dashboard has role-specific content and navigation. Anonymous visitors must log in; accessing another role's dashboard returns HTTP 403. Logout uses a CSRF-protected POST form.

The dashboards also show check-in data for each role (see Core feature below). Café discovery, saved places, and menu management remain planned features.

Public registration always creates Explorers. To prepare a Café Owner for a demo, register a second account and assign its role from the trusted Django shell:

```text
python manage.py shell
```

```python
from accounts.models import User
owner = User.objects.get(username="your_owner_username")
owner.role = User.Role.OWNER
owner.save(update_fields=["role"])
```

Sign in as each account in separate browser sessions to compare dashboards and try opening the other dashboard's URL.

The test suite covers registration validation, role assignment, login routing, role-specific rendering, cross-role access denial, invalid credentials, and logout.

## User profiles

After logging in, choose **My profile** in the navigation or visit `/profile/`. Both roles can view their own details and update their first name, last name, email, and contact number. Email addresses must be valid and unique regardless of case. Username and role are read-only. The server always uses the signed-in user; submitted account IDs and privilege fields cannot select another profile or change permissions. There are no public or per-user profile URLs. Profile tests cover anonymous access, updates, validation, account isolation, and CSRF protection.

## Core feature: Café check-ins

An Explorer records a visit to a café: the drink they tried, a 1-5 rating, an optional note, and the visit date. Check-ins are stored in PostgreSQL (Supabase) and shown on the role dashboards.

### Data model

- `Cafe`: name (unique), address, city (default Cebu City), price range (budget, mid-range, premium), description, active flag, and an optional owner (ForeignKey to User, Café Owner role only).
- `CheckIn`: belongs to a user (ForeignKey, deleted with the account) and a café (ForeignKey, protected from deletion while check-ins exist). Fields: drink name, rating (1-5), notes (up to 500 characters), visit date, and created/updated timestamps.

### CRUD operations

- **Create:** an Explorer adds a check-in with the form.
- **Read:** Explorers see their own check-ins; Café Owners see the check-ins left at their own cafés. Both appear on the role dashboards.
- **Update:** an Explorer can edit only their own check-ins.
- **Delete:** an Explorer can delete only their own check-ins, after a confirmation page.

### Validation and business rules

- Café, drink name, and rating are required; the rating must be 1-5 (checked in the form and by a database constraint).
- An Explorer can have only one check-in per café per day (database unique constraint plus a form error message).
- Clear success and error messages are shown after every action.

### Access control

- Only logged-in users can reach check-in pages; anonymous visitors are sent to log in.
- Users cannot view or change another user's check-ins. Accessing a page meant for another role returns HTTP 403.
- Every check-in is linked to the user who created it.

## Demo data and test accounts

On a disposable development or grading database, run the following command to create or refresh sample cafés and create any missing demo accounts:

```text
python manage.py seed_demo
```

Create check-ins through the UI. The seed command assigns **Demo Matcha House** and **Demo Whisk & Leaf** to the demo Café Owner.

| Role | Username | Password environment variable |
|---|---|---|
| Explorer | `explorer_demo` | `MATCHATRAIL_DEMO_EXPLORER_PASSWORD` |
| Café Owner | `owner_demo` | `MATCHATRAIL_DEMO_OWNER_PASSWORD` |

For a new account, supply its password through the process environment or enter it at the hidden terminal prompt. Django validates supplied passwords. Regular reruns preserve existing account passwords. Use `python manage.py seed_demo --rotate-passwords` only for an intentional rotation on the designated demo database and supply both new passwords.

Share grading credentials privately with the instructor through the agreed submission channel. Use unique disposable passwords for grading accounts. Previously published demo credentials remain visible in historical commits and PD2 reports. Any account still using a published password remains exposed until its password is rotated.

## Deployment (PD4)

**Deployment Link:** _to be added once the Render service is live_

Deployment target: Render (free web service) from the `main` branch, with Supabase hosted PostgreSQL. The Render service has not been created yet. Nothing secret is stored in the repository.

### Production settings

- Render refuses startup with `DJANGO_DEBUG=1`, a missing or weak `DJANGO_SECRET_KEY`, or unusable PostgreSQL configuration. The generated key and database settings come from the Render process environment.
- Render requires PostgreSQL with TLS. Local development and evaluation can still select SQLite.
- `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS` include the deployment domain (Render's `RENDER_EXTERNAL_HOSTNAME` is added automatically; extra domains go in `DJANGO_ALLOWED_HOSTS` and `DJANGO_CSRF_TRUSTED_ORIGINS`).
- The build collects static files into the ignored `staticfiles/` directory. WhiteNoise serves that directory when Gunicorn starts. Local checks with production settings can warn about the missing directory until `collectstatic` runs.
- Gunicorn serves `matchatrail.wsgi:application` on Render's assigned port. The `/login/` HTTP health check verifies that Django can serve a page for the deployment host. Database connectivity is verified separately during the build migration. If you add a custom domain, include its hostname and HTTPS origin in the Django allowlists.
- Session and CSRF cookies require HTTPS. Render redirects public HTTP to HTTPS at its edge and forwards the original scheme through `X-Forwarded-Proto`. Django uses that scheme and defaults to one year of HSTS for the responding host on Render. HSTS subdomain and preload policies are left opt-in for the domain owner.
- Django's deployment check can flag the Blueprint-generated key because its 256 random bits encode to 44 characters. Keep the generated key private and use it as supplied, or use a key generated by Django for a manually configured service.

### Deployment steps

1. Push the work to `develop` through a `deploy/<task>` pull request, then merge `develop` into `main` through a pull request.
2. In Supabase, copy the **Session pooler** connection string (the direct connection is IPv6-only and does not work from Render's free tier).
3. In Render, choose **New > Blueprint** (uses `render.yaml`) or **New > Web Service** for this repository with branch `main`.
   - Build command: `bash build.sh` (installs requirements, collects static files, and applies migrations to the configured PostgreSQL database)
   - Start command: `gunicorn --bind "0.0.0.0:$PORT" matchatrail.wsgi:application`
4. Set the environment variables in the Render dashboard: `DJANGO_SECRET_KEY` (generated), `DJANGO_DEBUG=0`, `DATABASE_URL` (Supabase session pooler URI), and `PYTHON_VERSION=3.14.10`. The Python pin matches Render's supported default and is a security release supported by Django 5.2.
5. Run `python manage.py seed_demo` on your own computer with `DATABASE_URL` in your local `.env` pointing at the same Supabase database, supplying the test passwords through the `MATCHATRAIL_DEMO_EXPLORER_PASSWORD` and `MATCHATRAIL_DEMO_OWNER_PASSWORD` environment variables (never commit them).
6. Open the Deployment Link in a private window and test login, the check-in feature and an invalid URL (custom 404).

### Migrations on the free plan

Render's free web services do not have a pre-deploy command, so `bash build.sh` applies migrations after installing dependencies and collecting static files. The script requires Render-mode PostgreSQL configuration and stops on the first failure. It does not seed data.

The database can advance before the new version passes its health check. A failed deploy or code rollback does not roll back completed migrations. Review future migrations for compatibility with the currently running version, check the database target and backup or recovery options before deploying, and schedule changes that could lock tables or interrupt traffic.

### Test accounts (deployed site)

_Test accounts per role will be listed here after `seed_demo` runs on the deployed database._

## Branching

- `main`: stable code only, changed through pull requests.
- `develop`: integration branch.
- PD4 deployment work: `deploy/<task>` (e.g. `deploy/production-settings`) and `fix/<issue>` for bug fixes; open pull requests into `develop`, then release from `develop` into `main`.
- PD3 work branches: `fix/<issue>`, `hardening/<area>`, `test/<area>`; open pull requests into `develop`. Retain merged branches. Release via a pull request from `develop` into `main`; no direct main commits.
