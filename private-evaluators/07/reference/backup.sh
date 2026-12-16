#!/usr/bin/env bash
set -euo pipefail
[[ $# -eq 1 ]] || { echo 'Usage: backup.sh OUTPUT' >&2; exit 2; }
umask 077
tmp=$(mktemp -- "$1.XXXXXX")
trap 'rm -f -- "$tmp"' EXIT
docker compose exec -T postgres pg_dump -U parcels -d parcels -Fc > "$tmp"
mv -- "$tmp" "$1"
