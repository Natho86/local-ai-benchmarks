#!/usr/bin/env bash
# Run the trusted ParcelCounter reference on an internal, disposable Compose network.
set -euo pipefail
repo=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
fixture=$(mktemp -d)
cleanup() {
  docker compose down --volumes --remove-orphans --rmi local >/dev/null 2>&1 || true
  rm -rf -- "$fixture"
}
cp -a "$repo/private-evaluators/07/reference/." "$fixture/"
cd "$fixture"
export COMPOSE_PROJECT_NAME="ai-bench-reference-${fixture##*.}"
COMPOSE_PROJECT_NAME=${COMPOSE_PROJECT_NAME,,}
export COMPOSE_FILE="$fixture/compose.yaml:$fixture/smoke.yaml"
trap cleanup EXIT
cat > smoke.yaml <<'YAML'
services:
  web:
    ports: !reset []
networks:
  default:
    internal: true
YAML
mkdir secrets
umask 077
python3 -c "import secrets; print(secrets.token_hex(24))" > secrets/postgres_password
chmod 0444 secrets/postgres_password
docker compose up -d --build --wait --wait-timeout 120
probe() {
  docker compose run --no-deps --rm --entrypoint python web -c \
    "import json; from urllib.request import urlopen; print(json.load(urlopen('http://web:8000/',timeout=5))['visits'])"
}
[[ $(probe) == 1 ]]
bash backup.sh smoke.dump
docker compose exec -T postgres psql -U parcels -d parcels -v ON_ERROR_STOP=1 -c 'DROP TABLE visits'
bash restore.sh smoke.dump
docker compose restart postgres
docker compose up -d --wait --wait-timeout 120
[[ $(probe) == 2 ]]
printf '%s\n' 'ParcelCounter health, persistence, backup and restore passed'
