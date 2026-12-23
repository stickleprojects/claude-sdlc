#!/usr/bin/env bash
# Has a person decided every "Descope: needs approval" thread on a PR? (#132) And every
# "Session decisions: needs approval" thread (#218): the one thread for everything a person
# decided during the build session, its plan amendments (#174) and its descopes. It's read the
# same way, so one person's reply approves all of them, never a line in build.md. An older
# review's "Plan changes: needs approval" thread counts as one too. So does a "CI change: needs
# approval" thread (ADR 0001, #293): the review job posts it, not the reviewer, when a PR changes
# a file that sets CI's rules (ci-changes.sh), and only a person's approval settles it: an
# `Approved:` reply, or a reply in the thread with an approving review of the head (#318).
#
# Usage: .sdlc/scripts/descopes-decided.sh <pr-number>
#
# Conversation resolution lets anyone with write access, the agent's App included, resolve a
# thread, so a descope could merge with nobody approving it. This reads the decision from the
# thread's replies instead. A thread the reviewer started whose first comment says
# `Descope: needs approval` is decided when a person (not a bot or an App) has replied in it:
#   - a reply with `Approved: <name>, <date>` approves the descope; its author and time are the
#     audit record;
#   - any other reply from a person sends the work back to be built, or says it's built. An agent
#     can write it from the person's account, so it settles the thread only once the thread is
#     resolved and the Claude review has run after the reply (#275): the re-review keeps an
#     unresolved thread as needing approval, and posts a new one when a resolved thread's work
#     still isn't there. A thread left open needs the Approved reply.
#   - a descope thread a person resolved (GitHub's resolvedBy is a User, never a bot or an App) is
#     settled once the latest review summary lists it in `<!-- descopes-checked: <ids> -->` (the
#     thread's first comment ids) and came after the thread's last comment (#365): the person built
#     or tried it, and the review saw it resolved and checked. GitHub gives no time for a resolve,
#     so a later review alone doesn't show it saw one. Plan changes, session decisions and CI
#     changes still need a reply.
# A `Chore over cap: needs approval` thread (#411) is settled the same way as a CI change: the review
# job posts it (chore-thread.sh) when check-chore.sh says a chore is over its line or file limit,
# and only a person's approval settles it. A guarded path or a deleted test is never approvable.
# A CI change thread a person resolved without approving gets its own message (#406): resolving
# settles nothing, and the status says what does. With CI_CHANGE_REPLY=1 (the review job and
# descopes-status.sh set it) the thread also gets one reply saying so, marked so it's posted once.
# The reply never carries the approval line, so it can't count as one (#356).
# Resolving alone, by the agent's App, never settles a thread. GitHub doesn't say when one was
# resolved, so a thread resolved after the re-review also counts, the next time this runs.
#
# Exits 0 when every descope thread is decided, printing who approved each one (or that there
# are none), 1 when one isn't (printing a reason short enough for a commit status), and 3 when
# the threads or comments can't be read.
#
# Env: GITHUB_REPOSITORY (owner/name; default: the gh repo of this checkout).
#      REVIEW_BOT (default: github-actions[bot],claude[bot]): the reviewer's logins, comma-separated.
#        The review posts with the job's token (ADR 0001); claude[bot] covers earlier reviews.
#      CI_BOT (default: github-actions[bot], the login the review job posts a CI change as).
#      CI_CHANGE_REPLY (default: unset): 1 posts the one reply on a resolved, unapproved CI change.
set -uo pipefail

pr="${1:-}"
[[ "$pr" =~ ^[0-9]+$ ]] || { sed -n '2,29p' "$0" >&2; exit 2; }
repo="${GITHUB_REPOSITORY:-$(gh repo view --json nameWithOwner -q .nameWithOwner 2>/dev/null)}"
[[ "$repo" == */* ]] || { echo "descopes-decided: can't tell which repo this is" >&2; exit 3; }
bots="${REVIEW_BOT:-github-actions[bot],claude[bot]}"
# As JSON arrays for jq: the REST logins, and GraphQL's, which drop an App's [bot] suffix.
bots_json="[$(sed -E 's/[^,]+/"&"/g' <<<"$bots")]"
logins_json="${bots_json//\[bot\]/}"
ci_bot="${CI_BOT:-github-actions[bot]}"
ci_login="${ci_bot%\[bot\]}"

# When the review last posted or replaced its summary (the comment with the count line).
# With it, the descope threads that review saw resolved by a person and found built (#365): GitHub
# gives no time for a resolve, so only the review's own list shows it ran after one.
summaries="$(gh api "repos/$repo/issues/$pr/comments" --paginate \
  --jq ".[] | select(.user.login | IN($bots_json[])) | select(.body | test(\"<!--\\\\s*review-findings:\"))
        | [.updated_at, (.body | capture(\"<!--\\\\s*descopes-checked:(?<ids>[0-9 ,]*)-->\").ids // \"\")] | @tsv")" \
  || { echo "descopes-decided: can't read PR #$pr's comments" >&2; exit 3; }
latest="$(sort <<<"$summaries" | tail -1)"
reviewed="${latest%%$'\t'*}"
checked=" $(tr ',' ' ' <<<"${latest#*$'\t'}") "
[[ "$latest" == *$'\t'* ]] || checked=" "

# A needs-approval marker counts only where those threads put it: at the start, or right after
# the `**Important…:**` lead-in. A finding that quotes one mid-text isn't one (#334).
lead='^\\s*(\\*\\*Important[^*]*\\*\\*:?\\s*)?(\\*\\*)?'
# One JSON line per descope thread: its first line, and the people's replies in order.
query='query($owner: String!, $name: String!, $pr: Int!, $endCursor: String) {
  repository(owner: $owner, name: $name) { pullRequest(number: $pr) {
    reviewThreads(first: 100, after: $endCursor) {
      pageInfo { hasNextPage endCursor }
      nodes { isResolved resolvedBy { login __typename } comments(first: 100) { nodes {
        databaseId author { login __typename } body createdAt } } } } } } }'
threads="$(gh api graphql --paginate -f query="$query" -F owner="${repo%%/*}" \
  -F name="${repo#*/}" -F pr="$pr" --jq "
    .data.repository.pullRequest.reviewThreads.nodes[] | .isResolved as \$resolved
    | (if .resolvedBy.__typename == \"User\" then .resolvedBy.login else null end) as \$resolver
    | .comments.nodes
    | select(length > 0)
    | select(.[0].body | test(\"${lead}(Descope|Plan changes|Session decisions|CI change|Chore over cap): needs approval\"))
    | (.[0].body | test(\"${lead}CI change: needs approval\")) as \$ci
    | (.[0].body | test(\"${lead}Chore over cap: needs approval\")) as \$chore
    | select(.[0].author.login // \"\" | sub(\"\\\\[bot\\\\]\$\"; \"\") as \$l
             | if (\$ci or \$chore) then \$l == \"$ci_login\" else (\$l | IN($logins_json[])) end)
    | {kind: (if \$ci then \"CI change\"
              elif \$chore then \"chore cap\"
              elif (.[0].body | test(\"${lead}Session decisions: needs approval\")) then \"session decision\"
              elif (.[0].body | test(\"${lead}Plan changes: needs approval\")) then \"plan change\" else \"descope\" end),
       resolved: \$resolved, resolver: \$resolver, id: .[0].databaseId, posted: .[0].createdAt,
       noted: (map(.body) | any(contains(\"<!-- ci-change-resolved -->\"))),
       last: (map(.createdAt) | max),
       first: (.[0].body | split(\"\\n\") | map(select(test(\"\\\\S\"))) | .[0] // \"\"),
       files: [.[0].body | split(\"\\n\")[] | select(startswith(\"- \u0060\")) | split(\"\u0060\")[1]],
       people: [.[1:][] | select(.author.__typename == \"User\")
                 | {who: .author.login, at: .createdAt,
                    approved: (.body | test(\"Approved:\\\\s*\\\\S\"))}]}
    | @json")" \
  || { echo "descopes-decided: can't read PR #$pr's review threads" >&2; exit 3; }

short() {  # the finding's first line, without its markdown lead-in, for a status
  local text
  text="$(sed -E 's/^\s*\*\*Important[^*]*\*\*:?\s*//; s/\*\*//g' <<<"$1")"
  text="${text#Descope: needs approval}"
  text="${text#Plan changes: needs approval}"
  text="${text#Session decisions: needs approval}"
  text="$(sed -E 's/^[.:]?\s*//' <<<"$text")"
  printf '%s' "${text:0:40}"
}

# A CI change's status names its files, as many as fit whole in GitHub's 140 characters (#421):
# the thread's first line is too long to quote, and a cut one lost what it was about.
ci_status() {  # <thread json>
  local lead="A CI change needs a person's approval" hint=". Reply Approved: <name>, <date>"
  local -a files
  mapfile -t files < <(jq -r '.files[]' <<<"$1")
  local n="${#files[@]}" room list="" try rest i
  room=$((140 - ${#lead} - ${#hint} - 2))  # 2 for ": "
  for ((i = 0; i < n; i++)); do
    try="${list:+$list, }${files[i]}"
    rest=""; ((i == n - 1)) || rest=" +$((n - i - 1)) more"
    ((${#try} + ${#rest} <= room)) || break
    list="$try"
  done
  if ((i < n)); then
    if [[ -n "$list" ]]; then list+=" +$((n - i)) more"; else list="$n file(s)"; fi
  fi
  printf '%s%s%s\n' "$lead" "${list:+: $list}" "$hint"
}

# A CI change is also approved by a person's approving review of the head, given after the
# thread was posted, from someone other than the PR's author who has replied in the thread (#318):
# the reply shows they read the CI files, and the review is the approval a team repo asks for
# anyway. Each person's latest review that approves or requests changes is the one that counts,
# and GitHub dismisses an approval on push in team mode, so a later CI change asks again. Prints
# "<who> (<date>)'s review", or nothing. The PR and its reviews are read only when needed.
pull="" reviews=""
load_reviews() {  # in this shell, not a subshell, so a read failure exits 3 and the result stays
  [[ -z "$pull" ]] || return 0
  pull="$(gh api "repos/$repo/pulls/$pr" --jq '{author: .user.login, head: .head.sha}')" \
    && reviews="$(gh api "repos/$repo/pulls/$pr/reviews" --paginate \
      --jq '.[] | {who: .user.login, type: .user.type, state, commit: .commit_id, at: .submitted_at}' \
      | jq -s .)" \
    && [[ -n "$pull" ]] \
    || { echo "descopes-decided: can't read PR #$pr's reviews" >&2; exit 3; }
}
review_approval() {
  jq -r --argjson pull "$pull" --argjson reviews "$reviews" '
    [.people[].who] as $replied | .posted as $posted
    | [$reviews[] | select(.state == "APPROVED" or .state == "CHANGES_REQUESTED" or .state == "DISMISSED")]
    | group_by(.who) | map(max_by(.at)) | .[]
    | select(.state == "APPROVED" and .type == "User" and .who != $pull.author)
    | select(.commit == $pull.head and .at > $posted and (.who | IN($replied[])))
    | "\(.who) (\(.at[:10]))'"'"'s review"' <<<"$1" | head -n 1
}

# Tell the person, in the thread they resolved, that resolving doesn't approve a CI change (#406).
# Once per thread (its marker), and only when asked to: a failed post never changes the verdict.
note_resolved() {  # <thread json> <resolver>
  [[ "${CI_CHANGE_REPLY:-}" == 1 ]] || return 0
  [[ "$(jq -r .noted <<<"$1")" != true ]] || return 0
  local id
  id="$(jq -r '.id // ""' <<<"$1")"
  [[ -n "$id" ]] || return 0
  gh api "repos/$repo/pulls/$pr/comments/$id/replies" --silent -f body="@$2 resolving this thread doesn't approve the CI change, so \`claude-review\` stays red. Reply here with the approval line the first comment gives, with your name and the date. In a team repo, approve the PR as well.

<!-- ci-change-resolved -->" 2>/dev/null \
    || echo "descopes-decided: couldn't reply in the CI-change thread" >&2
}

decided=()
n=0
while IFS= read -r thread; do
  [[ -n "$thread" ]] || continue
  n=$((n + 1))
  first="$(jq -r .first <<<"$thread")"
  kind="$(jq -r .kind <<<"$thread")"
  approval="$(jq -r '[.people[] | select(.approved)] | last | select(.) | "\(.who) (\(.at[:10]))"' <<<"$thread")"
  if [[ -n "$approval" ]]; then
    case "$kind" in
      descope) decided+=("approved by @$approval") ;;
      "plan change") decided+=("plan changes approved by @$approval") ;;
      "CI change") decided+=("CI change approved by @$approval") ;;
      "chore cap") decided+=("chore cap approved by @$approval") ;;
      *) decided+=("session decisions approved by @$approval") ;;
    esac
    continue
  fi
  if [[ "$kind" == "CI change" || "$kind" == "chore cap" ]]; then  # nothing to build: only a person's approval settles it
    load_reviews
    approval="$(review_approval "$thread")"
    if [[ -n "$approval" ]]; then
      decided+=("$kind approved by @$approval")
      continue
    fi
    resolver="$(jq -r '.resolver // ""' <<<"$thread")"
    if [[ -n "$resolver" ]]; then  # a person resolved it: resolving settles nothing (#406)
      [[ "$kind" == "CI change" ]] && note_resolved "$thread" "$resolver"
      echo "@$resolver resolved the $( [[ "$kind" == "CI change" ]] && echo CI-change || echo chore-cap ) thread but hasn't approved it: reply in it, then approve the PR"
      exit 1
    fi
    if [[ "$kind" == "chore cap" ]]; then  # a chore over its cap is a change, or a person's call (#411)
      echo "A chore is over its cap: start with /sdlc-intent for a change, or reply Approved: <name>, <date>"
      exit 1
    fi
    ci_status "$thread"
    exit 1
  fi
  reply="$(jq -r '.people | last | select(.) | "\(.who) \(.at)"' <<<"$thread")"
  resolver="$(jq -r '.resolver // ""' <<<"$thread")"
  if [[ "$kind" == descope && -n "$resolver" ]]; then
    last="$(jq -r .last <<<"$thread")"
    id="$(jq -r '.id // ""' <<<"$thread")"
    if [[ -n "$id" && "$checked" == *" $id "* && -n "$reviewed" && "$reviewed" > "$last" ]]; then
      decided+=("resolved by @$resolver, re-reviewed")
      continue
    fi
    echo "@$resolver resolved a descope ($(short "$first")): add the review label to check it"
    exit 1
  fi
  if [[ -z "$reply" ]]; then
    how="send it back"
    [[ "$kind" != descope ]] || how="resolve once built"  # a person's resolve counts (#365)
    echo "A $kind waits for a person's decision: $(short "$first"). Reply Approved: <name>, <date>, or $how"
    exit 1
  fi
  who="${reply% *}"
  at="${reply#* }"
  if [[ -z "$reviewed" || ! "$reviewed" > "$at" ]]; then
    echo "@$who sent a $kind back ($(short "$first")): once it's built, add the review label to check it"
    exit 1
  fi
  if [[ "$(jq -r .resolved <<<"$thread")" != true ]]; then
    echo "A $kind still needs approval: $(short "$first"). Reply Approved: <name>, <date>, or build, resolve, re-review"
    exit 1
  fi
  decided+=("sent back by @$who, re-reviewed")
done <<<"$threads"

if ((n == 0)); then
  echo "no descopes to approve"
else
  printf -v list '%s; ' "${decided[@]}"
  echo "descopes decided: ${list%; }"
fi
