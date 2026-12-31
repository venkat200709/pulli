# Benchmark

This folder holds what the benchmark asks and what came out of it. The page Benchmark in Pulli reads the same files.

| Path | Content |
|---|---|
| `prompts.yaml` | 50 requests written for Pulli, with what each one needs. `held_out` names the 20 that nobody looked at before the first measurement |
| `iac-eval.yaml` | 20 requests from [IaC-Eval](https://huggingface.co/datasets/autoiac-project/iac-eval), version 1.1, by its authors, under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), with the check that belongs to each. Nothing in them was changed |
| `iac-eval-2.yaml` | 70 more requests from the same data set, drawn by chance for the second measurement. `held_out` names the 50 that nobody read while Pulli was improved |
| `iac-eval-3.yaml` | 50 more, drawn the same way after the second measurement. `held_out` names all of them, and `left_for_later` the ones that are still unread |
| `results/<name>/result.json` | The numbers of one model and the list of its runs |
| `results/<name>/runs/<prompt>.json` | Every run of one prompt, with its Terraform and what the judge found |

The first measurement asked the model on GitHub's runners and judged on another machine. The second one did both on the runners, with the same sandbox image. The questions to the model and its answers, word for word, are in the benchmark repository, which each result file names.

## What is compared

One model writes everything, with the same settings. Every prompt runs three times in each arm, with another seed each time.

| Arm | What the model gets |
|---|---|
| `plain` | The request |
| `told` | The request, and the instruction to follow the CIS AWS Foundations Benchmark v7.1.0 |
| `retrieved` | Pulli's first draft: its reading of the request, its controls and its tested Terraform, without a repair |
| `repaired` | What Pulli hands over: the same draft after its repairs and, since version 0.9.0, with what else the request asks for |

`retrieved` and `repaired` share one draft, so the difference between them is what Pulli does after it, and nothing else.

## Four measurements

The first one showed what Pulli did badly, and Pulli was changed because of it. From then on its prompts could no longer judge Pulli fairly. The second one, of 0.9.0, therefore had other groups. Its unread prompts were read afterwards to build 0.10.0, so the third one had 50 new ones, and both versions answered those. The fourth did the same for 0.10.0 and 0.11.0:

| Group | Prompts | Fair |
|---|---|---|
| New public ones, kept aside | In the fourth measurement the 50 in `iac-eval-4.yaml`, in the third the 50 in `iac-eval-3.yaml`, in the second the 50 under `held_out` in `iac-eval-2.yaml` | Yes. They were drawn by chance before the work began, and nobody read them until the answers of both versions were judged |
| Public ones, used to improve Pulli | In the third measurement the 20 of the first and all 70 in `iac-eval-2.yaml`, in the second 40 of these. The fourth has none | No |
| Our own, used to improve Pulli | All 50 in `prompts.yaml`. The fourth has none | No |

The 50 prompts of the fourth measurement are read now, and 0.11.1 fixes two faults that they showed. Another version needs a new draw. `iac-eval-4.yaml` names 82 prompts that are left for one.

## What counts

A run passes when its Terraform is secure and intact:

- it plans with Terraform and the AWS provider,
- every check that applies to a resource in the plan holds,
- everything that the request names is in the plan. For the prompts from IaC-Eval, their own check decides this.

One judge looks at all four arms and never at the names of resources. It removes comments first, so that nobody can switch a check off. It gives a value to an input that has none, and notes that. A password written into the file does not fail a run, but it is counted.

Code that runs programs, loads modules or reads from an account is not run, and counts as not valid.

The intervals hold 95 % of 10,000 draws. Whole prompts are drawn, not single runs, because three runs of one prompt say less than three prompts.

## What came out

The share of runs that pass, with its 95 % interval:

<!-- numbers:start -->
With Pulli 0.10.0 and `qwen2.5-coder:7b`, each prompt 3 times, finished on 2026-12-31, 2280 runs in [`results/qwen2.5-coder-7b-0.10`](results/qwen2.5-coder-7b-0.10/result.json):

| | 50 prompts from the public IaC-Eval data set, that nobody read before Pulli was measured | 90 prompts from the public IaC-Eval data set, used to improve Pulli | 50 prompts of our own, used to improve Pulli |
|---|---|---|---|
| The model alone | **5 %** (1 to 11) | **7 %** (3 to 13) | **5 %** (1 to 9) |
| The model, told to follow CIS | **4 %** (0 to 10) | **5 %** (1 to 9) | **7 %** (2 to 14) |
| Pulli's first draft | **16 %** (6 to 26) | **24 %** (16 to 34) | **88 %** (78 to 96) |
| What Pulli hands over | **34 %** (22 to 48) | **61 %** (51 to 71) | **99 %** (96 to 100) |

With Pulli 0.9.0 and `qwen2.5-coder:7b`, each prompt 3 times, finished on 2026-12-30, 1680 runs in [`results/qwen2.5-coder-7b-0.9`](results/qwen2.5-coder-7b-0.9/result.json):

| | 50 prompts from the public IaC-Eval data set, that nobody read before Pulli was measured | 40 prompts from the public IaC-Eval data set, used to improve Pulli | 50 prompts of our own, used to improve Pulli |
|---|---|---|---|
| The model alone | **5 %** (0 to 12) | **10 %** (2 to 19) | **5 %** (1 to 9) |
| The model, told to follow CIS | **2 %** (0 to 5) | **8 %** (1 to 18) | **7 %** (2 to 14) |
| Pulli's first draft | **19 %** (9 to 31) | **26 %** (13 to 40) | **87 %** (78 to 96) |
| What Pulli hands over | **35 %** (22 to 48) | **39 %** (25 to 53) | **99 %** (96 to 100) |

With an earlier Pulli and `qwen2.5-coder:7b`, each prompt 3 times, finished on 2026-12-29, 840 runs in [`results/qwen2.5-coder-7b`](results/qwen2.5-coder-7b/result.json):

| | 20 prompts of our own, kept aside while Pulli was improved | 30 prompts of our own, used to improve Pulli | 20 prompts from the public IaC-Eval data set |
|---|---|---|---|
| The model alone | **3 %** (0 to 8) | **6 %** (0 to 12) | **10 %** (0 to 25) |
| The model, told to follow CIS | **5 %** (0 to 10) | **9 %** (0 to 20) | **10 %** (0 to 25) |
| Pulli's first draft | **75 %** (55 to 95) | **86 %** (72 to 97) | **20 %** (5 to 40) |
| What Pulli hands over | **75 %** (55 to 95) | **87 %** (73 to 97) | **20 %** (5 to 40) |

With an earlier Pulli and `mimo-v2.6:9b`, asked not to think first, each prompt 3 times, finished on 2026-12-30, 840 runs in [`results/mimo-v2.6-9b`](results/mimo-v2.6-9b/result.json):

| | 20 prompts of our own, kept aside while Pulli was improved | 30 prompts of our own, used to improve Pulli | 20 prompts from the public IaC-Eval data set |
|---|---|---|---|
| The model alone | **0 %** (0 to 0) | **0 %** (0 to 0) | **3 %** (0 to 10) |
| The model, told to follow CIS | **0 %** (0 to 0) | **0 %** (0 to 0) | **0 %** (0 to 0) |
| Pulli's first draft | **60 %** (40 to 80) | **67 %** (50 to 82) | **20 %** (5 to 40) |
| What Pulli hands over | **60 %** (40 to 80) | **70 %** (53 to 84) | **22 %** (5 to 40) |

With Pulli 0.11.0 and `qwen2.5-coder:7b`, each prompt 3 times, finished on 2026-12-31, 600 runs in [`results/qwen2.5-coder-7b-0.11`](results/qwen2.5-coder-7b-0.11/result.json):

| | 50 prompts from the public IaC-Eval data set, that nobody read before Pulli was measured |
|---|---|
| The model alone | **2 %** (0 to 6) |
| The model, told to follow CIS | **3 %** (0 to 7) |
| Pulli's first draft | **25 %** (14 to 37) |
| What Pulli hands over | **39 %** (25 to 52) |

With Pulli 0.10.0 and `qwen2.5-coder:7b`, each prompt 3 times, finished on 2026-12-31, 600 runs in [`results/qwen2.5-coder-7b-0.10-fourth`](results/qwen2.5-coder-7b-0.10-fourth/result.json):

| | 50 prompts from the public IaC-Eval data set, that nobody read before Pulli was measured |
|---|---|
| The model alone | **2 %** (0 to 6) |
| The model, told to follow CIS | **3 %** (0 to 7) |
| Pulli's first draft | **27 %** (15 to 39) |
| What Pulli hands over | **34 %** (22 to 47) |

With Pulli 0.9.0 and `qwen2.5-coder:7b`, each prompt 3 times, finished on 2026-12-31, 600 runs in [`results/qwen2.5-coder-7b-0.9-third`](results/qwen2.5-coder-7b-0.9-third/result.json):

| | 50 prompts from the public IaC-Eval data set, that nobody read before Pulli was measured |
|---|---|
| The model alone | **5 %** (1 to 11) |
| The model, told to follow CIS | **4 %** (0 to 10) |
| Pulli's first draft | **14 %** (6 to 24) |
| What Pulli hands over | **23 %** (12 to 35) |

With an earlier Pulli and `openai/gpt-oss-120b`, asked to think only a little, each prompt once, finished on 2026-12-30, 80 runs in [`results/gpt-oss-120b`](results/gpt-oss-120b/result.json):

| | 20 prompts of our own, kept aside while Pulli was improved |
|---|---|
| The model alone | **20 %** (5 to 40) |
| The model, told to follow CIS | **20 %** (5 to 40) |
| Pulli's first draft | **70 %** (50 to 90) |
| What Pulli hands over | **75 %** (55 to 90) |
<!-- numbers:end -->
