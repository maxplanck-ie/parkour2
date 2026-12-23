.PHONY: *
SHELL := /bin/bash
export COMPOSE_PROJECT_NAME := parkour2

ifeq ($(OS),Windows_NT)
	NcpuFraction := 2
else
	NcpuFraction := $(shell LC_NUMERIC=C echo "scale=0; ($$(nproc --all)*.999)" | bc | xargs printf "%.0f")
endif

stamp := $(shell date +%Y%m%d_%H%M%S)_$(shell git log --oneline -1 | cut -d' ' -f1)

deploy: check-rootdir set-prod deploy-webapp deploy-caddy collect-static load-fixtures  ## Deploy to localhost:9980 with initial and required data loaded!

help: check-rootdir
	@awk 'BEGIN {FS = ":.*?## "} /^[a-zA-Z_-]+:.*?## / {printf "\033[36m%-30s\033[0m %s\n", $$1, $$2}' $(MAKEFILE_LIST)
	@echo "" && echo 'Please note: this is just a list of the most common available routines, for details see the source Makefile.'

check-deploy-matrix:
	@set -euo pipefail; \
	echo "[1/6] Checking Makefile wiring..."; \
	grep -q '^set-prod: .*hardreset-caddyfile-prod' Makefile || { echo 'FAIL: set-prod must depend on caddy prod hardreset target'; exit 1; }; \
	grep -q '^set-dev: .*hardreset-caddyfile-dev' Makefile || { echo 'FAIL: set-dev must depend on caddy dev hardreset target'; exit 1; }; \
	grep -q '^set-playwright: hardreset-caddyfile-prod$$' Makefile || { echo 'FAIL: set-playwright must depend on hardreset-caddyfile-prod'; exit 1; }; \
	echo "[2/6] Checking frontend command defaults..."; \
	grep -q '^CMD \["npm", "run", "start-prod"\]$$' frontend.Dockerfile || { echo 'FAIL: frontend.Dockerfile default CMD must be start-prod'; exit 1; }; \
	echo "[3/6] Validating prod caddy profile..."; \
	$(MAKE) --no-print-directory hardreset-caddyfile-prod > /dev/null; \
	grep -q 'reverse_proxy parkour2-vite:5173' misc/Caddyfile || { echo 'FAIL: prod caddy profile must proxy frontend to :5173'; exit 1; }; \
	echo "[4/6] Validating dev caddy profile..."; \
	$(MAKE) --no-print-directory hardreset-caddyfile-dev > /dev/null; \
	grep -q 'reverse_proxy parkour2-vite:5173' misc/Caddyfile || { echo 'FAIL: dev caddy profile must proxy frontend to :5173'; exit 1; }; \
	grep -q '/@vite/\*' misc/Caddyfile || { echo 'FAIL: dev caddy profile must include vite internal routes'; exit 1; }; \
	echo "[4b/6] Checking caddy serves protected media only on Django's X-Accel-Redirect..."; \
	for profile in prod dev; do \
		$(MAKE) --no-print-directory hardreset-caddyfile-$$profile > /dev/null; \
		grep -q 'handle_response @accel' misc/Caddyfile || { echo "FAIL: $$profile caddy profile must honour X-Accel-Redirect (else protected downloads are empty)"; exit 1; }; \
		if grep -q 'handle /protected_media' misc/Caddyfile; then echo "FAIL: $$profile caddy profile must not serve /protected_media/ publicly"; exit 1; fi; \
	done; \
	echo "[5/6] Restoring default caddy profile..."; \
	$(MAKE) --no-print-directory hardreset-caddyfile-prod > /dev/null; \
	echo "[6/6] Checking compose parse..."; \
	docker compose config > /tmp/parkour2_compose_config.out; \
	echo 'PASS: deploy matrix wiring looks consistent.'

check-rootdir: check-deploy-matrix
	@test "$$(basename $$PWD)" == "parkour2" || \
		{ echo 'Makefile, and the corresponding compose YAML files, only work if parent directory is named "parkour2"'; \
		exit 1; }

set-prod: hardreset-caddyfile-prod
	@sed -i -e 's#\(target:\) pk2_.*#\1 pk2_base#' docker-compose.yml
	@sed -i -e 's#\(^CMD \["npm", "run", "start-\).*\]#\1prod"\]#' frontend.Dockerfile
	@test -e ./misc/parkour.env.ignore && cp ./misc/parkour.env.ignore ./misc/parkour.env || :
	@test -e ./misc/parkour.env && grep -qE '^INSTANCE_VERSION=.+' ./misc/parkour.env || { \
		ver=$$(date +%y.%m.%d); \
		sed -i '/^INSTANCE_VERSION=/d' ./misc/parkour.env 2>/dev/null; \
		echo "INSTANCE_VERSION=$$ver" >> ./misc/parkour.env; \
	}

ensure-media-dir:  ## Create ./media if missing (plain dir locally; a pre-made symlink on the VMs)
	@if [[ -L media && ! -e media ]]; then \
		echo "ERROR: ./media is a dangling symlink -> $$(readlink media)"; exit 1; \
	elif [[ ! -e media ]]; then \
		echo "Warning: ./media absent; creating a local directory. On the VMs this must be a symlink to /root/pk2media!"; \
		mkdir -p media; \
	fi

deploy-webapp: ensure-media-dir
	@docker compose build
	@docker compose --project-name=parkour2 up -d
	@git checkout docker-compose.yml

deploy-ready: apply-migrations collect-static

collect-static:
	@docker compose exec parkour2-django python manage.py collectstatic --no-input

check-templates:
	@docker compose exec parkour2-django python manage.py validate_templates

apply-migrations:
	@docker compose exec parkour2-django python manage.py migrate --traceback

migrasync:
	@docker compose exec parkour2-django python manage.py migrate --run-syncdb

migrate: apply-migrations

schema: apply-migrations

lint-migras:
	@docker compose exec parkour2-django python manage.py lintmigrations || exit 0

migrations:
	@docker compose exec parkour2-django python manage.py makemigrations
	@#find backend/ -user root -path '**/migrations/*.py' -print0 | xargs -0 -n 1 -I {_} echo docker compose exec parkour2-django chown 1000:1000 {_}  ## adjust `uid` and `gid`, and run this manually to fix permissions from within container.

check-migras:
	@docker compose exec parkour2-django python manage.py makemigrations --no-input --check --dry-run

stop:
	@docker compose -f docker-compose.yml -f misc/caddy.yml -f misc/nginx.yml -f misc/rsnapshot.yml stop

rm-volumes:
	@VOLUMES=$$(docker volume ls -q | grep "^parkour2_") || :
	@test $${#VOLUMES[@]} -gt 1 && docker volume rm -f $$VOLUMES > /dev/null || :

down: clean  ## Turn off running instance (persisting staticfiles' volume and the media bind mount)
	@CONTAINERS=$$(docker ps -a -f status=exited | awk '/^parkour2_parkour2-/ { print $$7 }') || :
	@test $${#CONTAINERS[@]} -gt 1 && docker rm $$CONTAINERS > /dev/null || :
	@docker compose -f docker-compose.yml -f misc/caddy.yml -f misc/nginx.yml -f misc/rsnapshot.yml down
	@docker volume rm -f parkour2_pgdb > /dev/null
	@docker network rm -f parkour2

set-base:
	@sed -i -e 's#\(target:\) pk2_.*#\1 pk2_base#' docker-compose.yml

clean:
	@#docker compose exec parkour2-django rm -f backend/logs/*.log
	@$(MAKE) set-base hardreset-caddyfile-prod hardreset-frontend-dockerfile disable-explorer > /dev/null
	@git ls-files --error-unmatch ./misc/parkour.env >/dev/null 2>&1 && git checkout -- ./misc/parkour.env 2>/dev/null || :

sweep:  ## Remove any sqldump and migrations tar gzipped older than a week. (Excluding current symlink targets.)
	@find ./misc -ctime +7 -name db_\*.sqldump \
		-not -name "$$(readlink misc/latest.sqldump || basename misc/latest.sqldump)" \
		-exec /bin/rm -rf {} +;
	@find ./misc -ctime +7 -name migras_\*.tar.gz \
		-not -name "$$(readlink misc/migras.tar.gz || basename misc/migras.tar.gz)" \
		-exec /bin/rm -rf {} +;

prune:
	@echo "Warning: Removing EVERY docker container, image and volume (even those unrelated to parkour2!)"
	@sleep 10s && docker system prune -a -f --volumes

clearpy:  ## Removes some files, created by 'prod' deployment and owned by root. 
	@docker compose exec parkour2-django find . -type f -name "*.py[co]" -exec /bin/rm -rf {} +;
	@docker compose exec parkour2-django find . -type d -name "__pycache__" -exec /bin/rm -rf {} +;
	@#docker compose exec parkour2-vite find . -type d -name "dist" -exec /bin/rm -rf {} +;

prod: check-not-bluegreen check-disk down set-prod check-prod-tls deploy-webapp deploy-nginx collect-static deploy-rsnapshot  ## Deploy Gunicorn instance with Nginx, and rsnapshot service (stop-everything process)
	@$(MAKE) clean

check-not-bluegreen:  ## Refuse the stop-everything deploy on a host that already runs blue/green
	@live=$$(misc/bg-deploy.sh active); \
	test "$$live" = parkour2-django || { \
		echo "ERROR: this host is in blue/green mode (nginx serves '$$live'); 'make prod' would leave nginx on the old code."; \
		echo "  Release with: make bg-deploy"; \
		echo "  To go back to 'make prod' ('make prod' deletes the database volume: run 'make save-postgres' first and restore after, see wiki Blue-Green-Deployment): docker compose -f misc/bluegreen.yml --project-name=parkour2-bg down; rm misc/active/backend.conf"; \
		exit 1; }

check-disk:  ## Refuse to build when the Docker disk has less than PK2_MIN_FREE_GB (default 15) free
	@misc/check-disk.sh

check-prod-tls:
	@test -e ./misc/cert.pem || { echo "ERROR: Missing TLS certificate: ./misc/cert.pem (required for 'make prod')."; exit 1; }
	@test -e ./misc/key.pem || { echo "ERROR: Missing TLS private key: ./misc/key.pem (required for 'make prod')."; exit 1; }

prod-ci: down set-prod deploy-webapp collect-static apply-migrations
	@docker exec parkour2-django python manage.py check
	@$(MAKE) clean

dev-easy: check-disk down set-dev deploy-webapp deploy-caddy collect-static  ## Deploy Werkzeug instance with Caddy
	@$(MAKE) clean

dev: check-disk down set-dev deploy-webapp deploy-nginx collect-static  ## Deploy Werkzeug instance with Nginx (incl. TLS)
	@$(MAKE) clean

dev-fix: dev load-fixtures  ## Like 'dev', but loads demo fixture data instead of an empty DB

set-demo: hardreset-caddyfile-prod
	@sed -i -e 's#\(target:\) pk2_.*#\1 pk2_demo#' docker-compose.yml
	@sed -i -e 's#\(^CMD \["npm", "run", "start-\).*\]#\1prod"\]#' frontend.Dockerfile
	@test -e ./misc/parkour.env.ignore && cp ./misc/parkour.env.ignore ./misc/parkour.env || :
	@test -e ./misc/parkour.env && grep -qE '^INSTANCE_VERSION=.+' ./misc/parkour.env || { \
		ver=$$(date +%y.%m.%d).demo+g$$(git rev-parse --short=9 HEAD); \
		sed -i '/^INSTANCE_VERSION=/d' ./misc/parkour.env 2>/dev/null; \
		echo "INSTANCE_VERSION=$$ver" >> ./misc/parkour.env; \
	}
	@grep -qE '^DEMO_MODE=' ./misc/parkour.env 2>/dev/null || echo "DEMO_MODE=true" >> ./misc/parkour.env

demo: down set-demo deploy-webapp deploy-caddy collect-static load-fixtures  ## Public-demo mode: staff auto-login, gunicorn-served, resettable hourly (see reset-demo)
	@$(MAKE) clean

reset-demo:  ## Truncate + reload fixtures on the running demo instance (wire to an hourly cron/scheduler)
	@docker compose exec parkour2-django python manage.py reset_demo

fly-deploy:  ## Retired -- the public demo now deploys from CI (.github/workflows/demo-deploy.yml)
	@echo "make fly-deploy is retired: the public demo deploys from CI."
	@echo
	@echo "backend.Dockerfile's pk2_demo stage copies backend/fixtures_snapshot.dump,"
	@echo "a pg_dump snapshot built against a throwaway Postgres by"
	@echo ".github/workflows/demo-deploy.yml. It is gitignored and never exists in a"
	@echo "clean checkout, so a local 'flyctl deploy' cannot build this image."
	@echo
	@echo "To deploy: publish a GitHub Release, or run the workflow manually"
	@echo "(gh workflow run demo-deploy.yml) -- manual runs always deploy whatever"
	@echo "release is currently marked Latest. See misc/fly.toml's header comment,"
	@echo "including the required post-deploy update of the hourly reset Machine."
	@exit 1

set-dev: hardreset-caddyfile-dev
	@sed -i -e 's#\(target:\) pk2_.*#\1 pk2_dev#' docker-compose.yml
	@sed -i -e 's#\(^CMD \["npm", "run", "start-\).*\]#\1dev"\]#' frontend.Dockerfile
	@test -e ./misc/parkour.env.ignore && cp ./misc/parkour.env.ignore ./misc/parkour.env || :
	@test -e ./misc/parkour.env && grep -qE '^INSTANCE_VERSION=.+' ./misc/parkour.env || { \
		ver=$$(date +%y.%m.%d).dev+g$$(git rev-parse --short=9 HEAD); \
		sed -i '/^INSTANCE_VERSION=/d' ./misc/parkour.env 2>/dev/null; \
		echo "INSTANCE_VERSION=$$ver" >> ./misc/parkour.env; \
	}

hardreset-caddyfile: hardreset-caddyfile-prod

hardreset-frontend-dockerfile:
	@sed -i -e 's#\(^CMD \["npm", "run", "start-\).*\]#\1prod"\]#' frontend.Dockerfile

hardreset-caddyfile-prod:
	@echo -e ":9980 {\n\thandle /static/* {\n\t\troot * /parkour2\n\t\tfile_server\n\t}\n\thandle /vue/vue-assets/* {\n\t\turi strip_prefix /vue\n\t\treverse_proxy parkour2-vite:5173\n\t}\n\thandle /vue/* {\n\t\treverse_proxy parkour2-vite:5173\n\t}\n\thandle /vue-assets/* {\n\t\treverse_proxy parkour2-vite:5173\n\t}\n\thandle {\n\t\treverse_proxy parkour2-django:8000 {\n\t\t\t@accel header X-Accel-Redirect *\n\t\t\thandle_response @accel {\n\t\t\t\tcopy_response_headers {\n\t\t\t\t\tinclude Content-Disposition\n\t\t\t\t}\n\t\t\t\troot * /parkour2/media\n\t\t\t\trewrite * {rp.header.X-Accel-Redirect}\n\t\t\t\turi strip_prefix /protected_media\n\t\t\t\tmethod * GET\n\t\t\t\tfile_server\n\t\t\t}\n\t\t}\n\t}\n\tlog\n}" > misc/Caddyfile

hardreset-caddyfile-dev:
	@echo -e ":9980 {\n\thandle /static/* {\n\t\troot * /parkour2\n\t\tfile_server\n\t}\n\thandle /vue/vue-assets/* {\n\t\turi strip_prefix /vue\n\t\treverse_proxy parkour2-vite:5173 {\n\t\t\theader_up Host parkour2-vite:5173\n\t\t}\n\t}\n\t@vite_dev {\n\t\tpath /vue/* /vue-assets/* /@vite/* /src/* /node_modules/* /@id/* /@fs/* /__vite_ping\n\t}\n\thandle @vite_dev {\n\t\treverse_proxy parkour2-vite:5173 {\n\t\t\theader_up Host parkour2-vite:5173\n\t\t}\n\t}\n\thandle {\n\t\treverse_proxy parkour2-django:8000 {\n\t\t\t@accel header X-Accel-Redirect *\n\t\t\thandle_response @accel {\n\t\t\t\tcopy_response_headers {\n\t\t\t\t\tinclude Content-Disposition\n\t\t\t\t}\n\t\t\t\troot * /parkour2/media\n\t\t\t\trewrite * {rp.header.X-Accel-Redirect}\n\t\t\t\turi strip_prefix /protected_media\n\t\t\t\tmethod * GET\n\t\t\t\tfile_server\n\t\t\t}\n\t\t}\n\t}\n\tlog\n}" > misc/Caddyfile

hardreset-envfile:
	@echo -e "INSTANCE_NAME=Parkour2\nTIME_ZONE=Europe/Berlin\nADMIN_NAME=admin\nADMIN_EMAIL=your@mail.server.tld\nEMAIL_HOST=mail.server.tld\nEMAIL_SUBJECT_PREFIX=[Parkour2]\nSERVER_EMAIL=errors@mail.server.tld\nCSRF_TRUSTED_ORIGINS=http://127.0.0.1,https://*.server.tld,http://localhost:5173\nPOSTGRES_DB=postgres\nPOSTGRES_USER=postgres\nPOSTGRES_PASSWORD=change_me__stay_safe\nDATABASE_URL=postgres://postgres:change_me__stay_safe@parkour2-postgres:5432/postgres\nREADONLY_USER=ropg\nREADONLY_PASSWORD=change_me__stay_safe2\nREADONLY_DATABASE_URL=postgres://ropg:change_me__stay_safe2@parkour2-postgres:5432/postgres\nOPENROUTER_API_KEY=aaaaaaaaaaaaaaaaa\nSECRET_KEY=generate__one__with__openssl__rand__DASH_hex__32\nVITE_GOATCOUNTER_URL=" > misc/parkour.env

deploy-caddy: ensure-media-dir
	@docker compose -f misc/caddy.yml --project-name=parkour2 up -d

deploy-nginx: ensure-media-dir  ## (Re)create nginx; creates misc/active/backend.conf (blue/green upstream) if missing
	@test -e ./misc/key.pem && test -e ./misc/cert.pem || \
		{ echo "ERROR: TLS certificates not found!"; exit 1; }
	@misc/bg-deploy.sh ensure-conf
	@docker compose -f misc/nginx.yml --project-name=parkour2 up -d

bg-init: deploy-nginx  ## One-time: make nginx read its backend from misc/active/ (recreates nginx, seconds of downtime)
	@misc/bg-deploy.sh status

bg-deploy:  ## Zero-downtime backend release. ARGS="[VERSION] [--yes] [--compatible] [--breaking]"
	@misc/bg-deploy.sh deploy $(ARGS)

bg-rollback:  ## Flip back to the previous (stopped) backend color
	@misc/bg-deploy.sh rollback

bg-status:  ## Show the live backend color, containers and what nginx serves
	@misc/bg-deploy.sh status

manage:  ## Run manage.py in the live backend (blue/green hosts; for cron). CMD="clearsessions"
	@test -n "$(CMD)" || { echo 'usage: make manage CMD="clearsessions"'; exit 1; }
	@docker exec $$(misc/bg-deploy.sh active) python manage.py $(CMD)

convert-backup:  ## Convert xxxly.0's pgdb to ./misc/*.sqldump (updating symlink too)
	@docker compose -f misc/convert-backup.yml --project-name=parkour2 up -d && sleep 1m && \
		echo "Warning: If this fails, most probably pg was still starting... retry manually!" && \
		docker exec parkour2-convert-backup sh -c \
			"pg_dump -Fc postgres -U postgres -f tmp_parkour_dump" && \
		docker cp parkour2-convert-backup:/tmp_parkour_dump misc/db_$(stamp).sqldump
		docker compose -f misc/convert-backup.yml down
	@ln -sf db_$(stamp).sqldump misc/latest.sqldump

## Deprecated: media now lives on a host bind mount (./media), nothing to load.
## Kept commented out for reference; remove once nobody expects this target.
# load-media:
# 	@[[ -d media_dump ]] && \
# 		find $$PWD/media_dump/ -maxdepth 1 -mindepth 1 -type d | \
# 			xargs -I {} docker cp {} parkour2-django:/usr/src/app/media/ && \
# 		echo "Info: Loaded media file(s)." || \
# 		echo 'ERROR: Folder media_dump not found!'

# django_migrations is pre-seeded by migrate, so its COPY is skipped (duplicate key) and the
# restored sequence can lag max(id); resync it or the next migrate collides on insert.
# Kept outside the sh -c string: a '#' inside would comment out the rest of the joined line.
load-postgres:  ## Restore instant snapshot (sqldump) on a migrated instance
	@[[ -f misc/latest.sqldump ]] || { echo 'ERROR: misc/latest.sqldump not found'; exit 1; }
	@docker cp "$$(readlink -f misc/latest.sqldump)" parkour2-postgres:/tmp_parkour-postgres.dump
	@docker exec parkour2-postgres sh -c "\
		pg_restore --data-only --disable-triggers \
			--dbname=postgres --username=postgres /tmp_parkour-postgres.dump \
			1>/tmp/pg_log_out.txt 2>/tmp/pg_log_err.txt; \
		noise=\$$(grep '^pg_restore: error:' /tmp/pg_log_err.txt | grep -c 'duplicate key value violates'); \
		grep '^pg_restore: error:' /tmp/pg_log_err.txt | grep -v 'duplicate key value violates' > /tmp/pg_log_real.txt; \
		psql -q -U postgres -d postgres -c \"SELECT setval(pg_get_serial_sequence('django_migrations','id'), (SELECT max(id) FROM django_migrations))\" >/dev/null; \
		echo \"Info: pg_restore finished; \$$noise expected duplicate-key error(s) on pre-seeded tables ignored.\"; \
		if [ -s /tmp/pg_log_real.txt ]; then echo 'ERROR: pg_restore failed, tables are INCOMPLETE:'; cat /tmp/pg_log_real.txt; exit 1; fi"
	@$(MAKE) clean

load-postgres-plain:
	@test -e ./this.sql && \
		docker cp ./this.sql parkour2-postgres:/tmp_parkour-postgres.dump && \
		docker exec parkour2-postgres sh -c \
			"psql -d postgres -U postgres < tmp_parkour-postgres.dump > /dev/null" || \
		echo "ERROR: ./this.sql not found, do something in the lines of... cd /parkour/data/docker/postgres_dumps/; ln -s this.sql 2022-Aug-04.sql"

get-schema:  ## Get schema of running instance (for prompting LLMs)
	@cat misc/get_schema.sql | \
		docker exec -i parkour2-postgres sh -c 'psql -d postgres -U postgres'

pg-analyze:
	@docker exec -it parkour2-postgres psql -d postgres -U postgres -c 'ANALYZE VERBOSE'  > pg-analyze.txt.ignore

db: schema load-postgres  ## Alias to: apply-migrations && load-postgres

load-fixtures: apply-migrations
	@docker compose exec parkour2-django python manage.py load_initial_data

drop-db:  ## Drop all tables (public schema) from the running database
	@docker compose exec parkour2-postgres sh -c \
		'psql -q -U "$$POSTGRES_USER" -d "$$POSTGRES_DB" \
		-c "DROP SCHEMA public CASCADE; CREATE SCHEMA public;"'

reset-fixtures: drop-db load-fixtures  ## Drop DB then reload fixtures (for reusing running containers)

load-backup: load-postgres  ## Restore instant snapshot (postgres only; media lives on the ./media bind mount)

## Deprecated: media now lives on a host bind mount (./media), nothing to extract.
## Kept commented out for reference; remove once nobody expects this target.
# save-media:
# 	@rm -rf media_dump && docker cp parkour2-django:/usr/src/app/media/ . && mv media media_dump

save-postgres:  ## Create instant snapshot (latest.sqldump) of running database instance
	@docker exec parkour2-postgres pg_dump -Fc postgres -U postgres -f tmp_parkour_dump && \
		docker cp parkour2-postgres:/tmp_parkour_dump misc/db_$(stamp).sqldump
	@ln -sf db_$(stamp).sqldump misc/latest.sqldump

import-media:  ## Mirror production media onto this host's ./media directory
	@rsync -raul -vhP -e "ssh -i ~/.ssh/parkour2" root@parkour:/root/pk2media/ media/

import-pgdb:
	@ssh -i ~/.ssh/parkour2 root@parkour -t "make --directory ~/parkour2 save-postgres"
	@rsync -raul -vhP -e "ssh -i ~/.ssh/parkour2" \
		--include='migras*.tar.gz' --include='*.sqldump' --exclude='*' \
		root@parkour:~/parkour2/misc/ misc/

# git-release:
# 	@echo '# Release'
# 	@echo gh pr create --fill -B main
# 	@echo git checkout main
# 	@echo git pull
# 	@echo git tag -a "0.4.0" -m "Small bug fixes, overall performance improvement and better stability."
# 	@echo git push --tags
# 	@echo git checkout develop
# 	@echo gh release create --generate-notes

deploy-rsnapshot: ensure-media-dir
	@docker compose -f misc/rsnapshot.yml --project-name=parkour2 up -d && \
		sleep 1m && \
		docker exec parkour2-rsnapshot rsnapshot halfy

# --buffer --reverse --timing
djtest:  ## Run Backend tests (reuse running container when available)
	@if docker ps --filter status=running --format '{{.Names}}' | grep -q '^parkour2-django$$'; then \
		echo "Info: Reusing running parkour2-django container for tests."; \
		docker compose exec -e DJANGO_SETTINGS_MODULE=config.settings.testing parkour2-django python manage.py test --parallel --failfast; \
	else \
		echo "Info: parkour2-django is not running, redeploying test stack first."; \
		$(MAKE) down set-testing deploy-webapp clean; \
		docker compose exec parkour2-django python manage.py test --parallel --failfast; \
	fi

set-testing:
	@sed -i -e 's#\(target:\) pk2_.*#\1 pk2_testing#' docker-compose.yml

set-playwright: hardreset-caddyfile-prod
	@sed -i -e 's#\(target:\) pk2_.*#\1 pk2_playwright#' docker-compose.yml
	@sed -i -e 's#\(^CMD \["npm", "run", "start-\).*\]#\1prod"\]#' frontend.Dockerfile
	@test -e ./misc/parkour.env.ignore && cp ./misc/parkour.env.ignore ./misc/parkour.env || :
	@test -e ./misc/parkour.env && grep -qE '^INSTANCE_VERSION=.+' ./misc/parkour.env || { \
		ver=$$(date +%y.%m.%d); \
		sed -i '/^INSTANCE_VERSION=/d' ./misc/parkour.env 2>/dev/null; \
		echo "INSTANCE_VERSION=$$ver" >> ./misc/parkour.env; \
	}

# pytest: down set-testing deploy-webapp
# 	@docker compose exec parkour2-django pytest -n auto

playwright:  ## Run Frontend tests (reuse running container when available)
	@if docker ps --filter status=running --format '{{.Names}}' | grep -q '^parkour2-django$$'; then \
		if docker compose exec parkour2-django sh -lc 'command -v pytest > /dev/null && pytest --help | grep -q -- --browser && find /root/.cache/ms-playwright -path "*/firefox/firefox" -type f 2>/dev/null | grep -q .'; then \
			echo "Info: Reusing running parkour2-django container for Playwright tests."; \
			$(MAKE) reset-fixtures e2e; \
		else \
			echo "Info: Testing runtime not ready in running container, installing testing requirements."; \
			if docker compose exec parkour2-django sh -lc 'PY_VERSION=$$(python -c "import sys; print(f\"{sys.version_info.major}.{sys.version_info.minor}\")"); uv pip install -r requirements/$${PY_VERSION}/testing.txt && playwright install --with-deps firefox' \
				&& docker compose exec parkour2-django sh -lc 'command -v pytest > /dev/null && pytest --help | grep -q -- --browser && find /root/.cache/ms-playwright -path "*/firefox/firefox" -type f 2>/dev/null | grep -q .'; then \
				echo "Info: Testing dependencies installed, running Playwright tests."; \
				$(MAKE) reset-fixtures e2e; \
			else \
				echo "Info: Could not prepare running container for Playwright tests, redeploying stack first."; \
				$(MAKE) down set-playwright deploy-webapp deploy-caddy collect-static load-fixtures; \
				$(MAKE) e2e; \
			fi; \
		fi; \
	else \
		echo "Info: parkour2-django is not running, redeploying Playwright stack first."; \
		$(MAKE) down set-playwright deploy-webapp deploy-caddy collect-static load-fixtures; \
		$(MAKE) e2e; \
	fi

playwright-migras: down set-playwright deploy-webapp deploy-caddy collect-static load-fixtures-migras e2e

wait-for-app:  ## Poll the app until Caddy serves it, so e2e doesn't race npm install/vite build/serve startup
	@for i in $$(seq 1 60); do \
		curl -sf -o /dev/null http://localhost:9980/vue/libraries_and_samples && exit 0; \
		sleep 2; \
	done; \
	echo "ERROR: app did not become ready on :9980 within 120s"; exit 1

e2e: wait-for-app
	@docker compose exec parkour2-django pytest -n $(NcpuFraction) -c playwright.ini

create-admin:
	@docker compose exec parkour2-django sh -c \
		"DJANGO_SUPERUSER_PASSWORD=testing.password DJANGO_SUPERUSER_EMAIL=test.user@test.com \
			python manage.py createsuperuser --no-input"

coverage-xml:  ## Run coverage (xml report), reuse running container when available
	@if docker ps --filter status=running --format '{{.Names}}' | grep -q '^parkour2-django$$'; then \
		echo "Info: Reusing running parkour2-django container for coverage."; \
	else \
		echo "Info: parkour2-django is not running, redeploying test stack first."; \
		$(MAKE) down set-testing deploy-webapp; \
	fi
	@docker compose exec parkour2-django pytest -n auto --cov=./ --cov-config=.coveragerc --cov-report=xml

coverage-html:  ## Run coverage (html report), reuse running container when available
	@if docker ps --filter status=running --format '{{.Names}}' | grep -q '^parkour2-django$$'; then \
		echo "Info: Reusing running parkour2-django container for coverage."; \
	else \
		echo "Info: parkour2-django is not running, redeploying test stack first."; \
		$(MAKE) down set-testing deploy-webapp; \
	fi
	@docker compose exec parkour2-django coverage erase
	@docker compose exec parkour2-django coverage run -m pytest -n auto --cov=./ --cov-config=.coveragerc --cov-report=html

test: playwright lint-migras check-migras check-templates coverage-html  ## Run all tests, on every level

shell:
	@docker exec -it parkour2-django python manage.py shell_plus --ipython

reload-code:  ## Gracefully ship small code updates into production Backend
	@docker compose exec -it parkour2-django kill -1 1

reload-ux:  ## Gracefully ship small code updates into production Frontend
	@if docker ps --filter status=running --format '{{.Names}}' | grep -q '^parkour2-vite$$'; then \
		docker compose exec parkour2-vite sh -lc "npm run build"; \
	else \
		echo "Info: parkour2-vite was not running, restarting container instead."; \
		docker compose restart parkour2-vite; \
	fi

## This should be a cronjob on your host VM/ production deployment machine.
clearsessions:
	@docker exec -it parkour2-django python manage.py clearsessions

dbshell:  ## Open PostgreSQL shell
	@docker exec -it parkour2-postgres psql -U postgres -p 5432

reload-nginx:  ## Reload nginx; warns if its cert.pem is stale (replaced file instead of overwritten in place)
	@[ "$$(sha256sum < ./misc/cert.pem)" = "$$(docker exec parkour2-nginx cat /etc/ssl/cert.pem | sha256sum)" ] || \
		{ echo "WARNING: nginx container sees a different cert.pem than ./misc/cert.pem (bind mount follows the old inode)." >&2; \
		  echo "         A reload will NOT pick it up. Overwrite in place instead: cat new.pem > ./misc/cert.pem" >&2; \
		  echo "         (never mv/cp/scp over it), or recreate the container with 'make prod'." >&2; }
	@docker exec parkour2-nginx nginx -s reload

models:
	@docker exec parkour2-django sh -c "apt update && \
		apt install -y pdfposter graphviz libgraphviz-dev pkg-config && \
		uv pip install --system pydot && \
		python manage.py graph_models -n --pydot -g -a -o /tmp_parkour.dot && \
		sed -i -e 's/\(fontsize\)=[0-9]\+/\1=20/' /tmp_parkour.dot && \
		dot -T pdf -o /tmp_parkour.pdf /tmp_parkour.dot"
	@docker exec parkour2-django sh -c \
		"pdfposter -mA3 -pA1 /tmp_parkour.pdf /tmp_models.A3.pdf && \
		pdfposter -mA4 -pA1 /tmp_parkour.pdf /tmp_models.A4.pdf && \
		pdfposter -mA4 /tmp_parkour.pdf /tmp_models.pdf"
	@docker cp parkour2-django:/tmp_models.A3.pdf models_poster_using_A3.pdf
	@docker cp parkour2-django:/tmp_models.A4.pdf models_poster_using_A4.pdf
	@docker cp parkour2-django:/tmp_models.pdf models_A4_preview.pdf

show-urls:
	@docker exec parkour2-django python manage.py show_urls

maintenance: compile ncu
	@uv tool upgrade pre-commit
	@pre-commit autoupdate

compile:
	@PY_VERSIONS=$$(awk '/python-version:/ { \
		match($$0, /\[(.*)\]/, a); \
		split(a[1], versions, ","); \
		for (i in versions) { \
			gsub(/^[ '\'']+|[ '\'']+$$/, "", versions[i]); \
			print versions[i]; \
		} \
	}' .github/workflows/django.yml); \
	for version in $$PY_VERSIONS; do \
		this=backend/requirements/$$version; \
		mkdir -p $$this; \
		uv pip compile --upgrade --quiet --no-progress --universal --python-version $$version \
			backend/requirements/base.in -o $$this/base.txt; \
		uv pip compile --upgrade --quiet --no-progress --universal --python-version $$version \
			backend/requirements/dev.in -c $$this/base.txt -o $$this/dev.txt; \
		uv pip compile --upgrade --quiet --no-progress --universal --python-version $$version \
			backend/requirements/testing.in -c $$this/dev.txt -o $$this/testing.txt; \
		uv pip compile --upgrade --quiet --no-progress --universal --python-version $$version \
			backend/requirements/demo.in -c $$this/base.txt -o $$this/demo.txt; \
	done

ncu:
	# TODO: upgrade ncu first?
	@cd frontend && ncu \!ag-grid-* -u

get-pin:
	@docker compose logs parkour2-django | grep PIN | cut -d':' -f2 | uniq

env-setup-dev:
	@echo "First, install uv: https://docs.astral.sh/uv/getting-started/installation/"
	@echo "$ uv python install 3.12"
	@echo "$ echo ruff black djlint | xargs -n1 uv tool install --python 3.12"
	@echo "$ uv tool install --python 3.12 pre-commit --with pre-commit-uv"
	## We're skipping this for now, since it's covered by the CI anyway.
	#@echo "Second, install npm: https://docs.npmjs.com/downloading-and-installing-node-js-and-npm"
	#@echo "$ npm install -g npm-check-updates"

open-pr:
	@git pull && git push && git pull origin develop
	@gh pr create --title "quick upgrade" --fill -B develop
	@echo "Info: Pull Request OPENED"

# merge-pr:
# 	@CURRENT_BRANCH=$$(git rev-parse --abbrev-ref HEAD) \
# 	&& git pull origin main \
# 	&& git checkout main \
# 	&& git merge $$CURRENT_BRANCH \
# 	&& git push -u origin main \
# 	&& echo "-- Pull Request MERGED" \
# 	&& git checkout $$CURRENT_BRANCH

# check later: https://docs.djangoproject.com/en/3.2/ref/django-admin/#fixtures-compression
save-db-json:
	@docker exec parkour2-django sh -c 'python manage.py dumpdata --exclude contenttypes --exclude auth.permission --exclude sessions | tail -1 > /tmp/postgres_dump' && \
		docker cp parkour2-django:/tmp/postgres_dump misc/db_$(stamp)-dump.json
	@ln -sf db_$(stamp)-dump.json misc/demo-dump.json

load-db-json:
	@docker cp misc/demo-dump.json parkour2-django:/tmp/postgres_dump.json && \
		docker exec parkour2-django python manage.py loaddata /tmp/postgres_dump.json

reload-json-dev: down prep4json dev migrasync load-db-json restore-prep4json

reload-json-ez: down prep4json dev-easy migrasync load-db-json restore-prep4json

prep4json:
	@rm -f backend/library_preparation/apps.py
	@rm -f backend/library_preparation/signals.py
	@rm -f backend/pooling/apps.py
	@rm -f backend/pooling/signals.py

restore-prep4json:
	@git restore -W backend/library_preparation/apps.py
	@git restore -W backend/library_preparation/signals.py
	@git restore -W backend/pooling/apps.py
	@git restore -W backend/pooling/signals.py

# reload-json-prod: down prep4json dev migrasync load-db-json restore-prep4json-prod

# restore-prep4json-prod:
# 	@scp -i ~/.ssh/parkour2 ~/parkour2/backend/library_preparation/apps.py ${VM_PROD}:~/parkour2/backend/library_preparation/
# 	@scp -i ~/.ssh/parkour2 ~/parkour2/backend/library_preparation/signals.py ${VM_PROD}:~/parkour2/backend/library_preparation/
# 	@scp -i ~/.ssh/parkour2 ~/parkour2/backend/pooling/apps.py ${VM_PROD}:~/parkour2/backend/pooling/
# 	@scp -i ~/.ssh/parkour2 ~/parkour2/backend/pooling/signals.py ${VM_PROD}:~/parkour2/backend/pooling/

rm-migras:
	@rm -rf backend/**/migrations/*

tar-old-migras:
	@find ./backend/*/ -path '**/migrations' \
			-exec tar czf ./misc/migras_$(stamp).tar.gz {} \+ && \
		ln -sf migras_$(stamp).tar.gz misc/migras.tar.gz

# Releases older than the frozen-SQL migrations ship files that import common.sql, which
# follows the live schema, not the one of that release. The loop swaps those files for their
# HEAD version, which carries the SQL inline and gives the same result.
put-old-migras:
	@if ! git diff --quiet HEAD -- 'backend/*/migrations/*' || [ -n "$$(git ls-files --others --exclude-standard -- 'backend/*/migrations/*')" ]; then \
		echo "put-old-migras: uncommitted changes under backend/*/migrations would be lost (the old files replace them)."; \
		echo "Commit them first. To discard a half-finished replay: git checkout -- backend/*/migrations && git clean -fdq backend/*/migrations"; \
		exit 1; \
	fi
	@[[ -f misc/migras.tar.gz ]] && \
		$(MAKE) rm-migras && \
		tar xzf misc/migras.tar.gz || \
		{ echo -n 'Symlink seems to be broken, '; ls -L misc/migras.tar.gz; exit 1; }
	@for f in $$(grep -lE '^from common\.sql import' backend/*/migrations/*.py 2>/dev/null); do \
		git checkout -- "$$f" 2>/dev/null && echo "put-old-migras: $$f imports common.sql, using its frozen version from HEAD" || \
		{ echo "put-old-migras: $$f imports common.sql and HEAD has no frozen version of it"; exit 1; }; \
	done

dev-migras: dev db-migras
dev-ez: dev-easy load-fixtures-migras

db-migras: put-old-migras db put-new-migras  ## Useful after 'git checkout <tag> && tar-old-migras && git switch -'

put-new-migras:
	@git checkout -- backend/**/migrations/
	@$(MAKE) migrate

load-fixtures-migras: put-old-migras apply-migrations
	@docker compose exec parkour2-django python manage.py load_initial_data
	@$(MAKE) put-new-migras

update-fixtures: dev-easy load-fixtures-migras  ## Redeploy (local) with fixtures, migrate fields, save data to json.
	@docker compose exec parkour2-django python manage.py save_initial_data

enable-ollama:
	@docker run -d -v ./misc/ollama:/root/.ollama -p 11434:11434 --name ollama ollama/ollama
	@echo "Work In Progress: this feature was not finalized, open an issue (or PR :D) if you need it."

enable-explorer:
	@docker exec parkour2-django python manage.py create_readonly_pg
	@sed -i -e \
		's%# \(path("explorer/", include("explorer.urls")),\)%\1%' \
		backend/config/urls.py
	@sed -i -e \
		's%# \("explorer",\)%\1%' \
		backend/config/settings/dev.py
	@$(MAKE) schema collect-static
	@docker exec parkour2-django python manage.py create_sample_queries

disable-ollama:
	@docker container stop ollama
	@docker container prune -f

disable-explorer:
	@sed -i -e \
		's%^\(\s*\)\(path("explorer/", include("explorer.urls")),\)%\1# \2%' \
		backend/config/urls.py
	@sed -i -e \
		's%^\(\s*\)\("explorer",\)%\1# \2%' \
		backend/config/settings/dev.py

# aider:
# 	@export OPENROUTER_API_KEY=$$(grep OPENROUTER_API_KEY misc/parkour.env.ignore | cut -d'=' -f2)
# 	@cd backend/ && aider --subtree-only --model openrouter/google/gemma-2-9b-it:free

deploy2dev:
	@git diff > test.patch && scp test.patch root@parkour-dev:~
	@ssh root@parkour-dev "cd parkour2 && \
		/root/anaconda/bin/git restore . && \
		/root/anaconda/bin/git apply ~/test.patch"

# Remember: (docker compose run == docker exec) != docker run
