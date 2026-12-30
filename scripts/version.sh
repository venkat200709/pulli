#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

version=$(sed -nE 's/^## ([0-9]+\.[0-9]+\.[0-9]+),.*/\1/p' CHANGELOG.md | head -1)
if [[ ${1:-} == notes ]]; then
  awk -v head="## $version," 'index($0, "## ") == 1 { on = index($0, head) == 1; next } on' CHANGELOG.md
  exit
fi
grep -qx "version = \"$version\"" apps/api/pyproject.toml && grep -q "\"version\": \"$version\"" apps/web/package.json || {
  echo "CHANGELOG.md says $version. apps/api/pyproject.toml or apps/web/package.json says something else" >&2
  exit 1
}
tags=$(gh api "repos/$GITHUB_REPOSITORY/releases?per_page=100" --jq '.[].tag_name')
grep -qx "v$version" <<<"$tags" || echo "version=$version"
echo "before=$(head -1 <<<"$tags")"
