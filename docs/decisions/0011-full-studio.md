# 0011: The full Studio

Date: 29 December 2026. Status: accepted.

## Code that somebody submits

| Decision | Reason | What would change it |
|---|---|---|
| Submitted code is round 0 of an ordinary run, and passes the same screen, sandbox, checks and repair rule | One pipeline has one set of holes. Nothing is easier to get past because a person sent it | Nothing planned |
| Secrets are masked before the first write, and a masked line is refused with its number | The event log can never be changed, so a secret that gets in stays. Running code with a fake secret would check something else than what the user has | Nothing planned |
| The dots come from the first valid plan, not from the text | `for_each`, `count` and names from variables exist only in the plan | Nothing planned |
| Before the first repair, Pulli writes down what the stack does: the engine and readers of a database, versions, deletion rules, who may use what. A repair that loses one of these is rejected | A request names its jobs. Submitted code has only what it does today, and "close the line by breaking the shop" must not work | Nothing planned |
| An opening to the internet is not a duty | It is what the checks are there to close. An open web port that no control forbids stays | Nothing planned |
| The `terraform` block and the default AWS provider are set aside, and come back in the download | They pick a state backend and an account. Pulli checks without either | Nothing planned |
| For a control about one setting, the model gets the submitter's own block with that setting corrected. Examples for a resource in a loop follow the loop. The prompt ends with a numbered list of the blocks to return | With an example database beside theirs, the 7B model copied the example and lost the firewall and the user name. The rule rejected it three times. With their own block, a stack with 7 open checks closed in one round, and one with loops over two buckets and 10 open checks did too | A larger default model, if the benchmark shows that it needs less |
| Every control is tested on the secure stacks written once, with `count` and with `for_each` | Checkov could not follow a loop from a bucket to its public access block, so a safe bucket stayed open for ever. Pulli's own rule replaces that check | Nothing planned |
| A check without a repair is a run too | It has the same log, evidence, map and link. "Close the last 3" starts a repair from it later | Nothing planned |

## The pages

| Decision | Reason | What would change it |
|---|---|---|
| Replay feeds the recorded events to the same function that draws a live run | Nothing on screen can differ from what happened. Waits are cut to under a second and the whole is kept between 5 and 40 seconds, but the clock shows the real time | Nothing planned |
| The map is worked out by the API from the Terraform plan, with the rules that also judge the jobs | The page would need a second set of rules for who reaches what, and the two would disagree | Nothing planned |
| The map shows a right that could be used, also one with a condition. A job counts only a right that surely works | A map that misses a way in is worse than one that shows a way too many. A job that is only maybe done is not done | Nothing planned |
| When the stack holds a service that Pulli cannot follow, such as a load balancer, the map names it and promises nothing | "No way leads to stored data" would be a guess | More services that Pulli can read |
| The map says in words what it draws, and its picture is hidden from screen readers | A graph read out node by node helps nobody. The list and the sentence hold everything the picture does | Someone who uses a screen reader and wants more |
| ELK places the map in a worker, and React Flow draws it | The layout never blocks typing or scrolling. Both load when the map opens | Nothing planned |
| Changes are marked by ground colour, a bar and a line through what is gone, not in red and green | Those colours would read as states | Nothing planned |
| A share link is a random address of 32 characters that can be ended. It leads to the run and to nothing else | Accounts come in phase 7. Until then, whoever can open Pulli can open every run, and the link only matters once they cannot | Accounts |
| Lists are read with TanStack Query, and the scrubber moves with Motion | 0006 kept both out until something needed them. Neither is part of the start page | Nothing planned |
| The search opens with Ctrl+K and is the menu on a phone | One place for pages, runs and what the page on screen can do | Nothing planned |

## Known limits

- Of the ready-made AWS policies, the map knows the five that open S3 or everything. It cannot read what others allow.
- Modules from elsewhere, `.tf.json` files and a second AWS provider are refused. Since 0.9.0, modules in the same folder and files with values are read. A variable needs a value.
- Submitted files are joined into one while Pulli works, with a comment that names each file. The download has the files apart again.
- A stack with more than 400 dots is refused, because nobody could read its pattern.
- A bucket that has its own policy gets an example with only the missing statement. The model must keep the others, and the rule rejects a round that loses what the stack did.
