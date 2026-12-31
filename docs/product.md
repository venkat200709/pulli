# Product brief

**Who it is for.** An engineer who needs a safe piece of AWS, and has to show why it is safe.

**The problem.** A language model writes Terraform in seconds, and most of it is open: in our benchmark, `qwen2.5-coder:7b` alone passed 5 % of 50 public prompts, and in 10 % every check held. Telling the model to follow the CIS benchmark did not help. Scanners find the holes, but they do not fix them, and they do not say when the work is done.

**What Pulli does.** It fixes the list of checks before it writes any code. It writes from tested files, checks with real tools in a closed sandbox, repairs what is open, and refuses a repair that breaks something else. Every check is a dot. The line around the dots closes only when all of them hold, and anybody can open the proof.

**What it does not do.** It never touches an AWS account. It never lets a model decide whether a check holds. It does not build everything: around its ten tested kinds of resources it adds what else was asked for, and it names what does not work out.

**How we know that it works.** The same requests go to the same model in four ways, and one judge counts. On 50 public prompts that nobody had read before, 39 % pass with Pulli and 2 % without. 93 % of what Pulli hands over plans and holds every check. Most of the rest lacks something the request asked for. On our own 50 prompts, which were used to improve Pulli, it is 99 % against 5 %.

**What it costs.** Nothing, on one's own computer with a local model.

**Next to it.**

| | Writes code | Checks it | Repairs it | Says what it does not cover |
|---|---|---|---|---|
| A model in a chat | yes | no | when asked | no |
| Checkov, Prowler, Security Hub | no | yes | no | in part |
| Pulli | yes | yes, with Checkov and own rules | yes, and never makes it worse | yes, by control number |

**What would prove us wrong.** People who save a stack and never open it again. A closed line on a stack that an auditor then fails. The feedback list and the exceptions show both.
