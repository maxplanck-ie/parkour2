## Node runtime + ro-crate-html-js CLI, built once here so the Python image below
## can just copy the binaries in (no apt-installed Node in the Python image).
FROM node:24-bullseye AS ro_crate_html_tool
WORKDIR /opt/ro-crate-html-js
RUN npm install ro-crate-html-js

## Vue SPA prod build, folded into pk2_demo below -- a bare Fly Machine has no
## separate parkour2-vite container (docker-compose.yml) or nginx path-router
## (misc/nginx-server.conf) to serve it, so pk2_demo serves it itself.
FROM node:24-bullseye AS pk2_demo_frontend
WORKDIR /usr/src/app
## Set via fly.toml's [build.args] -- baked in at build time since this stage
## runs `vite build` itself (no docker-compose env_file at this point).
ARG VITE_GOATCOUNTER_URL=""
ENV VITE_GOATCOUNTER_URL=$VITE_GOATCOUNTER_URL
ARG VITE_DEMO_TODAY=""
ENV VITE_DEMO_TODAY=$VITE_DEMO_TODAY
COPY ./frontend/package.json ./frontend/package-lock.json* ./frontend/.npmrc ./
RUN npm install
## docker-compose normally bind-mounts this at runtime (`./shared:/usr/src/shared:ro`)
## for src/constants/roCratePreviewConsts.js's `../../../shared/*.json` imports --
## a real `vite build` needs it on disk too, not just at dev-server runtime.
COPY ./shared /usr/src/shared
COPY ./frontend .
RUN npm run build

FROM python:3.12-bookworm AS pk2_base
ARG PyVersion=3.12

ENV \
    DEBIAN_FRONTEND=noninteractive \
    LANG=en_US.UTF-8 \
    LANGUAGE=en_US:en \
    LC_ALL=en_US.UTF-8 \
    LC_TIME=en_DK.UTF-8 \
    TZ="Europe/Berlin" \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_ROOT_USER_ACTION=ignore \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_SYSTEM_PYTHON=1 \
    PYTHONIOENCODING="UTF-8" \
    PYTHONUTF8=1

## postgresql-client pinned to match docker-compose.yml's `postgres:18` pin
## and the demo's Neon Postgres version -- pg_restore of a custom-format
## dump only restores forward (an older client reading a newer dump can
## fail), so this must never trail behind either. Confirm Neon's actual
## Postgres version (`flyctl postgres`/Neon dashboard) before this ships.
## Debian bookworm's own apt repo only carries postgresql-client 15
## (`apt-cache policy postgresql-client` -> 15+248+deb12u1), so the
## PostgreSQL APT repository (apt.postgresql.org) is added here to get
## postgresql-client-18 specifically. curl/gpg/ca-certificates are already
## present in the python:3.12-bookworm base, so nothing extra to install
## for that step.
RUN apt-get update --fix-missing \
    && apt-get install -y --no-install-recommends less locales \
    && install -d /usr/share/postgresql-common/pgdg \
    && curl -o /usr/share/postgresql-common/pgdg/apt.postgresql.org.asc --fail https://www.postgresql.org/media/keys/ACCC4CF8.asc \
    && echo "deb [signed-by=/usr/share/postgresql-common/pgdg/apt.postgresql.org.asc] https://apt.postgresql.org/pub/repos/apt bookworm-pgdg main" > /etc/apt/sources.list.d/pgdg.list \
    && apt-get update \
    && apt-get install -y --no-install-recommends postgresql-client-18 \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

RUN localedef -i en_US -f UTF-8 en_US.UTF-8

## Pinned so uv releases don't invalidate the apt layers above;
## kept up-to-date by the weekly deps.yml workflow
COPY --from=ghcr.io/astral-sh/uv:0.14.0 /uv /bin/uv

WORKDIR /usr/src/app

## Pre-heat the cache
RUN --mount=type=cache,target=/root/.cache/uv \
    uv pip install setuptools wheel psycopg2 gunicorn django~=5.2
## First, bring dependencies specification and install them
COPY ./backend/requirements requirements
RUN --mount=type=cache,target=/root/.cache/uv \
    uv pip install -r requirements/${PyVersion}/base.txt

## Node binary + ro-crate-html-js CLI, copied from the ro_crate_html_tool stage above.
## Kept below the apt/uv layers above: npm install isn't reproducible run-to-run,
## so this copy's digest changes every build -- placing it after those layers keeps
## them independently cacheable instead of invalidating on every build.
COPY --from=ro_crate_html_tool /usr/local/bin/node /usr/local/bin/node
COPY --from=ro_crate_html_tool /opt/ro-crate-html-js/node_modules /opt/ro-crate-html-js/node_modules
ENV PATH="/opt/ro-crate-html-js/node_modules/.bin:${PATH}"

## Second, bring source code, without invalidating the docker layer ;)
COPY ./backend .

EXPOSE 8000
ENV DJANGO_SETTINGS_MODULE=config.settings.prod
CMD ["gunicorn", "config.wsgi:application", "--bind=0.0.0.0:8000", "--name=pk2", "--timeout=600", \
    "--worker-class=gthread", "--worker-tmp-dir=/dev/shm", "--workers=4", "--threads=6"]

# ----------------------
FROM pk2_base AS pk2_prod
## Blue/green production (misc/bluegreen.yml). Everything the running backend needs lives in the
## image: docker-compose.yml's `./shared:/usr/src/shared:ro` bind mount is baked in, so a release
## does not depend on the host checkout after the build. --graceful-timeout lets in-flight requests
## finish when `docker stop -t 180` drains the old color (gunicorn's default is 30s).
COPY ./shared /usr/src/shared
CMD ["gunicorn", "config.wsgi:application", "--bind=0.0.0.0:8000", "--name=pk2", "--timeout=600", \
    "--graceful-timeout=170", "--worker-class=gthread", "--worker-tmp-dir=/dev/shm", "--workers=4", "--threads=6"]

# ----------------------
FROM pk2_base AS pk2_demo
## Public demo: gunicorn (not the Werkzeug dev server) since this is meant to be
## reachable from the internet -- same serving posture as pk2_base/prod, just with
## DEMO_MODE settings layered on top (auto-login + hourly self-reset allowed).
ENV DJANGO_SETTINGS_MODULE=config.settings.demo
## demo.txt adds whitenoise on top of base.txt -- serves collectstatic output
## directly from gunicorn, since a bare Fly Machine has no fronting Caddy
## container the way the docker-compose deploy does.
RUN --mount=type=cache,target=/root/.cache/uv \
    uv pip install -r requirements/${PyVersion}/demo.txt
## Nested under vue/ to match Vite's `base: "/vue/"` -- WHITENOISE_ROOT
## (config/settings/demo.py) serves this tree straight off the domain root,
## so /usr/src/app/vue_static/vue/vue-assets/x.js answers /vue/vue-assets/x.js.
COPY --from=pk2_demo_frontend /usr/src/app/dist vue_static/vue
## docker-compose normally bind-mounts this at runtime (`./shared:/usr/src/shared:ro`)
## too -- library/ro_crate.py reads /usr/src/shared/*.json unconditionally at import
## time. Fly has no host mount to supply it, so bake it into the image instead.
COPY ./shared /usr/src/shared
## Baked into the image (not left to a Fly release_command) -- collectstatic
## is pure filesystem work and doesn't need the real runtime secret/DB, just
## *a* SECRET_KEY (prod.py refuses the hard-coded default) and DATABASE_URL's
## working sqlite default (config/settings/base.py).
RUN SECRET_KEY=build-time-collectstatic-only python manage.py collectstatic --no-input
## Baked in by the release CI workflow (.github/workflows/demo-deploy.yml)
## before `docker build` runs -- see reset_demo.py's DUMP_PATH constant,
## which must match this destination exactly. Never committed to the repo.
COPY backend/fixtures_snapshot.dump /app/fixtures_snapshot.dump
CMD ["gunicorn", "config.wsgi:application", "--bind=0.0.0.0:8000", "--name=pk2", "--timeout=600", \
    "--worker-class=gthread", "--worker-tmp-dir=/dev/shm", "--workers=4", "--threads=6"]

# ----------------------
FROM pk2_base AS pk2_dev
RUN echo "from functools import partial\nimport rich\nhelp = partial(rich.inspect, help=True, methods=True)" \
    > /root/.pythonrc
ENV DJANGO_SETTINGS_MODULE=config.settings.dev \
    PYTHONSTARTUP=/root/.pythonrc \
    PYTHONDEVMODE=0 \
    PYTHONBREAKPOINT=ipdb.set_trace \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1
RUN --mount=type=cache,target=/root/.cache/uv \
    uv pip install -r requirements/${PyVersion}/dev.txt
CMD ["python", "/usr/src/app/manage.py", "runserver_plus", "--threaded", "0.0.0.0:8000"]

# ----------------------
FROM pk2_dev AS pk2_testing
ENV DJANGO_SETTINGS_MODULE=config.settings.testing
RUN --mount=type=cache,target=/root/.cache/uv \
    uv pip install -r requirements/${PyVersion}/testing.txt
## e2e/playwright runs hit this over real concurrent requests -- runserver_plus
## (Werkzeug dev server, inherited from pk2_dev) isn't built to serve that
## reliably even threaded, and caused intermittent session/auth failures under
## xdist parallelism. Serve with the same gunicorn setup as prod instead;
## nothing here needs live-reload.
CMD ["gunicorn", "config.wsgi:application", "--bind=0.0.0.0:8000", "--name=pk2", "--timeout=600", \
    "--worker-class=gthread", "--worker-tmp-dir=/dev/shm", "--workers=4", "--threads=6", \
    "--access-logfile=-"]

# ----------------------
FROM pk2_testing AS pk2_playwright
RUN playwright install --with-deps firefox
