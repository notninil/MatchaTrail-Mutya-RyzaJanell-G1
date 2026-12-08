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

The dashboards also show check-in data for each role (see Core feature below). Explorers can save cafés to Favorites.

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

## Owner café management and Explorer discovery

This expansion is live on Render. The approved release is `e43f9400ee83c585dda46d58147cea943bf82d27` from [PR #30](https://github.com/notninil/MatchaTrail-Mutya-RyzaJanell-G1/pull/30).

- **Owner:** Open **Manage cafés** to create a draft, edit its address, city, description and optional public contact details, set weekly hours and list drinks with prices in Philippine pesos. Publish when ready, archive to hide the listing, or restore an archived listing. Owners manage only their own cafés and their menus.
- **Explorer:** Open **Discover** to search published cafés by name, address or city. Café details show weekly hours and available drinks. Check in from the menu or enter a drink manually with **Other / Not listed on the menu**. The visit appears in the Explorer’s Passport and in the assigned Owner’s visitor check-ins, feedback and analytics.
- **Records:** Café visibility and drink listing status are separate from visit history. Renaming a drink archives the old listing and retains its historical label. Favorites, reviews, tickets and stamps continue to use existing records.

Migration `checkins.0004_owner_cafe_catalog` adds `CafeHour` (`checkins_cafehour`), one optional schedule row per café and weekday, with paired opening and closing times. It extends `Cafe` with archive status and public contacts, and `MenuItem` with description, price and listing status. The application now has seven project tables including the custom User, CheckIn, Review and Favorite. Existing active cafés stay visible and historical drink rows default to unlisted.

See the [final SDD](docs/MatchaTrail-Mutya-RyzaJanell-G1-SDD.pdf) for the ERD and data dictionary, the [editable SDD and rendering notes](docs/MatchaTrail-SDD-Editing.md), and the [Owner café release procedure](docs/MatchaTrail-Owner-Cafe-Release.md) for the backup, migration, grants and deployment steps.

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

For hosted grading, use only the verified synthetic application accounts listed below. Keep all other credentials private. Use unique disposable passwords for grading accounts. Previously published demo credentials remain visible in historical commits and PD2 reports. Any account still using a published password remains exposed until its password is rotated.

## Deployment (PD4)

**Public URL:** [MatchaTrail on Render](https://matchatrail.onrender.com/)

MatchaTrail uses Python, Django templates and authentication, hosted Supabase PostgreSQL, Gunicorn, and WhiteNoise on Render Free. Explorers manage profiles, save cafes, and create, edit, and delete visits in a private Matcha Passport. Cafe Owners see visits, feedback, and rating summaries for their assigned cafes. Ratings and notes are stored as visit-linked reviews, and drink labels resolve to cafe-scoped menu items.

### Production settings

- Render deploys from `main` using `bash build.sh`. The build installs dependencies and runs `collectstatic`. Database migrations run separately.
- Gunicorn starts `matchatrail.wsgi:application` on the Render port. `/healthz/` provides process liveness. Verify database readiness through an application smoke test.
- Keep `DJANGO_DEBUG=0`. Configure `DJANGO_SECRET_KEY` and `DATABASE_URL` in Render. The application uses TLS to connect to hosted PostgreSQL. Django includes the Render hostname and HTTPS origin in its host and CSRF allowlists. Add any custom domain to both allowlists.
- Use the dedicated runtime login for the deployed app. Keep database-owner credentials in the owner's private migration session. Never commit credentials or fall back to SQLite in production.

### Production deployment record

Current application release: `e43f9400ee83c585dda46d58147cea943bf82d27` from `main`, live since December 8, 2026 at 4:34:57 PM GMT+8. Render Free uses Supabase PostgreSQL and the dedicated `matchatrail_runtime` database role.

The earlier PD4 deployment used `1ab1cbe83caa0d810d5ba2f04353b98eb5455e6a` and established the normalized visit baseline:

1. Merged the deployment work branch into `develop`, then merged `develop` into `main` using pull requests.
2. Paused deploy automation. Deployed the approved main SHA with maintenance enabled, verified `/healthz/` and the write gate, and let the old writers drain. Exported and independently restored the final post-drain backup in an isolated PostgreSQL cluster.
3. Applied CheckIn migrations `0002_menu_item_review_favorite` and `0003_backfill_visit_details` in a separate owner-controlled PostgreSQL session. Reconciliation found zero drift. Verified the dedicated runtime role's scoped grants on the normalized tables and the two owned insert sequences.
4. Redeployed the same main SHA with maintenance disabled. Git changes that only finalize submission documentation do not require a new application deployment.

For the Owner café release, the team verified a fresh encrypted post-drain backup by restoring it to isolated PostgreSQL. Migration `0004_owner_cafe_catalog` and the scoped runtime grants then passed verification with zero drift and unchanged existing records. The operator deployed the approved SHA manually with maintenance disabled. The [release record](docs/MatchaTrail-Owner-Cafe-Release.md#production-release-verification) documents the ACL correction and the hosted results.

### Hosted verification

Verified public HTTPS, production debug disabled, health and login pages, CSS, JavaScript and images, and the custom 404 page. Hosted checks confirmed both role logins, account settings, role restrictions, Passport navigation, logout, check-in creation and editing, Owner dashboard and guestbook updates, Favorites, and deletion of the test visit. The test restored the Owner's starting visitor count and the original Favorite state. Final read-only reconciliation found zero drift and no pending migrations.

On the current Owner café release, all 13 authenticated browser checks passed. They covered draft visibility, hours, menu pricing, publishing, Explorer search, listed and manual drinks, tickets, stamps, Owner feedback, cleanup and both logouts. The test visit was deleted, the Owner count was restored, and the test café was archived and hidden from Discover. Post-smoke read-only reconciliation reported zero drift. `GET /logout/` returning 405 is expected because logout uses POST.

**Known usability issue.** The new-café form may prefill the optional public phone and email inputs. Clear those inputs before submitting if the listing has no public contact details. See the [release record](docs/MatchaTrail-Owner-Cafe-Release.md#known-optional-contact-field-issue) for the cause and proposed correction.

### Synthetic grading accounts

Use the public deployment link to sign in. These are active synthetic application accounts. Both have staff and superuser access disabled. Use **Midori Matcha House** to demonstrate the Explorer check-in and the Owner guestbook.

| Role | Username | Grading password |
| --- | --- | --- |
| Explorer | `explorer_demo` | <code>MatchaTrailDemo2026!</code> |
| Café Owner | `owner_demo` | <code>MatchaTrailDemo2026!</code> |

## Branching

- `main`: stable code only, changed through pull requests.
- `develop`: integration branch.
- PD4 deployment work: `deploy/<task>` (e.g. `deploy/production-settings`) and `fix/<issue>` for bug fixes; open pull requests into `develop`, then release from `develop` into `main`.
- PD3 work branches: `fix/<issue>`, `hardening/<area>`, `test/<area>`; open pull requests into `develop`. Retain merged branches. Release via a pull request from `develop` into `main`; no direct main commits.
