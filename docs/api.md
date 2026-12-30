# The API

This page is written from the code by `python -m pulli.api.export`. [`openapi.json`](../apps/api/openapi.json) holds every field of every answer.

- Everything is JSON. A refusal has a `message` and a `next_step`, both in plain words.
- A run answers at once with its ID and goes on by itself. Follow it with its `stream`, which sends every event since the one named in `Last-Event-ID`.
- With sign-in, a call needs the cookie of a signed-in person. **Who** names the roles that may make it.
- A public demo also lets visitors without an account start a few runs a day, and read their own.
- A page of another website cannot call it, and nobody gets more than 600 answers in a minute.

## Runs

| Call | What | Who | Takes |
|---|---|---|---|
| `POST /api/runs` | Create run | Owner, Engineer | `request`: text<br>`benchmark`: text, optional |
| `POST /api/runs/check` | Check code | Owner, Engineer | `files`: list of File<br>`benchmark`: text, optional<br>`repair`: yes or no, optional |
| `POST /api/runs/{run}/repair` | Repair run | Owner, Engineer |  |
| `POST /api/runs/{run}/revise` | Revise run | Owner, Engineer | `intent`: IntentSpec |
| `POST /api/runs/{run}/answer` | Answer run | Owner, Engineer | `question`: text<br>`choice`: text |
| `POST /api/runs/{run}/continue` | Continue run | Owner, Engineer |  |
| `DELETE /api/runs/{run}` | Delete run | Owner |  |
| `GET /api/runs` | List runs | Every member | `words`: text, optional<br>`found`: `closed` or `open` or `unfinished`, optional<br>`before`: text, optional<br>`limit`: number, optional |
| `GET /api/runs/{run}/share` | Read share | Every member |  |
| `POST /api/runs/{run}/share` | Share run | Owner, Engineer |  |
| `DELETE /api/runs/{run}/share` | Stop sharing | Owner, Engineer |  |
| `GET /api/runs/{run}/stack` | Read saved | Every member |  |
| `POST /api/runs/{run}/stack` | Save run | Owner, Engineer |  |
| `POST /api/runs/{run}/feedback` | Give feedback | Every member | `about`: `code` or `check` or `missing` or `unclear` or `other`<br>`words`: text |
| `GET /api/runs/{run}/log` | Run log | Every member |  |
| `GET /api/runs/{run}/stream` | Run stream | Every member | `after`: number, optional<br>`last-event-id`: number, optional |
| `GET /api/runs/{run}/map/{number}` | Run map | Every member |  |
| `GET /api/runs/{run}/{kept}` | Download | Every member | `kept`: `evidence.zip` or `report.json` or `report.sarif` or `report.pdf` |

## Saved stacks

| Call | What | Who | Takes |
|---|---|---|---|
| `GET /api/stacks` | Live view | Every member |  |
| `GET /api/stacks/{stack}` | Read stack | Every member |  |
| `DELETE /api/stacks/{stack}` | Remove stack | Owner, Engineer |  |
| `PUT /api/stacks/{stack}/home` | Name home | Owner, Engineer | `repository`: text<br>`folder`: text, optional |
| `POST /api/stacks/{stack}/check` | Check stack | Owner, Engineer |  |
| `POST /api/stacks/{stack}/repair` | Repair stack | Owner, Engineer |  |
| `POST /api/stacks/{stack}/watch` | Watch stack | Owner, Engineer |  |
| `POST /api/stacks/{stack}/exceptions` | Ask exception | Owner, Engineer | `dot`: text<br>`reason`: text<br>`owner`: number<br>`expires`: text |

## Watches on the emulator

| Call | What | Who | Takes |
|---|---|---|---|
| `POST /api/watches/{watch}/wish` | Wish | Owner, Engineer | `wish`: `make_public` or `put_back` or `stop`<br>`resource`: text, optional |
| `GET /api/watches/{watch}/log` | Watch log | Every member |  |
| `GET /api/watches/{watch}/stream` | Watch stream | Every member | `after`: number, optional<br>`last-event-id`: number, optional |

## Exceptions

| Call | What | Who | Takes |
|---|---|---|---|
| `POST /api/exceptions/{exception}/decision` | Decide exception | Owner, Reviewer | `approve`: yes or no<br>`answer`: text, optional |
| `POST /api/exceptions/{exception}/end` | End exception | Every member |  |

## Links that show one run

| Call | What | Who | Takes |
|---|---|---|---|
| `GET /api/shared/{token}/log` | Shared run log | Anybody |  |
| `GET /api/shared/{token}/stream` | Run stream | Anybody | `after`: number, optional<br>`last-event-id`: number, optional |
| `GET /api/shared/{token}/map/{number}` | Run map | Anybody |  |
| `GET /api/shared/{token}/{kept}` | Download | Anybody | `kept`: `evidence.zip` or `report.json` or `report.sarif` or `report.pdf` |

## Recorded runs

| Call | What | Who | Takes |
|---|---|---|---|
| `GET /api/recorded` | List recorded | Anybody |  |
| `GET /api/recorded/{recording}/log` | Recorded run log | Anybody |  |
| `GET /api/recorded/{recording}/stream` | Run stream | Anybody | `after`: number, optional<br>`last-event-id`: number, optional |
| `GET /api/recorded/{recording}/map/{number}` | Run map | Anybody |  |
| `GET /api/recorded/{recording}/{kept}` | Download | Anybody | `kept`: `evidence.zip` or `report.json` or `report.sarif` or `report.pdf` |

## The workspace

| Call | What | Who | Takes |
|---|---|---|---|
| `GET /api/workspace` | Read workspace | Every member |  |
| `PUT /api/workspace` | Rename workspace | Owner | `name`: text |
| `POST /api/workspace/new` | Open workspace | Owner | `name`: text |
| `POST /api/workspace/members` | Add member | Owner | `login`: text<br>`role`: `owner` or `engineer` or `reviewer` or `viewer` |
| `PUT /api/workspace/members/{person}` | Change role | Owner | `role`: `owner` or `engineer` or `reviewer` or `viewer` |
| `DELETE /api/workspace/members/{person}` | Remove member | Owner |  |
| `POST /api/workspace/leave` | Leave | Every member |  |
| `GET /api/workspace/audit` | Audit log | Owner, Reviewer | `before`: number, optional |
| `POST /api/workspace/repositories` | Connect repository | Owner | `name`: text |
| `DELETE /api/workspace/repositories/{repository}` | Disconnect repository | Owner |  |
| `PUT /api/workspace/webhook` | Change webhook | Owner | `url`: text |
| `PUT /api/workspace/keep` | Change keeping | Owner | `days`: number |
| `GET /api/workspace/export.zip` | Export | Owner |  |
| `DELETE /api/workspace` | Delete workspace | Owner | `name`: text |
| `GET /api/workspace/exceptions` | List exceptions | Every member |  |
| `GET /api/workspace/feedback` | List feedback | Owner, Reviewer |  |
| `POST /api/workspace/feedback/{number}/settle` | Settle feedback | Owner, Reviewer |  |
| `GET /api/workspace/work` | List work | Owner |  |
| `POST /api/workspace/work/{job}/again` | Try again | Owner |  |
| `DELETE /api/workspace/work/{job}` | Drop work | Owner |  |

## Your account

| Call | What | Who | Takes |
|---|---|---|---|
| `GET /api/me` | Me | Anybody |  |
| `DELETE /api/me` | Forget me | Anybody |  |
| `POST /api/me/workspace` | Turn to | Anybody | `workspace`: text |

## Sign-in

| Call | What | Who | Takes |
|---|---|---|---|
| `GET /api/sign-in` | Sign in | Anybody | `then`: text, optional |
| `GET /api/sign-in/done` | Signed in | Anybody | `code`: text, optional<br>`state`: text, optional |

## Sign-out

| Call | What | Who | Takes |
|---|---|---|---|
| `POST /api/sign-out` | Sign out | Anybody | `everywhere`: yes or no, optional |

## Controls

| Call | What | Who | Takes |
|---|---|---|---|
| `GET /api/library` | Library | Anybody |  |

## Benchmark

| Call | What | Who | Takes |
|---|---|---|---|
| `GET /api/benchmarks` | Benchmarks | Anybody |  |
| `GET /api/benchmarks/{name}/{run}` | Benchmark run | Anybody |  |

## GitHub

| Call | What | Who | Takes |
|---|---|---|---|
| `POST /api/github/{repository}` | Github tells | Anybody |  |

## Status

| Call | What | Who | Takes |
|---|---|---|---|
| `GET /api/status` | Read status | Anybody |  |

## Health

| Call | What | Who | Takes |
|---|---|---|---|
| `GET /api/health` | Health | Anybody |  |

## Health check of the container

| Call | What | Who | Takes |
|---|---|---|---|
| `GET /api/live` | Live | Anybody |  |
