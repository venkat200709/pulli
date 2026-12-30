# Changelog

## Unreleased

### Added

- The first slice: a request for S3 storage becomes checked Terraform, with four CIS controls.
- The Studio, on phone and desktop, in a dark and a light theme.
- Repair rounds that can never open a check that was closed.
- Every CIS control of v7.1.0 and v5.0.0 is sorted: 32 are checked, and the rest say why not, on the page and in the report.
- Requests for servers, databases, networks, shared folders, audit trails, keys, roles, groups and password rules.
- Another AWS account can be named as a reader, by its number.
- Checks for keys, IAM, servers, firewalls, networks, databases, shared folders and audit trails.
- An evidence file for every run, with the code, the results and checksums.
- Terraform that somebody already has can be pasted or uploaded, checked and repaired. Secrets in it are masked before anything is stored.
- Replay of a whole run, changes between any two rounds, and a map that shows every way from the internet to stored data.
- A list of runs with search, two runs side by side, and links that share a run for reading only.
- The full list of controls with both versions, and a search over everything with Ctrl+K.
- Servers may use the buckets of their stack, and the page lets you choose which server reaches which database.
- One command that starts everything with Docker Compose.
- Details that a request names are built: how many servers, a move to Glacier after some days, public and private subnets over the zones, a network without the internet, the alias of a key and the account that may use it.
- A benchmark of four ways to use the same model on 70 requests, with two models so far, with a page that shows every run, and a judge that is tested with a good answer to each of our own 50.
