import importlib.util
import os
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
from unittest import mock

from django.core.exceptions import ImproperlyConfigured
from django.core.management import call_command
from django.test import Client, SimpleTestCase, override_settings

from .database import POSTGRES_ENGINE


SETTINGS_FILE = Path(__file__).with_name("settings.py").resolve()


def read_settings(path=SETTINGS_FILE):
    spec = importlib.util.spec_from_file_location("matchatrail.test_settings_snapshot", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ProductionSettingsTests(SimpleTestCase):
    """PD4 Part 1: production settings are driven by environment variables."""

    RENDER_KEY = "abcdefghijklmnopqrstuvwxyz0123456789ABCDEFG="
    BASE_ENV = {"DJANGO_SECRET_KEY": RENDER_KEY, "DJANGO_USE_SQLITE": "1"}

    def load_settings(self, **extra):
        with mock.patch.dict(os.environ, self.BASE_ENV | extra, clear=True), \
                mock.patch("dotenv.load_dotenv", return_value=False):
            return read_settings()

    def test_debug_is_off_unless_explicitly_enabled(self):
        module = self.load_settings()
        self.assertFalse(module.DEBUG)
        self.assertTrue(module.SESSION_COOKIE_SECURE)
        self.assertTrue(module.CSRF_COOKIE_SECURE)
        self.assertTrue(self.load_settings(DJANGO_DEBUG="1").DEBUG)
        self.assertFalse(self.load_settings(DJANGO_DEBUG="0").DEBUG)

    def test_secret_key_comes_from_environment(self):
        self.assertEqual(self.load_settings(DJANGO_SECRET_KEY="from-env").SECRET_KEY, "from-env")

    def test_hosts_and_csrf_origins_come_from_environment(self):
        module = self.load_settings(
            DJANGO_ALLOWED_HOSTS="app.example.com, other.example.com",
            DJANGO_CSRF_TRUSTED_ORIGINS="https://app.example.com",
        )
        self.assertEqual(module.ALLOWED_HOSTS, ["app.example.com", "other.example.com"])
        self.assertEqual(module.CSRF_TRUSTED_ORIGINS, ["https://app.example.com"])

    def test_render_hostname_is_trusted_automatically(self):
        module = self.load_settings(
            RENDER_EXTERNAL_HOSTNAME="matchatrail.onrender.com", DJANGO_USE_SQLITE="0",
            DATABASE_URL="postgresql://example:placeholder@db.example.invalid/app",
        )
        self.assertIn("matchatrail.onrender.com", module.ALLOWED_HOSTS)
        self.assertIn("https://matchatrail.onrender.com", module.CSRF_TRUSTED_ORIGINS)

    def test_render_accepts_blueprint_generated_key_format_and_secures_cookies(self):
        module = self.load_settings(RENDER="true", DJANGO_USE_SQLITE="0", DATABASE_URL=self.URL)
        self.assertEqual(module.SECRET_KEY, self.RENDER_KEY)
        self.assertFalse(module.DEBUG)
        self.assertTrue(module.SESSION_COOKIE_SECURE)
        self.assertTrue(module.CSRF_COOKIE_SECURE)
        self.assertEqual(module.SECURE_HSTS_SECONDS, 31536000)

    def test_render_rejects_missing_or_weak_secret_key_without_echoing_it(self):
        for key in ("", "short-placeholder", "a" * 60, "django-insecure-" + self.RENDER_KEY):
            with self.subTest(length=len(key)), self.assertRaisesMessage(
                ImproperlyConfigured, "Set a strong, generated DJANGO_SECRET_KEY in the Render environment.",
            ) as caught:
                self.load_settings(RENDER="true", DJANGO_SECRET_KEY=key)
            if key:
                self.assertNotIn(key, str(caught.exception))

    def test_render_rejects_debug_even_when_postgres_is_configured(self):
        with self.assertRaisesMessage(ImproperlyConfigured, "DJANGO_DEBUG=1 is unavailable on Render"):
            self.load_settings(
                RENDER="true", DJANGO_DEBUG="1", DJANGO_USE_SQLITE="0", DATABASE_URL=self.URL,
            )

    def test_whitenoise_serves_collected_static_files(self):
        module = self.load_settings()
        middleware = module.MIDDLEWARE
        security = middleware.index("django.middleware.security.SecurityMiddleware")
        maintenance = middleware.index("matchatrail.maintenance.MaintenanceMiddleware")
        whitenoise = middleware.index("whitenoise.middleware.WhiteNoiseMiddleware")
        self.assertLess(security, maintenance)
        self.assertLess(maintenance, whitenoise)
        self.assertLess(whitenoise, middleware.index("django.contrib.sessions.middleware.SessionMiddleware"))
        self.assertEqual(
            module.STORAGES["staticfiles"]["BACKEND"],
            "whitenoise.storage.CompressedStaticFilesStorage",
        )
        self.assertTrue(str(module.STATIC_ROOT).endswith("staticfiles"))
        with TemporaryDirectory() as static_root, override_settings(STATIC_ROOT=static_root, DEBUG=False):
            call_command("collectstatic", interactive=False, verbosity=0)
            for enabled in (False, True):
                with self.subTest(maintenance=enabled), override_settings(MAINTENANCE_MODE=enabled):
                    client = Client()
                    for path in ("/healthz/", "/login/", "/static/passport.css"):
                        response = client.get(path, secure=True)
                        try:
                            blocked = enabled and path != "/healthz/"
                            self.assertEqual(response.status_code, 503 if blocked else 200)
                            self.assertEqual(response["X-Content-Type-Options"], "nosniff")
                            if blocked or path == "/healthz/":
                                self.assertEqual(response["Cache-Control"], "no-store")
                            if blocked:
                                self.assertEqual(response["Retry-After"], "300")
                            elif path.endswith(".css"):
                                self.assertTrue(response["Content-Type"].startswith("text/css"))
                                self.assertTrue(b"".join(response.streaming_content))
                        finally:
                            response.close()

    def test_proxy_forwards_https_scheme(self):
        self.assertEqual(
            self.load_settings().SECURE_PROXY_SSL_HEADER, ("HTTP_X_FORWARDED_PROTO", "https")
        )

    def test_wsgi_entry_point_for_gunicorn(self):
        from matchatrail.wsgi import application
        self.assertTrue(callable(application))


    URL = "postgresql://example:fake%40password@db.example.invalid:5433/app?sslmode=disable"
    INDIVIDUAL = {
        "DB_NAME": "app", "DB_USER": "example", "DB_PASSWORD": "literal@password",
        "DB_HOST": "db.example.invalid",
    }

    def test_dotenv_root_and_process_precedence(self):
        with TemporaryDirectory() as scratch:
            root = Path(scratch)
            settings_path = root / "matchatrail" / "settings.py"
            settings_path.parent.mkdir()
            copyfile(SETTINGS_FILE, settings_path)
            (root / ".env").write_text(
                f"DJANGO_SECRET_KEY=from-file\nDJANGO_ALLOWED_HOSTS=file.example.invalid\n"
                f"DATABASE_URL={self.URL}\n", encoding="utf-8",
            )
            with mock.patch.dict(os.environ, {"DJANGO_SECRET_KEY": "from-process"}, clear=True):
                module = read_settings(settings_path)
                self.assertEqual(module.SECRET_KEY, "from-process")
                self.assertEqual(module.ALLOWED_HOSTS, ["file.example.invalid"])
                self.assertEqual(module.DATABASES["default"]["PORT"], 5433)
            with mock.patch.dict(os.environ, self.INDIVIDUAL, clear=True):
                module = read_settings(settings_path)
                self.assertEqual(module.SECRET_KEY, "from-file")
                self.assertEqual(module.DATABASES["default"]["PORT"], "5432")
            with mock.patch.dict(os.environ, {"RENDER": "true"}, clear=True):
                with self.assertRaisesMessage(ImproperlyConfigured, "Set a strong, generated DJANGO_SECRET_KEY"):
                    read_settings(settings_path)
            with mock.patch.dict(
                os.environ, {"RENDER": "true", "DJANGO_SECRET_KEY": self.RENDER_KEY}, clear=True,
            ):
                with self.assertRaisesMessage(ImproperlyConfigured, "in the Render environment"):
                    read_settings(settings_path)

    def test_database_url_wins_over_individual_settings(self):
        module = self.load_settings(
            DJANGO_USE_SQLITE="0", DATABASE_URL=self.URL, **(self.INDIVIDUAL | {"DB_NAME": "ignored"}),
        )
        database = module.DATABASES["default"]
        self.assertEqual(database["ENGINE"], POSTGRES_ENGINE)
        self.assertEqual(database["NAME"], "app")
        self.assertEqual(database["PASSWORD"], "fake@password")
        self.assertEqual(database["OPTIONS"]["sslmode"], "require")
        self.assertEqual(database["CONN_MAX_AGE"], 60)
        self.assertTrue(database["CONN_HEALTH_CHECKS"])

    def test_individual_settings(self):
        database = self.load_settings(
            DJANGO_USE_SQLITE="0", DB_PORT="5434", **self.INDIVIDUAL,
        ).DATABASES["default"]
        self.assertEqual(database["ENGINE"], POSTGRES_ENGINE)
        for field in ("NAME", "USER", "PASSWORD", "HOST"):
            self.assertEqual(database[field], self.INDIVIDUAL[f"DB_{field}"])
        self.assertEqual(database["PORT"], "5434")
        self.assertEqual(database["OPTIONS"]["sslmode"], "require")

    def test_missing_or_incomplete_postgres_settings(self):
        with self.assertRaisesMessage(ImproperlyConfigured, "Configure PostgreSQL"):
            self.load_settings(DJANGO_USE_SQLITE="0")
        with self.assertRaisesMessage(ImproperlyConfigured, "Incomplete PostgreSQL settings"):
            self.load_settings(DJANGO_USE_SQLITE="0", DB_HOST="db.example.invalid")
        with self.assertRaisesMessage(ImproperlyConfigured, "DB_PORT must be a number"):
            self.load_settings(DJANGO_USE_SQLITE="0", DB_PORT="65536", **self.INDIVIDUAL)

    def test_malformed_or_non_postgres_database_url(self):
        for url in (
            "postgresql://user:placeholder@db.example.invalid:bad/app",
            "postgresql://user:placeholder@db.example.invalid",
            "postgresql://user:placeholder%@db.example.invalid/app",
            "sqlite:///db.sqlite3", "mysql://user:placeholder@db.example.invalid/app",
        ):
            with self.subTest(url=url), self.assertRaises(ImproperlyConfigured) as caught:
                self.load_settings(DJANGO_USE_SQLITE="0", DATABASE_URL=url, **self.INDIVIDUAL)
            self.assertIn("DATABASE_URL must be a valid PostgreSQL URL", str(caught.exception))
            self.assertNotIn("placeholder", str(caught.exception))

    def test_sqlite_is_explicit_and_takes_precedence_locally(self):
        module = self.load_settings(DATABASE_URL="invalid")
        self.assertEqual(module.DATABASES["default"], {
            "ENGINE": "django.db.backends.sqlite3", "NAME": module.BASE_DIR / "db.sqlite3",
        })

    def test_render_rejects_sqlite_even_with_postgres_url(self):
        with self.assertRaisesMessage(ImproperlyConfigured, "SQLite is unavailable on Render"):
            self.load_settings(RENDER="true", DATABASE_URL=self.URL)

    def test_render_rejects_missing_or_invalid_postgres(self):
        with self.assertRaisesMessage(ImproperlyConfigured, "in the Render environment"):
            self.load_settings(RENDER="true", DJANGO_USE_SQLITE="0")
        with self.assertRaisesMessage(ImproperlyConfigured, "valid PostgreSQL URL"):
            self.load_settings(RENDER="true", DJANGO_USE_SQLITE="0", DATABASE_URL="invalid")
