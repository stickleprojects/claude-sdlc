# Working on a change in its own copy of the code

`work-on.sh` gives a change its own copy of the code (a git worktree) on the right branch, with a Claude session that knows which change it's for. Several changes can run side by side without touching each other's files. `tidy-worktrees.py` removes the copies once their work has merged.

## Work on a change

```
.sdlc/scripts/work-on.sh 0063
```

From anywhere in the repo, this:

1. **Works out the branch.** A change has one branch name, its slug (`0063-garden`), for every stage (ADR 0002). It takes the change's one unmerged branch (that name, or an old stage-named one such as `plan/0063-…`), and with none, the plain name. It stops and says what to run instead when that isn't clear:
   - the change has several unmerged branches;
   - its next step is a spec, which CI writes;
   - it's done or withdrawn.

   Name the branch to choose: `work-on.sh 0063 0063-garden`. A number alone is never taken as a branch name.
2. **Makes or reopens the copy**, at `.claude/worktrees/0063` in the main checkout. Running it again for the same change reopens the same copy. A change keeps one copy through its stages: once a stage's PR has merged, the same command starts the next stage in the same copy, under the same branch name, from `origin/main` (`git switch -C`; local only, never a force push). If the repo keeps merged branches, it merges `origin/main` into the remote branch instead. A copy on an old stage-named branch moves to the plain name. It doesn't move the copy while that PR is open, while the copy has uncommitted files, or while it has commits that aren't in the merged PR. It then opens the copy where it is (#400). The session's first prompt says what's in the way, lists the files, and gives the command that moves the copy once that's clear. The session asks you before it commits, stashes or discards anything. It never opens a copy a Claude session is running in.
3. **Starts Claude in it**, in a new window titled for the change when `SDLC_TERMINAL` is set (see *In a new window*), else in this terminal, through `agent-session.sh`. So the session uses the agent's GitHub identity when that is set up, and `SDLC_CHANGE` names the change. A plain `/sdlc-build` or `/sdlc-next` in that session means that change. It carries none of the calling session's identity (`GH_TOKEN`, git author, Claude's own variables).

With `--no-start`, or with no terminal (run from a Claude session's tools), it sets up the copy and prints the command that starts Claude in it.

## Work outside a change

Some work belongs to no change, such as an ADR. Name its branch (for a small chore with limits CI holds it to, use `--chore` below):

```
.sdlc/scripts/work-on.sh --branch docs/adr-0005-team-roles
.sdlc/scripts/work-on.sh --branch chore/board-milestones
```

It takes `docs/`, `chore/` or `fix/`. The copy is `.claude/worktrees/docs-adr-0005-team-roles` (the kind, then the name), from `origin/main`. There is no change folder or number, and the session has no `SDLC_CHANGE`. Everything else works as for a change: the same command reopens the copy, starts again from `main` once its PR has merged, and takes `--prompt`, `--no-start`, `--new-window` and `--here`. Title its PR to match, such as `docs: …`. `tidy-worktrees.py` cleans it up like any other copy.

The plan gate doesn't hold code on these branches. Work that changes what the product does is still a change: start it with `/sdlc-intent`.

## Start a chore

A chore (#411) is a few lines with no new behaviour. It has a name, not a number, and no change folder ([chore.md](chore.md)):

```
.sdlc/scripts/work-on.sh --chore fix-typos
```

The flag says which it is; nothing is guessed from the argument. `--change` (the default) takes exactly four digits, so `work-on.sh 123`, `12345` and `"123 "` exit 2, with a hint to use `--chore` when a chore was meant. `--chore` takes a kebab-case name that starts with a letter (`chore/fix-typos` works too), so a chore can never be a number. A name that is an existing change's title (`early-export` when `0007-early-export` exists) is refused with "did you mean `work-on.sh 0007`?". The two flags don't go together.

The copy is `.claude/worktrees/fix-typos`, on branch `chore/fix-typos`, from `origin/main`, with no `SDLC_CHANGE`. The session's first prompt says it is a chore, gives the limits (the repo's `Chore limits:` and `Chore guarded paths:`, or the defaults), and says CI will fail it with "this needs a change: start with /sdlc-intent" if it grows past them. Everything else works as for a change: reopen, restart from `main` once merged, `--prompt`, `--no-start`, `--new-window`, `--here`. Title the PR `chore: ...`. `tidy-worktrees.py` removes the copy once its PR has merged.

## Hand over the first prompt

When a session finds work that belongs in its own change and the person asks for that work to start, it can hand over the first prompt:

```
.sdlc/scripts/work-on.sh --prompt-file /path/to/prompt.md 0077
.sdlc/scripts/work-on.sh --prompt '/sdlc-build' 0063
.sdlc/scripts/work-on.sh --prompt-file - 0077 <<'EOF'
/sdlc-intent bug: the lift stutters on arrival.
Evidence: changes/0072-…/build.md, M1's notes.
EOF
```

The new session starts on that text at once. The text gets a header saying another Claude session handed it over at the person's request, and that any decision or approval quoted in it is reported, not given. The new session still asks wherever it must. In single quotes or a quoted heredoc (`<<'EOF'`), `$`, backticks and `!` stay as typed. The text never goes into the repo: it's held in a file only you can read, which is deleted once read.

### In a new window

Set `SDLC_TERMINAL`, and `work-on.sh 0063` opens a terminal window titled for the change, with the new session in it, as `new-worktree` did (#398). `--here` starts it in this terminal instead. Without `SDLC_TERMINAL`, `--new-window` asks for a window. A Claude session has no terminal, so a window is how it hands work over:

```
SDLC_TERMINAL='mate-terminal --title {title} --' .sdlc/scripts/work-on.sh --prompt '/sdlc-build' 0063
```

`SDLC_TERMINAL` is the command that runs a command in a new window on your machine, with `{title}` for the window's title (the change's number and name), e.g. `gnome-terminal --title {title} --` or `kitty --title {title}`. Set it in your shell profile. Without it, `--new-window` says how to set it and prints the command. The window runs `work-on.sh` again, so the same checks hold: no Claude already running in the copy, and none of the calling session's identity. The prompt goes in a file only you can read, which the window deletes as it starts. Claude starts there with `CLAUDE_CODE_DISABLE_TERMINAL_TITLE=1`, so the window keeps that title (#393).

## Clean up

```
.sdlc/scripts/tidy-worktrees.py        # what would be removed, and why the rest stay
.sdlc/scripts/tidy-worktrees.py --go   # remove them
```

A copy is removed only when:
- its branch has a merged PR, and its commit is part of that PR and of `origin/main` (so a new copy with no commits stays);
- the branch has no open PR;
- nothing in it is uncommitted or untracked;
- it isn't the main checkout, locked, or the folder you're in;
- no process works in it (a Claude session, a build).

**Squash or rebase merges** put new commits on `origin/main`, not the branch's. The move to the next stage only needs the copy's commit to be part of the merged PR, so it works after them, and a stage whose PR merged that way no longer counts as an unmerged branch (#388). The clean-up still needs the commit on `origin/main`, so it refuses and changes nothing: remove a finished copy yourself with `git worktree remove .claude/worktrees/<number>`.

Ignored files you made by hand (notes, mock-ups; not caches, logs or test reports) are first copied to `~/.local/state/removed-worktrees/<repo>/<time>/`. The branches stay: `git branch -d <branch>` deletes a merged one.

## Needs

- `git`, plus `gh` signed in (to read PRs);
- Linux's `/proc` or `lsof` (macOS), to see which folders a Claude session runs in. With neither, `work-on.sh` refuses rather than guess;
- bash 3.2 or later, so stock macOS will do;
- for `work-on.sh` to start Claude, a terminal and `claude` on `PATH`;
- for `--new-window`, `SDLC_TERMINAL` (above).

Opening a new terminal window is up to your desktop: a launcher can run `work-on.sh` in a new window.
