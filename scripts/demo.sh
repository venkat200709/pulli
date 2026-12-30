#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077

if [[ ${1:-} != https://* ]]; then
  echo "scripts/demo.sh https://<address> starts a public demo on this server, or brings it to the version in this folder"
  exit 2
fi
home="${PULLI_HOME:-$HOME/.pulli}/demo"
settings="$home/settings.env"
mkdir -p "$home"
if [[ ! -s $settings ]]; then
  read -rsp "Key of the model host. It stays on this server: " key
  echo
  { cat infra/demo/settings.env && printf 'PULLI_PUBLIC_URL=%s\nPULLI_OPENAI_KEY=%s\n' "$1" "$key"; } >"$settings"
fi
: >"$home/images.env"
[[ -n "${PULLI_BUILT:-}" ]] || docker compose build
COMPOSE_FILE="${COMPOSE_FILE:-compose.yaml}:compose.demo.yaml" scripts/deploy.sh demo "$home/images.env"
