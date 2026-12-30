#!/usr/bin/env bash
set -euo pipefail

inside() { docker compose --file "$1" exec -T web node -e "$2"; }
for _ in $(seq 30); do
  if inside "$1" "
    const ask = (path) => fetch('http://127.0.0.1:3000' + path, { redirect: 'manual' });
    Promise.all([ask('/api/live'), ask('/controls'), ask('/api/health')])
      .then((all) => process.exit(all.every((answer) => answer.status === 200) ? 0 : 1))
      .catch(() => process.exit(1));
  "; then
    exit 0
  fi
  sleep 2
done
exit 1
