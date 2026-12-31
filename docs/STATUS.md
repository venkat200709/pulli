# Status

`PULLI_SPEC.md` in this repository is the current spec. The project instructions hold an older copy. Where they differ, follow this repository.

Phases 0 to 8 are done, which is all of the plan. Phase 6 ended with [a real pull request](https://github.com/venkat200709/pulli-gate/pull/1) in the public repository `pulli-gate`: GitHub refused to merge it, `pulli fix` repaired it, and it was merged. Phase 0 results are in `docs/decisions/0002-phase-0-results.md`. Phase 1 is one thin slice for S3: request, code, checks, repair and proof, in the Studio. Phase 2 sorts every CIS control, checks 32 of them, builds ten kinds of resources, and catches the hostile cases in `docs/decisions/0010-hostile-input.md`. Phase 3 is the full Studio in `docs/decisions/0011-full-studio.md`: replay, changes, map, runs, controls, sharing, and Terraform that somebody already has. Phase 4 is the benchmark in `docs/decisions/0012-benchmark.md`: 70 requests, four ways to use one model, one judge, and a page that shows every run. Phase 5 is Live in `docs/decisions/0013-live.md`: saved stacks that are checked again when a tool changes, news matched to them, and a watch on an emulator. The weaknesses of all phases are in `docs/REVIEW.md`. Phase 6 is the gate in `docs/decisions/0014-gate.md`: a check on pull requests, the command line, an MCP server, and exports. Phase 7 makes it ready for more than one person and for a server: accounts and roles in `docs/decisions/0015-accounts.md`, and releases, backups, alerts, the threat model and what was measured in `docs/decisions/0016-production.md`. Phase 8 is the first page, the recorded runs and the public demo in `docs/decisions/0017-demo.md`, with the 25 questions for the course review in `docs/VIVA.md`. Version 0.9.0 comes after the plan. It works on the three weak points that the benchmark showed: requests that ask for more than ten kinds of resources, repairs that added nothing, and modules in the gate. That is in `docs/decisions/0019-beyond.md`. Version 0.10.0 takes what a request says as said and corrects what Terraform refuses, in `docs/decisions/0020-as-asked.md`.

## Phase commits

Tags cannot be pushed from the workspace, because GitHub access here refuses them. Restore a phase from its commit instead.

| Phase | Commit on `main` |
|---|---|
| 0 | `52cb057f2581ce11d1fb0cad6b0397a1fbdc1e84` |
| 1 | `06abd4926959bdfb45bddca98999dd974d2874b7` |
| 2 | `786b20d3ed6e71b77c4302bd009028aa1186c42c` |
| 3 | `4c5f96dfa286bed073116a885e1511602369977e` |
| 4 | `9b0090b5ed65ddf871b69a270319547a2d320d10`, without the results of two more models |
| 5 | `6a3ba8de5d20bd8a09aab1ed578d6328959f8cd8` |
| 6 | `ce187f5f3d347cd51f198a608daf621ff39ebd03` |
| 7 | The tag `v0.7.0`, which the release job sets |
| 8 | The tag `v0.8.0` |

## What the workspace can run

Checked on 29 December 2026 in the project workspace: 4 cores, 15 GB of memory.

| Tool or source | Result |
|---|---|
| Python 3.13.18, Node 22.24.0, pnpm 10.28.0, uv 0.11.32 | Work |
| Postgres 18 | Works in its official container |
| Chromium and Playwright | Work |
| Docker 29.10.2 | Works after starting `dockerd` by hand |
| Docker Compose 5.8.1 | Starts all of Pulli with images from `scripts/build-images.sh`. A plain `docker compose build` fails here, because downloads need the workspace proxy |
| Terraform 1.17.3, AWS provider 6.75.0, Checkov 3.4.20, Conftest 0.71.1 | Work inside the sandbox image |
| AWS Emulator 1.0.1425 | Works, built from the AWS package |
| Ollama 0.40.26 with `qwen2.5-coder:7b` | Works in its official container, 3 to 6 tokens a second. Nothing else may run beside it: with the sandbox tests next to it, it wrote less than one token a second |
| LocalStack 4.12, the community version | Works. The current version needs a token, and none is set |
| News of AWS, Checkov, Prowler and Security Hub | Works from the workspace, but not from inside Compose here, because containers need the workspace proxy |
| Provider releases on the GitHub API | Blocked here. In GitHub Actions all five news sources answer, with 28 items. HashiCorp's own list of releases works here |
| Workflow artifacts | Blocked here. Print results to the job log |
| GitHub container registry | Blocked here. Docker Hub works |
| Data for the image scan (`grype.anchore.io`) | Blocked here, works in GitHub Actions |
| Pushing tags | Refused here. Branches work |

A new workspace starts empty: start `dockerd`, then run `scripts/build-images.sh`, which takes about three minutes.

## Commands

| Command | What it does |
|---|---|
| `scripts/build-images.sh` | Builds every image, also behind the workspace proxy |
| `docker compose up --build` | Builds and starts everything, with the local model |
| `docker compose -f compose.yaml -f compose.recorded.yaml up` | The same with recorded model answers |
| `scripts/demo.sh https://<address>` | Starts a public demo on a server, or brings it up to date. `docs/demo.md` |
| `uv run python ../../scripts/record.py <run>`, in `apps/api` | Writes a finished run into `demo/`. `docs/demo.md` |
| `scripts/first-run.sh <address>` | Waits until a new Pulli is ready and lets the real model close one line. `.github/workflows/clone.yml` does it from a fresh clone, once a month and on demand |
| `pnpm journey`, in `apps/web` | Runs the browser journeys against the started stack, on desktop and phone |
| `pnpm speed`, in `apps/web` | Measures the speed bars of section 12 on a slowed phone. Let the example requests for logs and for a web server with Postgres close once before |
| `pnpm check` and `pnpm test`, in `apps/web` | Lints, checks types and runs unit tests |
| `uv run python ../../scripts/provider.py`, in `apps/api` | Writes the list of every resource and setting of the AWS provider in the sandbox again, after a new version of the provider. The job for new versions does it by itself |
| `pnpm types`, in `apps/web` | Writes the API types again after `uv run python -m pulli.api.export openapi.json ../../docs/api.md` in `apps/api` |
| `uv run pytest -m "not sandbox and not solutions and not emulator"`, in `apps/api` | Tests without Docker. They need Postgres on port 55432, password `pulli` |
| `uv run pytest -m sandbox`, in `apps/api` | Tests with the real tools in the sandbox |
| `uv run pytest -m emulator -n 2`, in `apps/api` | Deploys every kind of stack to AWS Emulator, one to LocalStack, and makes a bucket public. About five minutes |
| `python scripts/raise.py checkov`, `provider` or `lists` | Raises one pin to the newest release, and prints nothing when there is none. `.github/workflows/versions.yml` does it every day |
| `uv run python -m tests.recorded.again http://127.0.0.1:11434`, in `apps/api` | Runs every recorded request again, asks the model only where a prompt changed, and removes answers nobody uses. About 35 minutes for all, with nothing else running, and 8 when few prompts changed. Asks the model for a second and third answer only when a repair is needed |
| `uv run pytest -m solutions -n 4`, in `apps/api` | Holds a good answer to each benchmark prompt against the judge. About six minutes |
| `uv run python -m pulli.benchmark advance --work <folder> --batches ../../../pulli-benchmark/batches --batch <name>`, in `apps/api` | Takes the benchmark as far as the answers go, and writes the questions that are still open as a new batch. Push the batch, let the workflow there answer it, pull, and run it again |
| `uv run python -m pulli.benchmark show` and `publish`, in `apps/api` | Print the numbers so far, and write the result files and the README's numbers |
| `scripts/scan.sh` | Lists what the images contain and looks for known holes. `scripts/scan.sh others` does it for the images of other people |
| `scripts/gate-repository.sh <folder>` | Packs the checking part of Pulli for the repository `pulli-gate`. CI packs it and runs its action on an open and a closed stack |
| `uv run pulli check <folder>`, in `apps/api` | Checks a stack. `docs/command-line.md` has the rest |
| `uv run python ../../proofs/phase-6/foreign.py check <data.csv> <result.json>`, then `fix`, in `apps/api` | Measures repairs on stacks that people wrote for IaC-Eval. `fix` needs the model and about an hour |
| `scripts/sandbox.sh <folder>` | Plans and checks one stack, prints JSON |
| `uv run pytest tests/test_evaluation.py -n 2`, in `apps/api` | The small evaluation: eleven recorded requests through the real tools, and twenty searches. A pull request that touches prompts, models or retrieval has to pass it |
| `uv run python ../../scripts/licences.py`, in `apps/api` | Writes `docs/third-party.md` again. It stops at a licence that nobody has read |
| `scripts/deploy.sh <place> <images.env>`, `scripts/rollback.sh <place>` | Start a version in a place, and go back. `docs/operations.md` says how |
| `scripts/rehearse.sh <new.env> <old.env>` | Goes from the old version to the new one, back, and to the new one again, with a run after each step. The release job does it |
| `scripts/restore.sh <name>.dump` | Puts a backup in the place of the database. CI does it after the journeys |
| `python proofs/phase-7/interrupted.py <result.json>`, with Pulli's settings for an empty database | Kills workers while 120 runs go on, and counts what was lost. 20 minutes |
| `python proofs/phase-7/load.py <address> <result.json>` | Finds out how many readers and runs one Pulli carries. Set `PULLI_REQUESTS_PER_MINUTE` very high for it. 9 minutes |

## Speed, measured in phase 8

Slow 4G and a processor slowed four times, on a phone-sized page, 30 December 2026, in the project workspace. `pnpm speed` measures it again.

| Bar | Wanted | Measured |
|---|---|---|
| Largest paint (LCP) on six pages | under 2.0 s | 0.65 to 0.77 s |
| Slowest of 15 kinds of taps and typing (INP) | under 200 ms | 80 to 104 ms in four of five measurements. One had a single tap of 208 ms, which took 56 to 64 ms in the other four |
| Layout shift (CLS) | under 0.05 | 0 to 0.01 |
| Script on the first page and in the Studio, compressed | under 180 KB | passes, checked by a test. The first page has about 151 KB |
| First sign of a run | within 300 ms | 86 ms in the middle, 105 ms at worst, of 5 runs |
| Replay on a computer | 60 frames a second | 58.9, with 1 % late |
| The first page while it plays, on a computer | 60 frames a second | 59.8, with 0.4 % late |

## Next

1. The webhook against GitHub itself. It has only met a stand-in, because GitHub cannot reach a Pulli on a laptop. Sign-in met GitHub itself on 30 December 2026: Venkatesan became the first Owner of a new installation on the laptop.
2. A server and a key for the public demo, which Venkatesan chooses. `docs/demo.md` has the one command.
3. The parts that people ask for and Pulli leaves out. That is first under phase 4 in `docs/REVIEW.md`, and it needs new held-out prompts, because the ones we have were read.

`pulli-benchmark` is public, approved by Venkatesan on 29 December 2026. `pulli-gate` is public, approved on 30 December 2026 for the checking part of Pulli and a sample stack. `pulli` itself is public since 30 December 2026, switched by Venkatesan after the checks in section 15 of `PULLI_SPEC.md`. `scripts/gate-repository.sh <folder>` packs `pulli-gate`, and every change there goes through a pull request, because its `main` is protected.

## Open items

- The daily version job may open pull requests since 2026-12-30, when Venkatesan allowed it in the settings of the repository. It has not opened one yet, because its last run found nothing newer.
- LocalStack's current version has not been tried, because it needs a token.
- The history of `pulli` holds a personal email address in the merge commits up to `e942ee6`. GitHub wrote it there. Venkatesan chose on 30 December 2026 to publish it as it is.
- `main` of `pulli` is not protected yet. GitHub offers that for public repositories, and only Venkatesan can switch it on: Settings, Rules, a pull request and the checks of CI are required.
