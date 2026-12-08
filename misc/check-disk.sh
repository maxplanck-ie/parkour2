#!/usr/bin/env bash
## Refuse to start a build/deploy when the disk holding Docker is nearly full.
##
##   check-disk.sh [MIN_FREE_GB]     # default: $PK2_MIN_FREE_GB, else 15
##
## Why: with Docker's `vfs` storage driver (CentOS 7 hosts such as parkour-dev) every image layer
## and every container filesystem is a full copy, so one rebuild needs ~20 GB. Running out of space
## half-way is the worst case: `make dev`/`make prod` have already removed the database volume by
## the time the build starts, and `bg-deploy` leaves a half-built color behind.
## Skipped in CI (throw-away runners). Exit 0 = enough space, 1 = not enough, 2 = bad usage.
set -euo pipefail

min=${1:-${PK2_MIN_FREE_GB:-15}}
[[ $min =~ ^[0-9]+$ ]] || { echo "[disk] ERROR: minimum '$min' is not a whole number of GB" >&2; exit 2; }
[[ -z ${CI:-} ]] || exit 0

root=$(docker info -f '{{.DockerRootDir}}' 2>/dev/null || true)
[[ -n $root && -d $root ]] || root=/var/lib/docker
[[ -d $root ]] || root=.   # rootless or remote docker: the checkout's disk is the best guess

free_kb=$(df -Pk "$root" | awk 'NR==2 {print $4}')
free_gb=$((free_kb / 1024 / 1024))
if ((free_gb < min)); then
	echo "[disk] ERROR: only ${free_gb} GB free on $root; a build needs at least ${min} GB." >&2
	echo "[disk] Free space first, e.g.: docker image prune -f; docker builder prune -f; make sweep" >&2
	echo "[disk] To override once: PK2_MIN_FREE_GB=<n> make ..." >&2
	exit 1
fi
echo "[disk] ok: ${free_gb} GB free on $root (need ${min} GB)"
