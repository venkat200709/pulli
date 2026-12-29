# Status

`PULLI_SPEC.md` in this repository is the current spec. The project instructions hold an older copy. Where they differ, follow this repository.

Phase 0, prove the risky parts. The plan was approved on 29 December 2026 with the decisions in `docs/decisions/0001-phase-0-plan.md`. Nothing is built yet.

## What the workspace can run

Checked on 29 December 2026 in the project workspace: 4 cores, 15 GB of memory.

| Tool or source | Result |
|---|---|
| Python 3.13.18, Node 22.24.0, pnpm 10.28.0, uv 0.11.32 | Installed |
| Postgres 16.16 | Client and server files installed, server not started |
| Chromium and Playwright | Installed, not exercised yet |
| Docker 29.10.2 | Starts by hand with `dockerd`. A container ran with no network, a read-only filesystem, a non-root user and memory and CPU limits |
| Terraform 1.17.3 | Downloaded from releases.hashicorp.com and ran `version` |
| Terraform AWS provider 6.75.0 | Downloaded, no plan run yet |
| Checkov 3.4.20 | Installed from PyPI and ran `--version` |
| Ollama | Not installed, ollama.com is blocked |
| AWS Emulator package, downloads.aws.com | Reachable since Venkatesan allowed it, not downloaded or run yet |
| AWS bulletins feed, aws.amazon.com | Reachable since Venkatesan allowed it |
| Provider releases, GitHub API | Blocked in the workspace, which can use only this repository |

## What was proven

- `packages/kolam/kolam.js`, in the workspace: 2,000 patterns (1 to 80 dots, 25 seeds each) were all one closed line with four arcs per dot.

## Next

1. Build the phase 0 proofs, including the model, in the workspace. Repeat the container work in GitHub Actions.
2. Write the decision record, tag the phase, and go straight on to phase 1.

## Open items

- When the project is finished and accepted, remind Venkatesan to make the repository public, after the checks in section 15 of `PULLI_SPEC.md`.
