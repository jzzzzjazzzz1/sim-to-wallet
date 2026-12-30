# ---------------------------------------------------------------------------
# Django settings for the eSewa + Khalti sandbox checkout.
#
# Sandbox (test) values are the defaults so the demo runs out of the box.
# Override any value with an environment variable (or a .env file next to
# manage.py).
#
#   !! SECRET KEYS LIVE ON THE SERVER ONLY. Never put them in a template or
#      send them to the browser. !!
#
# To go live: set *_ENV to "production", put your OWN live keys in the matching
# environment variables, and read the "Going live" section of the README.
# ---------------------------------------------------------------------------
import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured
from urllib.parse import urlparse

BASE_DIR = Path(__file__).resolve().parent.parent


# --- tiny .env loader (no extra dependency) --------------------------------
# Reads KEY=VALUE lines from a .env file next to manage.py into the process
# environment, without overriding variables that are already set.
def _load_dotenv(path):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, _, value = line.partition("=")
                key, value = key.strip(), value.strip().strip('"').strip("'")
                os.environ.setdefault(key, value)
    except FileNotFoundError:
        pass


_load_dotenv(BASE_DIR / ".env")


def env(key, default=None):
    value = os.environ.get(key)
    return value if value is not None else default


# --- core Django settings ---------------------------------------------------
_DEV_SECRET = "dev-only-insecure-key-change-me-in-production"
SECRET_KEY = env("DJANGO_SECRET_KEY", _DEV_SECRET)
DEBUG = env("DJANGO_DEBUG", "1") == "1"
# The secret key signs sessions and hashes OTPs; a public default would let anyone forge them.
if not DEBUG and (SECRET_KEY == _DEV_SECRET or len(SECRET_KEY) < 50):
    raise ImproperlyConfigured("Set DJANGO_SECRET_KEY to a long random value when DJANGO_DEBUG=0.")

# Where this app is reachable from a browser. On localhost this is fine because
# the gateways redirect the USER'S browser back here; they don't call it directly.
BASE_URL = env("BASE_URL", "http://localhost:8000")

_hosts = env("DJANGO_ALLOWED_HOSTS", "")
ALLOWED_HOSTS = [h.strip() for h in _hosts.split(",") if h.strip()] or [
    "localhost",
    "127.0.0.1",
    "[::1]",
    "testserver",
]
_base_host = urlparse(BASE_URL).hostname
if _base_host and _base_host not in ALLOWED_HOSTS:
    ALLOWED_HOSTS.append(_base_host)

# Trust our own origin for CSRF (needed if BASE_URL is an https domain).
CSRF_TRUSTED_ORIGINS = [BASE_URL] if urlparse(BASE_URL).scheme else []

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.messages",
    "django.contrib.contenttypes",
    "django.contrib.staticfiles",
    "pay",
    "transfer",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {"context_processors": [
            "django.template.context_processors.debug",
            "django.template.context_processors.request",
            "django.contrib.auth.context_processors.auth",
            "django.contrib.messages.context_processors.messages",
        ]},
    },
]

WSGI_APPLICATION = "config.wsgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
    }
}

STATIC_URL = "static/"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
USE_TZ = True
TIME_ZONE = "Asia/Kathmandu"  # daily transfer limits reset at Nepal midnight
SESSION_ENGINE = "django.contrib.sessions.backends.signed_cookies"


# --- security hardening -----------------------------------------------------
X_FRAME_OPTIONS = "DENY"               # no clickjacking of the confirm screen
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
SECURE_CROSS_ORIGIN_OPENER_POLICY = "same-origin"
SESSION_COOKIE_HTTPONLY = True         # JS never needs the session cookie
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_AGE = 60 * 60 * 12      # 12 hours
DATA_UPLOAD_MAX_MEMORY_SIZE = 16 * 1024  # the JSON bodies here are tiny

if not DEBUG:
    # Production is HTTPS only.
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_SSL_REDIRECT = env("DJANGO_SSL_REDIRECT", "1") == "1"
    SECURE_HSTS_SECONDS = 60 * 60 * 24 * 365
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    if env("DJANGO_BEHIND_PROXY", "0") == "1":
        SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# Per-IP throttling (config/ratelimit.py). Use Redis in production so all
# worker processes share counters.
RATELIMIT_ENABLED = env("RATELIMIT_ENABLED", "1") == "1"
TRUST_X_FORWARDED_FOR = env("DJANGO_BEHIND_PROXY", "0") == "1"
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
if env("REDIS_URL"):
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.redis.RedisCache",
                          "LOCATION": env("REDIS_URL")}}

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "loggers": {"security": {"handlers": ["console"], "level": "WARNING"}},
}

# Balance transfer is a simulator (demo SIMs, demo wallets, OTP shown on screen).
# It is switched off automatically when DEBUG is off.
TRANSFER_DEMO = env("TRANSFER_DEMO", "1" if DEBUG else "0") == "1"


# --- gateway configuration --------------------------------------------------
ESEWA_ENV = env("ESEWA_ENV", "sandbox")   # 'sandbox' | 'production'
KHALTI_ENV = env("KHALTI_ENV", "sandbox")  # 'sandbox' | 'production'

ESEWA = {
    "ENV": ESEWA_ENV,
    # Test merchant code + secret are eSewa's public sandbox values.
    "PRODUCT_CODE": env("ESEWA_PRODUCT_CODE", "EPAYTEST"),
    "SECRET": env("ESEWA_SECRET", "8gBm/:&EnhH.1/q"),
    "FORM_URL": (
        "https://epay.esewa.com.np/api/epay/main/v2/form"
        if ESEWA_ENV == "production"
        else "https://rc-epay.esewa.com.np/api/epay/main/v2/form"
    ),
    "STATUS_URL": (
        "https://epay.esewa.com.np/api/epay/transaction/status/"
        if ESEWA_ENV == "production"
        else "https://uat.esewa.com.np/api/epay/transaction/status/"
    ),
}

KHALTI = {
    "ENV": KHALTI_ENV,
    # Khalti requires YOUR OWN sandbox secret key from https://dev-admin.khalti.com.
    # The default below is a widely-circulated public test key and may stop
    # working at any time; replace it with your own sandbox key.
    "SECRET": env("KHALTI_SECRET", "live_secret_key_68791341fdd94846a146f0457ff7b455"),
    "BASE": (
        "https://khalti.com/api/v2/"
        if KHALTI_ENV == "production"
        else "https://dev.khalti.com/api/v2/"
    ),
}

# Live gateways must use your own keys from the environment, never the built-in test ones.
if ESEWA_ENV == "production" and not (env("ESEWA_SECRET") and env("ESEWA_PRODUCT_CODE")):
    raise ImproperlyConfigured("ESEWA_ENV=production needs ESEWA_SECRET and ESEWA_PRODUCT_CODE.")
if KHALTI_ENV == "production" and not env("KHALTI_SECRET"):
    raise ImproperlyConfigured("KHALTI_ENV=production needs KHALTI_SECRET.")
