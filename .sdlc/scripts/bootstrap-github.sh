#!/usr/bin/env bash
# Configure a GitHub repo for this pipeline. Safe to re-run: each step checks, then fixes.
#
# Usage: .sdlc/scripts/bootstrap-github.sh [--repo owner/name] [--mode solo|team] [--dry-run] [--skip-token]
#                                    [--update-agent-key]
#        .sdlc/scripts/bootstrap-github.sh --gitignore-only   (step 9 alone; needs no GitHub access)
#
# Every setting below was learned the hard way when this repo was first set up:
#   1. executable bits    NTFS/Windows checkouts commit scripts as 100644; hooks then fail silently
#   2. labels             `pipeline`, for platform-team issues; `review`, to re-run the AI review on a PR
#   3. CODEOWNERS         names the repo owner; team mode requires a code owner's review
#   4. Claude token       CLAUDE_CODE_OAUTH_TOKEN secret (from `claude setup-token`; Pro/Max plan)
#   5. Actions → PRs      Spec from intent opens PRs; GitHub blocks that by default
#   6. branch protection  PR + `check`, `pr-title` and `claude-review` statuses (the review job posts
#                         `claude-review` on each commit it reviews, so nobody merges on a stale
#                         review, #46), no admin bypass, branches must be
#                         up to date with main before merging (otherwise nobody is told that an
#                         open PR is behind main), stale approvals dismissed on push, review
#                         threads resolved before merging (#92). Required checks and strictness
#                         settings added by hand are kept, not replaced. And:
#        --mode solo (default)  0 approvals: one person, with Claude using their gh login. GitHub
#                               can't tell them apart, so the human gate is the merge click, and
#                               the production-gate hook stops the agent from merging or approving.
#        --mode team            1 code-owner approval: several people, or Claude under its own bot
#                               account, so authors and approvers are different GitHub users.
#        auto-merge (opt-in)    with the SDLC_AUTO_MERGE variable set (merge|squash|rebase; this
#                               script only reads it), team mode also
#                               turns on the repo's allow_auto_merge, and confirms the protection
#                               for .sdlc/scripts/auto-merge.sh (variable SDLC_AUTO_MERGE_CONFIRMED).
#                               Solo mode never auto-merges: the merge click is the human gate.
#   7. delete branches    delete_branch_on_merge, so merged PR branches don't pile up
#   8. agent identity     if .sdlc/scripts/agent-identity.sh create was run: checks each App is installed, and
#                         sets the SDLC_AGENT_APP_ID/_SLUG variables and SDLC_AGENT_APP_KEY secret
#                         the workflows use. With an agent identity, use --mode team.
#   9. .gitignore         adds any line of .sdlc/templates/gitignore that's missing; a stray `git add -A`
#                         once committed ~82,000 node_modules and build files
#  10. review event       a public repo gets the Actions event policy that lets the Claude review run
#                         on pull_request_target; without it GitHub blocks the run before it starts
#                         and nothing says why (#352, .sdlc/scripts/review-event-policy.sh)
# Steps it can only check or print (they need a browser or a human):
#  11. Claude GitHub app  https://github.com/apps/claude, needed by claude-code-action
#  12. workspace trust    run `claude` here once; until then .claude/settings.json allow rules are ignored
set -euo pipefail

repo="" mode=solo auto_merge="" auto_merge_given=0 dry=0 skip_token=0 print_protection=0 gitignore_only=0 update_agent_key=0
while [[ $# -gt 0 ]]; do
  case "$1" in
    --repo) repo="$2"; shift 2 ;;
    --mode) mode="$2"; shift 2 ;;
    --auto-merge) auto_merge="$2"; auto_merge_given=1; shift 2 ;;  # override SDLC_AUTO_MERGE (tests)
    --dry-run) dry=1; shift ;;
    --skip-token) skip_token=1; shift ;;
    --print-protection) print_protection=1; shift ;;  # print the step 6 JSON and exit (tests)
    --gitignore-only) gitignore_only=1; shift ;;       # run only step 9, no GitHub calls
    --update-agent-key) update_agent_key=1; shift ;;   # step 8: re-store the App key secret (after rekey)
    -h|--help) sed -n '2,42p' "$0"; exit 0 ;;
    *) echo "unknown argument: $1" >&2; exit 2 ;;
  esac
done
[[ "$mode" == solo || "$mode" == team ]] || { echo "--mode must be solo or team" >&2; exit 2; }
# SDLC_AUTO_MERGE is read by THE RULE in .sdlc/scripts/auto-merge.sh (#101): empty when auto-merge is
# off. A value given with --auto-merge goes through the same rule, before anything uses it.
auto_merge_sh="$(dirname "$0")/auto-merge.sh"
if ((auto_merge_given)); then auto_merge="$(SDLC_AUTO_MERGE="$auto_merge" bash "$auto_merge_sh" --method)"; fi

protection_json() {
  local approvals=0 code_owners=false checks='["check", "pr-title", "claude-review"]'
  [[ "$mode" == team ]] && approvals=1 code_owners=true
  jq -n --argjson n "$approvals" --argjson co "$code_owners" --argjson checks "$checks" '{
    required_status_checks: { strict: true, contexts: $checks },
    enforce_admins: true,
    required_conversation_resolution: true,
    required_pull_request_reviews: {
      require_code_owner_reviews: $co,
      required_approving_review_count: $n,
      dismiss_stale_reviews: true
    },
    restrictions: null,
    allow_force_pushes: false,
    allow_deletions: false
  }'
}
# What step 6 PUTs: protection_json plus what the repo already has on top of it (required
# checks and strictness settings someone added by hand), so a re-run never removes them. A PUT
# replaces the whole protection, so anything not carried over here is reset.
merged_protection() {  # <current protection JSON, or empty>
  protection_json | jq --argjson have "${1:-null}" '
    def on(x): if (x | type) == "object" then x.enabled else x end;
    if $have == null then . else
      .required_status_checks.contexts =
        (.required_status_checks.contexts + [$have.required_status_checks.contexts[]?] | unique
         # `review` (the check run of the review job) was the gate before the `claude-review`
         # status: a skipped job satisfied it (#101), so it is never carried over.
         | map(select(. != "review")))
      | .required_linear_history = (on($have.required_linear_history) // false)
      | .required_pull_request_reviews.require_last_push_approval =
          ($have.required_pull_request_reviews.require_last_push_approval // false)
    end'
}
if ((print_protection)); then merged_protection "${SDLC_HAVE_PROTECTION:-}"; exit 0; fi

ok()   { printf '  \033[32m✓\033[0m %s\n' "$*"; }
todo() { printf '  \033[33m!\033[0m %s\n' "$*"; }
step() { printf '\n\033[1m%s\033[0m\n' "$*"; }
run()  { if ((dry)); then printf '    would run: %s\n' "$*"; else "$@"; fi; }

# Step 9: append every line of .sdlc/templates/gitignore that .gitignore lacks. Idempotent.
merge_gitignore() {
  local line missing=()
  if [[ ! -f .sdlc/templates/gitignore ]]; then
    todo ".sdlc/templates/gitignore not found; run make sync-sdlc first"
    return 0
  fi
  while IFS= read -r line; do
    [[ -z "$line" || "$line" == \#* ]] && continue
    [[ -f .gitignore ]] && grep -qxF -- "$line" .gitignore && continue
    missing+=("$line")
  done < .sdlc/templates/gitignore
  if ((${#missing[@]} == 0)); then ok ".gitignore has every baseline line"
  elif ((dry)); then echo "    would add to .gitignore: ${missing[*]}"
  else
    { if [[ -s .gitignore ]]; then echo; fi
      echo "# claude-sdlc baseline (.sdlc/templates/gitignore)"
      printf '%s\n' "${missing[@]}"; } >> .gitignore
    todo "added ${#missing[@]} line(s) to .gitignore; commit it in a PR"
  fi
}

cd "$(git rev-parse --show-toplevel)"
if ((gitignore_only)); then merge_gitignore; exit 0; fi
for tool in gh git jq; do command -v "$tool" >/dev/null || { echo "missing: $tool" >&2; exit 1; }; done
gh auth status >/dev/null 2>&1 || { echo "run: gh auth login" >&2; exit 1; }
repo="${repo:-$(gh repo view --json nameWithOwner -q .nameWithOwner)}"
owner="${repo%%/*}"
# The variables are read the way .sdlc/scripts/auto-merge.sh reads them (repo, then organization;
# only "not found" means unset). Not `gh variable get`: gh before 2.48 (Ubuntu's packaged
# 2.46) has no `get`, and its error was swallowed as "not set" (spellbound3d, #89).
read_setting() { GITHUB_REPOSITORY="$repo" bash "$auto_merge_sh" --setting "$1"; }
if ((auto_merge_given == 0)) && ! auto_merge="$(GITHUB_REPOSITORY="$repo" bash "$auto_merge_sh" --method)"; then
  todo "can't read the SDLC_AUTO_MERGE variable, so auto-merge is treated as off; re-run with --auto-merge <method> to set it up"
  auto_merge=""
fi


echo "Configuring $repo$( ((dry)) && echo ' (dry run)')"

step "1. Executable bits on committed scripts"
bad=$(git ls-files -s '*.sh' | awk '$1 != "100755" {print $4}')
if [[ -z "$bad" ]]; then ok "all *.sh are 100755"
else
  for f in $bad; do run git update-index --chmod=+x "$f"; done
  todo "marked executable: $(echo $bad); commit this in a PR"
fi

step "2. Labels"
labels=$(gh label list -R "$repo" --limit 200 --json name -q '.[].name')
while IFS='|' read -r name color desc; do
  if grep -qx "$name" <<<"$labels"; then ok "label $name"
  else
    run gh label create "$name" -R "$repo" --color "$color" --description "$desc"
    ((dry)) || ok "created label $name"
  fi
done <<'EOF'
pipeline|5319e7|Pipeline, tooling and permissions (platform team)
review|0e8a16|Add to run the Claude review again on the latest push
EOF

step "3. CODEOWNERS"
want="* @$owner"
if [[ -f .github/CODEOWNERS ]] && grep -qxF "$want" .github/CODEOWNERS; then ok ".github/CODEOWNERS names @$owner"
else
  if ((dry)); then echo "    would write: $want"
  else
    mkdir -p .github
    printf '# Code owners approve PRs when branch protection runs in team mode.\n# The agent never counts as a code owner.\n%s\n' "$want" > .github/CODEOWNERS
  fi
  todo ".github/CODEOWNERS set to @$owner; commit it in a PR (team mode needs it on main)"
fi

step "4. Claude token secret (CLAUDE_CODE_OAUTH_TOKEN)"
has_secret=0
gh secret list -R "$repo" --json name -q '.[].name' | grep -x CLAUDE_CODE_OAUTH_TOKEN >/dev/null && has_secret=1
if ((has_secret)) && ! ((dry)) && ! ((skip_token)); then
  read -rp "  secret already exists; replace it? [y/N] " answer
  [[ "$answer" == [yY]* ]] || skip_token=1
fi
if ((skip_token)); then
  if ((has_secret)); then ok "secret exists"; else todo "secret missing; re-run without --skip-token"; fi
elif ((dry)); then
  ((has_secret)) && ok "secret exists (a real run asks whether to replace it)" \
    || echo "    would prompt for the token, test it with claude -p, then gh secret set"
else
  echo "  Run 'claude setup-token' in another terminal and copy the token it prints."
  echo "  Paste it below (input hidden). Line wraps are fine; finish with an empty line."
  token=""
  while IFS= read -rs line && [[ -n "$line" ]]; do token+="$line"; done
  token="$(tr -d '[:space:]' <<<"$token")"
  [[ "$token" == sk-ant-oat01-* ]] || { echo "  token should start with sk-ant-oat01- (got ${#token} chars); not saved" >&2; exit 1; }
  if command -v claude >/dev/null; then
    reply=$(CLAUDE_CODE_OAUTH_TOKEN="$token" claude -p "reply with just: ok" 2>&1 || true)
    [[ "$reply" == *ok* ]] || { echo "  token test failed: ${reply:0:200}" >&2; exit 1; }
    ok "token works locally"
  fi
  printf '%s' "$token" | gh secret set CLAUDE_CODE_OAUTH_TOKEN -R "$repo"
  unset token
  ok "secret saved"
fi

step "5. Let GitHub Actions create pull requests"
if [[ "$(gh api "repos/$repo/actions/permissions/workflow" -q .can_approve_pull_request_reviews)" == true ]]; then
  ok "already allowed"
else
  echo '{"default_workflow_permissions":"read","can_approve_pull_request_reviews":true}' \
    | run gh api -X PUT "repos/$repo/actions/permissions/workflow" --input -
  ((dry)) || ok "allowed (an approval by Actions never counts: team mode requires a code owner)"
fi

step "6. Branch protection on main ($mode mode)"
summary="PR + 'check', 'pr-title' and 'claude-review' statuses, up to date with main, no admin bypass"
[[ "$mode" == team ]] && summary+=", 1 code-owner approval" || summary+=", 0 approvals (you merge; the hook stops the agent)"
# Compare the settings that matter, normalised, with what this mode wants (#91: every setting
# protection_json sets is compared, so a later change by hand shows up and is put back).
shape='def on(x): if (x | type) == "object" then x.enabled else x end;
       {checks: (.required_status_checks.contexts | sort),
        strict: .required_status_checks.strict,
        admins: on(.enforce_admins),
        conversations: on(.required_conversation_resolution),
        approvals: .required_pull_request_reviews.required_approving_review_count,
        owners: .required_pull_request_reviews.require_code_owner_reviews,
        dismiss: .required_pull_request_reviews.dismiss_stale_reviews}'
have_raw="$(gh api "repos/$repo/branches/main/protection" 2>/dev/null || true)"
if jq -e '[.required_status_checks.contexts[]?] | index("review")' <<<"$have_raw" >/dev/null 2>&1; then
  summary+="; the old review check is no longer required (a skipped review job satisfied it)"
fi
want="$(merged_protection "$have_raw" | jq -c "$shape")"
have="$(jq -c "$shape" <<<"$have_raw" 2>/dev/null || true)"
if [[ "$have" == "$want" ]]; then
  ok "already protected: $summary"
elif ((dry)); then
  echo "    would PUT repos/$repo/branches/main/protection"
  echo "    have: ${have:-none}"
  echo "    want: $want"
elif merged_protection "$have_raw" | gh api -X PUT "repos/$repo/branches/main/protection" --input - >/dev/null 2>/tmp/bootstrap-err; then
  ok "protected: $summary"
else
  todo "could not protect main: $(head -c 200 /tmp/bootstrap-err). Private repos on a free plan need GitHub Pro."
fi
# Opt-in auto-merge (#89). .sdlc/scripts/auto-merge.sh re-checks approvals and the review check live;
# the stale-approval setting needs admin to read, so record it here, where it was just read.
if [[ -n "$auto_merge" && "$mode" != team ]]; then
  todo "SDLC_AUTO_MERGE=$auto_merge, but solo mode requires no approval, so the pipeline won't auto-merge. Use --mode team, or delete the variable."
elif [[ -n "$auto_merge" ]]; then
  if [[ "$(gh api "repos/$repo" -q .allow_auto_merge)" == true ]]; then ok "repo allows auto-merge"
  else run gh api -X PATCH "repos/$repo" -F allow_auto_merge=true --silent; ((dry)) || ok "allowed auto-merge on the repo"
  fi
  # Unreadable counts as possibly set: it's written if main qualifies, deleted if not.
  confirmed="$(read_setting SDLC_AUTO_MERGE_CONFIRMED)" || confirmed="unknown"
  if ((dry)); then
    echo "    would confirm main's protection for auto-merge (variable SDLC_AUTO_MERGE_CONFIRMED)"
  elif gh api "repos/$repo/branches/main/protection" | jq -e '
      (.required_pull_request_reviews.required_approving_review_count // 0) >= 1
      and .required_pull_request_reviews.dismiss_stale_reviews == true
      and ([.required_status_checks.contexts[]?] | index("claude-review")) != null' >/dev/null 2>&1; then
    [[ "$confirmed" == true ]] || gh variable set SDLC_AUTO_MERGE_CONFIRMED -R "$repo" --body true
    ok "auto-merge ($auto_merge) confirmed: approval required, stale approvals dismissed, the claude-review status required"
  else
    if [[ -n "$confirmed" ]] && ! out="$(gh variable delete SDLC_AUTO_MERGE_CONFIRMED -R "$repo" 2>&1)"; then
      grep -q '404' <<<"$out" || todo "couldn't delete the SDLC_AUTO_MERGE_CONFIRMED variable; delete it by hand, or auto-merge.sh will still trust it"
    fi
    todo "main doesn't qualify for auto-merge yet (approval, stale-approval dismissal and the claude-review status), so the pipeline won't enable it"
  fi
else
  # Auto-merge is off: a confirmation left from when it was on would be trusted if it's turned
  # on again later, whatever main's protection is by then (#101). Remove it.
  confirmed="$(read_setting SDLC_AUTO_MERGE_CONFIRMED 2>/dev/null)" || confirmed=""
  if [[ -n "$confirmed" ]]; then
    if ((dry)); then
      echo "    would delete SDLC_AUTO_MERGE_CONFIRMED (auto-merge is off)"
    elif out="$(gh variable delete SDLC_AUTO_MERGE_CONFIRMED -R "$repo" 2>&1)" || grep -q '404' <<<"$out"; then
      ok "deleted SDLC_AUTO_MERGE_CONFIRMED (auto-merge is off)"
    else
      todo "couldn't delete the SDLC_AUTO_MERGE_CONFIRMED variable; delete it by hand, or auto-merge.sh will trust it if auto-merge is turned on again"
    fi
  fi
fi

step "7. Delete PR branches after merge"
if [[ "$(gh api "repos/$repo" -q .delete_branch_on_merge)" == true ]]; then
  ok "already on"
else
  run gh api -X PATCH "repos/$repo" -F delete_branch_on_merge=true --silent
  ((dry)) || ok "turned on"
fi

step "8. Claude agent identity (GitHub App)"
export SDLC_AGENT_REPO="$repo"  # the App and its config belong to this repo
ci=agent  # the spec workflow acts as the same App as local sessions
if ! agent="$(.sdlc/scripts/agent-identity.sh show 2>/dev/null)"; then
  todo "no App set up: Claude sessions act as you. Create one with: .sdlc/scripts/agent-identity.sh create"
else
  read -r _ app_slug <<<"$agent"
  if .sdlc/scripts/agent-identity.sh token >/dev/null 2>/tmp/bootstrap-err; then
    ok "$app_slug[bot] can act on $repo"
  else
    todo "install $app_slug on $repo: https://github.com/apps/$app_slug/installations/new"
  fi
  read -r app_id app_slug <<<"$agent"
  vars=$(gh variable list -R "$repo" --json name,value -q '.[] | "\(.name)=\(.value)"' 2>/dev/null || true)
  for pair in "SDLC_AGENT_APP_ID=$app_id" "SDLC_AGENT_APP_SLUG=$app_slug"; do
    if grep -qxF "$pair" <<<"$vars"; then ok "variable ${pair%%=*}"
    else run gh variable set "${pair%%=*}" -R "$repo" --body "${pair#*=}"; ((dry)) || ok "set variable ${pair%%=*}"
    fi
  done
  if ((update_agent_key == 0)) && gh secret list -R "$repo" --json name -q '.[].name' | grep -x SDLC_AGENT_APP_KEY >/dev/null; then
    ok "secret SDLC_AGENT_APP_KEY (after a rekey, re-run with --update-agent-key)"
  elif ((dry)); then echo "    would store $ci's private key as secret SDLC_AGENT_APP_KEY"
  else .sdlc/scripts/agent-identity.sh key | gh secret set SDLC_AGENT_APP_KEY -R "$repo"; ok "stored secret SDLC_AGENT_APP_KEY ($ci)"
  fi
  [[ "$mode" == team ]] || todo "Claude has its own identity: re-run with --mode team so GitHub requires your approval on its PRs"
fi

step "9. .gitignore baseline"
merge_gitignore

step "10. Actions event policy for the Claude review (public repos)"
policy_sh=.sdlc/scripts/review-event-policy.sh  # from the top level, like step 8
rc=0; why="$(bash "$policy_sh" check "$repo")" || rc=$?
case $rc in
  0) ok "$why" ;;
  1) if ((dry)); then
       echo "    $why"
       echo "    would create: $(bash "$policy_sh" body | jq -c .)"
     elif out="$(bash "$policy_sh" create "$repo" 2>&1)"; then
       ok "$out: only sdlc-claude-review.yml, only pull_request_target"
     else
       todo "$why. Couldn't add the policy ($(head -c 200 <<<"$out")): add it in Settings > Actions > Policies (.sdlc/docs/public-repos.md)"
     fi ;;
  *) todo "$why: check Settings > Actions > Policies by hand (.sdlc/docs/public-repos.md)" ;;
esac

step "11. Claude GitHub app (manual)"
todo "install it on $repo: https://github.com/apps/claude → Configure → Only select repositories"

step "12. Claude Code workspace trust (manual)"
todo "run 'claude' in this folder once and accept the trust prompt"

echo
echo "Done. Verify: open a test PR and check that 'check', 'pr-title' and 'claude-review' pass and Claude posts a review summary."
