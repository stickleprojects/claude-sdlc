#!/usr/bin/env bash
# CI's check that a PR from a chore/<name> branch is small enough to be a chore (#411).
#
# Usage: .sdlc/scripts/check-chore.sh <head branch> <PR title> <base> [<head>]
#   Run in a checkout that has both commits (<head> defaults to HEAD, so a merge commit of the
#   PR checks out as it is: its diff against <base> is the PR's). It reads git objects only.
#
# A chore is a few lines with no new behaviour: a branch `chore/<name>`, a `chore:` title, no
# change folder, intent, spec or plan. CI sets the limits, not the agent, so an agent can't call
# a change a chore to skip the gate. The PR is a chore only if:
#   - its title is `chore: ...` or `chore(scope): ...`, not a breaking `!`;
#   - it changes no guarded path: the hooks, the workflows, a make target name (`.sdlc/sdlc.mk`),
#     an artifact's required sections (`.sdlc/templates/`, `.sdlc/src/sdlc/artifacts.py`) or the
#     sync manifest. A guarded path is never approvable: a hook edit is not a chore;
#   - it deletes no test file. Tests are the proxy for "no new behaviour": a chore may add test
#     lines, and change them in a file it didn't add, but not remove a test file. The proxy
#     doesn't prove a chore adds no behaviour; the reviewer and the PR's one-line why still do;
#   - it changes at most the repo's limit of lines (added plus deleted) and files.
# A chore over a limit, with nothing else wrong, exits 4: a person may approve it. The review job
# posts `Chore over cap: needs approval` (chore-thread.sh) and descopes-decided.sh holds
# `claude-review` until a person replies `Approved: <name>, <date>`. Any other failure is final.
#
# Exempt: branches `chore/sync-sdlc-<x>` (a framework sync) and `chore/sdlc-trial-<x>` (a consumer
# trial) pass with a notice, as a non-chore branch does. Nothing else under chore/ is.
#
# Settings are CLAUDE.md lines, read from SDLC_CLAUDE_MD (CI passes main's copy, so a PR can't
# change its own limits; default ./CLAUDE.md):
#   Chore limits: <lines> <files>        default 40 3
#   Chore guarded paths: <path> ...      default: see `defaults` below; replaces the defaults.
#                                        An entry ending in / is a folder, any other a file or folder.
#
# Exits 0 (a chore within its limits, or not a chore branch), 1 (not a chore), 2 (bad usage),
# 4 (over the line or file limit only; the lines it prints say by how much).
set -uo pipefail

branch="${1:-}" title="${2:-}" base="${3:-}" head="${4:-HEAD}"
[[ -n "$base" ]] || { sed -n '2,5p' "$0" >&2; exit 2; }
here="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
claude_md="${SDLC_CLAUDE_MD:-CLAUDE.md}"

# `chore/<name>` is the one branch this checks. sdlc.branches says what a branch is (ADR 0002).
read -r what name < <(
  PYTHONPATH="$here/.sdlc/src" python3 -m sdlc.cli branch-kind "$branch" 2>/dev/null || echo other
)
if [[ "$what" != chore || "$branch" != chore/* ]]; then
  echo "ok: $branch isn't a chore branch"
  exit 0
fi

# A framework sync and a consumer trial are branches of the pipeline itself: they change the
# hooks and workflows by design, so they are no chores and aren't held to the limits (Kieron,
# 23 Dec 2026). Only these two prefixes, with a name after them; any other chore/ branch is held.
case "$branch" in
  chore/sync-sdlc-?* | chore/sdlc-trial-?*)
    echo "ok: $branch is a framework sync or trial, not held to the chore limits"
    exit 0 ;;
esac

setting() {  # the last `<Name>: value` line (a leading "- " allowed) of CLAUDE.md, or nothing
  sed -nE "s/^(- )?$1: *(.*[^[:space:]])[[:space:]]*\$/\\2/p" "$claude_md" 2>/dev/null | tail -1
}

max_lines=40 max_files=3
limits="$(setting 'Chore limits')"
if [[ -n "$limits" ]]; then
  mapfile -t nums < <(grep -oE '[0-9]+' <<<"$limits")
  if ((${#nums[@]} != 2)); then
    echo "::error::CLAUDE.md's 'Chore limits: $limits' should give two numbers, lines then files," \
      "e.g. 'Chore limits: 40 3'."
    exit 1
  fi
  max_lines="${nums[0]}" max_files="${nums[1]}"
fi
defaults=".sdlc/hooks/ .github/workflows/ .sdlc/sdlc.mk .sdlc/templates/ .sdlc/src/sdlc/artifacts.py .sdlc/sync-paths.txt"
guarded="$(setting 'Chore guarded paths')"
read -ra guards <<<"${guarded:-$defaults}"

fork="$(git merge-base "$base" "$head" 2>/dev/null)" || fork="$base"
numstat="$(git -c core.quotepath=off diff --no-renames --numstat "$fork" "$head" 2>/dev/null)" \
  || { echo "::error::check-chore: can't compare $base with $head."; exit 1; }
status="$(git -c core.quotepath=off diff --no-renames --name-status "$fork" "$head" 2>/dev/null)" \
  || { echo "::error::check-chore: can't compare $base with $head."; exit 1; }

is_test() {
  case "$1" in
    tests/* | */tests/* | test/* | */test/* | test_* | */test_* | *_test.* | *.test.* | *.spec.* | */__tests__/*) return 0 ;;
  esac
  return 1
}

lines=0 files=0 hit=() gone=()
while IFS=$'\t' read -r add del path; do
  [[ -n "$path" ]] || continue
  files=$((files + 1))
  [[ "$add" =~ ^[0-9]+$ ]] && lines=$((lines + add))
  [[ "$del" =~ ^[0-9]+$ ]] && lines=$((lines + del))
  for g in "${guards[@]}"; do
    if [[ "$g" == */ ]]; then
      [[ "$path" == "$g"* ]] && { hit+=("$path"); break; }
    else
      [[ "$path" == "$g" || "$path" == "$g/"* ]] && { hit+=("$path"); break; }
    fi
  done
done <<<"$numstat"
while IFS=$'\t' read -r code path; do
  [[ "$code" == D ]] && is_test "$path" && gone+=("$path")
done <<<"$status"

fail=0
more="this needs a change: start with /sdlc-intent"
if ! [[ "$title" =~ ^chore(\([a-z0-9-]+\))?:\ .+ ]]; then
  echo "::error::$branch is a chore branch, so its PR title must be 'chore: <summary>'. Got:" \
    "$title. If it isn't a chore, $more."
  fail=1
fi
if ((${#hit[@]})); then
  echo "::error::A chore can't change a guarded path (${hit[*]:0:3}$( ((${#hit[@]} > 3)) && echo ' …')):" \
    "$more. Guarded paths are never approved as a chore."
  fail=1
fi
if ((${#gone[@]})); then
  echo "::error::A chore can't delete a test file (${gone[*]:0:3}): a chore adds no behaviour," \
    "so it keeps its tests. $more."
  fail=1
fi
((fail)) && exit 1

if ((lines > max_lines || files > max_files)); then
  echo "::warning::This chore changes $lines line(s) in $files file(s), over its limit of" \
    "$max_lines line(s) and $max_files file(s): $more, or a person approves the chore."
  exit 4
fi
echo "ok: $branch is a chore: $lines line(s) in $files file(s), within $max_lines and $max_files"
exit 0
