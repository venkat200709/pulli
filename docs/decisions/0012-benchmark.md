# 0012: The benchmark

Date: 29 December 2026. Status: accepted.

`benchmark/README.md` says what is compared and what counts. This record says why.

## The prompts

| Decision | Reason | What would change it |
|---|---|---|
| 50 prompts of our own, frozen in one commit before the first answer, with what each one needs written beside it | A prompt that changes after its answer is known measures nothing | A second set, never an edit of this one |
| 20 of them held out, drawn by a fixed seed for each service | Pulli gets better on the prompts we look at. Only the others say if that holds | Nothing planned |
| 20 prompts from IaC-Eval, drawn by the same seed from the 93 whose reference answer plans and passes its own check with our pinned tools | Somebody else wrote them, with their own check, so they cannot be chosen to suit Pulli. Its licence, CC BY 4.0, allows it. 27 of its rows for our services no longer plan with version 6 of the provider, and 24 fail their own check, so no answer could pass them | A new version of the data set |
| The IaC-Eval prompts are asked as they are, also those for a service that Pulli does not build | Leaving them out would hide what Pulli cannot do | Nothing planned |

## The four arms

| Decision | Reason | What would change it |
|---|---|---|
| The two arms without Pulli get a careful system prompt: version 6 of the provider, one whole file, fixed values instead of variables, only the AWS provider | A weak opponent proves nothing. The rules are the ones that Pulli's own prompts have | Nothing planned |
| Pulli's first draft and its repaired draft come from one run | The difference between them is the repairs, without the luck of a second draft | Nothing planned |
| When Pulli asks its question about who reads the files, the answer is "private", except for the prompt that says the files are for everyone. The other arms cannot ask | The question is part of the product. The answer adds nothing that the prompt does not say | Nothing planned |
| Every arm runs three times on every prompt, with seeds 1, 2 and 3 | One run shows luck. The repeats are averaged for each prompt before anything is compared | More repeats, if the intervals are too wide to say anything |

## The first pass

All prompts were answered once before the real runs, and only the answers to the 30 open prompts were read.

| What it showed | What changed |
|---|---|
| Our prompt for the two arms without Pulli asked for a default value in every variable. The 7B model wrote broken Terraform because of it in 17 of 60 answers | Both prompts now ask for fixed values. All their answers were thrown away and asked again |
| Pulli refused to work with a strict hosted model, failed on names with a random part, and gave up when an error shows only once values are known | Fixed in Pulli, before anything was counted |
| Pulli passed over a detail of the request in 8 of 30 cases and said nothing | Pulli takes counts, names and periods from the words of the request, builds more of them, and lists the rest as left out |

After that, the prompts, the pipeline and the judge stay as they are until every run is done. The numbers of the 30 open prompts are kinder to Pulli because of this pass. The held-out prompts and those of IaC-Eval are the fair ones.

The runs of the held-out prompts were read only after this freeze. Whoever changes Pulli because of what they show needs a new set of held-out prompts for the next benchmark.

## What came out with qwen2.5-coder:7b

The numbers are in the README and on the page. This is how we read them.

- The tested files that Pulli shows the model make the difference. Telling the model to follow CIS does not, because its interval of the difference holds zero.
- The repairs add next to nothing with this model. The first draft already holds, and where it does not, most repairs did not plan. Repairs are for code that Pulli did not write, which phase 6 measures.
- On IaC-Eval, Pulli is better at being secure and worse at holding everything asked for. It builds ten kinds of resources, and those prompts ask for more. This is the first thing to improve after the plan is done.
- Pulli never wrote a password into a file. The model alone did in every group of prompts.

## What came out with gpt-oss-120b

A hosted model on the free plan of Groq, about 100 answers a day. So it got only the 20 held-out prompts, once each, and was asked to think only a little. Its intervals are wide.

- Alone it passes more prompts than the small models, and still leaves most of them insecure or incomplete. Telling it to follow CIS changes nothing here.
- With Pulli it passes as many held-out prompts as `qwen2.5-coder:7b` does. All five that it misses lack a part that was asked for. Three of them no model passes, because Pulli does not build that part.
- After the repairs every one of its files plans and every check holds.
- It writes a whole stack in about a second. That is the reason to choose a hosted model, and not the quality.

## The default model

`qwen2.5-coder:7b` stays the default. `mimo-v2.6:9b` is newer and fits the same laptop. Both got the same questions. A hosted model stays a choice in the settings, because requests would leave the computer.

- After Pulli's repairs, qwen is better on 9 of the 70 prompts and worse on 1. The interval of the difference does not hold zero. It also needs about a third less time for a run.
- mimo was asked not to think first. Thinking adds many more tokens, and a computer without a graphics card writes about four of them in a second.
- mimo alone hardly ever writes Terraform that plans. It makes up resources and settings, and when it is told to follow CIS it often writes until the limit of 3,072 tokens cuts it off. We asked the 18 open prompts where that happened in the first run again with twice the room. 14 were cut off again, and none of the 18 plans. The limit is not what makes it fail.

## The judge

| Decision | Reason | What would change it |
|---|---|---|
| One judge for all arms, which works out the checks that apply from the plan and never looks at names | Pulli's own pipeline knows the names in its files. A judge that knew them too would favour it | Nothing planned |
| A good answer to each of the 50 prompts was written by hand and passes, and each prompt's needs were held against the other 49 answers | A judge that nobody can satisfy, or that anything satisfies, measures nothing. This found one fault: trust in a sign-in provider made in the same file was not seen | Nothing planned |
| Comments are removed before anything runs. An input without a value gets one | A comment can switch a check off. A missing value is a matter of use and not of security | Nothing planned |
| A password in the file is counted but does not fail the run | No CIS control covers it, and the measure is about the controls. The page shows the count | Nothing planned |
| Code that runs programs, loads modules or reads from an account counts as not valid | Pulli never runs such code, and without an account nobody can check it. Reads that have one answer everywhere, such as the zones of a region or a machine image, are answered | Nothing planned |

## Where it runs

| Decision | Reason | What would change it |
|---|---|---|
| The model answers on GitHub's runners in `pulli-benchmark`. The pipeline, Terraform and the judge run where Pulli is developed | On one computer without a graphics card the model alone needs days. Runners are free for a public repository, and 20 work at once. The code of Pulli stays private | Nothing planned |
| A question is known by the hash of its text, model and settings. Pulli stops at a question without an answer, and goes on when the answer is there | An answer can never belong to another question. A changed prompt asks again by itself | Nothing planned |
| Result files are written once by a program and read by the page and the README | No number is typed by hand | Nothing planned |

A second measurement with other prompts followed on 30 December 2026, when Pulli had been changed because of the first. Its prompts are described in [the benchmark's guide](../../benchmark/README.md) and its result in [0019](0019-beyond.md). It ran on GitHub's runners alone, with the sandbox image of Pulli.

## Known limits

- The judge knows the controls that Pulli checks. It cannot see a weakness that no check looks for, in any arm.
- The 50 prompts of our own and their needs come from the people and the model that build Pulli. IaC-Eval is there because of that.
- The four arms do not cost the same. Pulli reads and writes more, and the page shows how much.
- Every answer may hold 3,072 tokens, in all four arms. Pulli asks for each part of a stack by itself, so its files can be longer.
- Model time is measured on shared runners and changes from one to the next. Tokens do not.
