#!/usr/bin/env bash
set -euo pipefail

address=${1:-http://localhost:3000}
began=$SECONDS
until curl --fail --silent "$address/api/health" | grep -q '"message":null'; do
  ((SECONDS - began < 1500)) || { echo "Pulli is not ready after 25 minutes" && exit 1; }
  sleep 5
done
curl --fail --silent --output /dev/null "$address/"
echo "Ready after $((SECONDS - began)) seconds"

began=$SECONDS
run=$(curl --fail --silent "$address/api/runs" --header 'content-type: application/json' \
  --data '{"request": "A private bucket for app logs, deleted after 90 days"}' | cut -d'"' -f4)
until log=$(curl --fail --silent "$address/api/runs/$run/log") && grep -q '"run\.\(finished\|failed\)"' <<<"$log"; do
  ((SECONDS - began < 1500)) || { echo "$run is not finished after 25 minutes" && exit 1; }
  sleep 5
done
echo "$run ended after $((SECONDS - began)) seconds"
grep -q '"type":"run.finished","outcome":"closed"' <<<"$log"
