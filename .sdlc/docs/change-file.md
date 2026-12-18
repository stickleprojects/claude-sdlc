# change.toml: what a change is, which stage it's at, and whether it's done

Each change folder has a `change.toml` (#272). `make validate` fails on a folder without one; `make sync-changes FIX=1` creates the missing ones:

```toml
number = "0058"
slug = "0058-working-lift"
title = "The working lift and stacked floors"
stage = "build"
status = "done"
pr = "#282"
```

| Field | Comes from |
|---|---|
| `number`, `slug` | the folder name. They let a mislaid file be put back |
| `title` | the `# Intent:` or `# Bug:` heading |
| `stage` | `intent` or `bug`, `spec`, `plan` or `build`: the last stage that has merged, or that the branch's PR delivers (ADR 0002). Optional during the transition. A done change is at `build` |
| `status` | `open`; `done` once the change is built and merged (not deployed); `withdrawn` when its intent or bug has a `Withdrawn:` line |
| `pr` | optional: the PR that shipped it |

To list what isn't done: `make next REF=origin/main OPEN=1`, or `grep -l 'status = "open"' changes/*/change.toml`.

## Who keeps it in sync

| When | What happens | What holds it |
|---|---|---|
| A change starts | `make new-change` writes the file as `open`, at stage `intent` (or `bug`) | |
| Each stage's PR | sets `stage` to the stage it delivers (`make sync-changes CHANGE=<slug> FIX=1` reads it from the files) | CI's `pr-title` check (`check-stage.sh`), below |
| The heading changes | the intent skill runs `make sync-changes CHANGE=<slug> FIX=1` | `make validate` |
| The build PR | the build skill sets `done` (and with it stage `build`), so merging makes it true | CI's `pr-title` check, on PRs with code from the change's branch |
| A withdrawal PR | adds the `Withdrawn:` line and sets `withdrawn` | `make validate` |
| A roadmap row changes | the row and the status must agree | `make validate` |
| The build PR is reverted | the revert takes the status back to `open` | |

On a build branch the file says `done` before its PR merges. `make next` without `REF` checks main before it believes that.

## The stage, and what CI checks (ADR 0002)

A change is moving to one branch name, its slug (`0007-early-export`), with each stage a PR from it. So the stage can't come from the branch name: `stage` says it, and the files the PR changes prove it (`.sdlc/src/sdlc/stages.py`):

| The PR changes (in `changes/<slug>/`, plus code) | Stage |
|---|---|
| intent.md (and change.toml), nothing else | `intent` |
| bug.md, no code | `bug` |
| spec.md, no code | `spec` |
| plan.md (and build.md), no code | `plan` |
| code, with plan.md on main or in the PR | `build` |
| code, with bug.md and spec.md, no plan.md | `build` (the bug fast path) |
| code, with none of these | refused by the plan check |

Code is anything but `changes/`, `docs/` and top-level `*.md`. When a PR changes several artifacts, the latest wins. A PR that only edits an earlier artifact (a retitled intent after the spec merged) keeps the stage main has.

CI's `pr-title` job runs `.sdlc/scripts/check-stage.sh` on every PR from a change's branch. On a branch named after the change (`0007-x`, or `0007-x-m2` for a milestone), a missing or different `stage` fails, with both shown. During the transition, stage-named branches (`plan/0007-x`) still work: on those it only warns, and it also warns when the branch names a different stage than its files deliver. `make validate` checks that the folder holds what `stage` says (`plan` needs plan.md), and that a `done` change is at `build`.

## The sweep: `make sync-changes`

Housekeeping, for when something got past the checks. It is also how a repo that had no `change.toml` files gets them.

```
git fetch origin
make sync-changes                                     # report
make sync-changes FIX=1                               # correct the working tree
make sync-changes CHANGE=0017 STATUS=done PR=12 FIX=1 # set one by hand
```

It compares with `origin/main`, never commits, and exits 1 while anything is left wrong. It sets `stage` from the folder's files: the latest artifact there (build.md counts as the plan, as CI reads it), or `build` once the change is done. It keeps a later stage that change.toml already says while the folder holds it, since a merged milestone's folder looks like its plan's. Review what it wrote and open a PR. It never turns `done` back to `open`, and leaves a reopened change open: it lists those as `decide`. It needs full history: in a shallow clone it won't guess a missing file's status.

## Limits

- CI finds a build PR by its branch name. A change shipped from another branch must be set by hand.
- A fix merged under another name looks open to git, so the sweep fills it in as `open`.
