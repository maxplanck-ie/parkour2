from .prod import *
from config.demo_clock import freeze_today

DEMO_MODE = True

# The fixtures are dated around this day, so freeze "today" here: the demo then
# shows them in every default date range however long it stays deployed. Patched
# at settings import, before models bind `timezone.now`, so auto_now_add and
# field defaults follow. Keep in sync with VITE_DEMO_TODAY in misc/fly.toml.
DEMO_TODAY = os.environ.get("DEMO_TODAY", "2021-11-15")
freeze_today(DEMO_TODAY)

# A bare Fly Machine has no fronting Caddy/nginx (misc/nginx-server.conf) or
# separate parkour2-vite container, so gunicorn serves both Django's own
# collectstatic output *and* the Vue SPA's prod build (folded in by
# backend.Dockerfile's pk2_demo stage, see BASE_DIR/vue_static/vue/) via
# whitenoise. ROOT_URLCONF swaps to urls_demo, which adds the vue-router SPA
# fallback nginx used to provide via `npx serve -s dist`.
MIDDLEWARE = list(MIDDLEWARE)
MIDDLEWARE.insert(
    MIDDLEWARE.index("django.middleware.security.SecurityMiddleware") + 1,
    "whitenoise.middleware.WhiteNoiseMiddleware",
)
# base.py/prod.py never set STORAGES, so it's only Django's implicit global
# default -- not a name `from .prod import *` actually re-exports. Spell it out.
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"
    },
}
WHITENOISE_ROOT = os.path.join(BASE_DIR, "vue_static")
ROOT_URLCONF = "config.urls_demo"

# Fixture staff user (backend/common/fixtures/user.json, pk=2) that every request
# gets auto-authenticated as. Overridable so a different demo dataset can point
# at a different fixture user without a code change.
DEMO_STAFF_USER_EMAIL = os.environ.get("DEMO_STAFF_USER_EMAIL", "staff@omics.dev")

_auth_middleware_index = MIDDLEWARE.index(
    "django.contrib.auth.middleware.AuthenticationMiddleware"
)
MIDDLEWARE.insert(
    _auth_middleware_index + 1, "common.middleware.DemoAutoLoginMiddleware"
)
