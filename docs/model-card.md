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

| | Plans | Every check holds | Passes |
|---|---|---|---|
| 0.11.0 on 50 public prompts from IaC-Eval that nobody had read | 93 % | 93 % | 39 % |
| 0.10.0 on the same | 93 % | 93 % | 34 % |
| 0.10.0 on 90 public prompts from IaC-Eval, used to improve Pulli | 98 % | 98 % | 61 % |
| 0.10.0 on 50 prompts of our own, used to improve Pulli | 100 % | 100 % | 99 % |

Only the first two rows are a fair test. The model alone passes 2 % of those prompts, 7 % of the other public ones and 5 % of our own.

## What it does badly

- **It leaves things out.** Nearly every failure is something the request named and the stack lacks. The page says so for what Pulli noticed. It does not notice all of it.
- **It has tested files for ten kinds of resources.** Around them it adds others, with a tested example for 199 kinds and only the provider's description for the rest. Those without an example are as good as the model, and rare services often come out thin or are left out by name.
- **It can mistake a rare service for its better-known relative.** The ones we saw, such as Aurora, Lightsail and Elastic Beanstalk, are told apart by code since 0.10.0.
- **Functions and builds inside your network reach only what is there.** For the internet or other services of AWS they need a NAT gateway or endpoints, which Pulli builds only when asked.
- **It does not follow every wish.** A bucket gets exactly the name you ask for only when you put it in quotes or call it a name. Otherwise the name ends in random characters, because names of buckets are taken worldwide. It does not open a database to everybody.
- **It reads English only.** Another language was never measured.
- **It is slow without a graphics card.** One bucket takes one to three minutes on a laptop, a stack of five parts about nine.
- **"Every check holds" means the 32 controls Pulli can check.** The rest of the benchmark is named in every report. No person has reviewed our mapping of controls to checks yet. Claude held it against open sources, in `docs/decisions/0018-mapping-check.md`.
- **A summary of news can be wrong in a detail.** That is why it never changes a dot, and the source is always one click away.

## Where harm could come from

Somebody could take a closed line for "safe". The page and the report say what was not checked. Somebody could also ask for something harmful. Pulli writes Terraform for the requester's own account and never applies it. [The threat model](threats.md) covers attackers.

## When this card changes

With the default model, a prompt, or the numbers. A pull request that touches prompts, models or retrieval has to pass the small evaluation in `apps/api/tests/test_evaluation.py`.
