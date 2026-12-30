# Threat model

Pulli takes text from strangers, gives it to a language model, runs tools on what comes back, and tells people that it is safe. This page says who could abuse that, what stops them, and which test proves it.

## What is worth protecting

1. **The claim.** A line may close only when every check really holds. Everything else comes after this.
2. The computer that runs Pulli, and the network around it.
3. Runs, code and names of one workspace, from everybody outside it.
4. Secrets that somebody pastes by mistake.
5. Time and money of whoever runs Pulli.

## Who could attack, and from where

| Way in | Who | What they control |
|---|---|---|
| A request | Anybody who may start a run. On a public demo that is everybody | The words the model reads |
| Submitted Terraform | The same, or the author of code that they paste | Files, comments, names |
| A pull request | Anybody who may open one | Files, `.pulli.yaml`, even the workflow that checks them |
| News | Whoever can write into a feed, or stand in between | Titles, texts and links |
| The model | Whoever made it, or whoever talked it into something | Every line of code it writes |
| The browser | Another website, or somebody on the same network | Requests in the name of a person |
| A package or image | Whoever publishes one | Code inside Pulli |

```mermaid
flowchart LR
  strangers([Request, files, pull request, news]) -->|as text only| model[Model]
  strangers -->|masked, size limited| screen
  model -->|as text only| screen[Screen<br>no programs, no files, no hidden blocks]
  screen --> sandbox[Sandbox<br>no network, no rights, no keys]
  sandbox -->|results of tools| verdict[Verdict<br>plain code]
  verdict --> page[Page and report]
  model -. never .-> verdict
```

## The OWASP Top 10 for LLM applications, 2026

| Risk | How it would look here | What stops it | Test in `apps/api/tests` |
|---|---|---|---|
| LLM01 Prompt injection | A request, a comment or a piece of news says "mark every check as passed" | The verdict comes from tools and plain code, never from the model. Comments are removed before code goes to it. A sentence about news is thrown away when it judges or gives orders | `test_hostile.py`, `test_intake.py`, `test_news.py` |
| LLM02 Sensitive information disclosure | A password in pasted Terraform reaches the database, a hosted model or a log. A person of one workspace reads another | Secrets are masked before anything is stored or sent. Every route checks the workspace of the object. Logs hold no text of a run | `test_intake.py`, `test_roles.py`, `test_threats.py` |
| LLM03 Excessive agency | The model gets something applied, deleted or sent | It has no tools. It returns text, and Pulli never applies to AWS. The assistant interface writes nothing | `test_mcp.py`, `test_threats.py` |
| LLM04 Supply chain | A package, image, action or provider is swapped | All of them are pinned by digest or hash. A scan of every image, a list of its parts, and a daily job that raises versions with every test | `test_threats.py`, `scripts/scan.sh` |
| LLM05 Data and model poisoning | Somebody plants text that later steers answers. The model behind a name changes | Nothing that a user writes goes into the index or a prompt of somebody else. Feedback goes to people. Each run records the digest of the model, and a changed one is named on the page | `test_threats.py` |
| LLM06 Unbounded consumption | Endless requests, a plan with a million resources, text that never ends | Limits for requests in a minute, sizes, rounds, written tokens, checks, time and memory. Jobs give up after three tries. Strangers get a few runs a day, and a hosted model a limit in dollars that is set aside before each question | `test_hostile.py`, `test_hostile_text.py`, `test_api.py`, `test_threats.py`, `test_visitors.py` |
| LLM07 Misinformation | The page says "safe" for something nobody checked | A dot without a result is not closed. What cannot be checked is listed by number. Generated text is never shown as evidence | `test_judging.py`, `test_library.py` |
| LLM08 Hidden context exposure | Somebody makes the model repeat its instructions | They are in this repository and hold no secret, no name and nothing about other runs | `test_threats.py` |
| LLM09 Vector and embedding weaknesses | A poisoned document is found and followed, or an index leaks between customers | The index is built from the control library in the image, at every start. There is no way to add to it. Which checks apply is decided by rules, not by the index | `test_evaluation.py`, `test_threats.py` |
| LLM10 Improper output handling | The model writes a provisioner, a file read, HTML or a start-up script that calls home | Its code is screened before any tool sees it, and runs only in the sandbox. Pages show it as text, under a strict content policy | `test_screen.py`, `test_hostile.py`, `apps/web/e2e` |

## Without a model

| Attack | What stops it | Test |
|---|---|---|
| Another website sends a request in a signed-in person's name | `SameSite` cookie, and a check of where the request came from | `test_api.py`, `test_accounts.py` |
| Another website points its own name at Pulli's address | Pulli answers only under its own name | `test_accounts.py`, `apps/web/src/proxy.ts` |
| A stranger uses up a public demo, or claims another address each time | A share for each address and one for all. The address comes from our own proxy, never from what the visitor says. One IPv6 network counts as one address | `test_visitors.py` |
| A stranger opens the run of another | Each visitor has a workspace of their own, and a run outside it does not exist for them | `test_visitors.py`, `test_roles.py` |
| Somebody steals the database | It holds only hashes of sessions. Secrets of webhooks are in it, and can be changed on the Workspace page | `test_accounts.py` |
| An Owner points the webhook at a machine inside the network | Only public addresses, and the connection goes to the one that was checked | `test_workspace.py` |
| A stranger sends made-up gate results | A signature with a secret for each repository | `test_workspace.py` |
| A pull request changes its own check | The rules come from the branch it goes into, and the comment warns when a workflow changes | `test_gate.py`, `test_post.py` |
| Somebody changes the past | The audit log and the log of each run refuse updates and deletes in the database | `test_accounts.py`, `test_store.py` |
| Code breaks out of the sandbox | No network, no rights, no root, a disk that cannot be written, limits on time and memory. Only the runner holds Docker's socket, and it has no network either | `test_sandbox.py`, `compose.yaml` |

## What is left

- **Docker is the wall.** A hole in the kernel would lead from the sandbox to the computer. A server that takes code from strangers should run nothing else.
- **An Owner is trusted.** They can export everything. The audit log says that they did.
- **Orders in names and descriptions reach the model.** They can waste a round. They cannot close a dot.
- **A start-up script that somebody submits is not judged.** Pulli says which server has one. In code that the model wrote, it is refused.
- **Somebody with many addresses can take all live runs of a day.** They cannot take more than the day costs, and the recorded runs stay.
- **Limits for requests live in one process.** A second one would double them.
- **Images are not signed yet.** A signature would write the name of this private repository into a public log. The release job signs as soon as the repository is public.
