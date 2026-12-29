# Status

`PULLI_SPEC.md` in this repository is the current spec. The project instructions hold an older copy. Where they differ, follow this repository.

Phases 0 and 1 are done. Phase 0 results are in `docs/decisions/0002-phase-0-results.md`. Phase 1 is one thin slice for S3: request, code, checks, repair and proof, in the Studio. Its weaknesses are in `docs/REVIEW.md`. Phase 2 is next.

## Phase commits

Tags cannot be pushed from the workspace, because GitHub access here refuses them. Restore a phase from its commit instead.

| Phase | Commit on `main` |
|---|---|
| 0 | `52cb057f2581ce11d1fb0cad6b0397a1fbdc1e84` |
| 1 | The merge of pull request 10 |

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
| Ollama 0.40.26 with `qwen2.5-coder:7b` | Works in its official container, about 5.5 tokens a second |
| Provider releases, GitHub API | Blocked here, works in GitHub Actions |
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
| `pnpm journey`, in `apps/web` | Runs the browser journeys against the started stack, on desktop and phone |
| `pnpm check` and `pnpm test`, in `apps/web` | Lints, checks types and runs unit tests |
| `pnpm types`, in `apps/web` | Writes the API types again after `uv run python -m pulli.api.export openapi.json` in `apps/api` |
| `uv run pytest -m "not sandbox"`, in `apps/api` | Tests without Docker. They need Postgres on port 55432, password `pulli` |
| `uv run pytest -m sandbox`, in `apps/api` | Tests with the real tools in the sandbox |
| `uv run python -m tests.recorded.again http://127.0.0.1:11434`, in `apps/api` | Runs every recorded request again, asks the model only where a prompt changed, and removes answers nobody uses. About 20 minutes for all |
| `scripts/scan.sh` | Lists what the images contain and looks for known holes |
| `scripts/sandbox.sh check <folder>` | Plans and checks one stack, prints JSON |

## Next

1. Phase 2: the full control library, the repair rule and the hostile tests. Start with a plan in `docs/decisions/`, and take in the open points of `docs/REVIEW.md` that name phase 2.
2. Phase 4 runs the benchmark in a separate public repository, approved by Venkatesan on 29 December 2026. It holds only the prompts, the runner and the results. Create it private when phase 4 starts, then ask Venkatesan to switch it to public. The approval does not cover `pulli` itself or the public test repository for the gate in phase 6.

## Open items

- When the project is finished and accepted, remind Venkatesan to make the repository public, after the checks in section 15 of `PULLI_SPEC.md`.
