# There is no fresh backup

**What people notice.** Nobody notices anything. If the disk broke now, more than a day of work would be lost.

## Look

1. `docker compose logs --tail 50 backup` names the reason. A backup counts only when it was restored into a second database, and every table came out the same.
2. `docker compose run --rm --no-deps backup backup list` shows the files.

## Do

- The service stopped: `docker compose up --detach backup`. It starts with a backup.
- The disk is full: [disk-full](disk-full.md). A backup needs space for itself and for a second copy of the database.
- The copy differs from the database: keep the old files, run `docker compose exec backup backup now`, and look at the tables that it names.

<a id="restore"></a>

### Restore a backup

`scripts/restore.sh` lists the files. `scripts/restore.sh <name>.dump` puts one of them in the place of the database, and starts Pulli again. The database from before stays beside it under the name that the script prints. Everything after the backup is missing in the new one, so tell people from when it is.
