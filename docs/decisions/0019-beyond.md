# 0019: More than ten kinds of resources, repairs without the model, and modules

Date: 30 December 2026. Status: accepted.

The first benchmark showed three weak points. Pulli built ten kinds of resources and left the rest of a request out. Its repairs added next to nothing. Its gate blocked every stack that uses modules.

## What a request asks for beyond the ten kinds

| Decision | Reason | What would change it |
|---|---|---|
| The tested base comes first and must hold. What else was asked is added to it afterwards, in at most four rounds of its own | An addition that goes wrong can never cost a check that held | A model that writes everything rightly at once |
| Code looks for likely resources in the AWS provider's own list of types and settings. The model then picks among them in one short question | A 7B model that may name anything invents types. One that may only choose cannot | Nothing planned |
| What the model picks counts only when the request says it. Every telling word of the type must be there, numbers and texts must be the request's own, and something that is only read or used by a role is not built | On 45 real answers it named dozens of things that nobody had asked for | Nothing planned |
| An addition stays only if the stack still plans, nothing that held opens, every new check holds, and something that was asked for was added | The same rule as for repairs | Nothing planned |
| What does not work out is given up and listed under "Left out", with the reason | Somebody who reads "ready" must see what is missing | Nothing planned |
| 40 kinds have a tested example that plans in the sandbox and opens nothing. It also takes over when the model's version of an addition fails. Every other kind of the provider is built from its description only | The examples help most where a resource needs others beside it, such as a function with its role | A kind that people ask for often |
| An added part that no check looks at is named in the Studio, the terminal and the report | The CIS benchmark covers few of the added kinds. A closed line must not promise more | A larger library of controls |
| Account numbers, addresses and resource ids that stand in the code but not in the request are listed as values to replace | A 7B model writes `123456789012` where it knows nothing. Terraform plans it, and only `apply` would fail | Nothing planned |
| The port that everybody may use, the accounts that may take a role, and "read everything" are read from the request by code | The model copied the example and trusted a server instead of the auditors. Nothing noticed, because every check held | Nothing planned |

## Repairs

| Decision | Reason | What would change it |
|---|---|---|
| A draft that Pulli wrote gets its tested blocks back first, only the wrong ones and those that use them, then the whole tested stack. No model is asked | In the first benchmark a repair by the model added at most five points. The tested block is known to hold | Nothing planned |
| The model repairs only code that somebody submitted, additions, and what is still open after that | There the tested block is not the answer | Nothing planned |

## Modules in the gate and in `pulli check`

| Decision | Reason | What would change it |
|---|---|---|
| A module in the same repository is read as part of every stack that uses it. Each file goes through the same screen | The values that the stack gives decide whether a check holds | Nothing planned |
| A module from a registry or another repository is refused | Nothing may be downloaded while code is checked, and nobody has looked at that code | A way to pin and store such modules |
| `terraform.tfvars` and `*.auto.tfvars` are read. Other files with values are not | Terraform reads only these by itself. With others, the command that deploys decides | A line in `.pulli.yaml` that names the file |
| A stack with modules or files with values is checked and never repaired | One block can serve several stacks, so a repair for one can break another | Repairs that check every stack that uses the module |

## What it brought

The first measurement could not judge this work, because its prompts had shown what to change. So 50 more prompts were drawn by chance from IaC-Eval before the work began, and nobody read them until every answer was in. `qwen2.5-coder:7b` answered 140 prompts, each three times in four ways, which makes 1,680 runs. The runs were judged twice on different machines, and all 1,680 came out the same.

| Share of runs that pass | 50 public prompts nobody had read | 40 public prompts used to improve Pulli | 50 of our own used to improve Pulli |
|---|---|---|---|
| The model alone | 5 % | 10 % | 5 % |
| The model, told to follow CIS | 2 % | 8 % | 7 % |
| Pulli's first draft | 19 % | 26 % | 87 % |
| What Pulli hands over | 35 % | 39 % | 99 % |

- On the unread prompts Pulli wins on 17 of 50, loses on one and ties on 32. The intervals of the first and the last row do not touch.
- 94 % of what Pulli hands over there plans and holds every check, against 10 % for the model alone.
- What comes after the first draft adds 15 points on the unread prompts. In the first measurement the repairs added nothing there.

Afterwards the prompts that failed were read. 31 of the 50 never passed:

| Why | Prompts |
|---|---|
| A part or a setting that was asked for is missing or was built as something related, such as an Aurora cluster as a plain database | 19 |
| The file does not plan, because the model gave a setting a value that AWS does not know | 2 |
| The public check wants names or values that the request never gives | 4 |
| The bucket got a name that only starts as asked, because names of buckets are taken worldwide | 4 |
| Pulli does not open a database or a network to everybody | 2 |

One reader sorted them, and some prompts fail for two reasons. Whoever changes Pulli because of this list needs new prompts to judge the change.
