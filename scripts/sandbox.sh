#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
exec docker run --rm --network none --read-only --user 10001:10001 \
  --cap-drop ALL --security-opt no-new-privileges \
  --cpus 2 --memory 2g --memory-swap 2g --pids-limit 256 \
  --tmpfs /work:rw,noexec,nosuid,size=256m,uid=10001,gid=10001 \
  --tmpfs /tmp:rw,noexec,nosuid,size=64m \
  -v "$(realpath "$1"):/in:ro" -v "$PWD/controls/policy:/policy:ro" \
  pulli/sandbox:local check
