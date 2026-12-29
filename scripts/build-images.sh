#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

bake=(--allow "fs.read=/")
build=()
if [[ -n "${HTTPS_PROXY:-}" ]]; then
  bake+=(--allow network.host --set "*.network=host" --set "*.args.HTTPS_PROXY=$HTTPS_PROXY")
  build+=(--network host --build-arg "HTTPS_PROXY=$HTTPS_PROXY")
fi
if [[ -n "${SSL_CERT_FILE:-}" ]]; then
  bake+=(--set "*.secrets=id=ca,src=$SSL_CERT_FILE")
  build+=(--secret "id=ca,src=$SSL_CERT_FILE")
fi

if [[ $# -eq 0 ]]; then
  set -- sandbox api runner web emulator
fi
for image in "$@"; do
  if [[ "$image" == emulator ]]; then
    docker build "${build[@]}" -t pulli/emulator:local infra/emulator
  else
    docker buildx bake --file compose.yaml "${bake[@]}" --load "$image"
  fi
done
