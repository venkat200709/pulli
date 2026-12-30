#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

bake=(--allow "fs.read=/")
if [[ -n "${HTTPS_PROXY:-}" ]]; then
  bake+=(--allow network.host --set "*.network=host" --set "*.args.HTTPS_PROXY=$HTTPS_PROXY")
fi
if [[ -n "${SSL_CERT_FILE:-}" ]]; then
  bake+=(--set "*.secrets=id=ca,src=$SSL_CERT_FILE")
fi

if [[ $# -eq 0 ]]; then
  set -- sandbox emulator api runner web backup
fi
docker buildx bake --file compose.yaml "${bake[@]}" --load "$@"
