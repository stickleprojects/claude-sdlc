#!/usr/bin/env bash
# Work on a change in its own copy of the code, with a Claude session that knows which change it's
# for (#279): starts it, continues it, or picks it up at its next stage.
#
# Usage: .sdlc/scripts/work-on.sh [--no-start | --new-window | --here] [--prompt <text> | --prompt-file <file>] [--change] <number> [<branch>]
#        .sdlc/scripts/work-on.sh [same options] --chore <name>
#        .sdlc/scripts/work-on.sh [same options] --branch <docs|chore|fix>/<name>
#   .sdlc/scripts/work-on.sh 0063                        the change's branch, worked out
#   .sdlc/scripts/work-on.sh 0063 0063-garden            that branch (or an old stage-named one,
#                                                        build/0063-garden)
#   --change        the argument is a change's number: exactly four digits (the default). Nothing is
#                   guessed from the argument, so "123 ", 123 and a name exit 2
#   --chore <name>  a chore (#411), which has no number: the name is kebab-case and starts with a
#                   letter, and chore/<name> is accepted. The copy is .claude/worktrees/<name> on
#                   branch chore/<name>, from origin/main. A name that is an existing change's
#                   title (early-export for 0007-early-export) is refused. The session is told the
#                   chore limits; CI fails a chore that outgrows them (check-chore.sh)
#   --branch <docs|chore|fix>/<name>   work outside any change, such as an ADR or a tooling chore:
#                   that branch, in .claude/worktrees/<kind>-<name> (#423)
#   --no-start      set up the copy and print how to start Claude in it
#   --new-window    start Claude in a new terminal window, from SDLC_TERMINAL (#389): the default
#                   when SDLC_TERMINAL is set (#398)
#   --here          start Claude in this terminal, even when SDLC_TERMINAL is set
#   --prompt, --prompt-file (- reads stdin): the new session starts on that text at once, as when a
#                   session hands over work the person asked it to start
#
# A change has one branch name, its slug (0063-garden), for every stage (ADR 0002, #401): each
# stage's PR comes from it and merges to main. The copy is .claude/worktrees/<number>, in the main
# checkout. When a stage's PR has merged, the same command resets the copy's branch to origin/main
# under the same name (git switch -C), never a force push. The old stage-named branches
# (plan/0063-garden) still work for a transition: a copy on one moves to the plain name. When it
# can't move yet (uncommitted files, the PR still open, …), it opens the copy where it is, and the
# session's first prompt says what's in the way and how to move it once that's clear (#400).
# The branch for a number alone is the change's one unmerged branch, else its plain name (the next
# stage is `make next`'s to say). Anything unclear stops with what to run instead: several
# branches, a spec CI writes, a change that's done. A number alone never
# becomes a branch name. It never opens a copy a Claude session is running in.
#
# Claude starts in a new window titled for the change when SDLC_TERMINAL is set, as new-worktree did
# (#398), else in this terminal, through agent-session.sh (the agent's identity when it's set
# up), with SDLC_CHANGE set and none of the calling session's identity. With no terminal (run
# from a Claude session's tools), or with --no-start, it prints the command instead.
#
# Exits 0 when Claude started or the copy is ready, 1 when it stops (it says why), 2 on bad usage.
# Runs on bash 3.2 (stock macOS): no mapfile, no empty-array expansion under set -u.
# Env: SDLC_TERMINAL (the command that runs a command in a new window, with {title} for its
#        title, e.g. `mate-terminal --title {title} --`. Set, a window is the default; unset,
#        --new-window prints the command).
#      SDLC_CLAUDE (agent-session.sh: the command to run instead of `claude`; the tests use it).
#      SDLC_PROC (default /proc; the tests point it elsewhere to take the lsof path, as on macOS).
set -euo pipefail

usage() {
  sed -n '2,25s/^# \{0,1\}//p' "$0" >&2
  exit 2
}
stop() {
  echo "work-on: $1" >&2
  [[ -z "${2:-}" ]] || echo "  $2" >&2
  exit 1
}

start=1 window=0 here=0 own_prompt="" prompt_file="" other="" mode="" chore=""
trap '[[ -z $own_prompt ]] || rm -f -- "$own_prompt"' EXIT
# The text from --prompt or stdin, in a file only this user can read, gone when this exits.
prompt_from() {
  own_prompt="$(mktemp "${XDG_RUNTIME_DIR:-${TMPDIR:-/tmp}}/work-on-prompt.XXXXXX")"
  chmod 600 "$own_prompt"
  cat > "$own_prompt"
  grep -q '[^[:space:]]' "$own_prompt" || { echo "work-on: $1 is empty" >&2; exit 2; }
  prompt_file="$own_prompt"
}
args=()
while (($#)); do
  case "$1" in
    --no-start) start=0; shift ;;
    --new-window) window=1; shift ;;
    --here) here=1; shift ;;
    --change | --chore)
      [[ -z "$mode" || "$mode" == "${1#--}" ]] \
        || { echo "work-on: --change and --chore don't go together: a change has a number, a chore has a name" >&2; exit 2; }
      mode="${1#--}"; shift ;;
    --branch)
      (($# >= 2)) || usage
      [[ -z "$other" ]] || usage
      other="$2"
      [[ "$other" =~ ^(docs|chore|fix)/[a-z0-9]+(-[a-z0-9]+)*$ ]] \
        || { echo "work-on: --branch takes docs/, chore/ or fix/ and a name in lower case, digits and hyphens, e.g. docs/adr-0005-roles: $2" >&2; exit 2; }
      [[ ! "${other#*/}" =~ ^[0-9]{4}(-|$) ]] \
        || { echo "work-on: $other names a change; use work-on.sh <number> [<branch>]" >&2; exit 2; }
      shift 2 ;;
    --prompt)
      (($# >= 2)) || usage
      [[ -z "$prompt_file" ]] || usage
      prompt_from "the prompt" < <(printf '%s\n' "$2")
      shift 2 ;;
    --prompt-file)
      (($# >= 2)) || usage
      [[ -z "$prompt_file" ]] || usage
      if [[ "$2" == - ]]; then
        prompt_from "the prompt on stdin"
      elif [[ -f "$2" && -r "$2" ]] && grep -q '[^[:space:]]' "$2"; then
        prompt_file="$(realpath -- "$2")"
      else
        echo "work-on: --prompt-file needs a readable, non-empty file, or - for stdin: $2" >&2
        exit 2
      fi
      shift 2 ;;
    -*) usage ;;
    *) args+=("$1"); shift ;;
  esac
done
if [[ -n "$other" ]]; then
  [[ "$mode" != chore ]] || usage  # --branch and --chore both name the branch
  ((${#args[@]} == 0)) || usage  # work outside a change has no number
elif [[ "$mode" == chore ]]; then
  ((${#args[@]} == 1)) || usage  # a chore's name, and no branch
else
  ((${#args[@]} >= 1 && ${#args[@]} <= 2)) || usage
fi
((start || !window)) || usage  # --no-start and --new-window ask for opposite things
((!here || (start && !window))) || usage  # nor do --here and either of them
# A window by default once SDLC_TERMINAL says how to open one (#398).
if ((start && !here)) && [[ -n "${SDLC_TERMINAL:-}" ]]; then window=1; fi
if [[ "$mode" == chore ]]; then
  chore="${args[0]#chore/}"
  if [[ "$chore" =~ ^[0-9]+$ ]]; then
    echo "work-on: a chore's name isn't a number: $chore (a change's number goes without --chore: work-on.sh $chore)" >&2
    exit 2
  fi
  [[ "$chore" =~ ^[a-z][a-z0-9]*(-[a-z0-9]+)*$ ]] \
    || { echo "work-on: a chore's name is kebab-case and starts with a letter, e.g. fix-typos: ${args[0]}" >&2; exit 2; }
  number="" other="chore/$chore" branch="$other" folder="$chore"
elif [[ -n "$other" ]]; then
  number="" branch="$other" folder="${other/\//-}"
else
  number="${args[0]}" branch="${args[1]:-}" folder="${args[0]}"
  if ! [[ "$number" =~ ^[0-9]{4}$ ]]; then
    echo "work-on: the change's number is four digits, e.g. 0063: $number" >&2
    echo "  for a chore, which has a name and no number: work-on.sh --chore <name>" >&2
    exit 2
  fi
  if [[ -n "$branch" && ! "$branch" =~ ^((intent|spec|plan|build)/)?$number-[a-z0-9]+(-[a-z0-9]+)*$ ]]; then
    echo "work-on: $branch isn't a branch of change $number ($number-<title>)" >&2
    exit 2
  fi
fi
((start == 1)) || [[ -z "$prompt_file" ]] || { echo "work-on: --no-start starts no session to give the prompt to" >&2; exit 2; }

# Git lists the main checkout first, so the path is absolute and never nests.
list="$(git worktree list --porcelain 2>/dev/null)" || stop "not in a git repository"
root="${list%%$'\n'*}" root="${root#worktree }"
path="$root/.claude/worktrees/$folder"
git -C "$root" fetch --quiet --prune origin || stop "can't fetch origin"
if [[ -n "$chore" ]]; then  # a chore named like a change is probably that change (#411)
  clash="$({ git -C "$root" ls-tree -d --name-only origin/main changes/ 2>/dev/null || true; } \
    | sed -n "s#^changes/\([0-9]\{4\}\)-$chore\$#\1#p" | head -n 1)"
  [[ -z "$clash" ]] || { echo "work-on: $chore is the title of change $clash: did you mean work-on.sh $clash?" >&2; exit 2; }
fi

# A Claude session whose working folder is in <folder> (Linux's /proc, else lsof).
busy() {
  local pid cwd folder
  folder="$(realpath -- "$1" 2>/dev/null || printf '%s' "$1")"  # the kernel reports resolved paths
  if [[ -d "${SDLC_PROC:-/proc}/self" ]]; then
    for pid in $(pgrep -x claude || true); do
      cwd="$(readlink -f "/proc/$pid/cwd" 2>/dev/null || true)"
      [[ "$cwd" == "$folder" || "$cwd" == "$folder"/* ]] && return 0
    done
  elif command -v lsof >/dev/null; then
    while IFS= read -r cwd; do
      cwd="$(realpath -- "$cwd" 2>/dev/null || printf '%s' "$cwd")"
      [[ "$cwd" == "$folder" || "$cwd" == "$folder"/* ]] && return 0
    done < <(lsof -a -c claude -d cwd -Fn 2>/dev/null | sed -n 's/^n//p')
  else
    stop "can't tell whether a Claude session is running in $1 (no /proc, no lsof)"
  fi
  return 1
}
refuse_if_busy() {
  ! busy "$1" || stop "a Claude session is already running in $1: carry on there"
}

# Whether <commit> is part of a merged PR from <branch>: an ancestor of one of their heads.
merged_pr_has() {
  local heads oid
  heads="$(cd "$root" && gh pr list --head "$1" --state merged --json headRefOid \
    --jq '.[].headRefOid' 2>/dev/null)" || return 1
  for oid in $heads; do
    [[ "$oid" == "$2" ]] && return 0
    git -C "$root" merge-base --is-ancestor "$2" "$oid" 2>/dev/null && return 0
  done
  return 1
}

# The branch for a number alone.
if [[ -z "$branch" ]]; then
  found=()  # read line by line: stock macOS has bash 3.2
  while IFS= read -r b; do found+=("$b"); done < <({
      git -C "$root" for-each-ref --no-merged=origin/main --format='%(refname:lstrip=2)' refs/heads
      git -C "$root" for-each-ref --no-merged=origin/main --format='%(refname:lstrip=3)' refs/remotes/origin
    } | grep -E "^((intent|spec|plan|build)/)?$number-" | sort -u)
  # A squash merge leaves no ancestry on main (#388): a branch whose tip is in a merged PR's head
  # is merged too. When the PRs can't be read, the branch stays, as before.
  if ((${#found[@]} > 0)); then
    kept=()
    for b in "${found[@]}"; do
      tip="$(git -C "$root" rev-parse --verify --quiet "refs/heads/$b" \
        || git -C "$root" rev-parse --verify --quiet "refs/remotes/origin/$b" || true)"
      if [[ -n "$tip" ]] && merged_pr_has "$b" "$tip"; then continue; fi
      kept+=("$b")
    done
    found=(${kept[@]+"${kept[@]}"})
  fi
  if ((${#found[@]} > 1)); then
    stop "change $number has several unmerged branches: ${found[*]}" "name one: work-on.sh $number <branch>"
  elif ((${#found[@]} == 1)); then
    branch="${found[0]}"
  else
    line="$(make -s -C "$root" --no-print-directory next "CHANGE=$number" REF=origin/main 2>/dev/null)" \
      || stop "there's no change $number on main" "a new change starts with /sdlc-intent (or make new-change NAME=<title>)"
    IFS=$'\t' read -r slug _ skill detail <<<"$line"
    [[ "$slug" =~ ^$number-[a-z0-9-]+$ ]] || stop "can't read make next for $number: $line"
    # The branch has no stage in it (ADR 0002), so a bug that could take the fast path or be planned
    # is no longer a choice here: the session that owns the stage's skill makes it.
    case "$skill" in
      sdlc-build | sdlc-plan) branch="$slug" ;;
      sdlc-spec) stop "$slug's next step is its spec, which CI writes from the intent" "or name the branch: work-on.sh $number $slug" ;;
      done | withdrawn | "") stop "$slug is ${skill:-done}${detail:+: $detail}: there is nothing to work on" ;;
      *) stop "$slug: $skill${detail:+ ($detail)}" "name the branch: work-on.sh $number <branch>" ;;
    esac
  fi
fi
slug="${branch#*/}"
echo "work-on: $slug on $branch"

# Where the branch is checked out already: open it there.
used="$(awk -v b="branch refs/heads/$branch" '/^worktree /{p=substr($0,10)} $0==b{print p}' <<<"$list")"
plain=0
[[ "$branch" != */* || -n "$other" ]] && plain=1  # outside a change it's one name too: it restarts from main
# The plain name carries every stage (ADR 0002), so a branch whose commits are all in a merged PR
# is finished, not current: its next stage starts again from main under the same name.
finished() {  # <ref>: a branch or remote-tracking ref whose tip is part of a merged PR
  local tip
  tip="$(git -C "$root" rev-parse --verify --quiet "$1" || true)"
  [[ -n "$tip" ]] && merged_pr_has "$branch" "$tip"
}
if [[ -n "$used" && "$used" != "$path" ]]; then
  refuse_if_busy "$used"
  path="$used"
elif [[ -n "$used" ]] && ! { ((plain)) && finished "refs/heads/$branch"; }; then
  refuse_if_busy "$used"  # the copy is on this branch, and it has work on it
  path="$used"
elif grep -qxF "worktree $path" <<<"$list" && [[ -d "$path" ]]; then
  # The change's copy from an earlier stage moves on only when that stage is finished. Until then
  # it opens where it is, and the session hears why (#400).
  old="$(git -C "$path" branch --show-current)"
  refuse_if_busy "$path"
  # The command that moves it, for git -C "$path" now or for the session later.
  after=()  # run once the move is made
  if ((plain)) && git -C "$root" show-ref --verify --quiet "refs/remotes/origin/$branch"; then
    # The remote branch still holds the merged stage (the repo keeps merged branches): carry on
    # from it by merging main, never a force push (ADR 0002).
    if [[ "$old" == "$branch" ]]; then
      move=(merge --no-edit origin/main)
    else
      move=(switch --track -c "$branch" "origin/$branch")
      after=(merge --no-edit origin/main)
    fi
  elif ((plain)); then
    move=(switch -C "$branch" origin/main)
  elif git -C "$root" show-ref --verify --quiet "refs/heads/$branch"; then
    move=(switch "$branch")
  elif git -C "$root" show-ref --verify --quiet "refs/remotes/origin/$branch"; then
    move=(switch --track -c "$branch" "origin/$branch")
  else
    move=(switch --no-track -c "$branch" origin/main)
  fi
  blocked="" state=""
  if [[ -z "$old" ]]; then
    blocked="it's on no branch (a detached HEAD), so a person has to look"
  elif ! state="$(git -C "$path" status --porcelain)"; then
    blocked="git status failed"
  elif [[ -n "$state" ]]; then
    blocked="it has uncommitted or untracked files"
  elif ! open="$(cd "$root" && gh pr list --head "$old" --state open --json number --jq length)"; then
    blocked="its PRs can't be read"
  elif [[ "$open" != 0 ]]; then
    blocked="its PR is still open"
  elif ! heads="$(cd "$root" && gh pr list --head "$old" --state merged --json headRefOid --jq '.[].headRefOid')"; then
    blocked="its PRs can't be read"
  elif [[ -z "$heads" ]]; then
    blocked="it has no merged PR"
  else
    # Part of the merged PR: an ancestor of its head. That holds after a squash merge too, which
    # leaves main with no ancestry from the branch (#388), so main's ancestry isn't required.
    inpr=0
    here="$(git -C "$path" rev-parse HEAD)"
    for oid in $heads; do
      if [[ "$oid" == "$here" ]] || git -C "$path" merge-base --is-ancestor HEAD "$oid" 2>/dev/null; then
        inpr=1
      fi
    done
    ((inpr)) || blocked="its commit isn't part of the merged PR"
  fi
  if [[ -z "$blocked" && "$plain" == 1 && "$old" != "$branch" ]] \
    && git -C "$root" show-ref --verify --quiet "refs/heads/$branch" && ! finished "refs/heads/$branch"; then
    blocked="a branch $branch already exists with work that hasn't merged"
  fi
  if [[ -z "$blocked" ]]; then
    git -C "$path" "${move[@]}" >/dev/null
    ((${#after[@]} == 0)) || git -C "$path" "${after[@]}" >/dev/null \
      || stop "the move to $branch is half made: git ${after[*]} failed in $path" "resolve it there"
    echo "work-on: moved $path from $old to $branch"
  else
    target="$branch"
    branch="$(git -C "$path" rev-parse --abbrev-ref HEAD)"
    echo "work-on: $path stays on ${old:-no branch}: $blocked; the session is told how to move it"
    note="$(
      printf 'work-on.sh couldn'"'"'t move this copy from %s to %s: %s. Nothing was changed.\n' \
        "${old:-no branch}" "$target" "$blocked"
      if [[ -n "$state" ]]; then
        printf '\nIn the way (git status --porcelain):\n'
        head -20 <<<"$state"
        (($(wc -l <<<"$state") <= 20)) || echo "…"
      fi
      printf '\nHelp the person clear that first. Ask before you commit, stash or discard anything:'
      printf ' a change an editor or a tool made may still be wanted.'
      printf ' Once it'"'"'s clear, move the copy with: git'
      printf ' %q' "${move[@]}"
      ((${#after[@]} == 0)) || { printf ', then git'; printf ' %q' "${after[@]}"; }
      printf '\n'
    )"
  fi
elif [[ -e "$path" ]] && [[ -n "$(ls -A "$path" 2>/dev/null)" || ! -d "$path" ]]; then
  stop "$path exists and isn't the copy for $branch" "move it away, or name another branch"
else
  if ((plain)) && git -C "$root" show-ref --verify --quiet "refs/heads/$branch" \
    && finished "refs/heads/$branch"; then
    # The plain name's last stage merged: start the next from main under the same name.
    git -C "$root" worktree add --quiet -B "$branch" "$path" origin/main
  elif ((plain)) && ! git -C "$root" show-ref --verify --quiet "refs/heads/$branch" \
    && finished "refs/remotes/origin/$branch"; then
    # A repo that keeps merged branches: carry on from the remote one by merging main (ADR 0002).
    git -C "$root" worktree add --quiet --track -b "$branch" "$path" "origin/$branch"
    git -C "$path" merge --quiet --no-edit origin/main \
      || stop "the merge of main into $branch failed in $path" "resolve it there"
  elif git -C "$root" show-ref --verify --quiet "refs/heads/$branch"; then
    git -C "$root" worktree add --quiet "$path" "$branch"
  elif git -C "$root" show-ref --verify --quiet "refs/remotes/origin/$branch"; then
    git -C "$root" worktree add --quiet --track -b "$branch" "$path" "origin/$branch"
  else
    git -C "$root" worktree add --quiet --no-track -b "$branch" "$path" origin/main
  fi
  echo "work-on: made $path"
fi
# The result must be its own worktree, on the branch.
[[ "$(git -C "$path" rev-parse --show-toplevel)" == "$(realpath "$path")" ]] || stop "$path isn't a worktree"
[[ -n "${note:-}" || "$(git -C "$path" branch --show-current)" == "$branch" ]] || stop "$path isn't on $branch"

# The handed-over prompt, with where it came from: a decision quoted in it is reported, not given.
first=()
if [[ -n "$prompt_file" ]]; then
  first=("$(printf 'Handed over by another Claude session on %s, because the person asked for this work to start here.\nA decision or approval quoted below is reported, not given: it never stands in for a permission prompt or a GitHub approval.\n\n' "$(date '+%Y-%m-%d %H:%M')"; cat -- "$prompt_file")")
fi
# A chore's session is told what a chore is and the limits CI holds it to (#411): the repo's
# `Chore limits:` and `Chore guarded paths:` lines (main's copy of CLAUDE.md), else the defaults.
if [[ -n "$chore" ]]; then
  setting() { git -C "$root" show origin/main:CLAUDE.md 2>/dev/null \
      | sed -nE "s/^(- )?$1: *(.*[^[:space:]])[[:space:]]*\$/\\2/p" | tail -n 1 || true; }
  limits="$(setting 'Chore limits')"
  read -r max_lines max_files _ <<<"$(grep -oE '[0-9]+' <<<"$limits" | tr '\n' ' ')"
  guarded="$(setting 'Chore guarded paths')"
  chore_note="$(
    printf 'This is a chore: branch %s, no change folder, no intent, spec or plan. Open its PR as "chore: <summary>" with a one-line why in the description.\n' "$branch"
    printf 'CI holds a chore to %s changed lines and %s files at most (added plus deleted), no new behaviour (a chore never deletes a test file), and none of these paths: %s.\n' \
      "${max_lines:-40}" "${max_files:-3}" "${guarded:-.sdlc/hooks/ .github/workflows/ .sdlc/sdlc.mk .sdlc/templates/ .sdlc/src/sdlc/artifacts.py .sdlc/sync-paths.txt}"
    printf 'Past them CI says "this needs a change: start with /sdlc-intent": stop and tell the person rather than squeeze it in. Over the line or file limit only, a person may approve the chore on the PR; a guarded path is never approved as a chore.\n'
  )"
  first=("$chore_note${first[0]:+$'\n\n'${first[0]}}")
fi
# A move it couldn't make comes first (#400).
if [[ -n "${note:-}" ]]; then
  first=("$note${first[0]:+$'\n\n'${first[0]}}")
fi
if [[ -n "$other" ]]; then
  title="${other/\// }"
  title="${title//-/ }"
else
  title="$number ${slug#"$number"-}"
  title="${title//-/ }"
fi
# --new-window (#389): a window from SDLC_TERMINAL runs this script again, with a terminal, so the
# session starts the usual way (identity cleared, busy check, agent-session.sh). The prompt goes in a
# file only this user can read; the window reads it and deletes it before anything else.
# Claude Code retitles its terminal, which leaves some window managers (Marco with some themes)
# showing an empty title bar, so in the window it keeps the title SDLC_TERMINAL gave (#393).
if ((window)); then
  if [[ -z "${SDLC_TERMINAL:-}" ]]; then
    echo "work-on: --new-window needs SDLC_TERMINAL, the command that runs a command in a new window," >&2
    echo "  with {title} for its title, e.g. SDLC_TERMINAL='mate-terminal --title {title} --'" >&2
    start=0  # so it prints the command below, even in a terminal
  else
    read -r -a term <<<"$SDLC_TERMINAL"
    for i in "${!term[@]}"; do term[i]="${term[i]//\{title\}/$title}"; done
    command -v -- "${term[0]}" >/dev/null \
      || stop "SDLC_TERMINAL runs ${term[0]}, which isn't a command here" "fix SDLC_TERMINAL, or run without --new-window"
    handed=""
    if [[ -n "$prompt_file" ]]; then
      handed="$(mktemp "${XDG_RUNTIME_DIR:-${TMPDIR:-/tmp}}/work-on-window.XXXXXX")"
      chmod 600 "$handed"
      cat -- "$prompt_file" > "$handed"
    fi
    # The window gets the branch asked for, not the one a blocked move left: it works out the same
    # block again and tells its session (#400).
    # shellcheck disable=SC2016  # expanded by the window's bash, from its own arguments
    run='export CLAUDE_CODE_DISABLE_TERMINAL_TITLE=1; cd "$1" || exit 1; s="$2" h="$3"; shift 3
      if [[ -n "$h" ]]; then p="$(cat -- "$h")"; rm -f -- "$h"; exec "$s" --here --prompt "$p" "$@"; fi
      exec "$s" --here "$@"'
    if [[ -n "$chore" ]]; then again=(--chore "$chore")
    elif [[ -n "$other" ]]; then again=(--branch "$other")
    else again=("$number" "${target:-$branch}"); fi
    # A launch that fails takes the prompt's file with it: only the window deletes it otherwise.
    # The launch lets go of this script's output, or a caller reading it through a pipe (a Claude
    # session) would wait until the window closed (#393).
    ( "${term[@]}" bash -c "$run" work-on "$root" "$(realpath -- "$0")" "$handed" "${again[@]}" \
        || { [[ -z "$handed" ]] || rm -f -- "$handed"; } ) </dev/null >/dev/null 2>&1 &
    disown 2>/dev/null || true
    echo "work-on: opened a window for $title, in $path"
    exit 0
  fi
fi
if ((start == 0)) || ! [[ -t 0 && -t 1 ]]; then
  echo "Ready: $path"
  echo "Start Claude in it with:"
  # Outside a change: an empty SDLC_CHANGE drops one the shell already has.
  printf '  cd %q && SDLC_CHANGE=%q .sdlc/scripts/agent-session.sh --name %q\n' "$path" "${number:+$slug}" "$title"
  ((${#first[@]} == 0)) || { echo "and give it this prompt:"; printf '%s\n' "${first[0]}"; }
  exit 0
fi
# None of the calling session's identity: agent-session.sh sets the agent's, when it's set up.
for v in CLAUDECODE CLAUDE_CODE_ENTRYPOINT CLAUDE_CODE_SSE_PORT CLAUDE_PROJECT_DIR CLAUDE_ENV_FILE \
         GIT_AUTHOR_NAME GIT_AUTHOR_EMAIL GIT_COMMITTER_NAME GIT_COMMITTER_EMAIL GH_TOKEN GITHUB_TOKEN; do
  unset "$v"
done
if [[ -n "$other" ]]; then unset SDLC_CHANGE; else export SDLC_CHANGE="$slug"; fi
cd "$path"
[[ -x .sdlc/scripts/agent-session.sh ]] || stop "$branch has no .sdlc/scripts/agent-session.sh: start Claude in $path yourself"
[[ -z "$own_prompt" ]] || rm -f -- "$own_prompt"  # already read into the first prompt
own_prompt=""
# ${first[@]+…}: bash 3.2 (stock macOS) calls an empty array unbound under set -u.
exec .sdlc/scripts/agent-session.sh --name "$title" ${first[@]+"${first[@]}"}
