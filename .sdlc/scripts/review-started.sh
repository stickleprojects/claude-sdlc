#!/usr/bin/env bash
# Say on the PR when the Claude review was blocked before it started (#352).
#
# Usage: .sdlc/scripts/review-started.sh <pr-number> <head-sha>
#
# On a public repo without the Actions event policy (.sdlc/docs/public-repos.md), GitHub blocks
# the review's pull_request_target run: it ends in `startup_failure`, with no job and no log, so
# nothing posts `claude-review` and the PR says nothing about why. sdlc-review-started.yml runs
# this on the same PR events as the review, from a pull_request run, which GitHub doesn't block.
#
# It looks for the review's run on this head, created since this run began (less a margin),
# polling until one appears or the wait runs out. A blocked run (`startup_failure`) sets
# `claude-review` to failure, saying why and linking to the run, and exits 1 so the job is red
# too. Any other run, or none yet, exits 0: the review reports for itself. A `claude-review`
# status newer than the blocked run (a later review) is left alone.
#
# Env: GITHUB_REPOSITORY, GITHUB_RUN_ID (this run, for its start time)
#      SDLC_REVIEW_START_WAIT  seconds to wait for the review's run (default 60)
#      SDLC_REVIEW_START_POLL  seconds between looks (default 10)
set -uo pipefail

pr="${1:-}" head="${2:-}"
[[ "$pr" =~ ^[0-9]+$ && "$head" =~ ^[0-9a-f]{40}$ ]] || { sed -n '2,4p' "$0" >&2; exit 2; }
repo="${GITHUB_REPOSITORY:?}"
wait="${SDLC_REVIEW_START_WAIT:-60}" poll="${SDLC_REVIEW_START_POLL:-10}"
workflow=sdlc-claude-review.yml

# The review's run starts on the same event as this one, a little before or after it.
started="$(gh api "repos/$repo/actions/runs/${GITHUB_RUN_ID:?}" --jq .created_at)" \
  || { echo "review-started: can't read this run" >&2; exit 0; }
since="$(date -u -d "$started - 120 seconds" +%Y-%m-%dT%H:%M:%SZ 2>/dev/null)" || since="$started"

newest=""
for ((waited = 0; ; waited += poll)); do
  # ISO times in UTC compare as strings. Runs come newest first.
  newest="$(gh api "repos/$repo/actions/workflows/$workflow/runs?head_sha=$head&event=pull_request_target" \
    --jq "[.workflow_runs[] | select(.created_at >= \"$since\")][0]
          | select(.) | \"\(.conclusion // .status)\t\(.created_at)\t\(.html_url)\"" 2>/dev/null)" || newest=""
  [[ -z "$newest" && waited -lt wait ]] || break
  sleep "$poll"
done

if [[ -z "$newest" ]]; then
  echo "review-started: no Claude review run for ${head:0:7} within ${wait}s; nothing to say"
  exit 0
fi
IFS=$'\t' read -r state created url <<<"$newest"
if [[ "$state" != startup_failure ]]; then
  echo "review-started: the Claude review started for ${head:0:7} ($state): $url"
  exit 0
fi

msg="The Claude review didn't start: GitHub blocked it. A public repo needs an Actions event policy (.sdlc/docs/public-repos.md)"
echo "::error::$msg. The blocked run: $url"
latest="$(gh api "repos/$repo/commits/$head/statuses" \
  --jq '[.[] | select(.context == "claude-review")][0].created_at // empty' 2>/dev/null)" || latest=""
if [[ -n "$latest" && "$latest" > "$created" ]]; then
  echo "review-started: a newer claude-review status ($latest) is on ${head:0:7}; left alone"
else
  gh api "repos/$repo/statuses/$head" --silent -f state=failure -f context=claude-review \
    -f description="${msg:0:140}" -f target_url="$url" \
    || echo "review-started: can't post the claude-review status" >&2
fi
exit 1
