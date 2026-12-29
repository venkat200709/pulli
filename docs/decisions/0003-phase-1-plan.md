# 0003: Phase 1 plan

Date: 29 December 2026. Status: accepted, not built yet.

| Decision | Reason |
|---|---|
| `apps/web`, `apps/api`, `packages/kolam`, `controls`, `infra` | One modular application plus workers. `proofs/phase-0` stays as evidence and is not imported |
| Move `dots.py`, its tests and the sandbox runner into `apps/api` | They are proven. The proofs keep their own copy |
| The IntentSpec names each required resource, and the model must use that name, for example `aws_s3_bucket.logs` | Dots can be fixed before any code exists, and "every required resource still exists" becomes an exact comparison |
| Requests that need more than S3 get a plain message, not a partial stack | Phase 1 is S3 only, and the interface must not pretend otherwise |
| Four dots a bucket in v7.1.0, two in v5.0.0 | See the table below |
| Events live in one Postgres table keyed by run and sequence. Server-sent events read it and resume from the last event ID | The live view, refresh, replay and share links then have one source |
| An invalid first draft goes to repair with the Terraform error | Three of five plain drafts were invalid in phase 0 |
| CI replays stored model output. The model itself runs in the workspace | Phase 0 showed that a seed does not repeat a run |

## The four S3 dots

| Slug | v7.1.0 | v5.0.0 | Evidence | State |
|---|---|---|---|---|
| `s3-block-public-access` | 3.1.4 | 2.1.4 | Five Checkov checks | Built |
| `s3-require-tls` | 3.1.1 | 2.1.1 | Our OPA policy | Built |
| `s3-encrypt-with-managed-key` | 3.1.5 | None | Checkov `CKV_AWS_145`, to be proven with fixtures | To build |
| `s3-no-public-principal` | 2.21 | None | Our OPA policy. `CKV_AWS_70` returns nothing when a bucket has no policy, so it cannot show that the control holds | To build |

## Order of pull requests

1. The two missing S3 controls, the typed pipeline stages, the repair rule with property tests, and the event log.
2. The API, the worker and one trace per run.
3. The Studio in the real design, on phone and desktop.
4. Docker Compose, scanning in CI, and the full journey from request to closed line.
