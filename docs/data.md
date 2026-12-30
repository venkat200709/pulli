# What Pulli keeps

Pulli runs on your own computer or server. Nobody else gets its data, and nothing you enter is used to train a model.

| What | Why | How long |
|---|---|---|
| Requests, the facts read from them, the Terraform, and what every tool said about it | They are the run and its proof | Until somebody deletes the run or the workspace. An Owner can also set a number of days on the Workspace page |
| Terraform that somebody submits, with its secrets masked before it is stored | To check, repair and compare it | The same |
| Runs of visitors without an account | So that they can come back to them | One day after their first run, and at most an hour more |
| Visitors: the hash of their network address, mixed with a random value that is new at every start, and how many runs they started today | To hand out the live runs of a day fairly. The address cannot be read back from it | Until the day is over, at midnight UTC |
| What a hosted model has cost, one number for each day | To stop at the limit | For good |
| Saved stacks, their checks, and what a watch saw on the emulator | To notice when a line opens | Until the run behind the stack is deleted |
| GitHub number, name and display name of a person, and when they were last seen | To let the right people in | Until they delete their account, or an hour after the last workspace removes them |
| Sessions: the hash of a random value | To stay signed in | 7 unused days, 30 days at most |
| Who approved, shared, downloaded, changed, exported and deleted what | To answer for it later | For good. Nobody can change or delete an entry. It holds names, never code |
| Exceptions: the reason, who asked, who decided | An accepted risk needs a name | Until the stack is deleted. The audit log keeps that it existed |
| Feedback | To make Pulli better, by hand | Until the run is deleted |
| The webhook address, and a secret for each connected repository | To send and to trust messages | Until they are removed |
| News from AWS, Checkov, Prowler and the AWS provider | To match it to saved stacks | The newest of each source |
| Logs: time, route, status and the ID of a run, never a request or code | To find faults | The last 30 MB of each container |
| Metrics and traces: numbers, stages and IDs of runs | To see how Pulli does | Only when somebody switches them on. Metrics for 30 days, traces until Jaeger starts again |
| Backups of all of this | To get it back after a fault | The newest 14, so something deleted today is gone from them after 14 days |

## What leaves the computer

| Where to | What | When |
|---|---|---|
| Nowhere | The model runs beside Pulli | As it is delivered |
| The host of a model | The request and the Terraform, with secrets masked | Only when somebody sets `PULLI_MODEL_HOST=openai`, as the public demo does. Visitors read its name before they write |
| GitHub | The question who is signing in, and the names of people an Owner adds | Only with sign-in |
| Your webhook | The name of a saved stack and what opened | Only when an Owner sets one |
| AWS, Checkov, Prowler and GitHub, for news | A plain request for a public page, with nothing about you | Unless `PULLI_NEWS=false` |

## Take it along, or delete it

An Owner can download everything of a workspace as one ZIP file, and delete a run or the whole workspace. Everybody can delete their own account in the menu of the Workspace page. What a visitor did is deleted by itself, and is gone from the backups 14 days later. The names in the audit log stay.
