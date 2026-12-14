#!/usr/bin/env bash
# Turn on auto-merge for a PR the pipeline just opened, when the repo has opted in and a
# person's approval still stands between the PR and main (#89).
#
# Usage: .sdlc/scripts/auto-merge.sh <pr-number>
#        .sdlc/scripts/auto-merge.sh --setting <NAME>   print a variable as this script reads it:
#          empty when it isn't set anywhere; exit 1 when it can't be read (bootstrap uses this)
#        .sdlc/scripts/auto-merge.sh --method           print SDLC_AUTO_MERGE by THE RULE below: the
#          method in lower case, or empty when auto-merge is off; exit 1 when it can't be read
#
# THE RULE for SDLC_AUTO_MERGE (#101): case doesn't matter, and unset, empty or `off` means
# auto-merge is off. Anything else is the merge method. Every script reads it through
# `--method`; sdlc-claude-review.yml can't run a script in its `if`, so it spells the same rule as
# `vars.SDLC_AUTO_MERGE != '' && vars.SDLC_AUTO_MERGE != 'off'` (expression comparisons ignore
# case). tests/scripts/test_auto_merge_rule.py holds them all to the same answers.
#
# Run it straight after opening the PR: GitHub refuses once a PR is approved and green
# ("clean status"). sdlc-claude-review.yml's auto-merge job runs it on every PR as it opens
# (#384), so a PR a person or a session opens by hand gets it too. It enables auto-merge only when all of these hold, and otherwise says why
# and exits 0, so it never fails the job or session that called it:
#   1. SDLC_AUTO_MERGE is merge, squash or rebase (off when unset), and the repo allows
#      auto-merge and that merge method.
#   2. An approving review is required: the PR's reviewDecision isn't null. In solo mode
#      (0 approvals) the merge click is the only human gate, so it's never automated.
#   3. The Claude review's `claude-review` status is required on the PR's base branch. The review
#      job posts it itself, so a skipped job can't satisfy it; the job's own `review` check
#      could, and doesn't count (#101). And the PR doesn't change a file on the CI approval list
#      (ci-changes.sh: .github/, the hooks, .claude/settings.json, uv.lock): a person approves
#      those in the PR (ADR 0001), so it's merged by hand.
#   4. Stale approvals are dismissed on push, so an approval covers every commit that merges.
#      Read from branch protection or rulesets. A token that can't read protection (an App
#      without Administration: read) relies on SDLC_AUTO_MERGE_CONFIRMED=true, which only
#      bootstrap-github.sh sets, after reading the protection itself.
#   5. SDLC_AUTO_MERGE_PRS covers the PR (#384): `all` (the default, also when unset or empty),
#      `agent` (only PRs the agent's App, SDLC_AGENT_APP_SLUG, or the pipeline's github-actions
#      opened) or `none`. Case doesn't matter.
# It never merges directly, and never turns a request off. A PR whose auto-merge is already on
# keeps that request's method; the script then says which method applies (#386).
#
# Env: GITHUB_REPOSITORY (owner/name; default: the gh repo of this checkout).
#      SDLC_AUTO_MERGE, SDLC_AUTO_MERGE_CONFIRMED, SDLC_AUTO_MERGE_PRS, SDLC_AGENT_APP_SLUG: the
#      repo variables. CI passes them in;
#      in a session, when they aren't in the environment, they're read from the repo (or its
#      organization). That needs Variables: read; a token without it gets a warning, never a
#      silent "not opted in" (spellbound3d's App, #89).
set -uo pipefail

get_setting=""
if [[ "${1:-}" == --method ]]; then
  get_setting=SDLC_AUTO_MERGE want_method=1
  pr=""
elif [[ "${1:-}" == --setting ]]; then
  get_setting="${2:-}"
  [[ "$get_setting" =~ ^[A-Z_][A-Z0-9_]*$ ]] || { echo "usage: $0 --setting <NAME>" >&2; exit 2; }
  pr=""
else
  pr="${1:-}"
  [[ "$pr" =~ ^[0-9]+$ ]] || { sed -n '2,/^# keeps that request/p' "$0" >&2; exit 2; }
fi
# THE RULE (see the header): the method in lower case, or empty when auto-merge is off.
method_of() {
  local value
  value="$(tr '[:upper:]' '[:lower:]' <<<"$1")"
  [[ "$value" == off ]] || printf '%s' "$value"
}
# A setting given in the environment needs no repo to read it.
if [[ -n "$get_setting" && -n "${!get_setting+set}" ]]; then
  if [[ -n "${want_method:-}" ]]; then method_of "${!get_setting}"; else printf '%s' "${!get_setting}"; fi
  exit 0
fi
repo="${GITHUB_REPOSITORY:-$(gh repo view --json nameWithOwner -q .nameWithOwner 2>/dev/null)}"
if [[ -z "$repo" ]]; then
  [[ -z "$get_setting" ]] || { echo "auto-merge: can't tell which repo this is" >&2; exit 1; }
  echo "auto-merge: can't tell which repo this is; not enabled for #$pr" >&2; exit 0
fi

skip() { echo "auto-merge not enabled for #$pr: $*" >&2; exit 0; }
err="$(mktemp)"
trap 'rm -f "$err"' EXIT

# <name>: the environment's value when set (even empty), else the repo's variable, else the
# organization's. Prints nothing when it isn't set anywhere; fails when it can't be read.
# A failed `gh api` still prints the error's body on stdout, so each call's output is kept only
# when the call succeeds (spellbound3d: the 404 and 422 bodies came back as the value).
setting() {
  local out
  if [[ -n "${!1+set}" ]]; then printf '%s' "${!1}"; return 0; fi
  if out="$(gh api "repos/$repo/actions/variables/$1" --jq .value 2>"$err")"; then
    printf '%s' "$out"; return 0
  fi
  grep -q 'HTTP 404' "$err" || return 1
  # Not a repo variable; an organization one shared with the repo still counts. A personal
  # account's repo has none (404 or 422 here).
  if out="$(gh api "repos/$repo/actions/organization-variables" --paginate \
    --jq ".variables[] | select(.name == \"$1\") | .value" 2>"$err")"; then
    printf '%s' "$out"; return 0
  fi
  grep -Eq 'HTTP (404|422)' "$err"
}
if [[ -n "${want_method:-}" ]]; then
  value="$(setting SDLC_AUTO_MERGE)" || exit 1
  method_of "$value"
  exit 0
fi
if [[ -n "$get_setting" ]]; then setting "$get_setting"; exit; fi
unreadable="can't read the repo variable SDLC_AUTO_MERGE (the token needs Variables: read)"

value="$(setting SDLC_AUTO_MERGE)" || skip "$unreadable"
method="$(method_of "$value")"
case "$method" in
  "") exit 0 ;;  # not opted in: today's behaviour, say nothing
  merge) allow_field=allow_merge_commit ;;
  squash) allow_field=allow_squash_merge ;;
  rebase) allow_field=allow_rebase_merge ;;
  *) skip "SDLC_AUTO_MERGE is '$method'; use merge, squash or rebase" ;;
esac

# 5. Which PRs get it (#384). Unset or empty means all.
prs="$(setting SDLC_AUTO_MERGE_PRS)" || skip "${unreadable/SDLC_AUTO_MERGE/SDLC_AUTO_MERGE_PRS}"
prs="$(tr '[:upper:]' '[:lower:]' <<<"${prs:-all}")"
case "$prs" in
  all | agent) ;;
  none) skip "SDLC_AUTO_MERGE_PRS is none" ;;
  *) skip "SDLC_AUTO_MERGE_PRS is '$prs'; use all, agent or none" ;;
esac

# 1. The repo allows auto-merge and the method. A field the token can't see comes back null;
#    then the mutation itself is the check.
info="$(gh api "repos/$repo" --jq "[.allow_auto_merge, .$allow_field] | map(tostring) | join(\" \")")" \
  || skip "can't read repos/$repo"
read -r allow_auto allow_method <<<"$info"
[[ "$allow_auto" != false ]] || skip "the repo doesn't allow auto-merge (Settings → General → Allow auto-merge)"
[[ "$allow_method" != false ]] || skip "the repo doesn't allow '$method' merges"

# 2. An approval is required, read live from the PR (needs only read access).
owner="${repo%%/*}" name="${repo#*/}"
pr_info="$(gh api graphql -F pr="$pr" -f owner="$owner" -f name="$name" -f query='
  query($owner: String!, $name: String!, $pr: Int!) {
    repository(owner: $owner, name: $name) {
      pullRequest(number: $pr) { id reviewDecision baseRefName author { login } }
    }
  }' --jq '.data.repository.pullRequest
    | "\(.id) \(.reviewDecision // "NONE") \(.baseRefName) \(.author.login // "ghost")"')" \
  || skip "can't read the PR"
read -r node_id decision base author <<<"$pr_info"
[[ -n "$node_id" && "$node_id" != null ]] || skip "can't read the PR"
if [[ "$prs" == agent ]]; then
  # GraphQL names an App without its [bot] suffix; REST adds it. Accept both.
  author="${author%\[bot\]}"
  agent="$(setting SDLC_AGENT_APP_SLUG)" || agent=""
  [[ "$author" == github-actions || ( -n "$agent" && "$author" == "${agent%\[bot\]}" ) ]] \
    || skip "SDLC_AUTO_MERGE_PRS is agent, and $author opened it, not the agent's App or the pipeline"
fi
[[ "$decision" != NONE ]] \
  || skip "$base doesn't require an approving review (solo mode), so the merge click is the only human gate"

# 3. The Claude review is a required check: classic protection's summary (read access) or rulesets.
checks="$(gh api "repos/$repo/branches/$base" \
  --jq '.protection.required_status_checks // {} | [.contexts[]?, .checks[]?.context] | .[]' 2>/dev/null)"
rules="$(gh api "repos/$repo/rules/branches/$base" 2>/dev/null || echo '[]')"
checks+=$'\n'"$(jq -r '.[] | select(.type == "required_status_checks")
  | .parameters.required_status_checks[]?.context' <<<"$rules" 2>/dev/null)"
if ! grep -qxF claude-review <<<"$checks"; then
  grep -qxF review <<<"$checks" \
    && skip "$base requires the old 'review' check, which a skipped review job satisfies; re-run" \
      ".sdlc/scripts/bootstrap-github.sh --mode team so it requires the claude-review status instead"
fi
grep -qxF claude-review <<<"$checks" \
  || skip "the Claude review's claude-review status isn't required on $base (re-run .sdlc/scripts/bootstrap-github.sh --mode team)"

# A PR that changes a file setting CI's rules needs a person's approval of that change (ADR 0001),
# so it's never auto-merged: a person merges it after reading it. That covers today's review
# workflows, which the AI review can't review until the file matches the base branch.
files="$(gh api "repos/$repo/pulls/$pr/files" --paginate --jq '.[].filename' 2>/dev/null)" \
  || skip "can't list the PR's files"
ci="$("$(dirname "${BASH_SOURCE[0]}")/ci-changes.sh" --filter <<<"$files" | head -1)"
[[ -z "$ci" ]] \
  || skip "it changes $ci, which is on the CI approval list, so a person approves and merges it"

# 4. Stale approvals are dismissed on push. "Branch not protected" means there's no classic
#    protection at all (rulesets only), so the rulesets alone decide: a stale CONFIRMED left over
#    from a classic setup must not stand in for them (#101). Any other failure is a token that
#    can't read protection, and only then does bootstrap's confirmation count.
if dismiss="$(gh api "repos/$repo/branches/$base/protection" \
  --jq '.required_pull_request_reviews.dismiss_stale_reviews // false' 2>"$err")"; then
  :
elif grep -q 'Branch not protected' "$err"; then
  dismiss=false
else
  dismiss=unknown
fi
if [[ "$dismiss" != true ]] && jq -e 'any(.[]; .type == "pull_request"
    and .parameters.dismiss_stale_reviews_on_push == true)' <<<"$rules" >/dev/null 2>&1; then
  dismiss=true
fi
if [[ "$dismiss" == unknown ]]; then
  # This token can't read classic protection. Fall back to bootstrap's confirmation.
  confirmed="$(setting SDLC_AUTO_MERGE_CONFIRMED)" \
    || skip "${unreadable/SDLC_AUTO_MERGE/SDLC_AUTO_MERGE_CONFIRMED}"
  [[ "$confirmed" == true ]] && dismiss=true
  [[ "$dismiss" == true ]] || skip "can't read $base's protection to confirm stale approvals are dismissed;" \
    "give the token Administration: read, or run .sdlc/scripts/bootstrap-github.sh --mode team as an admin"
fi
[[ "$dismiss" == true ]] || skip "$base doesn't dismiss stale approvals on push, so an early approval would cover later commits"

upper="$(tr '[:lower:]' '[:upper:]' <<<"$method")"
# The mutation runs only from this script: the production-gate hook blocks it typed directly.
if gh api graphql -f id="$node_id" -f method="$upper" -f query='
  mutation($id: ID!, $method: PullRequestMergeMethod!) {
    enablePullRequestAutoMerge(input: {pullRequestId: $id, mergeMethod: $method}) {
      pullRequest { number autoMergeRequest { mergeMethod } }
    }
  }' --jq '.data[].pullRequest.autoMergeRequest.mergeMethod // ""' >"$err.out" 2>"$err"; then
  # GitHub keeps an existing request's method when it's enabled again (#386): report what applies.
  applied="$(cat "$err.out")"
  rm -f "$err.out"
  if [[ -n "$applied" && "$applied" != "$upper" ]]; then
    applied="$(tr '[:upper:]' '[:lower:]' <<<"$applied")"
    echo "auto-merge is on for #$pr, but as $applied, not $method: GitHub keeps the method of an" \
      "auto-merge request that was already on. To change it, a person turns auto-merge off on the" \
      "PR, then this script runs again (or the person turns it on with $method)." >&2
  else
    echo "auto-merge enabled for #$pr ($method): it merges once a person approves and the checks pass"
  fi
else
  rm -f "$err.out"
  skip "GitHub refused: $(head -c 300 "$err")"
fi
