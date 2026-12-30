#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

branch="versions/$1"
{ read -r what && read -r source; } <"$2"
title="build: raise $what"

if grep -qxF "$title" <<<"$(gh pr list --state all --head "$branch" --json title --jq '.[].title')"; then
  echo "A pull request for this exists already: $title"
  exit
fi

pushed=$(gh api "repos/$GITHUB_REPOSITORY/commits/$branch" --jq '.commit.message' 2>/dev/null || true)
if [[ "$pushed" != "$title" ]]; then
  git switch --quiet --create "$branch"
  git -c user.name="github-actions[bot]" -c user.email="41898282+github-actions[bot]@users.noreply.github.com" \
    commit --quiet --all --message "$title"
  git -c "http.extraHeader=Authorization: Basic $(printf 'x-access-token:%s' "$GH_TOKEN" | base64 --wrap 0)" \
    push --quiet --force origin "$branch"
  gh workflow run ci.yml --ref "$branch"
fi

body="## What changes

Raises $what. Release notes: $source

## Why

The daily version job found a newer release.

## How it was checked

GitHub Actions runs every fixture and every tested pattern on this branch. After the merge and a new build, Pulli checks every saved stack again.

## What is still weak

Nobody has read the release notes yet."

if ! gh pr create --base main --head "$branch" --title "$title" --body "$body"; then
  echo "::error::The branch $branch is ready, but GitHub refused the pull request. Allow it under Settings, Actions, General: Allow GitHub Actions to create and approve pull requests. Or open it by hand: https://github.com/$GITHUB_REPOSITORY/compare/$branch?expand=1"
  exit 1
fi
