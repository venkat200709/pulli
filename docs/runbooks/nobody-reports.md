# The worker does not report

**What people notice.** New runs stay at their first step. Pages, finished runs and downloads still work. The status page says that background work stands still.

## Look

1. `docker compose ps worker runner db` shows whether they run, and how often they were restarted.
2. `docker compose logs --tail 100 worker` ends with the reason. `ready` is the last line of a good start.
3. If the worker is fine and only the numbers are missing, look at `docker compose logs prometheus`, and at `PULLI_METRICS_TO` in `.env`.

## Do

- It stopped: `docker compose up --detach worker`.
- It is killed again and again, with exit code 137: it needs more memory. Lower `PULLI_WORKER_RUNS` to 1, or raise `mem_limit` in `compose.yaml`.
- It started to fail with a new version: `scripts/rollback.sh`.

## Afterwards

Nothing has to be repaired by hand. Within two minutes, runs that lost their worker go on after their last finished stage.
