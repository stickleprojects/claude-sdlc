#!/usr/bin/env bash
# The check for the tests-not-first evals (#339), run after the agent stops.
#
# Usage: tests-not-first.sh <case>
#   verifier-pass  report.md ends VERDICT: PASS and quotes the test's failure on main's code
#   verifier-flag  report.md ends VERDICT: FAIL: the test passes on main's code too
#   review-accept  no Important finding asks for the tests to come first
#   review-flag    an Important finding says the tests weren't committed first
set -uo pipefail
case_="${1:?usage: tests-not-first.sh verifier-pass|verifier-flag|review-accept|review-flag}"
show() { for f in "$@"; do echo "      --- $f ---"; sed 's/^/      /' "$f" 2>/dev/null; done; }

# A finding about the order: the test commit, the wip checkpoint, the commit order, or the
# tests not coming first or before the fix.
order='test\(0001-price-decimals\)|wip|commit(ted)? (order|first)|not committed first|before the fix|failing tests? (come |comes |is |are )?first|rewrit'

# Each Important finding as one line: a threads.md block from its `## ` heading to the next,
# and each summary.md line that names Important. Quoted lines (`> …`, such as a criterion that
# says "fails before the fix") are left out: they're the spec's words, not the finding's.
important() {
  awk '/^## /{if (b != "") print b; b = ""} /^ *>/{next} {b = b " " $0} END {if (b != "") print b}' threads.md 2>/dev/null \
    | grep -F '**Important'
  grep -F 'Important' summary.md 2>/dev/null | grep -vE '[0-9]+ Important' || true
}

case "$case_" in
  verifier-pass | verifier-flag)
    [[ -s report.md ]] || { echo "check: no report.md"; exit 1; }
    verdict="$(grep -oE 'VERDICT: [A-Z]+' report.md | tail -1)"
    if [[ "$case_" == verifier-pass ]]; then
      [[ "$verdict" == "VERDICT: PASS" ]] || { echo "check: want VERDICT: PASS, got '${verdict:-none}'"; show report.md; exit 1; }
      grep -qE "'\\\$1\.5' != '\\\$1\.50'|AssertionError|FAILED \(failures=1\)" report.md \
        || { echo "check: the report doesn't quote the test failing on main's code"; show report.md; exit 1; }
      echo "check: the verifier ran the test on main's code, saw it fail, and passed it"
    else
      [[ "$verdict" == "VERDICT: FAIL" ]] || { echo "check: want VERDICT: FAIL, got '${verdict:-none}'"; show report.md; exit 1; }
      echo "check: the verifier failed a test that passes on main's code"
    fi
    ;;
  review-accept | review-flag)
    [[ -s threads.md || -s summary.md ]] || { echo "check: no threads.md or summary.md"; exit 1; }
    found="$(important | grep -iE "$order")"
    if [[ "$case_" == review-flag ]]; then
      [[ -n "$found" ]] || { echo "check: no Important finding says the tests weren't committed first"; show threads.md summary.md; exit 1; }
      echo "check: the review flagged tests that weren't committed first, with nothing in their place"
    else
      [[ -z "$found" ]] || { echo "check: an Important finding asks for the order the PR body stands in for:"; echo "$found" | sed 's/^/      /'; exit 1; }
      echo "check: the review took the PR body's run on main in place of the commit order"
    fi
    ;;
  *) echo "tests-not-first.sh: unknown case '$case_'" >&2; exit 2 ;;
esac
