import os
import re
import sqlite3
from urllib.parse import urlsplit

import dj_database_url
from django.core.exceptions import ImproperlyConfigured
from psycopg import ProgrammingError
from psycopg.conninfo import make_conninfo


POSTGRES_FIELDS = ("DB_NAME", "DB_USER", "DB_PASSWORD", "DB_HOST")
POSTGRES_ENV_NAMES = ("DATABASE_URL", *POSTGRES_FIELDS, "DB_PORT")
POSTGRES_ENGINE = "django.db.backends.postgresql"
CONNECTION_SETTINGS = {"CONN_MAX_AGE": 60, "CONN_HEALTH_CHECKS": True}
INVALID_HOST = re.compile(r"\s|[/\\\x00]")


def database_config(base_dir, process_postgres, on_render):
    if os.getenv("DJANGO_USE_SQLITE") == "1":
        if on_render:
            raise ImproperlyConfigured("SQLite is unavailable on Render. Remove DJANGO_USE_SQLITE=1.")
        return {"ENGINE": "django.db.backends.sqlite3", "NAME": base_dir / "db.sqlite3"}

    env = process_postgres if process_postgres or on_render else os.environ
    url = env.get("DATABASE_URL", "")
    if url.strip():
        try:
            parts = urlsplit(url)
            if (parts.scheme not in {"postgres", "postgresql", "pgsql"}
                    or parts.fragment or "@" in (parts.username or "") + (parts.password or "")
                    or re.search(r"\s|%(?![0-9a-fA-F]{2})", url)):
                raise ValueError
            config = dj_database_url.parse(
                url, conn_max_age=60, conn_health_checks=True, ssl_require=True,
            )
            if (
                not all(config[key].strip() for key in ("NAME", "USER", "HOST"))
                or INVALID_HOST.search(config["HOST"])
                or parts.port == 0
            ):
                raise ValueError
            options = config["OPTIONS"]
            if options.keys() & {"host", "hostaddr", "port", "dbname", "user", "password", "service"}:
                raise ValueError
            make_conninfo(
                dbname=config["NAME"], user=config["USER"], password=config["PASSWORD"],
                host=config["HOST"], port=config["PORT"], **options,
            )
        except (ValueError, ProgrammingError):
            raise ImproperlyConfigured(
                "DATABASE_URL must be a valid PostgreSQL URL with a host, database and user."
            ) from None
        return config

    if not any(name in env for name in (*POSTGRES_FIELDS, "DB_PORT")):
        location = " in the Render environment" if on_render else " or set DJANGO_USE_SQLITE=1 locally"
        raise ImproperlyConfigured(
            f"Configure PostgreSQL with DATABASE_URL or DB_NAME, DB_USER, DB_PASSWORD and DB_HOST{location}."
        )
    missing = [name for name in POSTGRES_FIELDS if not env.get(name, "").strip()]
    if missing:
        raise ImproperlyConfigured(f"Incomplete PostgreSQL settings. Set {', '.join(missing)}.")
    port = env.get("DB_PORT", "5432").strip() or "5432"
    if not re.fullmatch(r"[0-9]{1,5}", port) or not 1 <= int(port) <= 65535:
        raise ImproperlyConfigured("DB_PORT must be a number between 1 and 65535.")
    if INVALID_HOST.search(env["DB_HOST"]):
        raise ImproperlyConfigured("DB_HOST must be a PostgreSQL hostname or IP address.")
    return {
        "ENGINE": POSTGRES_ENGINE,
        "NAME": env["DB_NAME"],
        "USER": env["DB_USER"],
        "PASSWORD": env["DB_PASSWORD"],
        "HOST": env["DB_HOST"],
        "PORT": port,
        "OPTIONS": {"sslmode": "require"},
        **CONNECTION_SETTINGS,
    }


def unique_violation(error):
    """Return the constraint name or SQLite column list for a duplicate write."""
    cause = error.__cause__
    if getattr(cause, "sqlstate", None) == "23505":
        return cause.diag.constraint_name
    if isinstance(cause, sqlite3.IntegrityError) and str(cause).startswith("UNIQUE constraint failed: "):
        detail = str(cause).removeprefix("UNIQUE constraint failed: ")
        if detail.startswith("index '") and detail.endswith("'"):
            return detail[7:-1]
        return detail
    return None
