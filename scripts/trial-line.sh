#!/usr/bin/env bash
# The release's consumer trial line, built from the trial PR itself (#419).
#
# Usage: scripts/trial-line.sh <sha> [consumer]
#   sha       a full or short commit SHA (the release passes $GITHUB_SHA)
#   consumer  the repo that tried it, owner/name (default: $SDLC_TRIAL_REPO, else stickleprojects/sdlc-sandbox)
#
# `scripts/consumer-trial.sh pr` opens a PR in the consumer titled
# `chore: trial sync of claude-sdlc <short sha> (do not merge)`. This finds that PR (open, closed
# or merged) and prints the line the release puts in its notes, from what GitHub shows:
#   <consumer>#<n> (claude-sdlc <sha>): CI check passed; <merged or not>; <claude-review state and text>; <findings>
# Tested: the PR's CI `check` job passed (a hard gate). Merged: the PR's state, and whether the
# consumer's default branch now pins this commit in .sdlc/version. Both are stated, neither is a gate
# beyond the check: a trial PR is usually closed unmerged, and a person decides what a merge means.
# It claims only that: whether the sync was clean is not on the PR, and the consumer's own `check`
# job is `make check` there. It fails when no trial PR names the SHA, or when that PR's `check` job
# didn't pass. A review that is red or didn't run isn't a failure here: the line says so, and a
# person decides whether it blocks (the /release skill). The line starts as check-trial-sha.sh reads it.
#
# Env: SDLC_TRIAL_REPO (the default consumer). GH_TOKEN: gh needs one even to read a public
#      consumer (in Actions: ${{ github.token }}); a private consumer needs a token that can read it.
set -euo pipefail

sha="${1:?usage: trial-line.sh <sha>}"
short="${sha:0:7}"
consumer="${2:-${SDLC_TRIAL_REPO:-stickleprojects/sdlc-sandbox}}"
title="chore: trial sync of claude-sdlc ${short} (do not merge)"

n="$(gh pr list -R "$consumer" --state all --search "\"$title\" in:title" --json number,title \
  --jq "[.[] | select(.title == \"$title\")] | max_by(.number) | .number // empty")" \
  || { echo "::error::can't list $consumer's pull requests" >&2; exit 1; }
if [[ -z "$n" ]]; then
  echo "::error::no trial PR in $consumer for ${short} (titled \"$title\"). Run the trial from step 2 of the /release skill on this commit." >&2
  exit 1
fi

pr="$(gh pr view "$n" -R "$consumer" --json statusCheckRollup,comments,headRefOid,state)" \
  || { echo "::error::can't read $consumer#$n" >&2; exit 1; }

check="$(jq -r '[.statusCheckRollup[] | select(.name == "check")] | last | .conclusion // "missing"' <<<"$pr" | tr 'A-Z' 'a-z')"
if [[ "$check" != success ]]; then
  echo "::error::$consumer#$n's CI check is '$check', not success: fix it or re-run the trial, then release." >&2
  exit 1
fi
# The rollup leaves out a status's text, so read the newest claude-review status of the head itself.
head="$(jq -r .headRefOid <<<"$pr")"
review="$(gh api "repos/$consumer/commits/$head/statuses" \
  --jq '[.[] | select(.context == "claude-review")][0] | if . then "claude-review \(.state): \(.description)" else "claude-review: not run" end')" \
  || { echo "::error::can't read $consumer#$n's statuses" >&2; exit 1; }
counts="$(jq -r '[.comments[].body | capture("<!--\\s*review-findings: important=(?<i>[0-9]+) nit=(?<n>[0-9]+)") ] | last
  | if . then "review findings: \(.i) important, \(.n) nit" else "no review summary" end' <<<"$pr")"
state="$(jq -r '.state | ascii_downcase' <<<"$pr")"
# What the consumer's default branch pins: the sync records the framework commit in .sdlc/version.
pinned="$(gh api "repos/$consumer/contents/.sdlc/version" --jq .content 2>/dev/null | base64 -d 2>/dev/null || true)"
pin="no"
grep -qi "$short" <<<"$pinned" && pin="yes"
where="PR $state; the consumer's main pins $short: $pin"
echo "$consumer#$n (claude-sdlc $short): CI check passed; $where; $review; $counts"
