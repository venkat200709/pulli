# 0001: Phase 0 plan and working rules

Date: 29 December 2026. Status: accepted.

| Decision | Reason |
|---|---|
| Default to CIS v7.1.0 and keep v5.0.0 | CIS lists 7.1.0 as the current version. The college proposal names v5.0.0. |
| One dot is one CIS control on one resource | One dot per tool check changes the drawing when a repair adds checks. One dot per control alone leaves an S3-only stack with too few dots and hides which resource failed. |
| Fix the dots before generation, and add new ones only between rounds | The drawing stays still while a round is running. |
| Checks with no CIS control are advice | The project is about CIS. The repair rule still protects these checks, so a repair cannot make one worse. |
| Prove merge blocking in a public test repository, and save SARIF as a file for now | The free GitHub plan offers neither on a private repository. |
| Run the model in the workspace, not on the laptop | Venkatesan wants no manual steps. The workspace has 4 cores and 15 GB of memory. Speed is still to be measured. |
| Claude reviews and merges its own pull requests when CI passes | Venkatesan asked Claude to do the work from start to finish. Tags at each phase make it reversible. |
