import os
import warnings

## Suppress expected warnings that occur during test fixture loading
## (must be at module level before Django models are imported)
warnings.filterwarnings(
    "ignore", category=RuntimeWarning, message=".*received a naive datetime.*"
)
warnings.filterwarnings("ignore", message=".*Substituting font.*")
warnings.filterwarnings("ignore", message='.*parameter "ln" is deprecated.*')

import dj_database_url

BASE_DIR = os.path.dirname(
    os.path.dirname(
        os.path.dirname(
            os.path.abspath(__file__),
        )
    )
)

LOG_DIR = os.path.join(BASE_DIR, "logs")

# Make sure the 'logs' directory exists. If not, create it
try:
    os.makedirs(LOG_DIR)
except OSError:
    pass

# Quick-start development settings - unsuitable for production
# See https://docs.djangoproject.com/en/1.9/howto/deployment/checklist/

SECRET_KEY = os.environ.get("SECRET_KEY", "94e9206c6a0ac99409aa")

# Allow all host headers
ALLOWED_HOSTS = ["*"]

LOGIN_URL = "/login/"
LOGIN_REDIRECT_URL = "/vue/"

# Fix FileUpload
X_FRAME_OPTIONS = "DENY"

# CSRF cookie
CSRF_TRUSTED_ORIGINS = os.environ.get("CSRF_TRUSTED_ORIGINS")
CSRF_TRUSTED_ORIGINS = (
    CSRF_TRUSTED_ORIGINS.split(",") if CSRF_TRUSTED_ORIGINS is not None else []
)

# Application definition
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "authtools",
    "rest_framework",
    "django_admin_listfilter_dropdown",
    "django_extensions",
    "import_export",
    "django_linear_migrations",
    "common",
    "library_sample_shared",
    "library",
    "sample",
    "request",
    "incoming_libraries",
    "index_generator",
    "library_preparation",
    "pooling",
    "flowcell",
    "invoicing",
    "usage",
    "stats",
    "metadata_exporter",
    "drf_spectacular",
    "simple_history",
]

IMPORT_EXPORT_USE_TRANSACTIONS = True

# Django's default (1000) is exceeded when saving an IndexType with a large
# number of selected IndexI7/IndexI5, or running an admin bulk action with
# "select all" over a large IndexI5/IndexI7 changelist (one POST field per
# selected row). Labs can have several thousand indices in their catalog,
# so raise the cap well above that; see ErrorMiddleware for the friendlier
# error message shown if it's ever exceeded anyway.
DATA_UPLOAD_MAX_NUMBER_FIELDS = 10000

MIDDLEWARE = [
    "django.middleware.common.CommonMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "extra.middleware.ErrorMiddleware",
    "simple_history.middleware.HistoryRequestMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [os.path.join(BASE_DIR, "common", "templates")],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "common.context_processors.instance_info",
            ],
            "debug": True,
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Database
# https://docs.djangoproject.com/en/1.9/ref/settings/#databases


DATABASE_URL = os.environ.get("DATABASE_URL", "sqlite:////usr/src/db.sqlite")

db_dict = dj_database_url.config(
    default=DATABASE_URL,
    conn_max_age=600,
    conn_health_checks=True,
)

# db_dict['OPTIONS'] = { "server_side_binding": True }

DATABASES = {
    "default": db_dict,
}

# Password validation
# https://docs.djangoproject.com/en/1.9/ref/settings/#auth-password-validators

AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.CommonPasswordValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.NumericPasswordValidator",
    },
]

# Internationalization
# https://docs.djangoproject.com/en/1.9/topics/i18n/

LANGUAGE_CODE = "en-us"
TIME_ZONE = os.environ.get("TIME_ZONE", "Europe/Berlin")
USE_I18N = True
USE_TZ = True

ADMINS = [
    (
        os.environ.get("ADMIN_NAME", "ParkourAdmin"),
        os.environ.get("ADMIN_EMAIL", "admin@mail.server.tld"),
    ),
]

AUTH_USER_MODEL = "common.User"  # authtools

# Instance branding: name and version (e.g. release date) shown on the
# login page and used as the email subject prefix
INSTANCE_NAME = os.environ.get("INSTANCE_NAME", "Parkour2")
INSTANCE_VERSION = os.environ.get("INSTANCE_VERSION", "")
INSTANCE_TITLE = f"{INSTANCE_NAME} {INSTANCE_VERSION}".strip()

# Email config
EMAIL_HOST = os.environ.get("EMAIL_HOST", "mail.server.tld")
EMAIL_SUBJECT_PREFIX = os.environ.get("EMAIL_SUBJECT_PREFIX", "[Parkour2]")
SERVER_EMAIL = os.environ.get("SERVER_EMAIL", "something@server.tld")

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {"require_debug_false": {"()": "django.utils.log.RequireDebugFalse"}},
    "formatters": {
        "simple": {
            "format": "[%(levelname)s] [%(asctime)s] %(message)s",
            "datefmt": "%d/%b/%Y %H:%M:%S",
        },
        "verbose": {
            "format": "[%(levelname)s] [%(asctime)s] [%(pathname)s:%(lineno)s]: %(funcName)s(): %(message)s",
            "datefmt": "%d/%b/%Y %H:%M:%S",
        },
        "rich": {"datefmt": "[%d-%b %X]"},
    },
    "handlers": {
        "mail_admins": {
            "level": "ERROR",
            "filters": ["require_debug_false"],
            # 'class': 'django.utils.log.AdminEmailHandler'
            "class": "django_error_mail_dedup.handlers.DedupAdminEmailHandler",
            "dedup_window_seconds": int(
                os.environ.get("ERROR_EMAIL_DEDUP_WINDOW_SECONDS", "180"),
            ),
            "summary_email_every_seconds": int(
                os.environ.get("ERROR_EMAIL_DEDUP_SUMMARY_EVERY_SECONDS", "60"),
            ),
            "state_file_path": os.environ.get(
                "ERROR_EMAIL_DEDUP_STATE_FILE",
                os.path.join(LOG_DIR, "error_email_dedup_state.json"),
            ),
        },
        "console": {
            "level": "INFO",
            "class": "logging.StreamHandler",
            "formatter": "simple",
        },
        "logfile": {
            "class": "logging.handlers.RotatingFileHandler",
            "filename": os.path.join(LOG_DIR, "django.log"),
            "formatter": "verbose",
            "maxBytes": 5 * 1024 * 1024,
            "backupCount": 2,
            "delay": True,
        },
        "dblogfile": {
            "level": "DEBUG",
            "class": "logging.handlers.RotatingFileHandler",
            "filename": os.path.join(LOG_DIR, "db.log"),
            "formatter": "verbose",
            "maxBytes": 5 * 1024 * 1024,
            "backupCount": 2,
            "delay": True,
        },
    },
}

# Honor the 'X-Forwarded-Proto' header for request.is_secure()
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# Static files (CSS, JavaScript, Images)
# https://docs.djangoproject.com/en/1.9/howto/static-files/

STATIC_URL = "/static/"

STATICFILES_DIRS = [os.path.join(BASE_DIR, "static")]

STATIC_ROOT = os.path.join(BASE_DIR, "staticfiles")

MEDIA_URL = "/media/"

MEDIA_ROOT = os.path.join(BASE_DIR, "media")

REST_FRAMEWORK = {
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "SEARCH_PARAM": "query",
    "DEFAULT_THROTTLE_RATES": {"solicit_approval": "20/hour"},
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
}

SPECTACULAR_SETTINGS = {
    "TITLE": "Parkour",
    "DESCRIPTION": "Quickly jump to that information that you need!",
    "VERSION": "2",
    "SERVE_INCLUDE_SCHEMA": False,
    "SERVE_PERMISSIONS": ["rest_framework.permissions.IsAuthenticated"],
    # OTHER SETTINGS
}

# Use plain Python by default for shell_plus
SHELL_PLUS = "plain"

NOTEBOOK_ARGUMENTS = [
    "--notebook-dir",
    os.path.join(BASE_DIR, "notebooks"),
]

IPYTHON_ARGUMENTS = [
    "--debug",
]

# Admin user defaults
SETUP_ADMIN_EMAIL = os.environ.get("SETUP_ADMIN_EMAIL", "")
SETUP_ADMIN_PASSWORD = os.environ.get("SETUP_ADMIN_PASSWORD", None)

# Facilities
DEEPSEQ = os.environ.get("DEEPSEQ", "DeepSeq")
BIOINFO = os.environ.get("BIOINFO", "Bioinfo")
