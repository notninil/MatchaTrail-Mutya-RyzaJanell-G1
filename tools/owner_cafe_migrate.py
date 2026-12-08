"""Apply the reviewed Owner café migration after the approved production drain."""

import getpass
import os
from pathlib import Path
import re
import subprocess
import sys
import warnings


ROOT = Path(__file__).resolve().parents[1]
CA_FILE = Path("D:/Downloads/prod-ca-2021.crt")
MIGRATION = "0004_owner_cafe_catalog"
PRIOR = ["0001_initial", "0002_menu_item_review_favorite", "0003_backfill_visit_details"]


class CutoverError(RuntimeError):
    pass


def run():
    if not sys.stdin.isatty() or not CA_FILE.is_file():
        raise CutoverError("Use a private interactive terminal with the verified CA.")
    approved_sha = input("Separately approved full main SHA: ").strip()
    git = ["git", "-C", str(ROOT)]
    head = subprocess.check_output([*git, "rev-parse", "HEAD"], text=True).strip()
    if not re.fullmatch(r"[0-9a-f]{40}", approved_sha) or approved_sha != head:
        raise CutoverError("Checkout SHA differs from the approved main SHA.")
    if subprocess.check_output([*git, "status", "--porcelain"], text=True).strip():
        raise CutoverError("Use a clean release checkout.")
    if input("Verified drain and successful recovery restore? Type DRAINED AND RESTORED: ") != "DRAINED AND RESTORED":
        raise CutoverError("Cutover prerequisites were not confirmed.")
    host = input("Verified production Session pooler hostname: ").strip()
    login = input("Verified production administrative pooler login: ").strip()
    if not re.fullmatch(r"[a-z0-9-]+\.pooler\.supabase\.com", host) or not re.fullmatch(r"postgres\.[a-z0-9]+", login):
        raise CutoverError("Expected the verified Supabase Session pooler host and administrative login.")
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        password = getpass.getpass("Administrative database password: ")
    if not password:
        raise CutoverError("Empty password.")

    for key in tuple(os.environ):
        if key.startswith(("PG", "RENDER")) or key == "DATABASE_URL":
            del os.environ[key]
    os.environ.update(
        DJANGO_SETTINGS_MODULE="matchatrail.settings",
        DJANGO_USE_SQLITE="1",
        DJANGO_DEBUG="0",
        DJANGO_SECRET_KEY="local-owner-catalog-migration",
        DJANGO_MAINTENANCE_MODE="0",
    )
    sys.path.insert(0, str(ROOT))
    import django
    from django.conf import settings
    from django.core.management import call_command
    from django.db import connection, transaction
    from django.db.migrations.executor import MigrationExecutor

    # Replace the bootstrap settings before Django opens any database connection.
    settings.DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": "postgres",
            "USER": login,
            "PASSWORD": password,
            "HOST": host,
            "PORT": "5432",
            "OPTIONS": {
                "sslmode": "verify-full",
                "sslrootcert": str(CA_FILE),
                "connect_timeout": 8,
                "application_name": "matchatrail_owner_catalog_migration",
            },
        },
    }
    del password
    django.setup()

    def verify_session(cursor):
        info = connection.connection.info
        if not connection.connection.pgconn.ssl_in_use or info.get_parameters().get("sslmode") != "verify-full" or info.host != host:
            raise CutoverError("The Session pooler connection failed client TLS or hostname verification.")
        cursor.execute("SELECT current_database(), session_user, current_user, pg_backend_pid()")
        database, session_role, current_role, pid = cursor.fetchone()
        if (database, session_role, current_role) != ("postgres", "postgres", "postgres"):
            raise CutoverError("Unexpected database or administrative identity.")
        return pid

    def verify_history(cursor, expected):
        cursor.execute("SELECT name FROM public.django_migrations WHERE app = 'checkins' ORDER BY id")
        if [row[0] for row in cursor.fetchall()] != expected:
            raise CutoverError("Unexpected applied checkins migration history.")

    def verify_plan(expected):
        executor = MigrationExecutor(connection)
        executor.loader.check_consistent_history(connection)
        plan = executor.migration_plan(executor.loader.graph.leaf_nodes())
        actual = [(step.app_label, step.name, backwards) for step, backwards in plan]
        print(f"Migration plan: {actual}")
        if actual != expected:
            raise CutoverError("Unexpected migration plan.")

    try:
        with transaction.atomic(), connection.cursor() as cursor:
            pid = verify_session(cursor)
            cursor.execute("SET LOCAL lock_timeout = '5s'")
            cursor.execute("SET LOCAL statement_timeout = '60s'")
            verify_history(cursor, PRIOR)
            verify_plan([("checkins", MIGRATION, False)])
            if input("Apply only migration 0004? Type APPLY 0004: ") != "APPLY 0004":
                raise CutoverError("Migration was not confirmed.")
            call_command("migrate", "checkins", MIGRATION, interactive=False)
            if verify_session(cursor) != pid:
                raise CutoverError("Session pooler backend changed.")
            verify_history(cursor, [*PRIOR, MIGRATION])
            verify_plan([])
            cursor.execute("""
                SELECT EXISTS (
                    SELECT FROM pg_roles
                    WHERE rolname IN ('anon', 'authenticated', 'service_role')
                      AND (
                        has_any_column_privilege(oid, 'public.checkins_cafehour', 'SELECT, INSERT, UPDATE, REFERENCES')
                        OR has_table_privilege(oid, 'public.checkins_cafehour', 'DELETE, TRUNCATE, TRIGGER')
                        OR has_sequence_privilege(oid, 'public.checkins_cafehour_id_seq', 'SELECT, USAGE, UPDATE')
                      )
                )
            """)
            if cursor.fetchone()[0]:
                raise CutoverError("Unexpected Supabase API role access. The migration was rolled back.")
        print("Migration 0004 committed.")
        with transaction.atomic(), connection.cursor() as cursor:
            cursor.execute("SET TRANSACTION READ ONLY")
            if verify_session(cursor) != pid:
                raise CutoverError("Session pooler backend changed before read-only reconciliation.")
            call_command("reconcile_visits", expect_backend="postgresql")
    finally:
        connection.close()


if __name__ == "__main__":
    try:
        run()
    except CutoverError as exc:
        print(exc, file=sys.stderr)
        sys.exit(1)
    except Exception as exc:
        state = getattr(exc.__cause__, "sqlstate", None)
        code = f", SQLSTATE {state}" if state else ""
        print(f"Cutover stopped ({type(exc).__name__}{code}). Keep the gate closed and inspect applied history.", file=sys.stderr)
        sys.exit(1)
