# Architecture

Everything runs in containers on one machine. The numbers of the decisions lead to [the reasons](decisions).

```mermaid
flowchart LR
  person([Person]) --> web
  gate([Pull request]) --> action[GitHub Action]
  terminal([Terminal, assistant]) --> cli[pulli]
  subgraph pulli [Compose]
    web[web<br>Next.js] --> api[api<br>FastAPI]
    api --> db[(db<br>Postgres)]
    worker[worker<br>stages of a run] --> db
    worker --> model[ollama<br>language model]
    worker -- socket --> runner[runner<br>starts containers]
    backup[backup] --> db
  end
  runner --> sandbox[sandbox<br>Terraform, Checkov, Conftest<br>no network]
  runner --> emulator[emulator<br>AWS on this computer<br>no network]
  action --> sandbox
  cli --> sandbox
  worker -. news .-> sources([AWS, Checkov, Prowler, Security Hub])
```

With `compose.demo.yaml`, a proxy stands in front of `web` and brings HTTPS. The model is then a hosted one, and `worker` asks it within a limit for each day. [0017](decisions/0017-demo.md)

| Part | What it may do | What it may not do |
|---|---|---|
| `web` | Draw pages, pass requests to `api` | Reach the database |
| `api` | Read and write the database, queue work, ask GitHub who somebody is | Run a tool, ask the model |
| `worker` | Run the stages, ask the model, read the news | Start a container itself |
| `runner` | Start two kinds of containers | Reach any network. It holds Docker's socket, so nothing else talks to it but the worker, over a file |
| `sandbox` | Plan and check one stack, for at most two minutes and 2 GB | Reach any network, write to its disk, become root |

## A run

A run is a list of events in the database, and nothing else. Each step reads the state out of the list and adds to it. That is why a run can stop anywhere and go on, why the page can show it live, and why it can be replayed. [0004](decisions/0004-pipeline.md), [0005](decisions/0005-api-and-worker.md)

```mermaid
sequenceDiagram
  participant P as Page
  participant A as api
  participant D as Postgres
  participant W as worker
  participant M as Model
  participant S as Sandbox
  P->>A: request
  A->>D: run, first event, job
  A-->>P: ID of the run
  P->>A: follow the run
  W->>D: take the job
  W->>M: read the request into facts
  W->>D: facts, and the fixed list of checks
  loop at most four rounds, then at most four that add what else was asked for
    W->>M: write or repair
    W->>W: screen the code
    W->>S: plan
    W->>S: check
    W->>D: what holds and what is open
    D-->>A: news of each event
    A-->>P: draw it
  end
  W->>D: seal, evidence, end
```

## Where things live

| Folder | What |
|---|---|
| `apps/api/src/pulli` | `pipeline.py` and `stages/` are a run. `api/` is what the web talks to. `live/` looks after saved stacks. `accounts/` knows people. `gate/`, `cli.py` and `mcp.py` are the ways in without a page. `benchmark/` measures. `operations/` watches Pulli itself |
| `apps/web/src` | `app/` are the pages, `components/` what is on them, `run/` turns events into what a page shows |
| `controls` | The CIS controls, their mapping to tools, our own rules, tested Terraform for each kind of resource, and a passing and a failing example of each control |
| `demo` | Recorded runs, as event logs with their files. The API reads them at its start and serves them like its own |
| `infra` | The images for the sandbox, the emulator and backups, the alerts, the public demo, and a server on AWS |
| `packages/kolam` | The drawing |

The API describes itself in [`apps/api/openapi.json`](../apps/api/openapi.json). [The pages of it](api.md) are written from that file.
