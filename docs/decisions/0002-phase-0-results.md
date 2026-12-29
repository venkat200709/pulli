# 0002: Phase 0 results

Date: 29 December 2026. Status: accepted. Every number below comes from a file in `proofs/phase-0/results/`, except where it says "estimate" or "sampled".

## What worked

| Risk | Result | Workspace | GitHub Actions |
|---|---|---|---|
| Offline plan in the sandbox | Works with no network, a read-only filesystem, a non-root user and no capabilities | 18.3 s for one bucket, 18.6 s for a full stack | Passed |
| Checkov result mapped to a CIS control | `s3-block-public-access` maps five Checkov checks to 3.1.4 in v7.1.0 and 2.1.4 in v5.0.0. One passing and two failing fixtures behave as expected | Passed | Passed |
| Check that Checkov does not have | `s3-require-tls` is our own OPA policy, with two passing and three failing fixtures | Passed | Passed |
| Drift on the emulator | Bucket deployed, opened, noticed, re-checked and put back. The dot went holds, open, holds | Re-check took 10.6 s | Re-check took 19.9 s |
| Live feeds | All six answered, and all six support conditional requests | 5 of 6. This workspace cannot read the provider's GitHub releases | 6 of 6 |
| Kolam | Drawn from 3 to 60 dots, with open dots breaking the line | Passed, `kolam.png` | Generator tests only |
| Model | `qwen2.5-coder:7b` answered five prompts | 5.4 to 5.7 tokens a second, 45 s a prompt on average | Not run |

## Dots per stack

| Stack | v7.1.0 | v5.0.0 |
|---|---|---|
| One bucket | 4 | 2 |
| Bucket, web server, network and Postgres | 22 | 19 |

These are the controls that code can show, listed in `controls/candidates.yaml`. Two are built so far. MFA delete is left out because only the root user can turn it on, with a one-time code.

## What we learned and changed

| Finding | Decision |
|---|---|
| A plan hides any value built from an ARN, so a correct bucket policy looks missing | After the plan, `terraform test` with `override_resource` resolves the values offline. Only values that the code itself sets are copied back, so made-up defaults never count as evidence |
| `mock_provider "aws" {}` returns empty lists, so picking a zone or an image fails | A small server inside the sandbox answers six common lookups and refuses the rest by name |
| Checkov's `CKV_AWS_379` is titled "secure data transport" but only inspects bucket ACLs | Map checks by what they inspect, never by title. Fixtures prove each mapping |
| A refresh-only plan leaves `planned_values` empty | Re-checks rebuild the plan from the refreshed state |
| The emulator does not receive S3 Control requests | `skip_requesting_account_id` makes the provider use the plain S3 API |
| A check with no result could be read as a pass | A dot holds only when every mapped check returned a pass |
| Three of the five generated stacks were not valid Terraform. In an earlier run it was four | An invalid stack is a repair case too. The spec now says what is sent back |
| The same seed and settings gave different text on the second run | Every output is stored. Replays never call the model |
| One generated stack had a hard-coded password, and one gave everyone write access to a log bucket | Both are cases for the hostile tests in phase 2 |

## Faults found in review and fixed

| Fault | Fix and proof |
|---|---|
| A sandbox that passed its time limit kept running to the end, because process 1 in a container ignores the stop signal | The container now runs under an init process. A 3-second limit stops it at 3 s |
| The TLS policy accepted a deny statement that named a different bucket, or only the objects | It now compares against the bucket's own ARN. Fixtures `fail-other-bucket` and `fail-objects-only` prove it |
| The rice-flour filter tore the kolam apart while the arc count still passed | The grain is limited to less than the line width, and the proof checks that |

## Memory

The model used 5.5 GB with an 8,192-token window. The emulator used 0.25 GB. A sandbox run peaked at about 0.75 GB (sampled). This fits a 16 GB laptop.

## How long the benchmark would take

Estimate: about 30 hours in this workspace, for 50 prompts, four arms and three repeats.

| Arm | Assumed work per run | Time per run |
|---|---|---|
| Plain | As measured | 45 s |
| Told to follow CIS | 400 tokens out | 75 s |
| With retrieval | 2,000 tokens in, 500 out | 130 s |
| With retrieval and repair | The same, plus three rounds of 1,500 in and 300 out | 385 s |
| Checking | Six checks at 19 s | 115 s for each set of four arms |

That is too slow here, because the workspace stops when a chat goes quiet. Private GitHub runners have 2 CPUs and a monthly allowance that this would use up. Standard runners for public repositories are free, have 4 CPUs and 16 GB, and can share the runs between parallel jobs. The best free way is a public benchmark repository that holds only the prompts, the runner and the results. Venkatesan approved this on 29 December 2026.

The workspace can only create private repositories. In phase 4, create it private, check that it holds nothing else, and ask Venkatesan to switch it to public.

## Terraform's licence

Version 1.17.3 uses the Business Source License. Its additional grant allows production use unless the product competes with the paid versions, and says a product that is not offered for payment does not compete. Pulli is free, so hosting it is allowed. If that ever changes, switch the adapter to OpenTofu.

## Still weak

- Drift is noticed in 11 s here but 20 s on a 2-CPU runner. With a check every 15 s, that can miss the 30-second target in phase 5. The watcher should keep Terraform and Checkov warm instead of starting them each time.
- The emulator was proven with one bucket, its access block and its policy. No other service has been tried.
- The lookup server covers six lookups. Phase 2 needs a list of the ones people really use.
- Values inside nested blocks stay unresolved when they depend on another resource. Phase 2 needs a rule and fixtures for them.
- An uploaded stack with a remote backend will fail at the plan until the backend is replaced with a local one.
- No person has reviewed the two control mappings yet.
- The emulator package was checked against AWS's published signature by hand. The build checks its SHA-256.
