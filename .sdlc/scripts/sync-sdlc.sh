#!/usr/bin/env bash
# Pull the pipeline from the claude-sdlc framework into this (consumer) repo.
#
# Usage: .sdlc/scripts/sync-sdlc.sh [ref]     ref = tag, branch or SHA (default: latest vX.Y.Z tag,
#        make sync-sdlc REF=main          or main if there are no releases yet)
#
# Env:
#   SDLC_REPO    GitHub repo to pull from (default: stickleprojects/claude-sdlc)
#   SDLC_SOURCE  local path or URL to clone instead of SDLC_REPO, e.g. ../claude-sdlc
#                to try unpushed framework changes; the scenario tests use this.
#
# Copies the files the framework owns (the list in .sdlc/sync-paths.txt), merging in any local edits
# instead of overwriting them (a clash stops the sync, like a git merge conflict), and records the exact commit in .sdlc/version and the installed files in .sdlc/files.
# Files the consumer adds, even inside framework folders such as .github/workflows or
# .claude/skills, are never touched. The result is staged for review in a PR.
#
# This script is itself framework-owned and may overwrite itself, so everything runs
# inside main(), which bash reads in full before executing.
set -euo pipefail

main() {
  local repo="${SDLC_REPO:-stickleprojects/claude-sdlc}" source="${SDLC_SOURCE:-}"
  local ref="${1:-}"

  # What the sync copies, and where, is the list in .sdlc/sync-paths.txt of the ref being
  # synced (read below, once it is checked out). sync-identical.sh reads the same file (#233).
  local paths=() skips=()
  # Where the sync keeps its own records, and where versions before v0.11 kept them.
  local files_list=".sdlc/files" version_file=".sdlc/version"
  local old_files_list=".sdlc-files" old_version_file=".sdlc-version"
  # make targets the synced files call: "<target> <what uses it>". The project's Makefile
  # defines the stack contract and includes .sdlc/sdlc.mk, which brings the rest (#133).
  local contract_targets=(
    "setup stack contract: install dependencies"
    "fmt stack contract: the format-after-edit hook"
    "lint stack contract: make check"
    "test stack contract: make check"
    "validate stack contract: artifact checks in make check, via the SDLC tool's check"
    "check stack contract: CI and every skill"
  )
  local optional_targets=(
    "coverage optional: /sdlc-build runs it when present"
    "deploy-dev optional: deploys to dev"
    "deploy-prod optional: the production gate's release route"
  )
  # What .sdlc/sdlc.mk defines; a project that still defines one itself should delete it.
  local sdlc_mk_targets=(new-change status next clauses exec-bits evals sync-sdlc)
  # Repo secrets and variables the synced workflows use: "<secret|variable> <NAME> <what uses it>".
  # Required ones break those workflows when missing. The agent App's three are optional but
  # go together: half set up, spec-from-intent or the Claude review fails at run time.
  # tests/test_scenario.py checks that every secrets.* and vars.* in the workflows is listed.
  local required_settings=(
    "secret CLAUDE_CODE_OAUTH_TOKEN the Claude review, @claude mentions, spec-from-intent and the agent evals"
  )
  local app_settings=(
    "variable SDLC_AGENT_APP_ID"
    "variable SDLC_AGENT_APP_SLUG"
    "secret SDLC_AGENT_APP_KEY"
  )
  # Opt-in auto-merge (#89): not reported when unset. When set, main's protection is checked.
  # The sync only reads these; it never writes repo variables, so an update can't reset them.
  local auto_merge_settings=(
    "variable SDLC_AUTO_MERGE"
    "variable SDLC_AUTO_MERGE_CONFIRMED"
    "variable SDLC_AUTO_MERGE_PRS"
  )
  # Optional runner (#126): every framework job runs on vars.SDLC_RUNNER when it's set, except
  # for fork PRs, which stay on GitHub-hosted runners. The jobs that run `make check` or the
  # evals take vars.SDLC_RUNNER_HEAVY first when it's set (#222). A fork PR can edit that line in
  # its own copy of the workflow, though, so on a public repo the sync checks that fork PR
  # workflows wait for a person's approval.
  local runner_settings=(
    "variable SDLC_RUNNER"
    "variable SDLC_RUNNER_HEAVY"
  )
  # Optional dependency bots the Claude review accepts (#142). Not reported when unset. A
  # Dependabot PR's workflows get only Dependabot secrets, so the review's token must be one too.
  local review_bot_settings=(
    "variable SDLC_REVIEW_EXTRA_BOTS"
  )
  # Optional (#163): `check` waits for a clean Claude review. Not reported when unset.
  local check_order_settings=(
    "variable SDLC_CHECK_AFTER_REVIEW"
  )
  # Optional (#244): the make target a PR's `check` runs, `check` by default. Not reported when unset.
  local pr_check_settings=(
    "variable SDLC_PR_CHECK_TARGET"
  )
  # Optional (#343): a docs-only PR runs SDLC_PR_DOCS_TARGET (`validate`); SDLC_PR_DOCS_SKIP=off
  # turns that off. On by default, so not reported when unset.
  local pr_docs_settings=(
    "variable SDLC_PR_DOCS_SKIP"
    "variable SDLC_PR_DOCS_TARGET"
  )
  # Optional (#240): a docs-only push to main runs make validate, not make check FULL=1. Not
  # reported when unset.
  local main_docs_settings=(
    "variable SDLC_MAIN_DOCS_SKIP"
  )
  # Optional (#174): a build PR may amend its plan, approved in one thread. Not reported when unset.
  local plan_amend_settings=(
    "variable SDLC_BUILD_AMENDS_PLAN"
  )
  # Optional (#182): turn off carrying a review forward over a base merge. Not reported when unset.
  local carry_forward_settings=(
    "variable SDLC_REVIEW_CARRY_FORWARD"
  )

  cd "$(git rev-parse --show-toplevel)"
  if [[ -n "$(git status --porcelain)" ]]; then
    echo "working tree has uncommitted changes; commit or stash them first" >&2
    return 1
  fi

  local tmp label
  tmp="$(mktemp -d)"
  trap 'rm -rf "$tmp"' RETURN
  if [[ -n "$source" ]]; then
    label="$source"
    git clone --quiet "$source" "$tmp/fw"
    [[ -n "$ref" ]] || ref="$(git -C "$tmp/fw" tag --list 'v*.*.*' --sort=-v:refname | head -1)"
  else
    label="$repo"
    gh repo clone "$repo" "$tmp/fw" -- --quiet
    [[ -n "$ref" ]] || ref="$(git -C "$tmp/fw" tag --list 'v*.*.*' --sort=-v:refname | head -1)"
  fi
  ref="${ref:-main}"
  git -C "$tmp/fw" -c advice.detachedHead=false checkout --quiet "$ref"
  local sha
  sha="$(git -C "$tmp/fw" rev-parse HEAD)"
  echo "syncing from $label@$ref (${sha:0:7})"

  local manifest="$tmp/fw/.sdlc/sync-paths.txt" kind a1 a2
  [[ -f "$manifest" ]] || { echo "$label@$ref has no .sdlc/sync-paths.txt" >&2; return 1; }
  while read -r kind a1 a2; do
    case "$kind" in
      path) paths+=("$a1:$a2") ;;
      skip) skips+=("$a1 $a2") ;;
    esac
  done < <(grep -vE '^[[:space:]]*(#|$)' "$manifest")

  # This script is itself part of what changes between versions. If the framework's
  # copy differs from the one running, run that copy instead (once), so files a new
  # version adds arrive in this sync, not the next one.
  if [[ -z "${SDLC_SYNC_SELF_UPDATED:-}" ]] && ! cmp -s "$tmp/fw/.sdlc/scripts/sync-sdlc.sh" "$0"; then
    echo "  the sync script itself changed; running the new one"
    SDLC_SYNC_SELF_UPDATED=1 bash "$tmp/fw/.sdlc/scripts/sync-sdlc.sh" "$ref"
    return $?
  fi

  # Install the new set, then delete files the previous sync installed (.sdlc/files) that
  # the framework has since dropped. Local edits are never lost: each file is merged three
  # ways, like `git merge`, against the base the previous sync installed (the commit in
  # .sdlc/version). A file unchanged locally takes the new version; a local edit is kept
  # and the framework's changes merged into it; a clash gets conflict markers and fails
  # the sync. Without a base (first sync, or a file the consumer already had), a file that
  # differs is a conflict. Writing in place, never delete-then-copy, matters: this script
  # is one of the files, and deleting an open file on some filesystems (NTFS via FUSE)
  # leaves a stray .fuse_hidden* behind. Files the consumer added are never touched.
  local previous="" base_sha="" base_ref="" files_list_src="" version_src="" upgrading=0
  [[ -f "$files_list" ]] || files_list_src="$old_files_list"
  [[ -f "$version_file" ]] || version_src="$old_version_file"
  [[ -f "${files_list_src:-$files_list}" ]] && previous="$(cat "${files_list_src:-$files_list}")"
  if [[ -f "${version_src:-$version_file}" ]]; then
    upgrading=1  # an earlier sync installed the framework, so this one is an upgrade
    base_ref="$(sed -n '1s/^[^@]*@//p' "${version_src:-$version_file}")"
    base_sha="$(sed -n '2p' "${version_src:-$version_file}")"
    git -C "$tmp/fw" cat-file -e "${base_sha}^{commit}" 2>/dev/null || base_sha=""
  fi

  local pair src dst file installed=() merged=() conflicts=() kept=() sidecars=() executables=()
  local carried=() moved=() policy_moved=0
  # The framework's executable files, by git's recorded mode (#79): the consumer's copies get
  # the same bit, whatever their extension. Nothing else is touched.
  local fw_exec
  fw_exec="$(git -C "$tmp/fw" ls-files -s | awk '$1 == "100755" { print $4 }')"
  # The v0.11 move (#133): where a file now under .sdlc/ lived before, in the consumer repo
  # (legacy_of) and in the framework (legacy_fw_of). The first sync after it uses these to
  # carry local edits to the new place and to delete the old copies.
  legacy_of() {  # <consumer path>
    case "$1" in
      .sdlc/src/sdlc/*) echo "tools/sdlc/src/sdlc/${1#.sdlc/src/sdlc/}" ;;
      .sdlc/hooks/* | .sdlc/skills/* | .sdlc/agents/*) echo ".claude/${1#.sdlc/}" ;;
      .sdlc/docs/* | .sdlc/scripts/* | .sdlc/templates/* | .sdlc/prompts/* | .sdlc/evals/* | .sdlc/REVIEW.md)
        echo "${1#.sdlc/}" ;;
    esac
  }
  legacy_fw_of() {  # <framework path>
    case "$1" in
      .sdlc/src/sdlc/*) echo "src/sdlc/${1#.sdlc/src/sdlc/}" ;;
      # The stubs lived in the framework's own .claude/ until #205.
      .sdlc/claude/*) echo ".claude/${1#.sdlc/claude/}" ;;
      *) legacy_of "$1" ;;
    esac
  }
  was_installed() { grep -qxF -- "$1" <<<"$previous"; }
  base_of() {  # <framework path> <out file>: the file as the previous sync installed it
    rm -f "$2"
    [[ -n "$base_sha" ]] || return 1
    git -C "$tmp/fw" show "$base_sha:$1" > "$2" 2>/dev/null && return 0
    local old
    old="$(legacy_fw_of "$1")"
    [[ -n "$old" ]] && git -C "$tmp/fw" show "$base_sha:$old" > "$2" 2>/dev/null
  }
  install_file() {  # <framework path> <consumer path>
    local new="$tmp/fw/$1" base="$tmp/base" out="$tmp/merged"
    installed+=("$2")
    grep -qxF -- "$1" <<<"$fw_exec" && executables+=("$2")
    # Its old copy was carried to .sdlc/ (below), so this path now gets the new file as is.
    if printf '%s\n' ${carried[@]+"${carried[@]}"} | grep -xF -- "$2" >/dev/null; then
      cp "$new" "$2"
      return
    fi
    # First sync after the move: a locally edited old copy becomes the starting point here,
    # so the edits are merged into the new file like any other local change.
    local legacy
    legacy="$(legacy_of "$2")"
    if [[ ! -e "$2" && -n "$legacy" && -f "$legacy" ]] && was_installed "$legacy"; then
      moved+=("$legacy")
      if ! { base_of "$1" "$base" && cmp -s "$base" "$legacy"; }; then
        if [[ "$2" == ".sdlc/skills/security-policy/SKILL.md" ]]; then
          # The policy is the project's own, so it becomes its override, not a merge into the
          # framework's placeholder (#133). The frontmatter stays in the stub.
          local policy=".sdlc-local/skills/security-policy/SKILL.md"
          if [[ ! -e "$policy" ]]; then
            mkdir -p "$(dirname "$policy")"
            awk 'NR == 1 && /^---$/ { fm = 1; next } fm && /^---$/ { fm = 0; next } !fm' \
              "$legacy" > "$policy"
            policy_moved=1
          fi
        else
          mkdir -p "$(dirname "$2")"
          cp "$legacy" "$2"
        fi
        carried+=("$legacy")
      fi
    fi
    if [[ ! -e "$2" ]]; then
      mkdir -p "$(dirname "$2")"
      cp "$new" "$2"
      return
    fi
    cmp -s "$new" "$2" && return
    if base_of "$1" "$base" && cmp -s "$base" "$2"; then
      cp "$new" "$2"  # unchanged locally: take the new version (cp writes in place)
      return
    fi
    [[ -f "$base" ]] || : > "$base"
    local rc=0
    git merge-file -p -L "yours" -L "${base_ref:-none}" -L "$ref" "$2" "$base" "$new" > "$out" || rc=$?
    if ((rc == 0)); then
      merged+=("$2")
    elif ((rc < 128)); then
      conflicts+=("$2")
    else  # can't merge (binary?): leave the local file alone, put the new one beside it
      cp "$new" "$2.sdlc-new"
      sidecars+=("$2.sdlc-new")
      return
    fi
    cat "$out" > "$2"
  }
  # The Makefile is the consumer's, but the synced hooks, skills and workflows call these
  # targets. Name the ones it doesn't define (each line: target, what uses it).
  report_targets() {
    local have line t missing=() dup=()
    if [[ -f Makefile ]] && ! grep -qE '^-?include[[:space:]]+\.sdlc/sdlc\.mk[[:space:]]*$' Makefile; then
      echo "your Makefile doesn't include the pipeline's targets; add this line near the top:"
      echo "  include .sdlc/sdlc.mk"
    fi
    for t in "${sdlc_mk_targets[@]}"; do
      if [[ -f Makefile ]] && grep -qE "^$t[[:space:]]*:([^=]|$)" Makefile; then dup+=("$t"); fi
    done
    if ((${#dup[@]})); then
      echo "your Makefile defines targets .sdlc/sdlc.mk now provides; delete yours:"
      echo "  ${dup[*]}"
    fi
    have="$(make -pRrq __sdlc_probe__ 2>/dev/null | awk '
      /^# Not a target/ { skip = 1; next }
      /^[a-zA-Z0-9][^$#\/\t=]*:([^=]|$)/ && !skip {
        split($0, a, ":"); n = split(a[1], t, " "); for (i = 1; i <= n; i++) print t[i] }
      { skip = 0 }')" || true  # make exits 2 here: the probe target doesn't exist
    # CLAUDE.md's `Deploy targets: none` says the project has nothing to deploy, so the sync
    # stops naming deploy-dev and deploy-prod every time (#234, .sdlc/docs/settings.md).
    local no_deploy=""
    grep -qiE '^(- )?Deploy targets:[[:space:]]*`?none`?[[:space:]]*$' CLAUDE.md 2>/dev/null && no_deploy=1
    for line in "${contract_targets[@]}" "${optional_targets[@]}"; do
      t="${line%% *}"
      [[ -n "$no_deploy" && "$t" == deploy-* ]] && continue
      grep -qxF -- "$t" <<<"$have" || missing+=("$line")
    done
    ((${#missing[@]})) || return 0
    echo "your Makefile doesn't define these targets the pipeline uses:"
    for line in "${missing[@]}"; do echo "  make ${line%% *}  (${line#* })"; done
  }
  # Check the GitHub repo's secrets and variables by name (values are never readable). Skipped
  # quietly without a GitHub origin or a logged-in gh, so the sync works offline and in CI.
  report_settings() {
    # Plain strings, not arrays: under set -u, bash before 4.4 (macOS) treats an empty
    # array's expansion as an unbound variable.
    local url gh_repo secrets="" vars="" line kind name uses rc
    local have="" missing="" n_missing=0 unknown="" out="" admin=""
    # What only an admin can read, gathered into one line at the end (#234): the same
    # "not checked" lines every sync get ignored, and then a real one is missed.
    url="$(git remote get-url origin 2>/dev/null)" || return 0
    [[ "$url" =~ github\.com[:/]([^/]+/[^/]+)$ ]] || return 0
    gh_repo="${BASH_REMATCH[1]%.git}"
    command -v gh >/dev/null && gh auth status >/dev/null 2>&1 || return 0
    names_of() {  # <secret|variable>: the repo's own names plus the org's shared with it
      local plural="${1}s"
      gh "$1" list -R "$gh_repo" --json name -q '.[].name' 2>/dev/null || return 1
      gh api --paginate "repos/$gh_repo/actions/organization-$plural" --jq ".$plural[].name" \
        2>"$tmp/gh-err" && return 0
      grep -q 'HTTP 422' "$tmp/gh-err"  # 422: a personal account's repo, which has no org ones
    }
    secrets="$(names_of secret)" || unknown+=" secret"
    vars="$(names_of variable)" || unknown+=" variable"
    set_in() {  # <kind> <name>: 0 set, 1 missing, 2 can't tell
      [[ "$unknown " == *" $1 "* ]] && return 2
      if [[ "$1" == secret ]]; then grep -qxF -- "$2" <<<"$secrets"; else grep -qxF -- "$2" <<<"$vars"; fi
    }
    for line in "${required_settings[@]}"; do
      read -r kind name uses <<<"$line"
      rc=0; set_in "$kind" "$name" || rc=$?
      ((rc != 1)) || out+="  MISSING (required): $kind $name. Without it these fail: $uses. Set it with .sdlc/scripts/bootstrap-github.sh."$'\n'
    done
    local id=2 key=2 slug=2  # 0 set, 1 missing, 2 can't tell
    for line in "${app_settings[@]}"; do
      read -r kind name <<<"$line"
      rc=0; set_in "$kind" "$name" || rc=$?
      case $name in SDLC_AGENT_APP_ID) id=$rc ;; SDLC_AGENT_APP_KEY) key=$rc ;; *) slug=$rc ;; esac
      case $rc in 0) have+=" $name" ;; 1) missing+=" $name"; ((n_missing += 1)) ;; esac
    done
    # Two halves (#377): spec-from-intent uses the ID and key, and skips the App when the ID is
    # empty (so an ID without the key fails, a key without the ID is unused); the Claude review
    # uses only the slug (allowed_bots), to accept the App's PRs. The slug alone is a working setup.
    if ((id == 0 && key == 1)); then
      out+="  ERROR: the agent App is half set up:$have set,$missing missing. Spec-from-intent fails until SDLC_AGENT_APP_KEY is set too (.sdlc/docs/setup-agent-apps.md)."$'\n'
    elif ((id == 1 && key == 0)); then
      out+="  WARNING: the agent App is half set up:$have set,$missing missing. Spec PRs open as github-actions[bot] until SDLC_AGENT_APP_ID is set too (.sdlc/docs/setup-agent-apps.md)."$'\n'
    elif ((slug == 1)) && ((id == 0 || key == 0)); then
      out+="  WARNING: the agent App has no SDLC_AGENT_APP_SLUG: spec PRs open as the App, and the Claude review refuses them until it's set (.sdlc/docs/setup-agent-apps.md)."$'\n'
    elif ((slug == 0 && id == 1 && key == 1)); then
      out+="  note: only SDLC_AGENT_APP_SLUG is set, which is enough for the Claude review to accept PRs a session opens as the App. Spec PRs still open as github-actions[bot]; set SDLC_AGENT_APP_ID and SDLC_AGENT_APP_KEY to open them as the App (.sdlc/docs/setup-agent-apps.md)."$'\n'
    elif ((n_missing == ${#app_settings[@]})); then
      out+="  not set (optional): the agent App (${missing# }). Without it, spec PRs open as github-actions[bot] and need the 'Approve and run workflows' click (.sdlc/docs/setup-agent-apps.md)."$'\n'
    fi
    # A repo from before v0.10 requires the old `review` check, which nothing posts on its sync PR:
    # that PR removes the old workflow, and main doesn't have the new one yet (#348).
    if gh api "repos/$gh_repo/branches/main/protection" 2>/dev/null | jq -e '
        [.required_status_checks.contexts[]?]
        | (index("review") != null) and (index("claude-review") == null)' >/dev/null 2>&1; then
      out+="  WARNING: main still requires the old 'review' check, which won't run on this sync PR, so it can't merge. Before merging, run .sdlc/scripts/bootstrap-github.sh --mode <solo|team> from the sync branch. If the PR then has no claude-review status, add its review label."$'\n'
    fi
    # Opt-in auto-merge: with this person's login (usually an admin), check main still qualifies.
    # The pipeline re-checks approvals and the review check live on each PR; the stale-approval
    # setting is the one an App token may not see, which SDLC_AUTO_MERGE_CONFIRMED stands in for.
    # By THE RULE in .sdlc/scripts/auto-merge.sh (#101): `off` is off, so it gets no warnings. A value
    # that can't be read still gets the check, as when only the name was known.
    local prot problems method=""
    if set_in variable SDLC_AUTO_MERGE; then
      method="$(GITHUB_REPOSITORY="$gh_repo" bash .sdlc/scripts/auto-merge.sh --method 2>/dev/null)" \
        || method="unknown"
    fi
    if [[ -n "$method" ]]; then
      if prot="$(gh api "repos/$gh_repo/branches/main/protection" 2>/dev/null)"; then
        problems="$(jq -r '[
          (if (.required_pull_request_reviews.required_approving_review_count // 0) < 1
            then "no approving review is required (solo mode)" else empty end),
          (if .required_pull_request_reviews.dismiss_stale_reviews != true
            then "stale approvals are not dismissed on push" else empty end),
          (if ([.required_status_checks.contexts[]?] | index("claude-review")) == null
            then "the claude-review status is not required" else empty end)
        ] | join("; ")' <<<"$prot" 2>/dev/null)"
        if [[ -n "$problems" ]]; then
          out+="  WARNING: SDLC_AUTO_MERGE is set, but main doesn't qualify: $problems. The pipeline won't enable auto-merge until .sdlc/scripts/bootstrap-github.sh --mode team fixes it."$'\n'
          if [[ "$problems" == *"stale approvals"* ]] && set_in variable SDLC_AUTO_MERGE_CONFIRMED; then
            out+="  ERROR: SDLC_AUTO_MERGE_CONFIRMED is set but no longer true of main. Delete it (gh variable delete SDLC_AUTO_MERGE_CONFIRMED) or re-run bootstrap."$'\n'
          fi
        fi
      else
        admin+="; main's branch protection, for SDLC_AUTO_MERGE"
      fi
    fi
    local private policy runner_var=""
    if set_in variable SDLC_RUNNER; then
      runner_var=SDLC_RUNNER
    elif set_in variable SDLC_RUNNER_HEAVY; then
      runner_var=SDLC_RUNNER_HEAVY
    fi
    if [[ -n "$runner_var" ]]; then
      private="$(gh api "repos/$gh_repo" --jq .private 2>/dev/null)" || private=""
      if [[ "$private" != true ]]; then
        policy="$(gh api "repos/$gh_repo/actions/permissions/fork-pr-contributor-approval" \
          --jq .approval_policy 2>/dev/null)" || policy=""
        if [[ -z "$policy" ]]; then
          admin+="; whether fork PR workflows need approval, for $runner_var (Settings > Actions > General, .sdlc/docs/self-hosted-runner.md)"
        elif [[ "$policy" != all_external_contributors ]]; then
          out+="  WARNING: $runner_var is set on a public repo, but some fork PRs run their workflows without approval ($policy). A fork PR can edit its workflow to run on your runner. In Settings > Actions > General, choose 'Require approval for all external contributors' (.sdlc/docs/self-hosted-runner.md)."$'\n'
        fi
      fi
    fi
    # A public repo blocks the review's pull_request_target run unless an Actions event policy
    # lets it through (#352): the run never starts, and nothing on the PR says why.
    local why
    rc=0; why="$(bash .sdlc/scripts/review-event-policy.sh check "$gh_repo" 2>/dev/null)" || rc=$?
    case $rc in
      0) ;;
      1) out+="  ERROR: $why. Run .sdlc/scripts/bootstrap-github.sh, which adds the narrowest policy, or see .sdlc/docs/public-repos.md."$'\n' ;;
      *) admin+="; $gh_repo's Actions event policies, which a public repo needs for the Claude review (.sdlc/docs/public-repos.md)" ;;
    esac
    # A repo that allows only selected actions fails a workflow at startup when it uses one
    # that isn't listed (#157: actions/upload-artifact). Check every action the synced
    # workflows use, plus oven-sh/setup-bun, which claude-code-action uses inside. A pattern
    # allows an action when the part before its `@` matches the action's name.
    local perms selected needed blocked="" action pattern ok
    if perms="$(gh api "repos/$gh_repo/actions/permissions" 2>/dev/null)"; then
      needed="$( { cat .github/workflows/sdlc-*.yml 2>/dev/null \
        | sed -nE 's#^\s*(- )?uses: ([A-Za-z0-9_.-]+/[A-Za-z0-9_./-]+)@.*#\2#p'
        echo oven-sh/setup-bun; } | sort -u)"
      case "$(jq -r .allowed_actions <<<"$perms" 2>/dev/null)" in
        all) ;;
        local_only) blocked="$(paste -sd ' ' <<<"$needed")" ;;
        selected)
          if selected="$(gh api "repos/$gh_repo/actions/permissions/selected-actions" 2>/dev/null)"; then
            while IFS= read -r action; do
              [[ -n "$action" ]] || continue
              ok=""
              [[ "$action" == actions/* && "$(jq -r .github_owned_allowed <<<"$selected")" == true ]] && ok=1
              [[ "$action" != actions/* && "$(jq -r .verified_allowed <<<"$selected")" == true ]] && ok=1  # can't tell
              while IFS= read -r pattern; do
                # shellcheck disable=SC2053  # the pattern is a glob on purpose
                [[ -n "$pattern" && "$action" == ${pattern%%@*} ]] && ok=1
              done < <(jq -r '.patterns_allowed[]?' <<<"$selected")
              [[ -n "$ok" ]] || blocked+=" $action"
            done <<<"$needed"
            blocked="${blocked# }"
          else
            admin+="; the selected actions $gh_repo allows, where the workflows need $(paste -sd ' ' <<<"$needed") (.sdlc/docs/self-hosted-runner.md)"
          fi
          ;;
      esac
      if [[ -n "$blocked" ]]; then
        out+="  ERROR: $gh_repo's allowed actions leave out $blocked, so the workflows that use them fail at startup. Add each as <name>@* in Settings > Actions > General (.sdlc/docs/self-hosted-runner.md)."$'\n'
      fi
    else
      admin+="; the actions $gh_repo allows (.sdlc/docs/self-hosted-runner.md)"
    fi
    local bots dependabot_secrets
    if set_in variable SDLC_REVIEW_EXTRA_BOTS; then
      if ! bots="$(gh api "repos/$gh_repo/actions/variables/SDLC_REVIEW_EXTRA_BOTS" --jq .value 2>/dev/null)"; then
        out+="  not checked: SDLC_REVIEW_EXTRA_BOTS is set, but can't read its value, so can't tell whether it names Dependabot."$'\n'
      elif [[ ",${bots// /}," == *",dependabot,"* || ",${bots// /}," == *",dependabot[bot],"* ]]; then
        if ! dependabot_secrets="$(gh api "repos/$gh_repo/dependabot/secrets" --jq '.secrets[].name' 2>/dev/null)"; then
          admin+="; $gh_repo's Dependabot secrets, which need CLAUDE_CODE_OAUTH_TOKEN since SDLC_REVIEW_EXTRA_BOTS names Dependabot"
        elif ! grep -qxF CLAUDE_CODE_OAUTH_TOKEN <<<"$dependabot_secrets"; then
          out+="  WARNING: SDLC_REVIEW_EXTRA_BOTS names Dependabot, but CLAUDE_CODE_OAUTH_TOKEN isn't a Dependabot secret in $gh_repo, and Dependabot PRs get only those. Their review fails until it is: gh secret set CLAUDE_CODE_OAUTH_TOKEN --app dependabot (an organization's Dependabot secret also works)."$'\n'
        fi
      fi
    fi
    for kind in $unknown; do
      out+="  not checked: can't read $gh_repo's $kind names, its own or its organization's (needs admin or maintain access)."$'\n'
    done
    [[ -z "$admin" ]] || out+="  not checked (needs admin): ${admin#; }."$'\n'
    [[ -n "$out" ]] || return 0
    echo "secrets and variables the workflows use, in $gh_repo (its own and its organization's):"
    printf '%s' "$out"
  }
  src_of() {  # <consumer path>: the framework path it was installed from
    local p from to
    for p in "${paths[@]}"; do
      from="${p%%:*}" to="${p#*:}"
      [[ "$1" == "$to" ]] && { echo "$from"; return; }
      [[ "$1" == "$to/"* ]] && { echo "$from/${1#"$to/"}"; return; }
    done
    return 0  # not in the manifest: prints nothing (a path from before the move, #133)
  }
  is_skipped() {  # <root> <file under it>: the manifest's skip lines
    local s
    for s in "${skips[@]}"; do
      [[ "${s%% *}" == "$1" ]] || continue
      [[ "$2" == "${s#* }" || "$2" == "${s#* }"/* ]] && return 0
    done
    return 1
  }
  for pair in "${paths[@]}"; do
    src="${pair%%:*}" dst="${pair#*:}"
    if [[ -f "$tmp/fw/$src" ]]; then
      install_file "$src" "$dst"
    elif [[ -d "$tmp/fw/$src" ]]; then
      while IFS= read -r -d '' file; do
        file="${file#./}"
        [[ "$file" == *__pycache__* ]] && continue
        is_skipped "$src" "$file" && continue
        install_file "$src/$file" "$dst/$file"
      done < <(cd "$tmp/fw/$src" && find . -type f -print0)
    else
      echo "  skip (not in framework): $src"
    fi
  done
  printf '%s\n' "${installed[@]}" | sort > "$files_list"
  local old from
  while IFS= read -r old; do
    [[ -n "$old" && "$old" != /* && "$old" != *..* ]] || continue
    grep -qxF -- "$old" "$files_list" && continue
    [[ -e "$old" ]] || continue
    # Carried to .sdlc/ with its edits: the old copy goes.
    if printf '%s\n' ${carried[@]+"${carried[@]}"} | grep -xF -- "$old" >/dev/null; then
      rm -f -- "$old"
      continue
    fi
    from="$(src_of "$old")"
    # Paths from before the move (#133) aren't in the manifest: they were installed from the
    # same path in the framework, except the tool, which came from src/sdlc.
    if [[ -z "$from" ]]; then
      case "$old" in
        tools/sdlc/src/sdlc/*) from="src/sdlc/${old#tools/sdlc/src/sdlc/}" ;;
        *) from="$old" ;;
      esac
    fi
    if base_of "$from" "$tmp/base" && cmp -s "$tmp/base" "$old"; then
      rm -f -- "$old"
    else
      kept+=("$old")  # changed locally: it's the consumer's now, so leave it
    fi
  done <<<"$previous"
  # Drop folders the removal left empty (git doesn't track them anyway).
  find .claude .github .sdlc tools scripts templates prompts docs evals -type d -empty -delete \
    2>/dev/null || true

  printf '%s@%s\n%s\n' "$repo" "$ref" "$sha" > "$version_file"
  rm -f -- "$old_files_list" "$old_version_file"

  # Upgrades (#20). A release can ship a script for the mechanical part of its upgrade
  # (.sdlc/migrations/<version>.sh, run here) and steps for Claude (the "## Upgrade steps" in
  # docs/release-notes/<version>.md, which /sdlc works through). A release counts as new when
  # its file wasn't in the framework at the previous sync's commit, or at its release tag when
  # that commit isn't in the framework's history. With neither, every release counts, so
  # scripts must be safe to run twice. A first install has nothing to upgrade.
  local pending=".sdlc/upgrade-pending.md" rel_file name ran=() failed=() steps=() since="$base_sha"
  if [[ -z "$since" && "$base_ref" =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
    since="$(git -C "$tmp/fw" rev-parse -q --verify "refs/tags/$base_ref^{commit}" 2>/dev/null)" || since=""
  fi
  new_since_base() {  # <framework path>
    [[ -z "$since" ]] || ! git -C "$tmp/fw" cat-file -e "$since:$1" 2>/dev/null
  }
  if ((upgrading)); then
    while IFS= read -r rel_file; do
      [[ -n "$rel_file" ]] && new_since_base ".sdlc/migrations/$rel_file" || continue
      if SDLC_UPGRADE_FROM="${base_ref:-unknown}" SDLC_UPGRADE_TO="$ref" \
        bash ".sdlc/migrations/$rel_file" > "$tmp/migration.log" 2>&1; then
        ran+=(".sdlc/migrations/$rel_file")
      else
        failed+=(".sdlc/migrations/$rel_file")
      fi
      sed 's/^/    /' "$tmp/migration.log"
    done < <(cd "$tmp/fw/.sdlc/migrations" 2>/dev/null && ls v*.sh 2>/dev/null | sort -V)
    while IFS= read -r rel_file; do
      [[ -n "$rel_file" ]] && new_since_base "docs/release-notes/$rel_file" || continue
      grep -qx '## Upgrade steps' "$tmp/fw/docs/release-notes/$rel_file" || continue
      steps+=("$rel_file")
    done < <(cd "$tmp/fw/docs/release-notes" 2>/dev/null && ls v*.md 2>/dev/null | sort -V)
  fi
  if ((${#steps[@]})); then
    # Appended, so steps left from an unfinished upgrade stay. make validate fails while the
    # file exists, so a sync PR can't merge with its upgrade half done.
    if [[ ! -f "$pending" ]]; then
      cat > "$pending" <<'EOF'
# Upgrade steps to do

The framework sync wrote this file. It holds the upgrade steps of each release it brought in, oldest first. Run `/sdlc`, which works through them with you, or work through them with Claude. Then delete this file. `make validate` (so `make check`) fails while it exists.
EOF
    fi
    for rel_file in "${steps[@]}"; do
      name="${rel_file%.md}"
      grep -qx "# $name" "$pending" && continue
      # Release notes use ## headings, so each release's sit under its own # heading.
      { printf '\n# %s\n\n' "$name"; cat "$tmp/fw/docs/release-notes/$rel_file"; } >> "$pending"
    done
  fi

  # Git loses the executable bit on some filesystems (NTFS); set it in the index from the
  # framework's modes, so a file executable there is executable here.
  git add -A
  ((${#executables[@]})) && git update-index --chmod=+x -- "${executables[@]}"
  # Like `git merge`, conflicted files stay unstaged until someone resolves them.
  ((${#conflicts[@]})) && git reset -q -- "${conflicts[@]}"
  ((${#sidecars[@]})) && git reset -q -- "${sidecars[@]}"

  report_targets
  report_settings
  local f
  # The repo's own scripts: the sync sets modes only on framework files, so it reports theirs
  # rather than changing them (#101). A non-executable hook or script is skipped silently.
  local not_exec
  not_exec="$(git ls-files -s -- '*.sh' | awk '$1 != "100755" { print $4 }' \
    | grep -vxF -f "$files_list" || true)"
  if [[ -n "$not_exec" ]]; then
    echo "your own scripts that aren't executable in git (the sync leaves them alone; fix with"
    echo "git update-index --chmod=+x <file>, which works on NTFS too, then commit):"
    while IFS= read -r f; do echo "  $f"; done <<<"$not_exec"
  fi
  if ((${#merged[@]})); then
    echo "kept your local changes (any framework changes are merged in):"
    for f in "${merged[@]}"; do echo "  $f"; done
    echo "(edits to .sdlc/ files merge on every update; an override in .sdlc-local/ doesn't need"
    echo " to: see .sdlc/docs/overrides.md)"
  fi
  # After the move (#133): the repo's own files that still name an old path, such as a
  # Makefile running the tool from tools/sdlc/src. The sync never edits them.
  if ((${#moved[@]})); then
    # An old path on its own, not the tail of its new one (.sdlc/scripts/x contains scripts/x).
    local stale pats=(-e '(^|[^.[:alnum:]_/-])tools/sdlc/src') m
    for m in "${moved[@]}"; do
      grep -qxF -- "$m" "$files_list" && continue  # still there: a skill or agent stub
      pats+=(-e "(^|[^.[:alnum:]_/-])${m//./\\.}")
    done
    # Matches in files the framework installed don't count: the sync just rewrote those.
    stale="$(git grep -n -E "${pats[@]}" -- . ':!.sdlc' ':!changes' ':!docs/release-notes' \
      2>/dev/null | awk -F: 'NR == FNR { ours[$0] = 1; next } !($1 in ours)' "$files_list" - \
      || true)"
    if [[ -n "$stale" ]]; then
      echo "the framework moved into .sdlc/; these lines of yours still use the old paths"
      echo "(tools/sdlc/src is now .sdlc/src, scripts/<x> is .sdlc/scripts/<x> and so on):"
      while IFS= read -r f; do echo "  $f"; done <<<"$stale"
    fi
  fi
  if ((policy_moved)); then
    echo "your security policy is the project's own, so it moved to its override:"
    echo "  .sdlc-local/skills/security-policy/SKILL.md (the sync never writes there again)"
  fi
  # Overrides (.sdlc-local/, #133) whose framework file this sync changed: re-read each one.
  # One that no longer applies (a block it names is gone) also fails make validate.
  if [[ -d .sdlc-local ]]; then
    local changed_now rel touched=() broken=()
    changed_now="$(git diff --cached --name-only -- .sdlc)"
    while IFS= read -r rel; do
      [[ -n "$rel" && "$rel" != hooks/* && "$rel" != local.mk ]] || continue
      grep -qxF -- ".sdlc/$rel" <<<"$changed_now" || continue
      touched+=(".sdlc-local/$rel")
      .sdlc/scripts/resolve.sh "$rel" >/dev/null 2>&1 || broken+=(".sdlc-local/$rel")
    done < <(cd .sdlc-local && find . -type f | sed 's|^\./||' | sort)
    if ((${#touched[@]})); then
      echo "your overrides of files this update changed (check each still fits):"
      for f in "${touched[@]}"; do echo "  $f"; done
    fi
    if ((${#broken[@]})); then
      echo "ERROR: these overrides no longer apply (make validate says why):"
      for f in "${broken[@]}"; do echo "  $f"; done
    fi
  fi
  if ((${#kept[@]})); then
    echo "kept (the framework dropped these, but you changed them; they're yours now):"
    for f in "${kept[@]}"; do echo "  $f"; done
  fi
  if ((${#ran[@]})); then
    echo "ran the upgrade scripts of the new releases (their changes are staged):"
    for f in "${ran[@]}"; do echo "  $f"; done
  fi
  if ((${#steps[@]})); then
    echo "upgrade steps to do, from ${steps[*]%.md}: run /sdlc, which works through"
    echo "  $pending with you (make check fails until they're done and the file is deleted)"
  fi
  if ((${#conflicts[@]} + ${#sidecars[@]} + ${#failed[@]})); then
    echo
    if ((${#failed[@]})); then
      echo "ERROR: these upgrade scripts failed (their output is above):" >&2
      for f in "${failed[@]}"; do echo "  $f" >&2; done
      echo "Fix what they report, run each again (bash <file>), git add the result, then run make check." >&2
    fi
    if ((${#conflicts[@]})); then
      echo "CONFLICT: your local changes clash with the framework's in:" >&2
      for f in "${conflicts[@]}"; do echo "  $f" >&2; done
      echo "Resolve the <<<<<<< markers (yours / ${base_ref:-none} / $ref), git add the files, then run make check." >&2
    fi
    if ((${#sidecars[@]})); then
      echo "CONFLICT: these can't be merged automatically (binary?); your file is untouched and the framework's version is beside it:" >&2
      for f in "${sidecars[@]}"; do echo "  ${f%.sdlc-new} (framework's version: $f)" >&2; done
      echo "Merge each one by hand, delete the .sdlc-new file, git add the result, then run make check." >&2
    fi
    echo "The rest of the sync is staged." >&2
    return 1
  fi

  if git diff --cached --quiet; then
    echo "already up to date"
    return 0
  fi
  # Is the staged result exactly the release? /sdlc puts this at the top of the sync PR (#233).
  if git rev-parse -q --verify HEAD >/dev/null && [[ -x .sdlc/scripts/sync-identical.sh ]]; then
    echo
    SDLC_IDENTICAL_FW="$tmp/fw" bash .sdlc/scripts/sync-identical.sh HEAD "$(git write-tree)" || true
  fi
  echo
  git diff --cached --stat
  echo
  echo "Changes are staged. Next:"
  echo "  make check"
  echo "  git switch -c chore/sync-sdlc-${sha:0:7} && git commit -m 'chore: sync pipeline from claude-sdlc $ref'"
  echo "  git push -u origin HEAD && gh pr create --fill"
}

# One line: bash reads a whole line before running it, so nothing after main is read from
# the file, which main may have replaced with a longer or shorter version.
main "$@"; exit $?
