# Many runs stop before their end

**What people notice.** A run says "Something went wrong inside Pulli", or names a part that did not answer.

## Look

1. `docker compose logs worker | grep '"stopped"'` shows the error with its run and trace.
2. `sum by (stage, error) (increase(pulli_stage_failures_total[1h]))` in Prometheus shows the stage where they stop.
3. The trace of one run, at `http://localhost:16686`, shows what was slow or broken.

## Do

- They stop at "Generate" or "Repair": [model-down](model-down.md).
- They stop at "Validate" or "Check": [sandbox-down](sandbox-down.md).
- They stop everywhere since a new version: `scripts/rollback.sh`.

## Afterwards

The failed work waits on the **Workspace** page. Press **Try again** there when the cause is gone.
