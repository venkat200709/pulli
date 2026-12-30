# Running Pulli for others

This page is for whoever keeps a Pulli running. To try it on your own computer, `docker compose up` from the [README](../README.md) is enough.

## Places

A place is a Pulli of its own, with its own database, port and settings: `preview` for a change that is not merged, `staging` for the next release, `production` for people. All of them run the same images, named by digest in the file `images.env` of a release.

```
mkdir -p ~/.pulli/production && cp .env.example ~/.pulli/production/settings.env
gh release download v0.7.0 --pattern images.env
scripts/deploy.sh production images.env
```

`scripts/deploy.sh` takes a backup, changes the database, starts the new images, and asks the pages and the API whether they work. If they do not, it goes back by itself.

For a preview, build the images of your branch with `scripts/build-images.sh` and give the script an empty file instead of `images.env`. `PULLI_PORT` in the settings of the place keeps it apart from the others.

## Go back

`scripts/rollback.sh production` starts the images and settings from before the last deploy. The database keeps its new shape. That works, because a new version only adds tables and columns, and takes nothing away that the version before it needs. A test fails when a migration does something else.

Restore a backup only when data is damaged. It loses everything that came after the backup.

## Backups

The service `backup` takes one a day and keeps 14. It restores each one into a second database and compares the number and the content of the rows of every table. Only then does it count. `PULLI_BACKUPS` names a folder for them, best on another disk, or synced to another place. The [Terraform for a server](../infra/host) copies them to a bucket every hour.

| What | Command |
|---|---|
| Take one now | `docker compose exec backup backup now` |
| See them | `docker compose exec backup backup list` |
| Put one back | `scripts/restore.sh <name>.dump` |

In a place, add `--file ~/.pulli/production/now` behind `docker compose`. For the restore, set `COMPOSE_FILE` to that path.

## See what happens

- `/status` is for everybody. Once a minute the worker asks the pages, the model, the sandbox, the news sources and the backups whether they work, and looks at how long work has waited.
- Every line of the logs is JSON and names its run. `docker compose logs worker | grep <run>` shows one run.
- `COMPOSE_PROFILES=trace,monitor` starts Jaeger on port 16686 with one trace for each run, and Prometheus on port 9090 with the metrics. The two addresses for them are in `.env.example`.
- Nine alerts go to the Slack or Discord address in `PULLI_ALERTS_TO`. Each one links to its page in [runbooks](runbooks).

| Metric | What it answers |
|---|---|
| `pulli_http_seconds` | How fast each route answers, and how often with an error |
| `pulli_stage_seconds`, `pulli_stage_failures_total` | How long each stage of a run takes, and where runs stop |
| `pulli_runs_ended_total` | How runs end |
| `pulli_jobs_waiting`, `pulli_jobs_oldest_seconds`, `pulli_jobs_failed` | How much work waits, and how long |
| `pulli_model_tokens_total`, `pulli:model_dollars:day` | What the model reads and writes, and what a day of it costs |
| `pulli_part_works`, `pulli_backup_age_seconds`, `pulli_disk_free` | Whether each part works |

## Work that failed

A job is tried three times. When a worker goes away, its job starts again within two minutes, after the last stage that was finished. What still fails waits on the Workspace page, under **Work**, for an Owner to try again or drop.

## Unfinished parts

`PULLI_UNFINISHED` switches on parts that are in the code and not proven yet. Staging has them on, production does not. Today that is `github-webhook`.

## A release

Write the new version at the top of `CHANGELOG.md`, and into `apps/api/pyproject.toml` and `apps/web/package.json`. When that reaches `main`, GitHub builds the images once, lists their parts, goes from the last release to this one and back on a staging place, publishes the release, and signs the images. A signature says which commit and which job built an image. This checks one, with its line from `images.env`:

```
gh attestation verify oci://ghcr.io/venkat200709/pulli/app@sha256:<digest> --repo venkat200709/pulli
```

The packages themselves are still private, so it needs a login that may read them. Releases before 0.8.1 are not signed.

## A public demo

`scripts/demo.sh https://<address>` starts one, with a proxy, a certificate and limits for strangers. [Its page](demo.md) says what it can cost.

## A server on AWS

`infra/host` describes one server with an encrypted disk, no open port but 443, no SSH, and a bucket for backups with its own key. It stands behind Pulli's own gate. Nobody has applied it, because it costs money every month.
