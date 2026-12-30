# 0015: Accounts, workspaces and roles

Date: 30 December 2026. Status: accepted.

| Decision | Reason | What would change it |
|---|---|---|
| Without the two GitHub values Pulli stays a program for one person, and refuses to start under an address that is not this computer | `docker compose up` must work without an account. An open Pulli on the internet must be impossible by accident | Nothing planned |
| Sign-in goes through a GitHub OAuth app with no scope, with PKCE and a state value. The token is used once and never stored | Pulli only needs to know who somebody is. A token that is not kept cannot leak | A feature that has to write to GitHub |
| A person must be added by an Owner before they can sign in. The first Owners stand in the settings | Whoever signs in first would otherwise own the place | Nothing planned |
| The session is a random value in a `__Host-` cookie. The database holds only its hash. It ends after 7 unused days, or 30 days at the latest | A copy of the database must not open anything. A session in the database can be ended at once, a signed token cannot | Nothing planned |
| Four roles map to four rights: read, build, review, own. Every route names the right it needs, and a test fails for a route that does not | One table to read, and one place to get wrong | A customer who needs a fifth role |
| The workspace of the object decides, not the one that is open in the browser. An object elsewhere answers "there is no such run" | A link from a colleague should just open. A refusal would confirm that the run exists | Nothing planned |
| `nobody approves their own exception` is a constraint in the database as well as a rule in the code | The spec makes it a promise, so one mistake in the code must not break it | Nothing planned |
| The audit log is written in the same transaction as the change. A trigger refuses updates and deletes | A change without its entry, or an entry without its change, would both be wrong | Nothing planned |
| Pages look away from what a role may not do. The server refuses it either way | A button that always fails is worse than no button. The page is never the guard | Nothing planned |
| A connected repository has its own address and secret, and only comments by GitHub's own bot count | The gate comments through GitHub's bot, and anybody can write a comment that looks like it | The gate gets its own GitHub App |
| The outgoing webhook may only go to a public HTTPS address once there is sign-in. The address is looked up once, and the connection goes to exactly that one | An Owner could otherwise make the server call machines inside its own network | Nothing planned |
| Rate limits live in the memory of the API process | There is one API process. Two would each allow the full number | A second API process |

## What is proven, and where

Sign-in met GitHub itself on 30 December 2026: Venkatesan created an OAuth app, signed in on the laptop, and became the first Owner. The tests use a stand-in (`apps/api/tests/recorded/github.py`), which checks the client, the secret, the return address and the PKCE value the way GitHub documents them. The incoming webhook has only been tried with messages in GitHub's documented form, signed with the secret.
