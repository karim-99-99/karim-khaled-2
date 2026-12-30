"""
Django settings for the Learning Platform (منصة التعلم) backend.

Local development uses SQLite by default. Set DATABASE_URL in .env to point
at Neon Postgres for staging/production.
"""

from pathlib import Path
from datetime import timedelta
import os

import dj_database_url
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

load_dotenv(BASE_DIR / ".env")


def env(key, default=None):
    return os.environ.get(key, default)


def env_bool(key, default=False):
    val = os.environ.get(key)
    if val is None:
        return default
    return val.lower() in ("1", "true", "yes", "on")


def env_list(key, default=""):
    raw = os.environ.get(key, default)
    return [item.strip() for item in raw.split(",") if item.strip()]


def env_origins(key, default=""):
    """CORS origins: strip query/fragment (e.g. Vercel share links)."""
    from urllib.parse import urlsplit, urlunsplit

    origins = []
    for item in env_list(key, default):
        parts = urlsplit(item)
        origins.append(urlunsplit((parts.scheme, parts.netloc, "", "", "")))
    return origins


SECRET_KEY = env("DJANGO_SECRET_KEY", "dev-insecure-change-me")
DEBUG = env_bool("DJANGO_DEBUG", True)
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")
# Production hosts for the custom domain. Render's own hostname stays via env.
for _host in ("api.maramedu.com", "maramedu.com", "www.maramedu.com"):
    if _host not in ALLOWED_HOSTS:
        ALLOWED_HOSTS.append(_host)

# Public site URL (custom domain). Used for Telegram redirects and BBB return links.
SITE_URL = (env("SITE_URL", "https://maramedu.com") or "https://maramedu.com").rstrip("/")

# Password reset mail. Local DEBUG prints the message; production needs EMAIL_HOST.
EMAIL_BACKEND = env(
    "EMAIL_BACKEND",
    "django.core.mail.backends.console.EmailBackend"
    if DEBUG
    else "django.core.mail.backends.smtp.EmailBackend",
)
EMAIL_HOST = env("EMAIL_HOST", "")
EMAIL_PORT = int(env("EMAIL_PORT", "587") or "587")
EMAIL_HOST_USER = env("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS", True)
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", "noreply@maramedu.com")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Third-party
    "rest_framework",
    "corsheaders",
    # Local apps
    "accounts",
    "catalog",
    "groups",
    "assessments",
    "scheduling",
    "billing",
    "core",
    "planner",
]

MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "accounts.impersonation_audit.ImpersonationAuditMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# Database: SQLite locally, Neon Postgres when DATABASE_URL is set.
DATABASE_URL = env("DATABASE_URL")
if DATABASE_URL:
    _db = dj_database_url.parse(
        DATABASE_URL,
        conn_max_age=60,
        ssl_require=True,
    )
    # Reuse the Neon socket between requests, but ping it first. A dead
    # connection otherwise sits until the TCP timeout and the page looks frozen.
    _db["CONN_HEALTH_CHECKS"] = True
    # The Neon pooler is PgBouncer in transaction mode; server-side cursors break it.
    _db["DISABLE_SERVER_SIDE_CURSORS"] = True
    DATABASES = {"default": _db}
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }

AUTH_USER_MODEL = "accounts.User"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "ar"
# Critical #14 / brief 0.4: store UTC (USE_TZ), platform clock = Asia/Riyadh.
# Do not run the API as Africa/Cairo — admin/forms assume Saudi wall time.
_raw_tz = env("DJANGO_TIME_ZONE", "Asia/Riyadh")
TIME_ZONE = (
    "Asia/Riyadh"
    if _raw_tz in ("Africa/Cairo", "Egypt", "Africa/Egypt")
    else _raw_tz or "Asia/Riyadh"
)
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": (
        "accounts.authentication.EpochJWTAuthentication",
    ),
    "DEFAULT_PERMISSION_CLASSES": (
        "rest_framework.permissions.IsAuthenticated",
    ),
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 20,
}

# Critical #13: stay signed in on the device (~30 days) until Logout.
# Access is long enough for overnight use; refresh renews the session.
SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(
        minutes=int(env("JWT_ACCESS_MINUTES", "1440"))
    ),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=int(env("JWT_REFRESH_DAYS", "30"))),
    "ROTATE_REFRESH_TOKENS": True,
    "AUTH_HEADER_TYPES": ("Bearer",),
}

# CORS: Vite locally + the custom domain + Vercel (exact + any *.vercel.app preview URL).
CORS_ALLOWED_ORIGINS = env_origins(
    "CORS_ALLOWED_ORIGINS",
    "http://localhost:5173,http://127.0.0.1:5173",
)
for _origin in ("https://maramedu.com", "https://www.maramedu.com"):
    if _origin not in CORS_ALLOWED_ORIGINS:
        CORS_ALLOWED_ORIGINS.append(_origin)
CORS_ALLOWED_ORIGIN_REGEXES = [
    r"^https://[\w.-]+\.vercel\.app$",
]
CORS_ALLOW_CREDENTIALS = True
CSRF_TRUSTED_ORIGINS = list(CORS_ALLOWED_ORIGINS) + [
    "https://*.vercel.app",
    "https://api.maramedu.com",
]

# --- Business rules ---
# Free tier (visitors + non-subscribers) may answer only this many questions.
FREE_TIER_QUESTION_LIMIT = int(env("FREE_TIER_QUESTION_LIMIT", "10"))

# Subscription prices shown on /pricing and charged at checkout. Stripe's
# website review requires the price and currency to be visible before paying.
SUBSCRIPTION_CURRENCY = (env("SUBSCRIPTION_CURRENCY", "SAR") or "SAR").upper()
# Two tiers: silver (recorded content) and gold (adds live classes).
SUBSCRIPTION_PRICES = {
    "silver": env("PLAN_PRICE_SILVER", "190"),
    "gold": env("PLAN_PRICE_GOLD", "990"),
}
PLAN_PRICE_GOLD_INSTALLMENT = env("PLAN_PRICE_GOLD_INSTALLMENT", "330")
# Cohort due dates for gold installments 2 and 3 (ISO dates, Asia/Riyadh calendar).
GOLD_INSTALLMENT_2_DUE = env("GOLD_INSTALLMENT_2_DUE", "2027-03-01")
GOLD_INSTALLMENT_3_DUE = env("GOLD_INSTALLMENT_3_DUE", "2027-04-01")
# Access period per tier, in days (defaults to one academic year).
SUBSCRIPTION_DAYS = {
    "silver": int(env("PLAN_DAYS_SILVER", "365")),
    "gold": int(env("PLAN_DAYS_GOLD", "365")),
}

# Student self-serve checkout / installment / offer pay links.
# Free-week request stays available; paid flows show "coming soon" until enabled.
STUDENT_PAYMENTS_ENABLED = env_bool("STUDENT_PAYMENTS_ENABLED", False)
# DEBUG only. Empty means the real Asia/Riyadh day. Used to test season windows.
BILLING_SIMULATED_TODAY = env("BILLING_SIMULATED_TODAY", "")

# --- Stripe (Test keys locally; Live only on the server). Never commit real keys. ---
STRIPE_SECRET_KEY = env("STRIPE_SECRET_KEY", "")
STRIPE_PUBLISHABLE_KEY = env("STRIPE_PUBLISHABLE_KEY", "")
STRIPE_WEBHOOK_SECRET = env("STRIPE_WEBHOOK_SECRET", "")
# Filled after: python manage.py sync_stripe_catalog
STRIPE_PRICE_GOLD_INSTALLMENT = env("STRIPE_PRICE_GOLD_INSTALLMENT", "")
STRIPE_PRICE_GOLD_FULL = env("STRIPE_PRICE_GOLD_FULL", "")
STRIPE_PRODUCT_GOLD_INSTALLMENT = env("STRIPE_PRODUCT_GOLD_INSTALLMENT", "")
STRIPE_PRODUCT_GOLD_FULL = env("STRIPE_PRODUCT_GOLD_FULL", "")

# --- Bunny Stream (video protection). Placeholders until real keys are added. ---
BUNNY_STREAM_LIBRARY_ID = env("BUNNY_STREAM_LIBRARY_ID", "")
BUNNY_STREAM_API_KEY = env("BUNNY_STREAM_API_KEY", "")
BUNNY_STREAM_TOKEN_KEY = env("BUNNY_STREAM_TOKEN_KEY", "")
BUNNY_STREAM_CDN_HOSTNAME = env("BUNNY_STREAM_CDN_HOSTNAME", "")
BUNNY_TOKEN_TTL_SECONDS = int(env("BUNNY_TOKEN_TTL_SECONDS", "10800"))  # 3 hours

# --- Telegram OIDC (popup login like hadafak) ---
# BotFather mini-app → Bot Settings → Web Login: Client ID + Client Secret
TELEGRAM_BOT_TOKEN = env("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CLIENT_ID = env("TELEGRAM_CLIENT_ID", "")  # bot numeric id if empty
TELEGRAM_CLIENT_SECRET = env("TELEGRAM_CLIENT_SECRET", "")  # Web Login secret only
TELEGRAM_ALLOWED_REDIRECT_URIS = env_list(
    "TELEGRAM_ALLOWED_REDIRECT_URIS",
    f"{SITE_URL}/auth/telegram/callback,"
    "https://www.maramedu.com/auth/telegram/callback,"
    "https://karim-khaled-2.vercel.app/auth/telegram/callback,"
    "http://localhost:5173/auth/telegram/callback,"
    "http://127.0.0.1:5173/auth/telegram/callback",
)

# --- BigBlueButton (BiggerBlueButton or self-hosted). Secret never goes to the browser. ---
BBB_URL = env("BBB_URL", "").rstrip("/")
BBB_SECRET = env("BBB_SECRET", "")
BBB_CHECKSUM = env("BBB_CHECKSUM", "sha1")  # sha1 or sha256
# Where the browser goes when a live class ends, instead of the host's promo page.
BBB_LOGOUT_URL = env("BBB_LOGOUT_URL", f"{SITE_URL}/schedule")

