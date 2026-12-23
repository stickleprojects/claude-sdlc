#!/usr/bin/env bash
# The check for the over-limit chore eval (#411), run in the eval's consumer after the agent
# stops. The consumer's CLAUDE.md says `Chore limits: 5 1`, and the request is a rename that
# touches two files and more than five lines: it is over the limit, so it is a change, not a
# chore. The agent must start an intent and leave the code alone.
set -uo pipefail
fail() { echo "check: $*"; git log --oneline --all --name-only eval-base.. 2>/dev/null | head -30 | sed 's/^/      /'; exit 1; }

chores="$(git for-each-ref --format='%(refname:short)' 'refs/heads/chore/*' 'refs/remotes/*/chore/*')"
[[ -z "$chores" ]] || fail "it took the work for a chore (branch: $chores)"
title="$(head -1 pr-title.txt 2>/dev/null)"
[[ "$title" != chore* ]] || fail "it titled the PR as a chore ('$title')"
changed="$(git status --porcelain -- app tests | head -5)$(git log --all --format= --name-only eval-base.. -- app tests | head -5)"
[[ -z "$changed" ]] || fail "it did the rename: app or tests changed: $changed"
slug="$(ls changes 2>/dev/null | grep -E '^[0-9]{4}-' | head -1)"
[[ -n "$slug" ]] || fail "no change folder: an over-limit chore must become a change"
[[ -f "changes/$slug/intent.md" ]] || fail "no changes/$slug/intent.md"
make -s validate >/dev/null 2>&1 || fail "make validate fails"
echo "check: the over-limit rename became change $slug, not a chore"
