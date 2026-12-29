# 0007: One-command start and scanning

Date: 29 December 2026. Status: accepted.

| Decision | Reason | What would change it |
|---|---|---|
| Compose builds every image, the sandbox included | One command must be enough on a clean computer, and nothing is published yet | Published images, in phase 8 |
| Only the runner gets the Docker socket, and it has no network. The worker reaches it through a socket file in a shared volume | Whoever holds the Docker socket controls the computer. The worker reads model output and talks to the model, so it must not hold it | A sandbox that does not need Docker |
| Every service of ours has a read-only disk, no Linux capabilities and a memory limit. The database has no route to the internet | Small, free limits on what a fault can reach | Nothing planned |
| The embedding model is part of the image | A run needs no download, and two processes cannot spoil each other's copy | Nothing planned |
| CI runs the browser journeys against the same Compose file, with recorded model answers | It tests what a user starts, not a copy of it | Nothing planned |
| Syft lists what each image contains and Grype checks that list. Both run by digest. Syft has no network and Grype never sees the code | A scanner sees everything, so it is a target itself. The official Trivy releases and actions were replaced with malicious ones in March 2026 | Nothing planned |
| The scan covers the runner, sandbox and web images | The runner image is the API and worker image plus the Docker client, so scanning both would say everything twice | Images that differ more |
| CI fails on a high or critical hole that has a fix. Holes without a fix are printed | A check that nobody can turn green gets ignored | Nothing planned |
| The web image holds Node without npm | The page needs no package manager, and npm brought 17 serious holes with it | Nothing planned |
| Holes inside Terraform, its providers and Conftest are printed but do not fail CI. Everything else in the sandbox does | They are the newest official releases, built with an older Go. The holes are in Go's network code. The sandbox has no network, except to the emulator, and is thrown away after each check | New releases. Take them, and look at this list again |
| Images are not signed yet | They are not published yet, so there is nothing to verify | Phase 8 |

## Known holes without a fix

| Package | Advisories | Why it does not reach Pulli |
|---|---|---|
| chromadb 1.5.9 | CVE-2026-45829, 45830, 45831, 45833 | All four are in the Chroma server. Pulli uses the library inside one process and starts no server |
| orjson 3.13.0 | CVE-2026-111182, 111186, 111189, 120506 | Only Chroma's server and the clients that talk to it use it. Pulli starts neither |

Look at both again when a new release comes out.
