#!/usr/bin/env bash
# CI's check that a PR's change.toml says the stage its files deliver (ADR 0002, #401).
#
# Usage: .sdlc/scripts/check-stage.sh <head branch> [<base sha>]   the PR's changed files on stdin
#   Run from the PR's checkout (the merge commit). The base commit must be fetched; it gives the
#   stage main has reached, so a PR that only edits an earlier artifact keeps main's stage.
#
# A change keeps one branch name, its slug, so the stage comes from the files: only intent.md
# is the intent, spec.md the spec, plan.md (and build.md) the plan, and code the build
# (sdlc.stages says it all). On a branch named after the change (0007-x, or 0007-x-m2 for a
# milestone) a missing or different stage fails. Stage-named branches (plan/0007-x) still work
# during the transition, so on them it only warns. Other branches aren't checked.
set -uo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
PYTHONPATH="$here/.sdlc/src" exec python3 -m sdlc.cli stage-check "${1:?usage: check-stage.sh <branch> [<base sha>]}" \
  ${2:+--base "$2"}
