# 0020: What the request says is taken as said

Date: 31 December 2026. Status: accepted.

The second measurement showed that most public prompts fail because a part or a setting is missing, has another name than asked, or carries a value that AWS does not know. A 7B model does not get better at that by being asked again. So more of it is now done by code, from the request, the provider's own description, and what Terraform answers.

## Reading the request

| Decision | Reason | What would change it |
|---|---|---|
| Names, tags, address ranges and settings that the request writes down go into the code as written | The model changed or dropped them, and nothing noticed, because every check held | Nothing planned |
| A name in quotes, or given with the word "name", becomes the whole name. A thing that is only called something keeps that word as the beginning, and Terraform adds the rest | Names of buckets are taken worldwide. Two people who ask for a bucket called logs cannot both have it | Nothing planned |
| Two things of a kind are built when the request names two or counts two. That includes a second network with a range of its own, and a second bucket | The model saw one of them | Nothing planned |
| AWS's own policies are attached by their name, from a list. Those that give full or administrator rights are not on it | The model invented numbers for them | A policy that people ask for often |
| Services that are often taken for a relative are named by code: Aurora, Lightsail, Elastic Beanstalk, Route 53, NAT gateways | An Aurora cluster became a plain database, an Elastic Beanstalk environment a server | Nothing planned |
| 113 kinds have a tested example, 73 more than before | The second measurement showed which ones people ask for | A kind that people ask for often |

## Correcting without a model

| Decision | Reason | What would change it |
|---|---|---|
| What Terraform refuses is corrected by code where its answer or the provider's description says how: a value outside a list, a setting that does not exist, a block written as a setting, a missing role or name, a reference to nothing | Of 28 files that the model had written wrongly, 23 plan after it. The model repaired few of them | Nothing planned |
| At most six corrections for each file. Each result goes through the screen again | A correction must not bring in what the screen keeps out | Nothing planned |
| Tested blocks and code that somebody submitted are never corrected this way | The first are known to be right. In the second, only what a check names may change | Nothing planned |
| A setting that was asked for and had to be dropped is listed under "Left out" | Somebody who reads "ready" must see what is missing | Nothing planned |

## Rights

| Decision | Reason | What would change it |
|---|---|---|
| An added function gets the right to read or write the bucket, table, queue, topic or secret beside it, as far as the request says so, and to use its key. When the request names one of them together with the function, the function gets nothing for the others | Before, it got none, and the page only said so. A function that reads a queue has no business in a bucket of contracts | Nothing planned |
| A role trusts the service that uses it. A role number that nobody gave becomes a real role | The model copied the trust of a server, or invented an account | Nothing planned |

## What it brought

50 public prompts were drawn before the work began. Nobody read them until the answers of both versions were judged. Each prompt ran three times, with the same model.

| | 0.9.0 | 0.10.0 | Difference |
|---|---|---|---|
| Passes, on the 50 unread prompts | 23 % (12 to 35) | 34 % (22 to 48) | 11 points (3 to 21) |
| Plans and holds every check, on the same | 74 % | 91 % | 17 points |
| Passes, on the 50 prompts that 0.10.0 was built with | 35 % | 71 % | 36 points |

The last row shows why the first one exists. On prompts we had read, the same work looks three times as good.

7 of the 50 unread prompts pass more often than before, and 1 less often. 33 never pass. Their usual reasons are a service without a tested example and a detail that only everyday words name.
