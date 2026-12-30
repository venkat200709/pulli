#!/usr/bin/env bash
set -euo pipefail
stack="$(realpath "$1")"
cd "$(dirname "$0")/.."

exec timeout --kill-after 10 "${PULLI_TIMEOUT:-120}" docker run \
  --rm --init --read-only --network none --user 10001:10001 --cap-drop ALL --security-opt no-new-privileges \
  --cpus 2 --memory 2g --memory-swap 2g --pids-limit 256 \
  --tmpfs /work:rw,noexec,nosuid,size=256m,uid=10001,gid=10001 --tmpfs /tmp:rw,noexec,nosuid,size=64m \
  -v "$stack:/in:ro" -v "$PWD/controls/policy:/policy:ro" pulli/sandbox:local check
