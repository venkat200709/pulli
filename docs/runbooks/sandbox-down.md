# The sandbox does not answer

**What people notice.** Every run and every check stops at the step "Validate". Nothing is shown as checked that was not checked.

## Look

1. `docker compose ps runner` and `docker compose logs --tail 50 runner`.
2. `docker image inspect pulli/sandbox:local` has to find the image.
3. `docker ps --filter name=pulli-` shows containers that are still at work.

## Do

- The runner stopped: `docker compose up --detach runner`.
- The image is gone, for example after `docker system prune`: `docker compose build sandbox emulator`.
- Docker itself is full or stuck: see [disk-full](disk-full.md), then restart Docker.

## Afterwards

Check one saved stack again on the Live page. It has to end with a number of closed checks.
