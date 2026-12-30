# Accounts, workspaces and roles

As it starts, Pulli is for one person. It answers on the computer that runs it, asks for no sign-in, and whoever uses that computer can do everything. It refuses to start under any other address until sign-in is on.

## Switch sign-in on

1. On GitHub, open Settings, Developer settings, OAuth Apps, **New OAuth App**.
2. Homepage URL: the address of your Pulli, such as `https://pulli.example.com`. Authorization callback URL: the same address with `/api/sign-in/done` behind it. On your own computer that is `http://localhost:3000` and `http://localhost:3000/api/sign-in/done`.
3. Press **Generate a new client secret**.
4. Put these into `.env`, and leave the first line out on your own computer:

```
PULLI_PUBLIC_URL=https://pulli.example.com
PULLI_GITHUB_CLIENT=the client ID
PULLI_GITHUB_SECRET=the client secret
PULLI_OWNERS=your-github-name
```

5. Run `docker compose up --detach`. `docker compose restart` does not read `.env` again.

The people in `PULLI_OWNERS` become Owners of the first workspace when they sign in. Without that line nobody can get in. They add everybody else by GitHub name on the Workspace page. Somebody whom nobody added gets no further than the sign-in page.

Pulli asks GitHub for no right at all. It learns the number, the name and the display name of an account. It cannot see repositories or e-mail addresses, and it forgets GitHub's token as soon as it knows the name.

An address on the internet needs HTTPS. The web container speaks HTTP on port 3000, so put a proxy with a certificate in front of it and let it pass the `Host` header on. It must write the address of the visitor into `X-Forwarded-For`, as Caddy does by itself, because the limits count by address. Behind two proxies set `PULLI_PROXIES=2`. `compose.demo.yaml` holds one that fetches its certificate by itself.

## Workspaces

A run, its files and the stack saved from it belong to one workspace, and nobody outside can open them. Their address then answers as if they did not exist. The one exception is a link made with **Share**, which opens that one run for reading, to anybody who has it.

A person can be in several workspaces with a different role in each. An Owner opens another one on the Workspace page.

## Roles

| | Owner | Engineer | Reviewer | Viewer |
|---|---|---|---|---|
| Read runs, stacks, signals and exceptions, download evidence, give feedback | yes | yes | yes | yes |
| Start, repair and share runs, save, check and watch stacks | yes | yes | | |
| Ask for an exception | yes | yes | | |
| Decide on an exception, read the audit log, settle feedback | yes | | yes | |
| Members, repositories, webhook, how long data is kept, export, deletion, failed work | yes | | | |

**Visitors.** A [public demo](demo.md) lets people in without an account. Each gets a workspace of their own for a day, can start a few runs in it, read and download them, and nothing else. `PULLI_GUEST_RUNS` switches that on.

Every role and a visitor are tried on every route in `apps/api/tests/test_roles.py`. A route without a stated right fails that test. A role that is taken away counts at once, also for a page that is still open: it stops receiving news within 15 seconds.

## Exceptions

On the page of a saved stack, open a check that is open and press **Ask to accept this risk**. It needs a reason, a member who answers for it, and a last day, at most a year away. Another Owner or a Reviewer decides on the Workspace page. Nobody approves their own, which the database checks as well.

An accepted risk gets a slash through its dot, and the line stays open there. After its last day the check is open again, and the webhook says so.

The pull request gate has its own list of accepted risks, in `.pulli.yaml`, because it runs without a Pulli server. [How that works](gate.md).

## Connected repositories

With sign-in, this part is behind a flag, `PULLI_UNFINISHED=github-webhook`, because it has only met recorded messages and not GitHub itself.

Live shows the results of the [gate](gate.md) for the pull requests of a connected repository. After you connect one, the Workspace page shows an address and a secret. In the repository on GitHub, open Settings, Webhooks, Add webhook, enter both, choose `application/json`, and pick only the event **Issue comments**. Pulli takes a message only when its signature fits and GitHub's own bot wrote the comment.

A Pulli without sign-in cannot be reached by GitHub. It asks for the comments instead, every 15 minutes, or every 5 with `PULLI_GITHUB_TOKEN`.

On the page of a saved stack, say which repository and folder it lives in. Then a result of the gate for that folder leads to that stack.

## The audit log

It lists approvals, changes of roles and members, shared links, downloads, exports, deletions and changed settings, with who and when. The database refuses to change or delete an entry. It stays when a run or the whole content of a workspace is deleted.
