import importlib
import os
from unittest import mock

from django.test import SimpleTestCase


class ProductionSettingsTests(SimpleTestCase):
    """PD4 Part 1: production settings are driven by environment variables."""

    BASE_ENV = {"DJANGO_SECRET_KEY": "test-secret", "DJANGO_USE_SQLITE": "1"}

    def load_settings(self, **extra):
        env = {k: v for k, v in os.environ.items()
               if not k.startswith("DJANGO_") and k != "RENDER_EXTERNAL_HOSTNAME"}
        env.update(self.BASE_ENV)
        env.update(extra)
        # Ignore the developer's real .env so these tests only see the variables set above.
        with mock.patch.dict(os.environ, env, clear=True), \
                mock.patch("dotenv.load_dotenv", lambda *args, **kwargs: False):
            from matchatrail import settings
            return importlib.reload(settings)

    def tearDown(self):
        from matchatrail import settings
        importlib.reload(settings)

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
        module = self.load_settings(RENDER_EXTERNAL_HOSTNAME="matchatrail.onrender.com")
        self.assertIn("matchatrail.onrender.com", module.ALLOWED_HOSTS)
        self.assertIn("https://matchatrail.onrender.com", module.CSRF_TRUSTED_ORIGINS)

    def test_whitenoise_serves_collected_static_files(self):
        module = self.load_settings()
        middleware = module.MIDDLEWARE
        self.assertEqual(
            middleware.index("whitenoise.middleware.WhiteNoiseMiddleware"),
            middleware.index("django.middleware.security.SecurityMiddleware") + 1,
        )
        self.assertEqual(
            module.STORAGES["staticfiles"]["BACKEND"],
            "whitenoise.storage.CompressedStaticFilesStorage",
        )
        self.assertTrue(str(module.STATIC_ROOT).endswith("staticfiles"))

    def test_proxy_forwards_https_scheme(self):
        self.assertEqual(
            self.load_settings().SECURE_PROXY_SSL_HEADER, ("HTTP_X_FORWARDED_PROTO", "https")
        )

    def test_wsgi_entry_point_for_gunicorn(self):
        from matchatrail.wsgi import application
        self.assertTrue(callable(application))
