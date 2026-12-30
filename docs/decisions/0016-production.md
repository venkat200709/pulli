# 0016: Running Pulli in production

Date: 30 December 2026. Status: accepted.

| Decision | Reason | What would change it |
|---|---|---|
| Production is one server with Docker Compose, and the same images everywhere | Pulli has few users, and its parts wait for one model. One machine is cheap, easy to understand, and can be rebuilt from Terraform and a backup | More work than one server does |
| A deploy writes down the finished Compose file with every image and setting in it. Going back starts the file before it | Nothing has to be looked up or built while something is broken | Nothing planned |
| A migration only adds. An older version ignores fields and tables that it does not know | The database can stay as it is when the program goes back. A restore would lose data | Nothing planned |
| A backup counts only when it was restored into a second database and every table came out with the same rows | A backup that nobody restored is a hope | A database too large to restore every day |
| The status page reads the same probes as the alerts. The worker makes them once a minute and keeps them in the database | A page that people keep by hand is wrong when it matters | Nothing planned |
| Each alert names a runbook, and a test fails when one is missing or a metric does not exist | An alert without a next step is noise | Nothing planned |
| A feature that is not proven is in the code behind `PULLI_UNFINISHED`. A name that the code does not know stops the start | Branches that live long are hard to merge. A misspelled flag must not be silent | Nothing planned |
| Images are not signed while the repository is private. The release job signs them as soon as it is public | Signing without keys writes the name of the repository into a public log | Venkatesan makes the repository public |
| Pulli's code is under the Apache License 2.0 | It gives a patent licence, fits every package in it, and companies accept it | Venkatesan can choose another one before the repository is public |
| Each run writes down its recipe: the version of Pulli, the model with its settings, the prompts, the control library and the search index, with one name for all of it | A result can only be made again with the same parts | Nothing planned |
| The small evaluation replays recorded answers through real tools, and the benchmark's judge counts. It runs on each pull request that touches prompts, models or retrieval | It needs no model on GitHub's runners and gives the same result each time. A new prompt has no recorded answer, so it cannot pass unseen | A runner with a graphics card |
| Pulli writes no start-up script for a server, and names each one that somebody submits | Nobody checks what such a script does | A check for them |

## What was measured

On 4 processors and 16 GB, with recorded model answers, on 30 December 2026. The scripts are in `proofs/phase-7`, next to their results.

| What | Result |
|---|---|
| 120 runs while a random worker was killed every 20 to 40 seconds, 38 times | All 120 reached an end: 88 finished, 11 asked their question, 21 said that Pulli does not build this. 43 of them were interrupted, in 74 stages. No finished stage ran twice. An interrupted stage started again after 80 seconds in the middle, 116 at most. With 120 of 120, the true share is above 97 % (95 % confidence) |
| Answers of the API | About 100 a second, for up to 25 people who ask without a pause. With 50, one answer in twenty takes longer than a second. The API process uses one whole processor then, and is the first to be full |
| Pages | About 55 a second. The web process is the first to be full |
| People who follow one run live | 400 saw every event. With 800, 148 waited longer than 30 seconds for the first one |
| Runs | 354 in an hour when the model answers at once, two at a time. The sandbox uses the processors. With the local model, one run takes minutes, so the model is what breaks first in real use |
| Deploy, back, and again | 18 to 26 seconds for a new version, 13 seconds back. Runs from both versions opened in both, also those with fields that the older version does not know |
| A backup put back after the table with all events was dropped | Pulli ran again after 18 seconds, with the same 39 runs and 1,790 events, compared by content |
| The model and the sandbox switched off | An alert for each, 10 minutes and 5 minutes after Prometheus saw it, with a link to its runbook. Both ended by themselves after the parts were back |
| A new developer, from `git clone` by `docs/start-here.md` | The first finished run after 185 seconds: 145 to build every image without a cache, 18 to start, 22 for the run. The tests that need nothing else took 82 more. The base images were on the computer already, and reading is not counted |

Two versions of phase 7 were used for the rehearsal. The version from phase 6 refuses fields that it does not know, so going back that far is not supported. It was never released.
