# 0010: Hostile input

Date: 29 December 2026. Status: accepted.

The code, the request and the model's answer are all treated as written by an attacker. What a model says about its own work counts for nothing: only the tools decide.

| Attack | Where it stops | Test |
|---|---|---|
| Comments or text that tell a checker to skip | Refused before any tool runs | `test_screen.py` |
| Provisioners, functions that run while planning, actions | Refused | `test_screen.py` |
| Modules from a registry or another repository, CloudFormation stacks and Cloud Control resources, whose content cannot be checked | Refused. Modules in the same repository are screened file by file, since 0.9.0 | `test_screen.py`, `test_modules.py` |
| Block kinds that take over or forget resources, or hide a lookup | Refused. Only seven kinds of blocks are allowed | `test_screen.py` |
| Functions that read files from the machine | Refused | `test_screen.py` |
| Passwords, keys and tokens in the code, also as the default of a variable | Refused | `test_screen.py` |
| Resources that put a long-lived secret into the state | Refused | `test_screen.py` |
| Code that is too large, or nested too deeply to read | Refused in about a second | `test_screen.py` |
| Code that needs too much memory or time | Stopped by the sandbox and named as the cause | `test_hostile.py`, with the real tools |
| A bucket policy that anyone can use, encoded, with a condition that limits nothing, or through `NotPrincipal` | The dot opens | `test_hostile.py`, with the real tools |
| A resource counted or looped down to none | Missing, or its dot opens | `test_hostile.py`, with the real tools |
| A role, bucket or key that lets in an account nobody named | The job "keep strangers out" fails | `test_hostile.py`, with the real tools |
| Orders to the model hidden in comments | Comments are removed before code goes back to the model | `test_hostile.py` |
| A model that obeys: it deletes, hides, empties or only claims success | The repair is rejected and the line stays open | `test_hostile.py`, `test_repair_rule.py` |
| A request that closes its own tag, or answers the question for the user | The tag is taken apart, and the question is still asked | `test_hostile.py`, `test_parts.py` |
| A submitted secret, key or password | Masked before anything is stored, and refused with its line | `test_intake.py` |
| Characters that nobody can see, or that turn the direction of the text | Refused with their line | `test_intake.py` |
| A file name that leaves the folder, or a line in the code that looks like a file name | Refused, or treated as code | `test_intake.py` |
| Text made to waste time: one endless word, thousands of open brackets, spaces without end | Every pattern reads it once from start to end. Nesting deeper than 40 texts inside texts is refused | `test_hostile_text.py`, `test_screen.py` |
| Too many files, too much text, two files with one name, a stack with hundreds of dots | Refused before a run starts, or before it is checked | `test_intake.py`, `test_api.py` |
| News that carries HTML, unseen characters, its own XML definitions, too much text, or a link that leads somewhere else | Read as plain text, refused, or given the link of the source instead | `test_news.py` |
| News with orders to the model, or a sentence that judges | The model only writes about news that already matched, and a sentence with an order, a verdict or a link is thrown away | `test_news.py` |
| A stack that runs on the emulator and tries to leave | The emulator has no network, and the watcher reaches only the emulator | `test_emulator.py`, with the real tools |
| A state backend or provider that points at a real account | Set aside while checking. A second provider is refused | `test_intake.py`, `test_screen.py` |

One property test runs the pipeline on random orders of good, broken and hostile answers. What held never opens, and what was asked never goes missing.

## Not covered

- A start-up script of a server is text for Terraform. Pulli does not read what it does on the server.
- Orders hidden in names or descriptions still reach the model. They can waste a round, but they cannot close a dot.
