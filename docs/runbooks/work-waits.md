# Work waits too long

**What people notice.** Runs show "waiting for a free place" for a long time.

## Look

1. The alert names the queue. `runs` are requests, `stacks` are checks of saved stacks, `news`, `notices` and `upkeep` are Pulli's own work.
2. The **Workspace** page, under **Work**, shows how much waits and what failed.
3. `docker stats --no-stream` shows whether processor or memory is used up.

## Do

- Many people ask at once: raise `PULLI_WORKER_RUNS` by one, if the machine has processor time left. A local model writes for one run at a time, so more places help only with a hosted model.
- One job blocks the rest: `docker compose restart worker`. The job goes on after its last finished stage.
- One person sends too much: lower `PULLI_RUNS_PER_MINUTE`.
