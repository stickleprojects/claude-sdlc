#!/usr/bin/env bash
# The Actions event policy a public repo needs before the Claude review can start (#352).
#
# Usage: .sdlc/scripts/review-event-policy.sh check  <owner/repo>   does the review's event get through?
#        .sdlc/scripts/review-event-policy.sh create <owner/repo>   add the policy below
#        .sdlc/scripts/review-event-policy.sh body                  print the policy's JSON
#
# The review runs main's copy of its workflow on `pull_request_target` (ADR 0001). GitHub blocks
# that event on a public repo unless an Actions event policy applies to the workflow (enforced
# from 2 Dec 2026), and the run then ends in `startup_failure`, with no job, no log and nothing on
# the PR. Private and internal repos aren't affected.
#
# The policy is the narrowest that works: scoped to sdlc-claude-review.yml alone, allowing only
# `pull_request_target`, the one event that workflow uses. An event rule is an allowlist for the
# workflows it covers, so a wider scope would have to list every event the framework uses.
#
# check exits 0 when the event gets through (a private repo, or an active policy covering the
# workflow allows it), 1 when it doesn't, and 2 when the policies can't be read (they need admin).
# It prints one line saying which, and why.
set -euo pipefail

workflow=.github/workflows/sdlc-claude-review.yml
event=pull_request_target

body() {
  jq -n --arg wf "$workflow" --arg ev "$event" '{
    name: "pull_request_target for the Claude review (claude-sdlc, #352)",
    enforcement: "active",
    conditions: {workflow_path: {include: [$wf], exclude: []}},
    rules: [{type: "restrict_action_events", parameters: {allowed_events: [$ev]}}]
  }'
}

# The event rules of every active policy that covers the workflow, one JSON array of each
# policy's allowed events per line. A path entry is `~ALL` or a glob.
event_rules() {  # <repo>
  local list id policy
  list="$(gh api "repos/$1/actions/policies" 2>/dev/null)" || return 2
  for id in $(jq -r '.policies[]? | .id' <<<"$list"); do
    policy="$(gh api "repos/$1/actions/policies/$id" 2>/dev/null)" || return 2
    jq -c --arg wf "$workflow" '
      def covers($p): $p == "~ALL" or ($wf | test("^" + ($p | gsub("[.]"; "[.]")
        | gsub("[*][*]"; "\u0000") | gsub("[*]"; "[^/]*") | gsub("\u0000"; ".*")) + "$"));
      select(.enforcement == "active")
      | select(.conditions == null or any(.conditions.workflow_path.include[]?; covers(.)))
      | select(any(.conditions.workflow_path.exclude[]?; covers(.)) | not)
      | .rules[]? | select(.type == "restrict_action_events") | .parameters.allowed_events // []
    ' <<<"$policy"
  done
}

check() {  # <repo>
  local repo="$1" private rules rc=0
  private="$(gh api "repos/$repo" --jq .private 2>/dev/null)" || private=""
  if [[ "$private" == true ]]; then
    echo "$repo is private: GitHub lets pull_request_target through without a policy"
    return 0
  fi
  [[ "$private" == false ]] || { echo "can't read whether $repo is public"; return 2; }
  rules="$(event_rules "$repo")" || rc=$?
  if ((rc)); then
    echo "can't read $repo's Actions policies (needs admin), so can't tell whether the Claude review can start"
    return 2
  fi
  if [[ -z "$rules" ]]; then
    echo "$repo is public and no active Actions event policy covers $workflow, so GitHub blocks its $event run and the Claude review never starts"
    return 1
  fi
  if jq -se --arg ev "$event" 'all(.[]; index($ev) != null)' <<<"$rules" >/dev/null; then
    echo "an active Actions event policy lets $workflow run on $event"
    return 0
  fi
  echo "an active Actions event policy covers $workflow but doesn't allow $event, so the Claude review never starts"
  return 1
}

case "${1:-}" in
  body) body ;;
  check) [[ -n "${2:-}" ]] || { echo "usage: $0 check <owner/repo>" >&2; exit 2; }; check "$2" ;;
  create)
    [[ -n "${2:-}" ]] || { echo "usage: $0 create <owner/repo>" >&2; exit 2; }
    body | gh api -X POST "repos/$2/actions/policies" --input - --jq '"created policy \(.id): \(.name)"'
    ;;
  *) sed -n '2,6p' "$0" >&2; exit 2 ;;
esac
