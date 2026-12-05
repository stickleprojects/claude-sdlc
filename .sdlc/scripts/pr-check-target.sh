#!/usr/bin/env bash
# Which make target a PR's `check` runs (#244, #343): $SDLC_PR_CHECK_TARGET, or `check`; and for
# a PR that changes only docs, $SDLC_PR_DOCS_TARGET, or `validate`.
#
# Usage: .sdlc/scripts/pr-check-target.sh     prints the target; run from the repo root
#
# A project with a slow `make check` can give PRs a lighter tier (`make check-pr`, say) by
# setting the repo variable SDLC_PR_CHECK_TARGET. sdlc-ci.yml and sdlc-check-after-review.yml
# run that target on a PR. A push to main still runs `make check FULL=1`, and `make check`
# stays the full check everywhere else (the build, the verifier, the pre-PR rule).
#
# A PR that changes only docs (docs/**, changes/** and top-level *.md, the split
# main-docs-only.sh makes for pushes to main) runs the docs target instead: no test reads
# those files, and `make validate` checks the intents, specs and plans among them. A project
# with docs checks of its own names its target in SDLC_PR_DOCS_TARGET; SDLC_PR_DOCS_SKIP=off
# runs the PR's normal target whatever changed. Both workflows check out GitHub's merge of the
# PR (refs/pull/N/merge), whose first parent is the base, so the PR's changes are HEAD^1..HEAD.
# A checkout that isn't such a merge (a local run) can't be judged and runs the normal target,
# as does anything main-docs-only.sh can't read. The reason goes to stderr, for the run's log.
#
# Each value must be a plain make target name, and the Makefile must define it: a typo fails
# here, naming the variable, rather than as make's "No rule to make target". The workflows pass
# them through `env`, never `${{ }}` in the script, so they can't inject shell.
set -euo pipefail

# make's database, without running anything: -q runs no recipes, -p prints the rules.
db="$(make -pRrq 2>/dev/null || true)"

# known_target <variable> <value> <default>: fail unless <value> is a target the Makefile has.
known_target() {
  local var="$1" value="$2" default="$3"
  if ! [[ "$value" =~ ^[a-z][a-z0-9-]*$ ]]; then
    echo "::error::$var is '$value', which isn't a make target name" \
      "(lower-case letters, digits and -). Fix the repo variable, or delete it to run '$default'." >&2
    exit 1
  fi
  if ! grep -qE "^${value}:" <<<"$db"; then
    echo "::error::$var is '$value', but the Makefile has no '$value' target." \
      "Add it, or delete the repo variable to run '$default'." >&2
    exit 1
  fi
}

# docs_only: exit 0 when the PR changes only docs. Prints why either way.
docs_only() {
  local base
  if ! git rev-parse -q --verify 'HEAD^2' >/dev/null 2>&1; then
    echo "this checkout isn't GitHub's merge of a PR, so what the PR changed is unknown"
    return 1
  fi
  base="$(git rev-parse 'HEAD^1')" || return 1
  bash "$(dirname "$0")/main-docs-only.sh" "$base" "$(git rev-parse HEAD)"
}

target="${SDLC_PR_CHECK_TARGET:-check}"
known_target SDLC_PR_CHECK_TARGET "$target" check

skip="${SDLC_PR_DOCS_SKIP:-on}"
case "$skip" in
  on) ;;
  off)
    echo "SDLC_PR_DOCS_SKIP is off: make $target" >&2
    echo "$target"
    exit 0
    ;;
  *)
    echo "::error::SDLC_PR_DOCS_SKIP is '$skip'; it takes on or off." \
      "Fix the repo variable, or delete it for on." >&2
    exit 1
    ;;
esac

if why="$(docs_only)"; then
  docs="${SDLC_PR_DOCS_TARGET:-validate}"
  known_target SDLC_PR_DOCS_TARGET "$docs" validate
  echo "$why, so this PR runs make $docs, not make $target (SDLC_PR_DOCS_SKIP=off runs it)" >&2
  target="$docs"
else
  echo "${why:-what the PR changed is unknown}: make $target" >&2
fi
echo "$target"
