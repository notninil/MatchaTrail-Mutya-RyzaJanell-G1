import os
import re
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

from .database import POSTGRES_ENV_NAMES, database_config
from .maintenance import maintenance_enabled

BASE_DIR = Path(__file__).resolve().parent.parent
process_postgres = {name: os.environ[name] for name in POSTGRES_ENV_NAMES if name in os.environ}
on_render = os.getenv("RENDER", "").lower() == "true" or bool(os.getenv("RENDER_EXTERNAL_HOSTNAME"))
render_secret_key = os.getenv("DJANGO_SECRET_KEY", "") if on_render else ""
load_dotenv(BASE_DIR / ".env", override=False)
MAINTENANCE_MODE = maintenance_enabled(os.getenv("DJANGO_MAINTENANCE_MODE", "0"))
if on_render and (
    # Render's Blueprint generator encodes 32 random bytes as 44 base64 characters.
    (len(render_secret_key.strip()) < 50 and not re.fullmatch(r"[A-Za-z0-9+/]{43}=", render_secret_key))
    or len(set(render_secret_key)) < 5
    or render_secret_key.startswith("django-insecure-")
):
    raise ImproperlyConfigured("Set a strong, generated DJANGO_SECRET_KEY in the Render environment.")
SECRET_KEY = render_secret_key if on_render else os.getenv("DJANGO_SECRET_KEY")
if not SECRET_KEY:
    raise ImproperlyConfigured("Set DJANGO_SECRET_KEY in .env or the environment.")
# DEBUG is off unless DJANGO_DEBUG=1 is set explicitly (local development only).
DEBUG = os.getenv("DJANGO_DEBUG") == "1"
if on_render and DEBUG:
    raise ImproperlyConfigured("DJANGO_DEBUG=1 is unavailable on Render. Set DJANGO_DEBUG=0.")


def env_list(name, default=""):
    """Read a comma-separated environment variable into a clean list."""
    return [item.strip() for item in os.getenv(name, default).split(",") if item.strip()]


ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")
CSRF_TRUSTED_ORIGINS = env_list("DJANGO_CSRF_TRUSTED_ORIGINS")
# Render sets RENDER_EXTERNAL_HOSTNAME (e.g. matchatrail.onrender.com) on every web service.
RENDER_EXTERNAL_HOSTNAME = os.getenv("RENDER_EXTERNAL_HOSTNAME")
if RENDER_EXTERNAL_HOSTNAME:
    if RENDER_EXTERNAL_HOSTNAME not in ALLOWED_HOSTS:
        ALLOWED_HOSTS.append(RENDER_EXTERNAL_HOSTNAME)
    if f"https://{RENDER_EXTERNAL_HOSTNAME}" not in CSRF_TRUSTED_ORIGINS:
        CSRF_TRUSTED_ORIGINS.append(f"https://{RENDER_EXTERNAL_HOSTNAME}")
ROOT_URLCONF = "matchatrail.urls"
INSTALLED_APPS = [
    "django.contrib.auth", "django.contrib.contenttypes",
    "django.contrib.sessions", "django.contrib.messages", "django.contrib.staticfiles",
    "accounts", "checkins",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "matchatrail.maintenance.MaintenanceMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [BASE_DIR / "templates"],
    "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
    ]},
}]
DATABASES = {"default": database_config(BASE_DIR, process_postgres, on_render)}
AUTH_USER_MODEL = "accounts.User"
LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "dashboard"
LOGOUT_REDIRECT_URL = "login"
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": f"django.contrib.auth.password_validation.{validator}"}
    for validator in (
        "UserAttributeSimilarityValidator", "MinimumLengthValidator",
        "CommonPasswordValidator", "NumericPasswordValidator",
    )
]
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = not DEBUG
# Render redirects public HTTP at its edge and forwards the original HTTPS scheme.
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
if not DEBUG:
    SECURE_HSTS_SECONDS = int(os.getenv("DJANGO_HSTS_SECONDS", "31536000" if on_render else "0"))
    SECURE_CONTENT_TYPE_NOSNIFF = True
TIME_ZONE = "Asia/Manila"
USE_TZ = True
STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    # Compressed static files served by WhiteNoise after `collectstatic`.
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedStaticFilesStorage"},
}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
