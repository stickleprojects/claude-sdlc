#!/usr/bin/env bash
# Which change is this copy of the code for? Prints its slug; prints nothing (exit 0) when none.
#
# Usage: .sdlc/scripts/current-change.sh    run anywhere in the checkout or worktree
#
# The plan gate, the test lock and the skills (routing.md) all ask here, so they agree (#279):
#   - the NNNN-name slug in the branch name (build/0003-x, fix/0003-x, …); else
#   - the worktree folder's name: the slug (0003-x), or the number alone (0003), which is what
#     `claude --worktree 0003` makes. Its branch, worktree-0003, carries no slug; else
#   - $SDLC_CHANGE, when changes/$SDLC_CHANGE exists.
# A slug counts only when changes/<slug>/ exists. A number two changes share is neither.
# A milestone's own branch or copy (build/0003-x-m7, folder 0003-m7 or 0003-x-m7) names its
# change: a trailing -m<n> that isn't part of a change's name is dropped (#395).
# The copy beats SDLC_CHANGE: a session sets it once, and its subagents inherit it in whatever
# copy they work in, so in another change's copy it is stale (#395).
set -euo pipefail

top="$(git rev-parse --show-toplevel 2>/dev/null)" || exit 0
cd "$top"

folder="$(basename "$top")"
for name in "$(git branch --show-current 2>/dev/null || true)" "$folder"; do
  slug="$(grep -oE '[0-9]{4}-[a-z0-9]+(-[a-z0-9]+)*' <<<"$name" | head -1 || true)"
  [[ -n "$slug" && ! -d "changes/$slug" && "$slug" =~ ^(.+)-m[0-9]+$ ]] && slug="${BASH_REMATCH[1]}"
  if [[ -n "$slug" && -d "changes/$slug" ]]; then
    echo "$slug"
    exit 0
  fi
done
if [[ "$folder" =~ ^([0-9]{4})(-m[0-9]+)?$ ]]; then
  shopt -s nullglob
  dirs=("changes/${BASH_REMATCH[1]}"-*/)
  if ((${#dirs[@]} == 1)); then
    basename "${dirs[0]}"
    exit 0
  fi
fi
if [[ -n "${SDLC_CHANGE:-}" && "$SDLC_CHANGE" != */* && -d "changes/$SDLC_CHANGE" ]]; then
  echo "$SDLC_CHANGE"
fi
