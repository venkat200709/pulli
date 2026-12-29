#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

args=()
if [[ -n "${HTTPS_PROXY:-}" ]]; then
  args+=(--network host --build-arg "HTTPS_PROXY=$HTTPS_PROXY")
fi
if [[ -n "${SSL_CERT_FILE:-}" ]]; then
  args+=(--secret "id=ca,src=$SSL_CERT_FILE")
fi

for name in "${@:-sandbox emulator}"; do
  for image in $name; do
    docker build "${args[@]}" -t "pulli/$image:local" "infra/$image"
  done
done
