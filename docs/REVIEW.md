# Review

Weaknesses found by using Pulli as its three users: an engineer, a review panel and a recruiter. Worst first. Each entry says what was seen, not what was expected.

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
| 2 | With benchmark v5.0.0 no control covers public principals, so an open key policy shows up only as advice | Phase 2 |
| 3 | A request that names who may read the files, such as another account, is not tracked as a requirement | Phase 2 |
| 4 | A bucket that receives S3 access logs cannot use a KMS key as its default, and Pulli does not ask about that | Phase 2 |
| 5 | A fault in our own tools during validation is reported as a fault in the code | Phase 2 |
| 6 | Terraform, its providers and Conftest are built with an older Go that has known holes. No newer releases exist yet. The sandbox has no network | Take new releases when they come |
| 7 | A bucket can use a key from outside the stack. Pulli cannot read the policy of that key, and does not say so | Phase 2 |
| 8 | The grain on the line is an SVG filter, not the WebGL layer from the spec | Phase 8, with the landing page |
