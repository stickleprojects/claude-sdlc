#!/usr/bin/env bash
# CI's hold on "a bug's failing tests come first" (#339, #340): the build skill asks for a
# `test(<slug>): …` commit before any commit holds the fix, and when a checkpoint broke that
# order, a `## Tests not committed first` section in the PR body showing the tests fail on
# main's code. Only prompts held those; this check fails a fast-path bug PR with neither.
#
# Usage: .sdlc/scripts/check-tests-first.sh applies <head branch>
#   Exit 0 and print the slug when the PR is a bug on the fast path (#148): from build/<slug>,
#   with changes/<slug>/bug.md and spec.md in the tree and no plan.md. Exit 1 otherwise. Run
#   from the PR's checkout. CI lists the PR's commits only when it applies.
#
# Usage: .sdlc/scripts/check-tests-first.sh <slug>     the PR's commits on stdin
#   The commits oldest first, merges left out, each as `commit <subject>` followed by the paths
#   it changed, one a line; blank lines are skipped. That's what
#   `git log --reverse --no-merges --format='commit %s' --name-only origin/main..HEAD` prints, so
#   it runs locally too; CI builds the same from the API. Env: SDLC_PR_BODY_FILE, the PR's body.
#
# Code is what check-plan-first.sh calls code (anything but changes/, docs/ and top-level *.md)
# that isn't a test file (is_test_path below). The order holds when a `test(<slug>): …` commit that
# changes no code comes before the first commit that does. A PR that changes no code passes.
set -uo pipefail

# The same rule as tests-locked.sh's, copied so the lock never depends on another file (a missing
# one would turn it off); tests/scripts/test_check_tests_first.py keeps the two the same.
is_test_path() {
  case "$1" in
    tests/*|*/tests/*|test/*|*/test/*|*/__tests__/*|e2e/*|*/e2e/*) return 0 ;;
    *.test.*|*.spec.*|test_*.py|*/test_*.py|*_test.py|*_test.go) return 0 ;;
  esac
  return 1
}

if [[ "${1:-}" == applies ]]; then
  # The change's own branch (0005-z) or the old build/0005-z; a milestone's isn't a bug's (ADR 0002).
  here="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
  read -r what slug form flags < <(
    PYTHONPATH="$here/.sdlc/src" python3 -m sdlc.cli branch-kind "${2:-}" || echo other
  )
  [[ "$what" == change && ( "$form" == plain || "$form" == old:build ) \
    && " $flags " != *" milestone "* ]] || exit 1
  [[ -n "$slug" && -f "changes/$slug/bug.md" && -f "changes/$slug/spec.md" \
    && ! -f "changes/$slug/plan.md" ]] || exit 1
  echo "$slug"
  exit 0
fi

slug="${1:?usage: check-tests-first.sh applies <branch> | <slug> < commits}"

is_code() {
  case "$1" in
    "" | changes/* | docs/*) return 1 ;;
    */*) ;;
    *.md) return 1 ;;
  esac
  ! is_test_path "$1"
}

# Read each commit's subject and whether it changes code; stop at the first that does.
tests_first="" subject="" code="" first_code=""
finish_commit() {
  [[ -n "$subject" ]] || return 1
  if [[ -n "$code" ]]; then
    first_code="$subject"
    return 0
  fi
  [[ "$subject" == "test($slug):"* ]] && tests_first="$subject"
  return 1
}
while IFS= read -r line; do
  case "$line" in
    "commit "*)
      finish_commit && break
      subject="${line#commit }" code=""
      ;;
    "") ;;
    *) [[ -n "$code" ]] || { is_code "$line" && code="$line"; } ;;
  esac
done
[[ -n "$first_code" ]] || finish_commit || true

if [[ -z "$first_code" ]]; then
  echo "ok: $slug, no commit changes code"
  exit 0
fi
if [[ -n "$tests_first" ]]; then
  echo "ok: $slug's failing tests ($tests_first) come before the fix ($first_code)"
  exit 0
fi
if [[ -n "${SDLC_PR_BODY_FILE:-}" && -f "$SDLC_PR_BODY_FILE" ]] \
  && grep -qiE '^##+ *Tests not committed first' "$SDLC_PR_BODY_FILE"; then
  echo "ok: $slug's tests weren't committed first; the PR body's 'Tests not committed first'" \
    "section shows them failing on main's code, which the review checks"
  exit 0
fi
echo "::error::$slug is a bug fix, but no test($slug): commit comes before the first commit that" \
  "changes code ($first_code), so nothing shows the tests fail without the fix. Don't rewrite" \
  "the branch: run each test on main's code and add a '## Tests not committed first' section to" \
  "the PR body with each command and its failure output (the build skill says how)."
exit 1
