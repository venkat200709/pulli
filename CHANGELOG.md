# Changelog

## 0.11.1, 2026-12-31

### Added

- The benchmark has its fourth measurement: 0.10.0 and 0.11.0 on 50 public prompts that nobody had read. 0.11.0 passes 39 % of them, 0.10.0 34 %, and the model alone 2 %.

### Fixed

- "Auto snapshots" for a Lightsail server were left out.
- "A Memcached cluster" was sent back with a question.

## 0.11.0, 2026-12-31

### Added

- A server runs the system that the request names: Ubuntu, Debian, Red Hat, Windows Server or Amazon Linux 2.
- Functions and builds go inside the network when the request says so or when the database or cache they use is there, with a security group, the rights and a way in.
- A build project writes its logs, and keeps its results in the bucket when the request says so.
- A service that is named, such as Security Hub, App Runner or an SFTP server, is built also when the model missed it.
- Everyday words for one setting, counts such as "4 shards", and the values of a TXT record are taken as said.
- 86 more tested examples, from an SFTP server, a GraphQL API and App Runner to budgets, Security Hub, Batch jobs and Glue workflows. That makes 199.
- Pulli knows what serves a purpose: a login, mail from an own domain, a Docker image as a web service, a data warehouse, a firewall for a website, an API with a function, a static website, builds on every push, logs in one place, a safe place for a password.
- What belongs together is tied: an upload, a queue or an API calls its function, CloudFront reads its bucket, a load balancer reaches its containers, a web firewall guards what stands beside it, a pipeline starts its build, a data warehouse reads the files it loads.
- A server that is asked for with a public or an Elastic IP is open for HTTPS from the internet, and gets the address. Before, the address was attached to nothing.

### Changed

- Servers are tied to the load balancer in front of them, and the firewall lets it in. Each added part has a firewall group and a role of its own.
- A public load balancer stands in two zones, speaks HTTPS with a certificate, and has a way in from the internet. Plain HTTP stays when the request says HTTP or port 80.
- A queue that a function reads calls it.
- "Every night", "every 5 minutes" or "every day at 6 pm" starts the function, job or build that was asked for.
- An alarm watches the server that is there and reaches its topic. Glue jobs may use their files. Copies between buckets switch on versions and carry encrypted files.
- Settings that neither the tested example has nor the request asks for are dropped.
- An added part brings what ties it to its neighbour, such as the attachment of an address or the rights of a server's role.
- A Route 53 record points at the load balancer, distribution, site or address beside it, and a name that repeats another part becomes a link to it.
- Three Kafka brokers get a third zone.
- A size that nobody asked for is the tested one, and a data warehouse can be reached from inside the network.
- A backup plan names what stands beside it, and a rollout to the servers gets its stage and its rights.

### Fixed

- "Storage autoscaling" became a group of servers.
- A Redis cache was built as Memcached. It is a Redis group with encryption and a second node now, and a single Redis node when the request says "cache cluster".
- An added part sometimes borrowed the role or the firewall group of another part, which AWS would refuse.
- An SFTP server became a virtual machine.
- A function inside the network was named as left out although it was there.
- A function that was added kept the example's package name, `resize.zip`.
- "us-east2" was not seen as a region.
- A static website became a virtual machine, and "keep the password safe" a password policy.
- A queue beside a topic was forgotten, and nothing said so.
- A value that Terraform refuses deep inside a part, such as the threshold of a budget, was never corrected.
- Parts were named as left out that nobody had asked for, or that were there under another word.
- A second, empty network stood beside the tested one.

## 0.10.0, 2026-12-31

### Added

- Names, tags, address ranges and settings that a request writes down go into the code as written.
- Two of a kind: a second network with its own range, a second bucket, two users. Networks can be connected, and a NAT gateway can stand on its own.
- AWS's own policies are attached by name, except those that give full rights.
- An added function gets the right to the bucket, table, queue, topic or secret beside it, as far as the request says so.
- Tested examples for 73 more kinds, such as Neptune, DocumentDB, Elastic Beanstalk, Kafka, SageMaker, Glue, pipelines, flow logs and Route 53 records. That makes 113.

### Changed

- What Terraform refuses is corrected by code first, from Terraform's own answer and the provider's description. A setting that was asked for and had to go is listed under "Left out".
- A role trusts the service that uses it, and a role number that nobody gave becomes a real role.

### Fixed

- An Aurora cluster became a plain database, and a Lightsail or Elastic Beanstalk environment a server.
- A long list of allowed values was cut out of Terraform's answer, so the model never saw it.
- A part that is added alone brings the lookups, roles and other parts it points to. Before, a Lightsail instance without a network ended in a file that Terraform refuses.
- Blocks with a digit in their name, such as `ec2_attributes`, are read, also by the gate and `pulli check`.

## 0.9.0, 2026-12-30

### Added

- Pulli builds what a request asks for beyond its ten kinds, such as a queue, a function, a load balancer or a second subnet. It closes the line first and adds the rest afterwards, one step at a time. An addition that would open a check, or take something away, is not accepted.
- What could not be added is listed with the reason, in the Studio, the terminal and the report. So is every added part that no check looks at, and every value that nobody gave, such as a made-up account number.
- The request itself can say which port everybody may use, which accounts may take a role, and that a role or a group may read everything.
- `pulli check` and the gate read modules of the same repository, `terraform.tfvars` and `*.auto.tfvars`. Such stacks are checked, not repaired. Modules from a registry are still refused.
- A second measurement with 50 public requests that nobody had read before. `benchmark/README.md` has the numbers of both.

### Changed

- A draft that Pulli wrote gets its own tested blocks back before a model is asked to repair anything. That takes seconds.
- A request that names only things Pulli has no tested files for is built too, where it used to be refused.

### Fixed

- "Create the bucket, plus a role" built only the role.
- "Accounts 111122223333 and 444455556666 may read everything" became a role for a server.
- A parameter group, an option group or a scaling group is no longer taken for a group of people.
- A fault inside Pulli could leave a run waiting for ever. It now stops and says what happened.

## 0.8.5, 2026-12-30

### Fixed

- Claude held all 32 checks against three open sources, and every CIS number is right. Nine checks gave a wrong answer in rare cases. `docs/decisions/0018-mapping-check.md` has the list, and five questions for a person.
- An audit trail for one region, or a stopped one, no longer passes as a record of every stored file.
- Rights that a user or a group gets through `aws_iam_user_policy_attachments_exclusive` and `aws_iam_group_policy_attachments_exclusive` are seen.
- A key that rotates less than once a year is open, and so is a server whose instance profile has no role.
- A bucket or key policy that is limited to a fixed range of addresses no longer counts as open to everyone.
- The report says that encryption of every new disk is a setting of the account, which Pulli does not see.

## 0.8.4, 2026-12-30

### Fixed

- The first start and every update get through a connection that drops or stalls. Every download goes on where it stopped or tries again, and what has arrived is kept for the next start. Before, one stalled download ended everything, with "Could not find a version that satisfies the requirement uv".
- An update no longer downloads the model of the search again.

## 0.8.3, 2026-12-30

### Security

- ONNX Runtime, the library that runs the search over the controls, reports its use to Microsoft unless it is told not to. Pulli now tells it. No request and no code was in those reports, but `docs/data.md` says that nothing leaves the computer, and that was not true.

### Fixed

- `pulli fix` and `pulli gen` stopped with "Read-only file system" when Docker ran them with `--user`, which the guide asks for on Linux.
- Both say at once when they may not write to a folder. Before, `fix` said so after minutes of work.
- The pages about the gate still said that Pulli is not public and has no licence.

## 0.8.2, 2026-12-30

### Fixed

- A new Pulli with sign-in told its own owner to ask an Owner. It now says that there is none yet, and which line in `.env` makes one.
- The names in the top bar stay on one line at every width, also next to a long GitHub name.
- The Studio, the page for submitted code and the controls no longer scroll sideways on narrow phones.

## 0.8.1, 2026-12-30

### Added

- The images of a release are signed, now that the repository is public. A signature says which commit and which job built an image. `docs/operations.md` shows how to check one.

## 0.8.0, 2026-12-30

### Added

- A first page that plays a real run in under 20 seconds: the request, the code as it was written, the checks as they closed, and the time it really took.
- Recorded runs that anybody can open, replay and download, without an account and without a model.
- A public demo: visitors without an account start a few runs a day in a workspace of their own, which is deleted a day later. `scripts/demo.sh https://<address>` starts one behind HTTPS.
- A limit in dollars for what a hosted model may cost in a day. Pulli sets the most that an answer can cost aside before it asks.
- A page about the dots, the line, and who made Pulli.
- The line looks like rice flour in the moment it closes, drawn with WebGL.
- 25 questions about Pulli with short answers, for a course review.
- A list of the known holes in other people's images, with every pull request, and a job that starts Pulli from a fresh clone with the real model.

### Changed

- The Studio moved from `/` to `/studio`.
- A hosted model that is busy is asked again for up to two minutes, before a run stops.
- The time of a run starts when a worker takes it, not when it was asked for.
- News about "RDS" and "IAM" is matched to saved stacks also when AWS leaves "Amazon" or "AWS" out of the title.
- What is old is deleted every hour, not once a night.

## 0.7.0, 2026-12-30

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
- A benchmark of four ways to use the same model on 70 requests, with three models. A page shows every run, and the judge is tested with a good answer to each of our own 50.
- Live: finished stacks can be saved. They are checked again by themselves when Terraform, Checkov, the AWS provider or Pulli's own checks change, and a line that opens says why and can send a message.
- News from AWS, Checkov, the AWS provider, Prowler and Security Hub, matched to the saved stacks by rules. A line leads from each piece of news to the stacks it touches.
- A saved stack can run on AWS Emulator, or on LocalStack, and be watched there. A change made behind Terraform's back opens the line, and "Put it back" closes it.
- A gate on pull requests: a GitHub Action checks the Terraform that changed, answers with the seal and the open checks, and blocks the merge while the line is open. A person can accept a risk, with a reason, an owner and a last day.
- The command line: `pulli check`, `pulli fix` in your own files, and `pulli gen`.
- An MCP server, so that an assistant can use the same three actions.
- Every run can be downloaded as a PDF to read, and as SARIF for code scanning tools.
- Gate results of connected repositories appear on Live.
- A daily job that opens a pull request for each new tool version, with every test.
- Sign-in with GitHub, workspaces and four roles. Without the settings for it, Pulli stays a program for one person that answers on its own computer only.
- Exceptions: a person asks to accept the risk of an open check, with a reason, an owner and a last day, and somebody else decides. The line stays open at that dot.
- The Workspace page: members, repositories, the webhook, feedback, failed work, how long runs are kept, export, deletion, and an audit log that nobody can change.
- GitHub tells Pulli about gate results by itself. A saved stack can say which repository and folder it lives in.
- A status page for everybody, fed by a look at every part once a minute.
- A backup every day that counts only when it was restored into a second database and every table came out the same. `scripts/restore.sh` puts one back.
- Metrics, nine alerts, and a runbook for each of them.
- Every run says what made it: the version of Pulli, the model and its settings, the prompts, the controls and the search index.
- A small evaluation on each pull request that touches prompts, models or retrieval: eleven requests and twenty searches with known answers.
- Releases with one set of images for every place, a script that deploys and goes back by itself when the new version does not work, and `scripts/rollback.sh`.
- An own server on AWS as Terraform, behind Pulli's own gate.
- The Apache License 2.0, a list of every licence in the images, a model card, a threat model with a test for each risk, a list of what is stored and for how long, and first steps for a new developer.
- One person or address can send 600 requests and start 10 runs a minute.

### Changed

- `PULLI_REPOSITORIES` and `PULLI_WEBHOOK_URL` are gone. Both are set on the Workspace page.
- Pulli writes no start-up script for a server, and says so when a request asks for software on it. In somebody's own code it names each script, because no check reads them.
- The Studio says when a repair holds an example address, and what to put there.
