#!/usr/bin/env bash
set -u
log() { printf '%(%Y-%m-%dT%H:%M:%S%z)T %s\n' -1 "$*"; }
fail() { log "$*" >&2; exit 2; }
opts=(-a)
dry=0
while (( $# )); do
  case "$1" in
    --dry-run) opts+=(--dry-run); dry=1 ;;
    --verbose) opts+=(--verbose) ;;
    --exclude) (( $# > 1 )) || fail 'Missing exclusion'; opts+=("--exclude=$2"); shift ;;
    --) shift; break ;;
    -*) fail "Unknown argument: $1" ;;
    *) break ;;
  esac
  shift
done
(( $# == 2 )) || fail 'Expected source and destination'
[[ -d $1 ]] || fail 'Source must be a directory'
src=$(realpath -m -- "$1") || fail 'Invalid source'
dst=$(realpath -m -- "$2") || fail 'Invalid destination'
[[ $src != / && $dst != "$src" && $dst != "$src/"* ]] || fail 'Recursive destination'
[[ ! -e $dst || -d $dst ]] || fail 'Destination must be a directory'
if (( ! dry )); then
  mkdir -p -- "$(dirname -- "$dst")" || exit
  exec 9>"$dst.ai-bench.lock" || exit
  if ! flock -n 9; then log 'Backup already running' >&2; exit 3; fi
fi
log 'Backup started'
if rsync "${opts[@]}" -- "$src/" "$dst/"; then
  log 'Backup completed'
else
  status=$?
  log "Backup failed ($status)" >&2
  exit "$status"
fi
