# Pulli answers with errors

**What people notice.** Buttons say that something went wrong, and pages say "Pulli is not answering".

## Look

1. `docker compose logs api | grep '"level": "error"'` shows the error and the route.
2. `sum by (route) (rate(pulli_http_seconds_count{status="5xx"}[10m]))` in Prometheus shows which routes fail.
3. `docker compose ps db`. If the database is down, every route fails.

## Do

- The database is down: `docker compose up --detach db`, and read its log. If its files are damaged, [restore a backup](no-fresh-backup.md#restore).
- One route fails since a new version: `scripts/rollback.sh`.
