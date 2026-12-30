#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077

if [[ $# -ne 2 || ! -f $2 ]]; then
  echo "scripts/deploy.sh <place> <images.env> starts these images in preview, staging or production"
  exit 2
fi
place=$1
images=$(realpath "$2")
home="${PULLI_HOME:-$HOME/.pulli}/$place"
mkdir -p "$home"
touch "$home/settings.env"
export PULLI_SETTINGS="$home/settings.env"
next="$home/$(date -u +%Y%m%d-%H%M%S).yaml"
began=$SECONDS

IFS=: read -ra files <<<"${COMPOSE_FILE:-compose.yaml}"
docker compose --project-name "pulli-$place" "${files[@]/#/--file=}" \
  --env-file "$home/settings.env" --env-file "$images" config --output "$next"
sed -i '/^    profiles:$/,/^      - [a-z]*$/d' "$next"
run() { docker compose --file "$next" "$@"; }

run pull --policy missing --quiet
if run ps --services --status running | grep -qx db; then
  run run --rm --no-deps backup backup now
fi
if run up --detach --no-build --remove-orphans && run up --detach --no-build --wait --no-deps web api worker &&
  scripts/works.sh "$next"; then
  [[ ! -L $home/now ]] || mv "$home/now" "$home/before"
  ln -s "$(basename "$next")" "$home/now"
  echo "$place runs $(basename "$images") after $((SECONDS - began)) seconds"
else
  echo "The new version does not work"
  run logs --no-color --tail 50 migrate api worker web
  [[ ! -L $home/now ]] || scripts/rollback.sh "$place" "$home/now"
  exit 1
fi
