#!/usr/bin/env bash
set -euo pipefail
[[ $# -eq 1 && -s $1 ]] || { echo 'Usage: restore.sh BACKUP' >&2; exit 2; }
docker compose exec -T postgres pg_restore -U parcels -d parcels --single-transaction --exit-on-error < "$1"
