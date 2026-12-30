#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

new=$1 before=${2:-}
export PULLI_HOME COMPOSE_FILE=compose.yaml:compose.recorded.yaml
PULLI_HOME=$(mktemp -d)
mkdir "$PULLI_HOME/staging"
echo "PULLI_PORT=3100" >"$PULLI_HOME/staging/settings.env"
pulli=http://127.0.0.1:3100/api

closes() {
  local run
  run=$(curl --fail --silent --show-error --header 'content-type: application/json' \
    --data '{"request": "A private bucket for press photos, encrypted with AES256"}' "$pulli/runs" | jq --raw-output .id)
  for _ in $(seq 90); do
    if curl --fail --silent "$pulli/runs?words=$run&found=closed" | jq --exit-status '.runs | length == 1' >/dev/null; then
      runs+=("$run")
      return
    fi
    sleep 2
  done
  echo "The run $run did not close" >&2
  return 1
}
opens() {
  for run in "${runs[@]}"; do
    curl --fail --silent "$pulli/runs/$run/log" | jq --exit-status '.[-1].payload.type == "run.finished"' >/dev/null
  done
  echo "All ${#runs[@]} runs so far open"
}

runs=()
if [[ -n $before ]]; then
  scripts/deploy.sh staging "$before"
  closes && opens
fi
scripts/deploy.sh staging "$new"
closes && opens
if [[ -n $before ]]; then
  scripts/rollback.sh staging
  closes && opens
  scripts/deploy.sh staging "$new"
  closes && opens
fi
docker compose --file "$PULLI_HOME/staging/now" down --volumes
