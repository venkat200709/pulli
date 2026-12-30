# Model card

Pulli is not a trained model. It is a fixed way of working around one that somebody else trained. This card is about the two together.

| | |
|---|---|
| Model as delivered | `qwen2.5-coder:7b` from Alibaba, Q4_K_M, digest `dae161e27b0e`, Apache 2.0. It runs in Ollama on your own computer |
| Also measured | `mimo-v2.6:9b`, and `gpt-oss-120b` at a host, which the public demo uses |
| Settings | Temperature 0.2, 8,192 tokens of context, at most 3,072 written, a fixed seed. The same request can still give another text on another computer |
| What the model does | Reads a request into a form, picks what else is asked for from the list of the AWS provider, writes Terraform from tested files, repairs blocks, and sums up a piece of news in one sentence |
| What it never does | Decide whether a check holds, change the list of checks, run anything, or reach your data |
| Finding controls | By words and by meaning, with `all-MiniLM-L6-v2`. The index holds the control library and nothing else |
| Trained on your data | No. Feedback is read by people |

Every run writes down the model with its digest and settings, the versions of all prompts, the version of the control library and index, the version of Pulli, and those of the tools. So any result can be made again.

## What it is for

Drafts of small AWS stacks, up to about five parts, that a person reads before they are applied. It is not a certificate, not legal advice, and no replacement for a review of the account the stack goes into.

## How well it does

Share of runs that pass, with the default model, from [the benchmark](../benchmark/README.md). A run passes when it plans, every check holds, and everything that was asked for is there.

| | Plans | Every check holds | Everything asked for is there | Passes |
|---|---|---|---|---|
| 20 prompts kept aside | 98 % | 98 % | 75 % | 75 % |
| 30 prompts used while building | 100 % | 100 % | 87 % | 87 % |
| 20 public prompts from IaC-Eval | 93 % | 93 % | 20 % | 20 % |

## What it does badly

- **It leaves things out.** Nearly every failure is something the request named and the stack lacks. A page says so for what Pulli noticed. It does not notice all of it.
- **It knows ten kinds of resources.** A load balancer, a Lambda function or a queue is not built. On public prompts that costs four of five.
- **It is weakest on networks and databases.** Over all prompts, 18 of 45 runs for VPC and 24 of 45 for RDS passed, against 15 of 15 for KMS and 18 of 21 for servers.
- **The repairs hardly matter.** They add between nothing and five points, depending on the model and the prompts. The tested files do the work.
- **It reads English only.** Another language was never measured.
- **It is slow without a graphics card.** One bucket takes one to three minutes on a laptop, a stack of five parts about nine.
- **"Every check holds" means the 32 controls Pulli can check.** The rest of the benchmark is named in every report. No person has reviewed our mapping of controls to checks yet. Claude held it against open sources, in `docs/decisions/0018-mapping-check.md`.
- **A summary of news can be wrong in a detail.** That is why it never changes a dot, and the source is always one click away.

## Where harm could come from

Somebody could take a closed line for "safe". The page and the report say what was not checked. Somebody could also ask for something harmful. Pulli writes Terraform for the requester's own account and never applies it. [The threat model](threats.md) covers attackers.

## When this card changes

With the default model, a prompt, or the numbers. A pull request that touches prompts, models or retrieval has to pass the small evaluation in `apps/api/tests/test_evaluation.py`.
