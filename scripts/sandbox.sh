#!/usr/bin/env bash
set -euo pipefail
stage="$1"
stack="$(realpath "$2")"
cd "$(dirname "$0")/.."

limits=(
  --rm --init --read-only --user 10001:10001 --cap-drop ALL --security-opt no-new-privileges
  --cpus 2 --memory 2g --memory-swap 2g --pids-limit 256
  --tmpfs /work:rw,noexec,nosuid,size=256m,uid=10001,gid=10001
  --tmpfs /tmp:rw,noexec,nosuid,size=64m
  -v "$stack:/in:ro" -v "$PWD/controls/policy:/policy:ro"
)
if [[ "$stage" == check ]]; then
  limits+=(--network none)
else
  limits+=(--network container:pulli-emulator -v pulli-connection:/connection:ro -v pulli-state:/state)
fi
exec timeout --kill-after 10 "${PULLI_TIMEOUT:-120}" docker run "${limits[@]}" pulli/sandbox:local "$stage"
