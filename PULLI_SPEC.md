# Build Pulli

This is the full specification. The copy in the repository, `PULLI_SPEC.md`, is always the current one. The Claude project instructions hold an older copy: where the two differ, follow the repository. The approved image is `docs/pulli-look.png` and the generator is `packages/kolam/kolam.js`. Re-read this spec at the start of every phase. Where it and your usual habits disagree, follow the spec.

The repository is `venkat200709/pulli`. It is private and already connected.

This is a real repository with a real backend. Do not build it as an artifact, a single HTML page or a mock.

## 1. What we are building

Pulli turns a plain-English infrastructure request into AWS Terraform that passes the CIS AWS Foundations Benchmark checks that apply to it, shows the evidence, and keeps watching afterwards. It retrieves the relevant controls, has a code LLM write the Terraform, checks the result with real tools, sends failures back for repair, and refuses any repair that makes something else worse.

It is the Gen AI and LLM course project of N. Venkatesan and Neethivendhan.T at Chennai Institute of Technology. Official title: "Secure Configuration Generation for Cloud Infrastructure Using Code LLMs on CIS Benchmarks".

Three people will judge it:
- An engineer who needs a safe stack and wants to know why each line is there.
- A review panel that will ask how every number was measured.
- A recruiter who gives the live demo about one minute.

Work to the standard of a principal engineer whose customers will audit this code. There is no chat transcript in this product. The code, the checks and the repair history are the interface.

## 2. The idea everything hangs on

"Pulli" (புள்ளி) is Tamil for dot. A sikku kolam starts as a grid of dots; one line then loops around every dot and closes on itself. It is drawn on the doorstep, the threshold of the house.

Pulli works the same way. Each dot is one CIS control on one resource, for example "Block Public Access on the orders bucket". A dot that holds earns its piece of the line. A failing one leaves a gap. When all of them hold, the line closes and the stack may pass the gate. If the world changes later and one stops holding, the line opens again.

Where this spec talks about a check in the interface, it means one of these dots. The rules for them:
- A dot holds only when every tool check mapped to that control holds on that resource.
- Fix the set of dots from the `IntentSpec` before code generation starts, so the drawing does not change during a round.
- If a repair adds a resource, its dots join at the start of the next round, never mid-round. Say why they appeared, and count them at the gate.
- Tool checks with no CIS control behind them, such as enhanced monitoring, appear separately as advice. They never become dots and never block the gate. The approved image was drawn before this rule, so its count of 24 is not a target.

This drawing is the live progress view, the status, the report seal, the pull request image and the app icon. Spend the design effort there and keep everything around it quiet.

`kolam.js` is already tested: every result is one closed line with exactly four arcs per dot. Use it as written. `kolam(n, seed)` returns `dots`, `arcs` and `loops`. Each arc has `dot`, the index of the check that owns it, and `pts`, cubic Bézier points in grid units, in drawing order. Draw an arc only while its check holds. Seed it from the run ID, and always print the run ID beside the seal, because two runs can share a pattern.

Credit the practice on the About page: kolam is a living art, drawn mostly by women at doorsteps across Tamil Nadu. Use its dot-and-line logic only, with no deities or religious symbols.

## 3. Where you are working

You are working in chats inside a Claude project. Check what the workspace can do before you plan, and keep the current answer in `docs/STATUS.md`.

Prove each kind of work where it can really run:

| Work | Where |
|---|---|
| Everything that can run here: app, API, database, Checkov, Terraform, containers, the emulator, screenshots, local model runs | This workspace |
| The same container work again, from a clean machine, and anything this workspace cannot reach | GitHub Actions |

- Do not plan any step that needs my laptop. Run the model in this workspace. If a download site is blocked, first look for an official source that is already allowed. If there is none, give me one complete list of sites to allow, once, with the exact place to add them.
- In phase 0, measure the model's real speed here and work out how long the full benchmark would take. If it is too slow, propose the best free way to run it before phase 4.
- I may run Pulli on my own Windows laptop later, so the finished product must start there with one command.
- Never report something as working unless it ran in one of these places. Say which one.
- GitHub is the source of truth, because each chat has its own workspace. Start every session by cloning. End it with all work merged into `main` and nothing left only in the workspace.
- The free GitHub plan has a limited number of Actions minutes for private repositories. Cache well, run only the jobs a change needs, and tell me if we are using them quickly.
- End every session by updating `docs/STATUS.md`: what works, what was proven and where, and what is next.
- If GitHub is not connected, stop and ask me to connect it.

## 4. The pipeline

Every stage is a typed function with its own tests, and every stage writes events to the run log.

1. **Understand.** Turn the request into a typed `IntentSpec`: required resources, data sensitivity, exposure, region, assumptions. Ask a question only when the answer changes the architecture, at most two. Otherwise list the assumption so the user can edit it.
2. **Retrieve.** Hybrid keyword and vector search over the control library, filtered by the resource types in the spec. Each record holds the control number per benchmark version, our own one-sentence summary, the mapped checks and one compliant snippet.
3. **Generate.** The code LLM writes Terraform using those records. Stream it.
4. **Screen.** Parse the HCL before any tool runs it. Reject providers off the allowlist, `external` and `http` data sources, provisioners, remote modules, hard-coded secrets and any `checkov:skip` comment.
5. **Validate.** `terraform fmt`, `init` from a local provider mirror, `validate`, then an offline plan exported as JSON with its unknown values resolved (section 6).
6. **Check.** Checkov and OPA/Conftest on the source and the plan, mapped to CIS controls.
7. **Repair.** Send back only the failing resource, its failed checks and their control records. Maximum three rounds. When the Terraform is not valid, send back the validation error and the block it names instead. That uses up a round, and its tab says "Did not validate".
8. **Prove.** Build the report, the seal and the evidence bundle.

### The repair rule
Accept a repair only if all three are true:
- It validates.
- No tool check that held now fails. This includes advice that has no CIS control behind it.
- Every resource required by the `IntentSpec` still exists and still does its job.

Otherwise discard it and record why. The third condition matters because the easiest way for a model to pass a check is to delete the resource or suppress the check. Show rejected repairs in the interface, for example: "Round 2 rejected: it deleted the log bucket".

### Four states for a check
- **Holds.**
- **Open.**
- **Not visible from code.** Many CIS controls concern the AWS account, such as root MFA, and Terraform cannot prove them. List them separately and never count them as passed.
- **Excepted.** A person accepted the risk, with a reason, an owner and an expiry date. The gate lets it through, but the line stays visibly open at that dot. When the exception expires, the check becomes open.

## 5. Live

Three things are live, and all three are real. Never fake movement: if nothing has changed, say when it was last checked.

### Live runs
Code, checks and repairs appear as they happen, streamed from the run log.

### Live signals
A background worker collects changes in the outside world that could affect saved stacks.

| Source | Why it matters | How |
|---|---|---|
| AWS Security Bulletins, `https://aws.amazon.com/security/security-bulletins/rss/feed/` | New issues in services our stacks use | Every 15 minutes |
| Checkov releases, `https://pypi.org/pypi/checkov/json` | New or changed checks | Every 30 minutes |
| Terraform AWS provider releases, GitHub API | Changed defaults and deprecations | Every 30 minutes |
| Prowler and AWS Security Hub control lists | Control mappings changed | Daily |
| Pull requests in connected repositories | Gate results | Webhook when deployed, polling in local development |

The first two answered on 29 December 2026. Prove the others in phase 0.

- Match a signal to stacks with plain rules on service, resource type and version. The model only writes a one-sentence summary of a matched signal. It never decides severity.
- AWS bulletins cover all Amazon software, so most will not concern us. Say "No saved stack is affected". Do not inflate them.
- A signal never changes a verdict by itself. Only re-running a check does.
- When Checkov, the provider or a mapping has a new version, open a pull request that raises our pinned version and runs every fixture. After we merge it, re-check all saved stacks. A stack that now fails opens its line, records why and sends a notification.
- Show the source, the publication time and the last successful check. If a source is down, say so and keep the last good data.
- Use timeouts, backoff, de-duplication and ETags. GitHub allows only 60 unauthenticated requests an hour, so use a token if one is set.
- Store the title, link, date and our own summary, never the full text. Treat fetched text as untrusted data.

### Live watch
Deploy an accepted stack to a local AWS emulator and watch it for drift, meaning a change made outside the code.

- While the watch screen is open, run a refresh-only plan about every 15 seconds. When something has changed, re-run the affected checks on the refreshed state. The line opens at that dot in front of the user.
- Show what changed, which control it breaks and when it was noticed. "Put it back" re-applies the approved code and the line closes.
- Include one control labelled as a demo, "Make this bucket public", so anyone can see it work.
- Default emulator: **AWS Emulator**, released by AWS in November 2026. It is free and needs no account. No prebuilt image is published, so build one from the Dockerfile in the AWS documentation, and do not use third-party images that carry its name. It needs about 2 GB of memory, loses its state on restart, and has telemetry on by default, so turn that off.
- AWS says not to use it to test security, because it does not evaluate policies the way AWS does. Use it only to detect configuration changes. Never present it as proof that a policy works.
- Its Terraform support varies by service. Prove S3 first, then add services one at a time, and list the unsupported ones in the interface.
- Offer LocalStack as a second adapter. It needs an auth token.
- Never connect to a real AWS account or ask for its credentials.

## 6. Facts to build on

Your training data may be out of date. Check current documentation before using a library or tool, and record the versions you pin.

- **CIS AWS Foundations Benchmark:** v7.1.0 is current, checked on 29 December 2026. Our college proposal names v5.0.0. Treat the benchmark as versioned data and support both, with v7.1.0 as default. Control numbers change between versions, so key our records by our own stable slug.
- **Control text is licensed.** Never commit the CIS PDF or its wording. Store the control number, our own summary and a link. Work from the public Security Hub and Prowler lists, so I do not have to download anything. If the PDF is ever used, it stays in the git-ignored `private/` folder.
- **Checkov does not give you the CIS mapping.** Its `benchmarks` field came back empty in our test of 3.4.20. Build and own `controls/mapping.yaml`. Cross-check it against AWS Security Hub's published v5.0.0 list and Prowler's open-source v7.1.0 mapping. Every entry needs one failing and one passing Terraform fixture that run in CI, a `proposed_by` field, and a `reviewed_by` field. You fill in `proposed_by`. Only Venkatesan or Neethivendhan may be named in `reviewed_by`, and only after they have really reviewed it. Leave it empty until then. An empty field does not block the build, but the Controls screen shows "Not yet reviewed by a person".
- **`checkov:skip` comments hide failures.** We confirmed this. That is why stage 4 rejects them.
- **Offline plan:** use dummy credentials with the AWS provider's `skip_*` settings. Proven in phase 0, with two additions recorded in `docs/decisions/0002-phase-0-results.md`:
  - `mock_provider "aws" {}` returns empty lists, so a stack that picks a zone or an image fails. A small server inside the sandbox answers the common read-only lookups instead, and refuses the rest by name.
  - A plan hides any value built from an ARN, such as most bucket policies. Resolve these with `terraform test` and `override_resource`, and copy back only the values that the code itself sets.
- **Terraform's licence is not a standard open-source one.** Check its terms for a hosted service. Keep the binary behind an adapter so OpenTofu can replace it.
- **Ollama can silently cut long prompts.** Set `num_ctx` explicitly and send `truncate: false`, so a prompt that does not fit is refused.
- **A fixed seed does not repeat a model run exactly.** Store every output with the run. Replays read the stored output and never call the model again.
- **The core path must run on a 16 GB laptop with Docker and no paid account.** Measure the memory it really uses.

### Keys and environment
- The core path needs no keys. Features that need one stay hidden until it is set.
- Read keys only from `.env`, which is git-ignored, or from the host's secret store. Commit a `.env.example` listing each variable, what it unlocks and where to get it.
- Never log a key, send it to the browser, or ask for one in chat.
- Give the public demo a daily spending cap on the hosted model. When it is reached, fall back to recorded runs, labelled as recorded.

## 7. Screens and features

**Studio**, the main screen
- The user's request is the page title and can be edited in place. Offer three real example requests. The user can also paste or upload existing `.tf` files to check and repair.
- Assumptions sit beside the request. Changing one re-runs from that stage.
- Code streams into the editor. Any line that satisfies or breaks a control has a dot in the gutter. Selecting it shows the control, the check, the evidence and the round that changed the line. Selecting a control highlights its lines.
- Round tabs, a diff between any two rounds, and a scrubber that replays the whole run.
- A map view of the resources. When a path exists from the internet to stored data, draw it.

**Live:** on the body, every saved stack with its own small kolam, open ones first. On the border, signals in time order. Selecting a signal draws a thread to each stack it touches. The watch view opens from a stack.

**Runs:** history, search, side-by-side comparison, read-only share links.

**Controls:** the full library with a version switch, showing which controls we check, which are not visible from code, and which we have not covered yet. Say so plainly.

**Benchmarks:** the results of section 10, down to each individual run.

**Gate**
- A GitHub Action that checks Terraform in a pull request, comments with the seal and the open checks, uploads SARIF, and blocks the merge while the line is open.
- The free GitHub plan cannot block merges or accept SARIF uploads on a private repository. Save SARIF as a build file until Pulli is public, and prove merge blocking in a public test repository.
- Treat pull request code as hostile: use `pull_request`, never `pull_request_target`, and expose no secrets.

**Workspace:** members and roles, exceptions waiting for approval, the audit log, connected repositories, one outgoing webhook for notifications, and data export and deletion.

**Everywhere:** a command palette, full keyboard use, exports to PDF, JSON and SARIF, a CLI with `pulli gen`, `pulli check` and `pulli fix`, and an MCP server exposing the same three actions.

**Landing page:** the first thing on it is a real recorded run playing back, with code arriving and the line forming. One sentence says what Pulli does and one button opens the Studio.

## 8. Look and feel

`docs/pulli-look.png` is the approved direction. Match its character; you do not need to copy it pixel for pixel.

**Concept:** a Kanchipuram silk has a body in one colour and a border in a strongly contrasting one, joined by a row of woven teeth. The app has the same structure: work happens on the body, evidence lives on the border.

| Token | Dark | Light | Use |
|---|---|---|---|
| body | `#36091A` | `#F6F1F3` | main ground |
| body-deep | `#27050F` | `#FFFFFF` | editor |
| body-raised | `#4A1226` | `#EBE2E5` | changed lines, selection |
| border | `#00343A` | `#00343A` | evidence panel, both themes |
| text | `#F8EEF1` | `#24070F` | text; on the border always `#F8EEF1` |
| muted | `#D9BAC4` | `#6B4450` | secondary text; on the border `#A9CFD1` |
| holds | `#3FD6CB` | `#00636A` | on the border always `#3FD6CB` |
| open | `#FFB52E` | `#8A4B00` | on the border always `#FFB52E` |
| repair | `#F58BE0` | `#961E82` | model activity; on the border `#F58BE0` |

- State colours mean state and nothing else. The primary button is solid text colour on the ground.
- Never show state by colour alone. Holds is a filled dot. Open is a ringed dot with the line broken. Not visible from code is a dotted ring. Excepted is a dot with a slash. Each has a word beside it.
- Separate areas by ground colour and thin rules. Corners are 4px.

**Type:** Anek Latin and Anek Tamil, with Martian Mono for code, self-hosted from the `@fontsource-variable` packages, which include the width axis. Headlines at weight 600 and width 112, interface text at width 100, dense tables at width 88, code at width 87. Sizes 40, 32, 24, 18, 17, 15. Sentence case throughout.

**Layout:** on wide screens the body takes about 65% and the border 35%, full height, with the toothed join between them. Below 900px the border becomes a strip at the top holding a small kolam and "3 of 24 checks are open", and expands on tap. Design the phone layout properly; the recruiter may open it there.

**Motion:** there is one physical idea, a line being laid down by hand.
- When a check holds, its four arcs draw in along the path over about 420ms.
- When a repair is rejected or a check stops holding, its arcs withdraw in about 240ms.
- When the last check holds, light travels once around the closed line and the border shifts from peacock towards lac and back, like silk turning. It happens once per run.
- Everything else takes 120 to 180ms, uses only transform and opacity, and can be interrupted.
- With reduced motion on, show the final state immediately.

**Graphics:** draw the kolam as SVG by default. Use one WebGL layer with a rice-flour grain for the landing playback and the closing moment, loaded only when needed, with SVG as the fallback.

**Words:** plain and specific. "3 of 24 checks are open", not "Compliance score: 87%". Buttons say what happens: "Close the last 3". Errors say what failed and what to do next.

**Leave out:** purple or blue gradients, glass panels, glowing blobs, grids of identical cards, emoji as icons, sparkle icons, Inter, Space Grotesk, scroll-triggered entrances, and invented testimonials, logos or statistics.

## 9. Architecture

- **Web:** Next.js App Router, React, strict TypeScript, Tailwind with the tokens above as CSS variables, Motion, Base UI for unstyled accessible controls, CodeMirror 6, React Flow with ELK layout, TanStack Query. Motion and TanStack Query join in phase 3, when a screen needs them (`docs/decisions/0006-studio.md`).
- **API:** FastAPI, Pydantic, async SQLAlchemy, Postgres. Procrastinate runs jobs and schedules on Postgres, so no Redis.
- **AI:** LangGraph for the pipeline and its repair loop, ChromaDB for retrieval, with the sentence-transformers model `all-MiniLM-L6-v2` on ONNX Runtime (`docs/decisions/0004-pipeline.md`). One model interface with two adapters: Ollama, and any OpenAI-compatible host. Models are configuration. Start with `qwen2.5-coder:7b`, then compare it with a newer small model that fits the laptop and one hosted model. Let the benchmark choose the default.
- **Checks:** Terraform, Checkov, OPA/Conftest.
- **Delivery:** Docker Compose for one-command local start, GitHub Actions, OpenTelemetry.

**A run is an append-only event log.** Each event has a run ID, sequence number, type, payload and time. The live view, page refresh, replay, share links, recorded demos and reports are all projections of that log. Stream it with server-sent events and resume from the last event ID. Signals and watches use the same log.

**Build one modular application plus workers.** No microservices, Kubernetes or Kafka. A senior team would not add them at this size. Record that decision and what would change it.

**Sandbox:** generated Terraform is untrusted code, and some of it can execute during a plan. Run stages 5 and 6 in a throwaway container with no network, a read-only filesystem, a non-root user, and CPU, memory and time limits. Bake the provider plugins into the image. The watch job uses a separate network that reaches only the emulator. Treat comments, names and file contents inside submitted Terraform as data, never as instructions to the model.

**Code style:** clean and minimal, with no comment lines. Put reasoning in short decision records under `docs/decisions/`.

## 10. The benchmark

This is what makes the project credible, so build it as carefully as the interface.

- **Prompts:** 50 of our own across S3, IAM, VPC, EC2, RDS, CloudTrail and KMS, plus a subset of IaC-Eval if its licence allows. Freeze the set before tuning anything. Hold out 20 that are never looked at while improving prompts.
- **Four arms on the same model and settings:** plain LLM; plain LLM told to follow CIS; with retrieval; with retrieval and repair. The second arm matters, because without it a reviewer can say a better prompt would have done the same.
- **Main measure:** secure and intact, meaning it validates, every applicable mapped check holds, and every required resource survives.
- **Also record:** valid rate, open checks per run, repairs rejected and why, tokens, time.
- Run each prompt at least three times per arm. Report 95% bootstrap intervals and paired comparisons.
- The Benchmarks page and README read from committed result files that carry run IDs. If a result does not exist, the page says it has not been run. Publish the failures too.

## 11. How a serious company would run it

Build these into the work from phase 1. Do not leave them for the end.

**Process**
- Short branches, small pull requests with a template, Conventional Commits, semantic versions, a changelog and tagged releases.
- You open, review and merge your own pull requests. Merge only when every CI job passes and you have re-read the full diff as a strict reviewer and fixed what you found. Never merge red, skip a test or weaken one to get it through.
- Tag `main` at the end of each phase, so any phase can be restored.
- A one-page product brief, an architecture page with diagrams, decision records and generated API documentation. A new developer goes from clone to running in 15 minutes.

**Access and audit**
- GitHub sign-in, workspaces and four roles: Owner, Engineer, Reviewer, Viewer. Enforce them in the API and test every role against every route.
- Nobody approves their own exception. Every approval, role change, export and deletion goes to an append-only audit log.
- Recorded runs on the public demo need no sign-in.

**Security**
- A threat model covering the generated code, submitted files, fetched feeds, pull requests and the model. Map it to the OWASP Top 10 for LLM Applications 2026, with a test for each risk that applies.
- Rate limits, strict content security policy, CSRF protection, secure sessions, and file size and type limits.
- In CI: secret scanning, dependency and container scanning, a software bill of materials, signed images with provenance, and third-party actions pinned by commit.
- Find and mask secrets in submitted Terraform before it is stored or sent to a hosted model, and tell the user what was masked.

**Reliability**
- Targets, measured on real runs: 99% of runs reach a final state, and an interrupted run resumes without repeating finished stages.
- Idempotent jobs, timeouts, bounded retries and a visible queue for failed jobs.
- If the model is down, checking uploaded Terraform still works. If a feed is down, everything else still works.
- Safe database migrations, automatic backups and a restore that has actually been tested.
- A load test that finds the real limit. Publish the number and what breaks first.

**Observability**
- One trace per run across every stage, structured logs with the run ID and no secrets, and metrics for speed, failures, queue length, tokens and cost.
- A few alerts that need action, each linked to a runbook. A public status page fed by real checks.

**Running the AI**
- Version prompts, models, settings and the retrieval index together. Every run records what it used, so any result can be reproduced.
- A small fixed evaluation runs on every pull request that touches prompts, models or retrieval, and blocks a regression.
- A model card stating what Pulli does badly.
- User feedback goes to a review list. It never goes straight into the held-out set.

**Release**
- Preview, staging and production with the same images, feature flags for unfinished work, and a rehearsed rollback.
- Pulli's own infrastructure is written in Terraform and must pass Pulli's own gate.

**Data and licences**
- A list of what is stored, why and for how long, plus working export and delete. No submitted code is used for training.
- A licence for our code and a generated list of third-party licences.

## 12. Quality bars

- **Speed:** landing page LCP under 2.0s on a throttled phone, INP under 200ms, CLS under 0.05, landing JavaScript under 180 KB compressed. Load the editor and map on demand. Show the first pipeline event within 300ms of submitting. Hold 60fps on a mid-range laptop.
- **Accessibility:** WCAG 2.2 AA. The kolam has an equivalent list that a screen reader can use, and live changes are announced without stealing focus.
- **Tests:** unit tests per stage, fixtures for every mapped check, property tests for the repair rule, contract tests for the API, and Playwright for the main journeys on phone and desktop. Include a hostile set: suppression comments, deleted resources, instructions hidden in comments and feed items, provisioners, oversized input. CI may use recorded model responses; the product never does, except in replays labelled as recorded.
- **Honesty:** no placeholder data, simulated results or buttons that do nothing. If something is unfinished, leave it out of the interface.

## 13. Phases

Finish each phase before starting the next. A smaller finished product beats a larger broken one. Phases 0 to 5 are the course submission. Phases 6 to 8 turn it into a portfolio product. If time runs short, stop at the end of a phase, never in the middle.

0. **Prove the risky parts.** An offline plan inside the sandbox, one Checkov result mapped to a CIS control, the kolam on screen, each live feed fetched once, one S3 bucket deployed to the emulator and its drift detected and re-checked, and five real prompts through the model in this workspace. Count how many dots an S3-only stack and a full stack really get. *Done when* a decision record states what worked, where, and with what timings.
1. **One thin slice.** S3 only, all eight stages, in the real Studio design, with CI, scanning, tracing and the event log in place. *Done when* a new user goes from request to closed line without help.
2. **Full control library, repair rule and hostile tests.** *Done when* every mapped check has both fixtures passing and every hostile case is caught.
3. **Full Studio.** Rounds, replay, map, runs, controls, phone layout, both themes. *Done when* the section 12 bars are met and measured.
4. **Benchmark.** *Done when* all four arms have run and the page shows real results.
5. **Live.** Signals, re-checking and watch. *Done when* a real feed item appears by itself, a version change re-checks saved stacks, and making a bucket public opens the line within 30 seconds.
6. **Gate, CLI, MCP and exports.** Ask me before creating the public test repository. *Done when* a real pull request there is blocked, repaired and merged.
7. **Production readiness.** The rest of section 11. *Done when* the role tests, restore test, load test and rollback have all been run and recorded.
8. **Landing page, public demo and documentation.** The demo plays recorded real runs, labelled as recorded, and allows a limited number of live ones. *Done when* a stranger understands the product within a minute, and a fresh clone starts with one command.

## 14. How to work

At the end of every phase, before you call it done:

1. Use the product as each of the three people in section 1. Take screenshots at 390, 820 and 1440 pixels in both themes and look at them closely.
2. Write the weaknesses you find in `docs/REVIEW.md`, worst first, with evidence. Ask of each part: is there a clearly better way to do this, and would I approve it in a colleague's review?
3. Fix them, then review again from the start. Stop when a complete pass finds nothing you would raise.
4. Do one last pass looking only for things to remove.

Then report in at most ten lines: what works, where it was proven, what you measured and how, and what is still weak. Do not wait for an answer. Start the next phase.

### Who does what
You do all the work: planning, code, tests, reviews, merges, fixes and documentation. Never hand me a task that you can do yourself. Do not ask me to approve plans, review code or run commands.

Make decisions yourself and record the important ones in `docs/decisions/`. If something in this spec turns out to be wrong or impossible, choose the closest alternative that keeps its intent, update the spec in the same pull request, and mention it in the phase report.

Stop and ask me only for:
- Spending money or using a paid plan.
- Signing in, creating an account, or adding a key. I do those myself, and never in chat.
- Allowing a blocked website.
- Creating any public repository, deploying publicly, or making this one public.
- Deleting data that git cannot restore.
- Dropping a phase, or a feature named in this spec.

When you need one of these, ask in one short message with the exact clicks, and keep working on everything that does not depend on it.

When a chat is getting long, finish the current piece, merge it, update `docs/STATUS.md`, and tell me to open a new chat in this project and send `continue`.

Before the course review, write `docs/VIVA.md`: the 25 questions a panel is most likely to ask, with answers in plain English that point to our real code and results.

## 15. Final reminder

When the project is finished and we have accepted it, remind me to change the `pulli` repository from private to public. That means after phase 8, or earlier if I say the project is finished. Do not change it yourself. Keep this as the last open item in `docs/STATUS.md` from the first session, and repeat the reminder in every later chat until I confirm it is done.

Before you remind me, check and report:
- No keys, passwords or tokens anywhere in the full commit history.
- No CIS PDF or copied CIS text anywhere in the history.
- A licence is in place, and the README is ready for recruiters.

Then give me the steps: repository Settings > General > Danger Zone > Change visibility > Public.

## 16. Start

Read `docs/STATUS.md` and continue from there, without waiting for approval.
