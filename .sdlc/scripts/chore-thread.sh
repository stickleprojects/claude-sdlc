#!/usr/bin/env bash
# Ask a person to approve a chore that is over its limits (#411).
#
# Usage: .sdlc/scripts/chore-thread.sh <pr-number> <base> <head> <branch> <title>
#
# Run by the Claude review job beside ci-change-thread.sh, with both commits in this checkout.
# check-chore.sh says whether the PR is a chore over its line or file limit and nothing else
# (exit 4). Then this posts one file-level thread that starts `Chore over cap: needs approval`,
# and descopes-decided.sh holds `claude-review` until a person replies `Approved: <name>, <date>`
# (or replies and approves the PR, as for a CI change). The job posts it, not the reviewer. Like
# the CI-change thread it doesn't start with `**Important`, so it is no review finding. A chore
# that breaks any other rule (a guarded path, a deleted test file, the title) gets no thread:
# check-chore.sh fails it in `pr-title`, and a person can't approve that.
#
# The thread carries a digest of the PR's per-file line counts and the limits: a push that
# changes the size gets a new thread, so an approval covers only the size it was given for.
#
# Exits 0 when there's nothing to ask or the thread is posted or already there, 1 when it can't
# be posted (the job then fails, so an over-cap chore is never left unflagged), 2 on bad usage.
#
# Env: GITHUB_REPOSITORY (owner/name; default: the gh repo of this checkout).
#      CI_BOT (default: github-actions[bot], the login this job's token comments as).
#      SDLC_CLAUDE_MD: where check-chore.sh reads the limits (CI: main's CLAUDE.md).
set -uo pipefail

pr="${1:-}" base="${2:-}" head="${3:-}" branch="${4:-}" title="${5:-}"
[[ "$pr" =~ ^[0-9]+$ && -n "$base" && "$head" =~ ^[0-9a-f]{40}$ && -n "$branch" ]] \
  || { sed -n '2,5p' "$0" >&2; exit 2; }
repo="${GITHUB_REPOSITORY:-$(gh repo view --json nameWithOwner -q .nameWithOwner 2>/dev/null)}"
[[ "$repo" == */* ]] || { echo "chore-thread: can't tell which repo this is" >&2; exit 1; }
bot="${CI_BOT:-github-actions[bot]}"
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

out="$("$here/check-chore.sh" "$branch" "$title" "$base" "$head" 2>&1)"
rc=$?
if ((rc != 4)); then
  echo "chore-thread: nothing to ask (check-chore.sh exit $rc)"
  exit 0
fi
fork="$(git merge-base "$base" "$head" 2>/dev/null)" || fork="$base"
numstat="$(git -c core.quotepath=off diff --no-renames --numstat "$fork" "$head")" \
  || { echo "chore-thread: can't compare $base with $head" >&2; exit 1; }
digest="$(printf '%s\n%s\n' "$numstat" "$out" | sha256sum | cut -c1-16)"
marker="<!-- chore-cap: $digest -->"

asked="$(gh api "repos/$repo/pulls/$pr/comments" --paginate \
  --jq ".[] | select(.user.login == \"$bot\") | select(.body | contains(\"$marker\")) | .id")" \
  || { echo "chore-thread: can't read PR #$pr's comments" >&2; exit 1; }
if [[ -n "$asked" ]]; then
  echo "chore-thread: this chore already has its thread"
  exit 0
fi

mapfile -t list < <(cut -f3 <<<"$numstat")
summary="$(sed -E 's/^::warning:://; s/`/'"'"'/g' <<<"$out" | head -n 1 | cut -c1-300)"
body="**Chore over cap: needs approval.** ${summary}

A chore is a few lines with no new behaviour, and CI sets how few. This one is over, so it is either a change (start with \`/sdlc-intent\`) or a person decides it is still a chore. Read the diff, then reply \`Approved: <name>, <date>\`. Or reply here and approve the PR: a person's reply plus their approving review of this head also settles it. The cap covers size only: a guarded path or a deleted test file is never approved here. A push that changes the size asks again.

$marker"

for path in "${list[@]}"; do
  if gh api "repos/$repo/pulls/$pr/comments" --silent -f subject_type=file -f path="$path" \
      -f commit_id="$head" -f body="$body" 2>/dev/null; then
    echo "chore-thread: asked for approval of an over-cap chore, on $path"
    exit 0
  fi
done
echo "chore-thread: couldn't post the thread on any of: ${list[*]}" >&2
exit 1
