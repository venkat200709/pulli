# The disk is nearly full

**What people notice.** At first nothing. Then backups fail, and then the database stops.

## Look

1. `df -h /` and `docker system df`.
2. `docker compose exec db psql -U pulli -c '\l+'` shows the size of each database. A name with `_before_` is an old copy that a restore left behind.

## Do

- Old images and build files: `docker image prune` and `docker builder prune`. Both leave volumes alone.
- An old copy of the database that nobody needs any more: `docker compose exec db dropdb -U pulli <name>`. This cannot be undone.
- Too many backups: lower `PULLI_BACKUPS_KEPT`.
- Too many old runs: an Owner sets on the **Workspace** page how long runs are kept.

Never run `docker system prune --volumes`. It deletes the database.
