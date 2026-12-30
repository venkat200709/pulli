# Pulli

Pulli writes AWS Terraform from a plain request, checks it against the CIS AWS Foundations Benchmark with real tools, repairs what fails, and shows the proof for every check.

![The first page of Pulli: a request on the left, the Terraform it became, and a kolam whose line has closed because all checks hold](docs/pulli.png)

In Tamil, a *pulli* is a dot. A kolam is a line drawn around dots, and it is only finished when the line closes. Here every check is a dot, and the line closes when all of them hold.

## In one minute

- **The model writes, and never judges.** The checks are fixed before any code is written. Checkov and our own OPA policies decide, in a container without a network. The page shows the line of code behind every result.
- **Measured against the same model without Pulli.** On 50 public requests that nobody had read before, the share that is secure and complete goes from 5 % to 35 %. On our own 50 it goes from 5 % to 99 %. [The numbers](#does-it-help) come with their intervals, and with every run that failed.
- **It never makes things worse.** A repair that opens a closed check, or drops something you asked for, is rejected.
- **It works on pull requests.** [Here GitHub refused to merge](https://github.com/venkat200709/pulli-gate/pull/1) while four checks were open, and `pulli fix` repaired the code.
- **It runs on a laptop,** with a small open model, without an account, a key or AWS access.
- **It is run like a product:** accounts and four roles, an audit log, tested backups, alerts with runbooks, a [threat model](docs/threats.md) with a test for each risk, and a release that is rehearsed forwards and back.

Python with FastAPI, LangGraph and Postgres. TypeScript with Next.js. Terraform, Checkov, OPA and Docker. [How it fits together](docs/architecture.md), and [25 questions about it with answers](docs/VIVA.md).

## Start it

You need Docker with Compose, 16 GB of memory and about 25 GB of free disk space. On Windows and macOS, install Docker Desktop.

```
git clone https://github.com/venkat200709/pulli.git
cd pulli
docker compose up --build
```

Then open <http://localhost:3000>. A recorded run plays there at once. The first start builds the images and downloads a language model of 4.7 GB, which took GitHub's machines four and six and a half minutes. The page says when it is ready. If your connection breaks for longer, run the last command again. It goes on where it stopped.

No account, key or AWS access is needed, and Pulli never connects to an AWS account. To use another model or port, copy `.env.example` to `.env`.

`docker compose down` stops it and keeps your runs.

## How a request becomes a closed line

1. **Understand.** The model turns the request into a short list of facts. You can change each of them.
2. **Find the controls** that apply. They are fixed before any code is written.
3. **Write** the Terraform.
4. **Screen** it for anything that could run code or read secrets.
5. **Validate** it with Terraform in a throwaway container without a network.
6. **Check** it with Checkov and with our own OPA policies, there as well.
7. **Repair** what is open, at most three times. Pulli puts its own tested blocks back first, and asks the model only when that is not enough. A repair that opens a closed check, or drops something you asked for, is rejected.
8. **Add** what else you asked for, once the line is closed. An addition stays only if nothing opens. What does not work out is named, with the reason.
9. **Prove** it: the code, the evidence for every check, and checksums, in one file.

It has tested files for S3, EC2, RDS, EFS, VPC, IAM, KMS and CloudTrail, and tested examples for 40 more parts, such as a load balancer, a function or a queue. Any other resource of the AWS provider is written from its description alone. When no check looks at a part, Pulli says so. Its library has 32 checks for 31 of the 94 CIS controls, and names the ones it cannot check.

You can also give it Terraform that you already have, under "Check your own Terraform". It is checked and repaired the same way, a repair may not take away what the stack does today, and secrets are masked before anything is stored. Every run can be replayed, compared with another one, and shown as a map of who reaches what.

## After the line closes

Save a finished stack, and the page Live looks after it.

- **It is checked again** when Terraform, the AWS provider, Checkov or Pulli's own checks change. If a check breaks, the line opens, says why, and can send a message to Slack or any other address.
- **The news is read** from AWS security bulletins, Checkov, the AWS provider, Prowler and Security Hub. Rules decide which saved stacks a piece of news touches. News never opens a line, only a check does.
- **It can run on an emulator** on your computer, where Pulli looks at it every 15 seconds. Press "Make this bucket public" and the line opens within 30 seconds, with what changed and who could read the files. "Put it back" closes it again.

An emulator shows which settings are there. It does not prove that AWS would refuse a visitor.

## With other people

To let strangers try it, `scripts/demo.sh` starts [a public demo](docs/demo.md) behind HTTPS, with recorded runs, a few live ones for each visitor, and a limit in dollars for each day.

Without further settings Pulli is for one person, on one computer. With [sign-in through GitHub](docs/accounts.md) it has workspaces with four roles: Owner, Engineer, Reviewer and Viewer. An Engineer can ask to accept a risk for some time, and somebody else has to approve it. The line stays open at that dot, and the audit log keeps who did what.

## Where you already work

- **On a pull request.** A GitHub Action checks the Terraform that changed, comments with the seal and the open checks, and blocks the merge while a check is open. [Set up the gate](docs/gate.md).
- **On the command line.** `pulli check` a folder, `pulli fix` it in your own files, or `pulli gen` a new one. [The command line](docs/command-line.md).
- **In an assistant.** `pulli mcp` offers the same three actions over the Model Context Protocol, so an assistant can check its own Terraform before you see it.
- **On paper.** Every run can be downloaded as a PDF, as JSON, as SARIF, or whole with its checksums.

## Does it help

The same requests go to the same model, with and without Pulli. A run passes when its Terraform plans, every check that applies holds, and everything the request names is there. The share of runs that pass, with its 95 % interval:

<!-- numbers:start -->
| | 50 public prompts nobody had read | 40 public prompts used to improve Pulli | 50 prompts of our own used to improve Pulli |
|---|---|---|---|
| `qwen2.5-coder:7b` alone | **5 %** (0 to 12) | **10 %** (2 to 19) | **5 %** (1 to 9) |
| `qwen2.5-coder:7b` with Pulli | **35 %** (22 to 48) | **39 %** (25 to 53) | **99 %** (96 to 100) |

The first measurement, with an earlier Pulli and other prompts:

| | 20 prompts kept aside | 30 prompts used to improve Pulli | 20 public prompts |
|---|---|---|---|
| `qwen2.5-coder:7b` alone | **3 %** (0 to 8) | **6 %** (0 to 12) | **10 %** (0 to 25) |
| `qwen2.5-coder:7b` with Pulli | **75 %** (55 to 95) | **87 %** (73 to 97) | **20 %** (5 to 40) |
| `mimo-v2.6:9b` alone | **0 %** (0 to 0) | **0 %** (0 to 0) | **3 %** (0 to 10) |
| `mimo-v2.6:9b` with Pulli | **60 %** (40 to 80) | **70 %** (53 to 84) | **22 %** (5 to 40) |
| `openai/gpt-oss-120b` alone | **20 %** (5 to 40) | not asked | not asked |
| `openai/gpt-oss-120b` with Pulli | **75 %** (55 to 90) | not asked | not asked |
<!-- numbers:end -->

- The 50 public prompts that nobody had read are the fair test. Our own prompts and the known public ones were used to improve Pulli, so they flatter it.
- Of what Pulli hands over for the unread prompts, 94 % plans and passes every check that applies. What is missing is parts: a second network, a service it does not know, or a detail. In at least four of the 50, the public check wants names or values that the request never gives.
- What Pulli does after its first draft now adds 15 points on the unread prompts. Before version 0.9.0 it added next to nothing.
- In the first measurement, the small model with Pulli passed as many of the prompts kept aside as a hosted one with 120 billion parameters. Without Pulli, the large one is better.
- `qwen2.5-coder:7b` is the default model. The newer `mimo-v2.6:9b` fits the same laptop, passes fewer prompts and takes longer.
- The judge knows the controls that Pulli checks, and no others.

The page Benchmarks shows every single run, also the failed ones. [How it is measured](benchmark/README.md) has all four ways, and says what the judge can and cannot see.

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
| [Running Pulli for others](docs/operations.md), [a public demo](docs/demo.md), [accounts and roles](docs/accounts.md), [runbooks](docs/runbooks) | Who keeps one running |
| [Threat model](docs/threats.md), [model card](docs/model-card.md), [what Pulli keeps](docs/data.md) | Who has to trust it |
| [Spec](PULLI_SPEC.md), [status](docs/STATUS.md), [review notes](docs/REVIEW.md) | Who wants to see what is planned, what works and what is weak |

## Licence

[Apache License 2.0](LICENSE). [Other people's work in Pulli](docs/third-party.md) has its own.
