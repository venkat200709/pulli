# Status

`PULLI_SPEC.md` in this repository is the current spec. The project instructions hold an older copy. Where they differ, follow this repository.

Phase 0 is done. Results and timings are in `docs/decisions/0002-phase-0-results.md`. Phase 1 is next, and its plan is in `docs/decisions/0003-phase-1-plan.md`.

## Phase commits

Tags cannot be pushed from the workspace, because GitHub access here refuses them. Restore a phase from its commit instead.

| Phase | Commit on `main` |
|---|---|
| 0 | `52cb057f2581ce11d1fb0cad6b0397a1fbdc1e84` |

## What the workspace can run

Checked on 29 December 2026 in the project workspace: 4 cores, 15 GB of memory.

| Tool or source | Result |
|---|---|
| Python 3.13.18, Node 22.24.0, pnpm 10.28.0, uv 0.11.32 | Work |
| Postgres 16.16 | Client and server files installed, server not started yet |
| Chromium and Playwright | Work |
| Docker 29.10.2 | Works after starting `dockerd` by hand |
| Terraform 1.17.3, AWS provider 6.75.0, Checkov 3.4.20, Conftest 0.71.1 | Work inside the sandbox image |
| AWS Emulator 1.0.1425 | Works, built from the AWS package |
| Ollama 0.40.26 with `qwen2.5-coder:7b` | Works in its official container, about 5.5 tokens a second |
| Provider releases, GitHub API | Blocked here, works in GitHub Actions |
| Workflow artifacts | Blocked here. Print results to the job log |
| Pushing tags | Refused here. Branches work |

A new workspace starts empty. `scripts/build-images.sh` rebuilds both images in about three minutes.

## Commands

| Command | What it does |
|---|---|
| `scripts/build-images.sh` | Builds the sandbox and emulator images |
| `scripts/sandbox.sh check <folder>` | Plans and checks one stack, prints JSON |
| `python proofs/phase-0/checks.py out.json "where"` | Runs every fixture, stack and hostile case |
| `python proofs/phase-0/drift.py out.json "where"` | Runs the deploy, open, notice and put-back loop |
| `node --test "packages/**/*.test.js"` | Tests the kolam generator |

## Next

1. Phase 1, following the order of pull requests in its plan.
2. Phase 4 runs the benchmark in a separate public repository, approved by Venkatesan on 29 December 2026. It holds only the prompts, the runner and the results. Create it private when phase 4 starts, then ask Venkatesan to switch it to public. The approval does not cover `pulli` itself or the public test repository for the gate in phase 6.

## Open items

- When the project is finished and accepted, remind Venkatesan to make the repository public, after the checks in section 15 of `PULLI_SPEC.md`.
