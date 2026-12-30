#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ ${1:-} != *.dump ]]; then
  echo "scripts/restore.sh <name>.dump puts a backup in the place of the database. These are here:"
  docker compose run --rm --no-deps --quiet-pull backup backup list
  exit 2
fi
began=$SECONDS
docker compose stop web api worker backup
docker compose run --rm --no-deps backup backup restore "$1"
docker compose up --detach --wait web api worker backup
echo "Pulli runs again after $((SECONDS - began)) seconds. When everything is there, remove the old copy:"
echo "docker compose exec db psql -U pulli -d postgres -l"
