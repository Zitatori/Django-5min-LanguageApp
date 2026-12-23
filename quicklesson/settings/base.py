from pathlib import Path
from django.utils.translation import gettext_lazy as _
import os



BASE_DIR = Path(__file__).resolve().parent.parent.parent

SECRET_KEY = os.getenv("SECRET_KEY", "django-insecure-change-me")

INSTALLED_APPS = [
    "daphne",
    "channels",
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "core",

]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "quicklesson.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "core.context_processors.gold_status",
                "core.services.pricing.pricing_context",
            ],
        },
    },
]

WSGI_APPLICATION = "quicklesson.wsgi.application"
ASGI_APPLICATION = "quicklesson.asgi.application"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "ja"
TIME_ZONE = "Europe/Zurich"
USE_I18N = True
USE_TZ = True

LANGUAGES = [
    ("ja", _("Japanese")),
    ("en", _("English")),
    ("es", _("Spanish")),
    ("fr", _("French")),
]

LOCALE_PATHS = [
    BASE_DIR / "locale",
]

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]

LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "home"
LOGOUT_REDIRECT_URL = "home"

AUTHENTICATION_BACKENDS = [
    "core.backends.EmailOrUsernameBackend",
]

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"


ASGI_APPLICATION = "quicklesson.asgi.application"

CHANNEL_LAYERS = {
    "default": {
        "BACKEND": "channels.layers.InMemoryChannelLayer",
    },
}
# Production credentials must be provided by the hosting environment.
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
OPENAI_QUESTION_MODEL = os.getenv("OPENAI_QUESTION_MODEL", "gpt-4.1-mini")

# AI study notes: reusable existing key, independent configurable model and bounds.
OPENAI_STUDY_MODEL = os.getenv('OPENAI_STUDY_MODEL', 'gpt-4.1-mini')
OPENAI_STUDY_MAX_OUTPUT_TOKENS = min(6000, max(1000, int(os.getenv('OPENAI_STUDY_MAX_OUTPUT_TOKENS', '3600'))))
# A two-lesson sheet takes about 25-30 seconds and a full 3600-token one about a minute.
# Stay under Render's 100-second limit on a web request.
OPENAI_STUDY_TIMEOUT_SECONDS = min(90, max(1, int(os.getenv('OPENAI_STUDY_TIMEOUT_SECONDS', '75'))))

LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'handlers': {'study_console': {'class': 'logging.StreamHandler'}},
    'loggers': {
        'core.services.study_notes': {'handlers': ['study_console'], 'level': 'INFO', 'propagate': False},
        'core.services.call_diagnostics': {'handlers': ['study_console'], 'level': 'INFO', 'propagate': False},
    },
}

# Display-only fixed exchange rates; actual payments remain manually confirmed.
GOLD_MONTHLY_PRICE_CHF = '100'
DISPLAY_CURRENCY_RATES = {
    'JPY': os.getenv('DISPLAY_CHF_TO_JPY', '190'),
    'USD': os.getenv('DISPLAY_CHF_TO_USD', '1.2'),
    'EUR': os.getenv('DISPLAY_CHF_TO_EUR', '1.1'),
}

# Cloudflare Realtime TURN relay for lesson calls. Without these the lesson room
# falls back to the free public relay.
CLOUDFLARE_TURN_KEY_ID = os.getenv("CLOUDFLARE_TURN_KEY_ID", "").strip()  # pasted values often carry a trailing newline
CLOUDFLARE_TURN_API_TOKEN = os.getenv("CLOUDFLARE_TURN_API_TOKEN", "").strip()  # pasted values often carry a trailing newline
