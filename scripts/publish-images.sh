#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

registry=$1 version=$2
declare -A made_by=([app]=api [runner]=runner [web]=web [sandbox]=sandbox [emulator]=emulator [backup]=backup)
for image in "${!made_by[@]}"; do
  export "PULLI_${image^^}_IMAGE=$registry/$image:$version"
done
about=$(mktemp)
docker buildx create --use --driver docker-container >&2
docker buildx bake --file compose.yaml --push --provenance=mode=max --sbom=true --metadata-file "$about" "${made_by[@]}" >&2
echo "PULLI_VERSION=$version"
for image in "${!made_by[@]}"; do
  digest=$(jq --exit-status --raw-output ".\"${made_by[$image]}\".\"containerimage.digest\"" "$about")
  echo "PULLI_${image^^}_IMAGE=$registry/$image@$digest"
done
