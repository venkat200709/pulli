# Pulli

Pulli turns a request in plain English into Terraform for AWS, checks it against the CIS AWS Foundations Benchmark, repairs what fails, and shows the proof for every check. In Tamil, a *pulli* is a dot. A kolam is a line drawn around dots, and it is only finished when the line closes. Here every check is a dot, and the line closes when all of them hold.

It builds with S3, EC2, RDS, EFS, VPC, IAM, KMS and CloudTrail, and says so when a request needs more than that. Its library checks 32 CIS controls, and names the ones it cannot check.

## Start it

You need Docker with Compose, 16 GB of memory and about 25 GB of free disk space. On Windows and macOS, install Docker Desktop.

```
git clone https://github.com/venkat200709/pulli.git
cd pulli
docker compose up --build
```

Then open <http://localhost:3000>. The first start builds the images and downloads a language model of 4.7 GB. The page says when it is ready.

No account, key or AWS access is needed, and Pulli never connects to an AWS account. To use another model or port, copy `.env.example` to `.env`.

`docker compose down` stops it and keeps your runs.

## How a request becomes a closed line

1. **Understand.** The model turns the request into a short list of facts. You can change each of them.
2. **Find the controls** that apply. They are fixed before any code is written.
3. **Write** the Terraform.
4. **Screen** it for anything that could run code or read secrets.
5. **Validate** it with Terraform in a throwaway container without a network.
6. **Check** it with Checkov and with our own OPA policies, there as well.
7. **Repair** what is open, at most three times. A repair that opens a closed check, or drops something you asked for, is rejected.
8. **Prove** it: the code, the evidence for every check, and checksums, in one file.

The model writes code. It never decides whether a check holds.

You can also give it Terraform that you already have, under "Check your own Terraform". It is checked and repaired the same way, a repair may not take away what the stack does today, and secrets are masked before anything is stored. Every run can be replayed, compared with another one, and shown as a map of who reaches what.

## After the line closes

Save a finished stack, and the page Live looks after it.

- **It is checked again** when Terraform, the AWS provider, Checkov or Pulli's own checks change. If a check breaks, the line opens, says why, and can send a message to Slack or any other address.
- **The news is read** from AWS security bulletins, Checkov, the AWS provider, Prowler and Security Hub. Rules decide which saved stacks a piece of news touches. News never opens a line, only a check does.
- **It can run on an emulator** on your computer, where Pulli looks at it every 15 seconds. Press "Make this bucket public" and the line opens within 30 seconds, with what changed and who could read the files. "Put it back" closes it again.

An emulator shows which settings are there. It does not prove that AWS would refuse a visitor.

## With other people

Without further settings Pulli is for one person, on one computer. With [sign-in through GitHub](docs/accounts.md) it has workspaces with four roles: Owner, Engineer, Reviewer and Viewer. An Engineer can ask to accept a risk for some time, and somebody else has to approve it. The line stays open at that dot, and the audit log keeps who did what.

## Where you already work

- **On a pull request.** A GitHub Action checks the Terraform that changed, comments with the seal and the open checks, and blocks the merge while a check is open. [Set up the gate](docs/gate.md).
- **On the command line.** `pulli check` a folder, `pulli fix` it in your own files, or `pulli gen` a new one. [The command line](docs/command-line.md).
- **In an assistant.** `pulli mcp` offers the same three actions over the Model Context Protocol, so an assistant can check its own Terraform before you see it.
- **On paper.** Every run can be downloaded as a PDF, as JSON, as SARIF, or whole with its checksums.

## Does it help

The same requests go to the same model in four ways. A run passes when its Terraform plans, every check that applies holds, and everything the request names is there. The share of runs that pass, with its 95 % interval:

<!-- numbers:start -->
With `qwen2.5-coder:7b`, each prompt 3 times, finished on 2026-12-29, 840 runs in [`benchmark/results/qwen2.5-coder-7b`](benchmark/results/qwen2.5-coder-7b/result.json):

| | 20 prompts of our own, kept aside while Pulli was improved | 30 prompts of our own, used to improve Pulli | 20 prompts from the public IaC-Eval data set |
|---|---|---|---|
| The model alone | **3 %** (0 to 8) | **6 %** (0 to 12) | **10 %** (0 to 25) |
| The model, told to follow CIS | **5 %** (0 to 10) | **9 %** (0 to 20) | **10 %** (0 to 25) |
| Pulli's first draft | **75 %** (55 to 95) | **86 %** (72 to 97) | **20 %** (5 to 40) |
| Pulli after its repairs | **75 %** (55 to 95) | **87 %** (73 to 97) | **20 %** (5 to 40) |

With `mimo-v2.6:9b`, asked not to think first, each prompt 3 times, finished on 2026-12-30, 840 runs in [`benchmark/results/mimo-v2.6-9b`](benchmark/results/mimo-v2.6-9b/result.json):

| | 20 prompts of our own, kept aside while Pulli was improved | 30 prompts of our own, used to improve Pulli | 20 prompts from the public IaC-Eval data set |
|---|---|---|---|
| The model alone | **0 %** (0 to 0) | **0 %** (0 to 0) | **3 %** (0 to 10) |
| The model, told to follow CIS | **0 %** (0 to 0) | **0 %** (0 to 0) | **0 %** (0 to 0) |
| Pulli's first draft | **60 %** (40 to 80) | **67 %** (50 to 82) | **20 %** (5 to 40) |
| Pulli after its repairs | **60 %** (40 to 80) | **70 %** (53 to 84) | **22 %** (5 to 40) |

With `openai/gpt-oss-120b`, asked to think only a little, each prompt once, finished on 2026-12-30, 80 runs in [`benchmark/results/gpt-oss-120b`](benchmark/results/gpt-oss-120b/result.json):

| | 20 prompts of our own, kept aside while Pulli was improved |
|---|---|
| The model alone | **20 %** (5 to 40) |
| The model, told to follow CIS | **20 %** (5 to 40) |
| Pulli's first draft | **70 %** (50 to 90) |
| Pulli after its repairs | **75 %** (55 to 90) |
<!-- numbers:end -->

- Pulli's tested files make the difference. The repairs add next to nothing here, because the first draft already holds.
- On the public prompts Pulli does less well. It builds a fixed set of parts and says what it leaves out, so `qwen2.5-coder:7b` alone gives people what they asked for more often there. Most of those files leave checks open.
- With Pulli, the small model on a laptop passes as many of the held-out prompts as a hosted one with 120 billion parameters. Without Pulli, the large one is better.
- `qwen2.5-coder:7b` is the default model. The newer `mimo-v2.6:9b` fits the same laptop, passes fewer prompts and takes longer.
- The judge knows the controls that Pulli checks, and no others.

The page Benchmarks shows every single run, also the failed ones. [How it is measured](benchmark/README.md) says what the judge can and cannot see.

## Work on it

| What | Command |
|---|---|
| Start with recorded model answers, in seconds | `docker compose -f compose.yaml -f compose.recorded.yaml up --build` |
| API and pipeline tests, in `apps/api` | `uv run pytest -m "not sandbox and not solutions and not emulator"`, `uv run pytest -m sandbox` and `uv run pytest -m emulator` |
| Web checks and tests, in `apps/web` | `pnpm check`, `pnpm test` |
| Browser journeys, in `apps/web`, with the recorded start | `pnpm journey` |

| Page | For whom |
|---|---|
| [Product brief](docs/product.md) | Who wants to know what Pulli is for, on one page |
| [Your first 15 minutes](docs/start-here.md), [architecture](docs/architecture.md), [API](docs/api.md), [decisions](docs/decisions) | Who wants to change it |
| [Running Pulli for others](docs/operations.md), [accounts and roles](docs/accounts.md), [runbooks](docs/runbooks) | Who keeps one running |
| [Threat model](docs/threats.md), [model card](docs/model-card.md), [what Pulli keeps](docs/data.md) | Who has to trust it |
| [Spec](PULLI_SPEC.md), [status](docs/STATUS.md), [review notes](docs/REVIEW.md) | Who wants to see what is planned, what works and what is weak |

## Licence

[Apache License 2.0](LICENSE). [Other people's work in Pulli](docs/third-party.md) has its own.
