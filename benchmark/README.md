# Benchmark

This folder holds what the benchmark asks and what came out of it. The page Benchmark in Pulli reads the same files.

| Path | Content |
|---|---|
| `prompts.yaml` | 50 requests written for Pulli, with what each one needs. `held_out` names the 20 that nobody looks at while Pulli is improved |
| `iac-eval.yaml` | 20 requests from [IaC-Eval](https://huggingface.co/datasets/autoiac-project/iac-eval), version 1.1, by its authors, under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), with the check that belongs to each. Nothing in them was changed |
| `results/<name>/result.json` | The numbers of one model and the list of its runs |
| `results/<name>/runs/<prompt>.json` | Every run of one prompt, with its Terraform and what the judge found |

The questions to the model and its answers, word for word, are in the benchmark repository, which each result file names.

## What is compared

One model writes everything, with the same settings. Every prompt runs three times in each arm, with another seed each time.

| Arm | What the model gets |
|---|---|
| `plain` | The request |
| `told` | The request, and the instruction to follow the CIS AWS Foundations Benchmark v7.1.0 |
| `retrieved` | Pulli's first draft: its reading of the request, its controls and its tested Terraform, without a repair |
| `repaired` | The same draft after Pulli's repairs |

`retrieved` and `repaired` share one draft, so the difference between them is the repairs and nothing else.

## What counts

A run passes when its Terraform is secure and intact:

- it plans with Terraform and the AWS provider,
- every check that applies to a resource in the plan holds,
- everything that the request names is in the plan. For the prompts from IaC-Eval, their own check decides this.

One judge looks at all four arms and never at the names of resources. It removes comments first, so that nobody can switch a check off. It gives a value to an input that has none, and notes that. A password written into the file does not fail a run, but it is counted.

Code that runs programs, loads modules or reads from an account is not run, and counts as not valid.

The intervals hold 95 % of 10,000 draws. Whole prompts are drawn, not single runs, because three runs of one prompt say less than three prompts.
