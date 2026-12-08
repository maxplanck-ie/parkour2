#!/usr/bin/env bash
# Nightly refresh of a STAGING host that runs blue/green: current code + a fresh copy of the
# production database, then a normal blue/green deploy (so the release's migrations run against
# production-shaped data every night). Never use on production: it overwrites the database.
#
# Cron example (pk2test), log kept in ~/bg-nightly.log:
#   0 5 * * * BRANCH=develop /root/parkour2/misc/bg-nightly.sh
# While blue/green is not merged into develop, track the feature branch and merge develop on top:
#   0 5 * * * BRANCH=feat/blue-green-deploy MERGE_REF=origin/develop /root/parkour2/misc/bg-nightly.sh
#
# env: BRANCH (default develop), MERGE_REF (optional ref merged into BRANCH, aborted on conflict),
#      BG_FLAGS (default --compatible: nobody confirms at 05:00 and staging has no real users),
#      LOG (default ~/bg-nightly.log).
set -Eeuo pipefail

main() {
	cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/.."
	local branch=${BRANCH:-develop} log=${LOG:-$HOME/bg-nightly.log} dump tmp
	read -ra flags <<<"${BG_FLAGS---compatible}"

	exec 9>/tmp/bg-nightly.lock
	flock -n 9 || { echo "another bg-nightly is running"; return 0; }
	touch "$log"
	tmp=$(mktemp) && tail -n 3000 "$log" >"$tmp" && cat "$tmp" >"$log" && rm -f "$tmp"
	exec >>"$log" 2>&1
	echo "=== $(date -Is) bg-nightly start (branch $branch${MERGE_REF:+ + $MERGE_REF})"
	trap 'echo "=== $(date -Is) bg-nightly FAILED at line $LINENO; the live color keeps serving"' ERR

	# 1. code. `checkout -B` discards the host-local branch each night, so merges do not pile up.
	if ! git diff --quiet || ! git diff --cached --quiet; then echo "tracked files have local changes; refusing"; return 1; fi
	git fetch --quiet origin
	git checkout --quiet -B "$branch" "origin/$branch"
	if [[ -n ${MERGE_REF:-} ]]; then
		git -c user.name=bg-nightly -c user.email=bg-nightly@localhost merge --no-edit "$MERGE_REF" \
			|| { git merge --abort; echo "merge of $MERGE_REF conflicts; nothing deployed"; return 1; }
	fi
	git log --oneline -1

	# 2. production dump (dumped on production, copied here), refused unless it is fresh
	make --no-print-directory import-pgdb
	dump=$(readlink -f misc/latest.sqldump)
	[[ -n $(find "$dump" -mmin -60) ]] || { echo "$dump is older than 60 min: import-pgdb did not bring a fresh dump"; return 1; }

	# 3. load it: all-or-nothing (one transaction), so a failure leaves the old data untouched.
	#    It carries the schema and django_migrations of production, so the deploy below applies
	#    exactly the migrations of the new release.
	#    The public schema is dropped and rebuilt instead of using `pg_restore --clean`: after a
	#    deploy the database is ahead of the dump (new foreign keys), and --clean fails as soon as one
	#    of them depends on an object it drops (seen with secondary_organism). The SQL is written to
	#    a file first, so a failing pg_restore aborts before psql runs anything. This host's own
	#    logins (django_session rows) are kept across the rebuild.
	docker cp "$dump" parkour2-postgres:/tmp/nightly.dump
	docker exec parkour2-postgres sh -ec "
		pg_restore -l /tmp/nightly.dump | grep -v 'TABLE DATA public django_session' > /tmp/nightly.list
		{
			echo 'CREATE TEMP TABLE pk2_keep_sessions AS TABLE public.django_session;'
			echo 'DROP SCHEMA public CASCADE; CREATE SCHEMA public;'
			pg_restore --no-owner -L /tmp/nightly.list -f - /tmp/nightly.dump
			echo 'INSERT INTO public.django_session SELECT * FROM pg_temp.pk2_keep_sessions;'
		} > /tmp/nightly.sql
		psql -q -1 -v ON_ERROR_STOP=1 -U postgres -d postgres -f /tmp/nightly.sql"
	docker exec parkour2-postgres rm -f /tmp/nightly.dump /tmp/nightly.list /tmp/nightly.sql

	# 4. new release next to the live color, migrate, flip
	misc/bg-deploy.sh deploy --yes "${flags[@]}"
	echo "=== $(date -Is) bg-nightly done"
}

main "$@"; exit
