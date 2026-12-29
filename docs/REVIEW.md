# Review

Weaknesses found by using Pulli as its three users: an engineer, a review panel and a recruiter. Worst first. Each entry says what was seen, not what was expected.

## Phase 2, 29 December 2026

Pulli ran on requests that the model had not seen, and its Terraform was read line by line.

### Found and fixed

| # | What was wrong | How it was seen | What changed |
|---|---|---|---|
| 1 | A group got rights on a bucket name that does not exist. Every check held, and the group could have read nothing | A real run: a bucket for sales reports and a group that reads it | Rights must point at a bucket of the stack or at one the request names, and also at its key. The model sees the right address in its example |
| 2 | For a server with a database, the model wrote the server and forgot its firewall, its role and most of the network. Two repairs did not bring them back | The first real run beyond storage | The model gets one whole tested file for each part and returns it whole. A network that nobody asked for comes from Pulli |
| 3 | The model changed finished files: it let in an invented account, and wrote a key policy open to everyone | Real runs for logs, invoices and contracts. The checks caught all of them | It sees the numbers of the controls and not their texts, which read like orders |
| 4 | Two servers that "share a folder" got no folder, and nothing said so | A real run | More words count, and the page names whatever was left out |
| 5 | A bucket that the request only mentions was built again | A real run: a role for an existing bucket | A bucket that belongs to somebody already is not built. The page says that it is not part of the stack |
| 6 | A private server could still be reached through a second network card, an extra firewall or a default public address | Reading the check against the ways into a server | Each of them now opens the line, with tests |
| 7 | A condition that matches everybody counted as a limit, and a role could be used by every GitHub user | Writing policies as an attacker would | Wildcards and variables no longer count, and an open sign-in provider is a stranger |
| 8 | Any comment in Terraform was refused as a hidden block, since phase 1 | A property test with ordinary comments | Comments are allowed. Orders to a checker are still refused |
| 9 | A script or a failed test that had drawn a seal never returned. The worker was not affected: it stops in under a second | A small script that did not return, and then timing the worker | The drawing engine is closed when the process ends, with a test |
| 10 | Code that needs too much memory looked like a fault in Docker | A plan with a very large count | The run names the cause, and the model gets it as a problem to fix |
| 11 | A setting that the stack has, encryption, was listed as left out, and a closed line said that nothing was missing beside a list of what was left out | Looking at the screenshots of a finished run | Words that belong to a part do not count, and the sentence points at the list |
| 12 | A database asked for "in one zone and easy to delete" got two zones and deletion protection, and the page did not say so | A real run for a cheap test database | The page names a wish that the checks forbid as left out: one zone, easy deletion, no encryption |

### Still open

| # | Weakness | Plan |
|---|---|---|
| 1 | A server gets no rights on a bucket in the same stack. The page says so, but many requests need it | Phase 3 |
| 2 | Nobody has reviewed the control mappings. The page says so beside each check | Venkatesan and Neethivendhan |
| 3 | Every server in a stack may reach every database and folder in it | Phase 3, as a fact that can be changed |
| 4 | When a request asks for AES256 instead of a managed key, the repair undoes it. The page shows the open check and its repair, but does not say that the request was overruled | Phase 3 |
| 5 | A stack of five parts takes nine minutes on a computer without a graphics card | Phase 4 measures it, also with a hosted model |
| 6 | The start-up script of a server is not read | Phase 7, with the threat model |
| 7 | Terraform, its providers and Conftest are built with an older Go that has known holes. No newer releases exist yet. The sandbox has no network | Take new releases when they come |

## Phase 1, 29 December 2026

### Found and fixed

| # | What was wrong | How it was seen | What changed |
|---|---|---|---|
| 1 | The model wrote an encryption key whose policy let anyone on AWS manage it, and no control looked at key policies | A real run for a contracts bucket | A new check on the policy of the key a bucket uses, with three fixtures. The control text now says that a key needs no policy of its own |
| 2 | After an invalid draft, the model repeated the same mistake and rewrote the rest of the stack from memory | The same run, round 1 | The repair now shows only the broken blocks, with a pattern that is known to work |
| 3 | A stack without something the user asked for was labelled "all hold" | Reading the page code against the event log | The page lists what is missing, and the tab says how much |
| 4 | "You did not say how long to keep files", although the request said that nothing is ever deleted | The same run | Requests that say files must stay are recognised |
| 5 | A failing check showed only its ID | Using the evidence list as an engineer | Each failing check says what it found |
| 6 | The model step showed only a counter for minutes | Waiting for real runs | After 20 seconds the page says why it can take minutes |
| 7 | The live page did not come back after the API had stopped | Stopping the API during a run | It connects again and continues from the last event |
| 8 | A closed line said that the stack may pass the gate, and there is no gate yet | Reading the page as a panel member | It says what is proven instead |
| 9 | The web image held npm, with 17 serious known holes, and Pulli never uses it | The image scan in CI | npm is not in the image any more |
| 10 | A policy, key, versioning or deletion rule written inside the bucket block was not seen. A public policy there passed, and versioning there was called missing | Opening an earlier draft, and then reading the rules for what they skip | The rules and the job checks read both places, with three new fixtures that must fail |
| 11 | An earlier draft with open checks said that every check holds, because the sentence described the whole run | Opening the first draft of a closed run | The sentence describes the draft on screen |
| 12 | A request to keep old versions and delete everything after a year closed, although the old versions would have stayed for ever | A run with a request the model had not seen, and then reading its Terraform | Such a bucket must also delete old versions, the job check proves it, and the page says how long they are kept |

### Still open

| # | Weakness | Plan |
|---|---|---|
| 1 | Nobody has reviewed the control mappings. The page says so beside each check | Venkatesan and Neethivendhan |
| 2 | With benchmark v5.0.0 no control covers public principals, so an open key policy shows up only as advice | Fixed in phase 2 |
| 3 | A request that names who may read the files, such as another account, is not tracked as a requirement | Fixed in phase 2 |
| 4 | A bucket that receives S3 access logs cannot use a KMS key as its default, and Pulli does not ask about that | Fixed in phase 2 |
| 5 | A fault in our own tools during validation is reported as a fault in the code | Fixed in phase 2 |
| 6 | Terraform, its providers and Conftest are built with an older Go that has known holes. No newer releases exist yet. The sandbox has no network | Take new releases when they come |
| 7 | A bucket can use a key from outside the stack. Pulli cannot read the policy of that key, and does not say so | Fixed in phase 2 |
| 8 | The grain on the line is an SVG filter, not the WebGL layer from the spec | Phase 8, with the landing page |
