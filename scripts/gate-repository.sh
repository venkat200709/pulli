#!/usr/bin/env bash
set -euo pipefail
to=$(mkdir -p "$1" && cd "$1" && pwd)
cd "$(dirname "$0")/.."

if [[ -d "$to/.git" ]]; then git -C "$to" rm -rq --ignore-unmatch .; fi
if [[ -n $(ls -A "$to" | grep -vx .git) ]]; then echo "$to is not empty" >&2 && exit 1; fi
git archive HEAD LICENSE action.yml comment controls infra/sandbox packages/kolam docs/gate.md .gitignore \
  apps/api/pyproject.toml apps/api/uv.lock apps/api/src/pulli | tar -x -C "$to"
git archive HEAD:infra/gate | tar -x -C "$to"
cd "$to/apps/api/src/pulli"
rm -r accounts api benchmark live migrations operations prompts {atlas,budget,examples,managed,mcp,migrate,patterns,prompting,provider,queue,recorded,runner,store,trust,worker}.py
rm models/{ollama,openai}.py stages/{allowed,details,exact,extend,fitting,keeping,inside,naming,notice,phrases,restore,rights,roles,systems,understand,wiring,write,flows,purposes}.py
rm -r "$to/controls/patterns" "$to/controls/extras" "$to/controls/example.tf" "$to/controls/provider.json.gz"
