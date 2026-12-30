#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

place=${1:-production}
home="${PULLI_HOME:-$HOME/.pulli}/$place"
to=${2:-$home/before}
if [[ ! -e $to ]]; then
  echo "There is no version of $place to go back to"
  exit 2
fi
began=$SECONDS
docker compose --file "$to" up --detach --no-build --no-deps --wait runner api worker web
scripts/works.sh "$to"
if [[ $to == "$home/before" ]]; then
  mv "$home/now" "$home/undone" && mv "$home/before" "$home/now"
fi
echo "$place runs the version from before after $((SECONDS - began)) seconds. The database stays as it is"
