# The public demo

A demo is a Pulli that strangers may use without an account. They can watch recorded runs as often as they like, and start a few of their own.

## What a visitor sees

| Page | What is there |
|---|---|
| `/` | A recorded run that plays by itself, and a field to try one's own request |
| `/recorded` | The recorded runs. Each opens as an ordinary run, with its replay, code, checks and evidence, and says when it was recorded and on what |
| `/studio` | A run of one's own, with the number of runs that are left today |
| `/controls`, `/benchmarks`, `/status`, `/about` | What Pulli checks, how well it does, whether it works, and who made it |

A visitor cannot save a stack, share a run, watch an emulator, or see what another visitor does. `apps/api/tests/test_roles.py` tries every route as one.

## Start it

You need a server with Docker, 4 GB of memory and 30 GB of disk, an address that leads to it, ports 80 and 443 open, and a key for a hosted model. The model on the server itself would need 16 GB and take minutes for each run.

```
git clone https://github.com/venkat200709/pulli.git && cd pulli
scripts/demo.sh https://<address>
```

The script asks for the key once, without showing it, and keeps it in `~/.pulli/demo/settings.env`, which only you can read. It builds the images, fetches a certificate, starts everything, and asks the pages whether they work. Run it again after `git pull` to bring the demo to the new version. When that fails, it goes back by itself.

`docs/operations.md` describes backups, alerts and going back. The place is called `demo`.

## What it can cost

`infra/demo/settings.env` sets the limits, and `~/.pulli/demo/settings.env` can change them.

| Limit | As delivered |
|---|---|
| Runs from one address in a day | 3 |
| Runs of all visitors in a day | 20 |
| What the model may cost in a day | 0.10 US dollars. Before each question Pulli sets aside the most that the answer can cost, and asks nothing when that is more than what is left |
| Runs at the same time | 1. The others wait, and their page says so |

The model as delivered is `openai/gpt-oss-120b` at Groq. Its [free plan](https://console.groq.com/docs/rate-limits) takes 100 questions and 200,000 tokens a day, which is about 25 to 50 runs, and it costs nothing without a payment card. When Groq says that it is busy, Pulli waits up to two minutes, and then says so. When a limit is reached, the page says that no live runs are left for today and leads to the recorded ones.

`PULLI_GUEST_RUNS=0` in the settings keeps the recorded runs and lets nobody start one. A Pulli without a hosted model can do that too.

## Recorded runs

`demo/runs.yaml` lists them. The first one plays on the front page. Each folder holds the event log of a real run and its files, just as the database held them. Nothing in them was written or shortened by hand. The front page cuts the waits and shows the real time next to them.

To add one, let it finish, and write it out:

```
cd apps/api
PULLI_DATABASE_URL=postgresql+psycopg://pulli:pulli@<address of the database>:5432/pulli \
  uv run python ../../scripts/record.py <run>
```

Then give it a line in `demo/runs.yaml` that says what it shows.

## What to know before you open one

- What visitors write goes to the host of the model. The page names it next to the field. Secrets in submitted Terraform are masked before that.
- Runs of visitors are deleted after a day. [What Pulli keeps](data.md) has the details.
- The server runs Terraform on code from strangers. It does so in the sandbox, but run nothing else on that server. [The threat model](threats.md) says why.
