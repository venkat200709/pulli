#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

syft=anchore/syft@sha256:1be4f32a53fdf0e20751603b88a26853044648089a017cc5cad7f5778a9fda03
grype=anchore/grype@sha256:4a04a5aa499cf7b31034a7a64adc098d642ab35b76535db878503dfacf8e9a77
out="$PWD/sbom"
mkdir -p "$out"
trap 'rm -f "$out"/*.tar' EXIT

list() {
  docker save "pulli/$1:local" -o "$out/$1.tar"
  docker run --rm --network none --user "$(id -u)" --tmpfs /tmp:mode=1777 -v "$out:/sbom" "$syft" \
    scan --quiet "docker-archive:/sbom/$1.tar" -o "spdx-json=/sbom/$1.spdx.json" -o "syft-json=/sbom/$1.syft.json"
  rm "$out/$1.tar"
}

look() {
  docker run --rm -v "$out:/sbom:ro" -v "$PWD/.grype.yaml:/.grype.yaml:ro" -v pulli-grype:/cache \
    -e GRYPE_DB_CACHE_DIR=/cache "$grype" --quiet "${@:2}" "sbom:/sbom/$1.syft.json"
}

judge() {
  echo "== $1: every known hole, by severity"
  look "$1" --show-suppressed --sort-by severity | head -40
  echo "== $1: high or critical, with a fix that is not installed"
  look "$1" --only-fixed --fail-on high
}

failed=0
for image in runner sandbox web backup; do
  list "$image"
  [[ "${1:-}" == list ]] || judge "$image" || failed=1
done
exit "$failed"
