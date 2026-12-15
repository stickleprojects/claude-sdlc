# ADR 0002: A change keeps one branch name; change.toml says its stage, and the PR's files prove it

## Status

accepted (Kieron, 2026-12-15, by merging #403). Kieron made the four decisions below on 15 Dec 2026, and suggested change.toml for the stage the same day. This ADR records them and the design that follows from them.

## Context

Each stage of a change is a PR from a branch named after the stage: `intent/0007-early-export`, then `spec/…` (CI writes it), `plan/…` and `build/…`. A bug on the fast path uses `build/…`, and a milestone of a large build uses `build/…-m<n>` (#395). The branch name is how the framework tells which stage a PR is at.

This shows up in two ways:
- **A copy has to move between branches.** `work-on.sh` keeps one copy per change (`.claude/worktrees/0007`), and moves it to the next stage's branch once a stage merges. A move can be blocked, for example by a stray Godot import file on pc-shop-godot 0007. #400 (PR #402) now opens a copy that can't move, so this no longer stops anyone, but the move is still there.
- **The stage name is in every place that reads a branch:**
  - `check-plan-first.sh` (CI): a `build/<slug>` PR needs plan.md and change.toml `done`; the bug fast path is allowed only from `build/<slug>`; a stage branch with no number is refused (#185);
  - `check-tests-first.sh` (CI): a fast-path bug PR is one from `build/<slug>`;
  - `.sdlc/hooks/plan-gate.sh`: the fast-path and no-number rules again;
  - `current-change.sh`: the slug inside any branch name (unaffected: it reads `NNNN-name` wherever it is);
  - `roadmap.py`: `build/<slug>` (and `-m<n>`) may mark the roadmap row done;
  - `routing.py` (`merged_build`): a build merged if a merge commit says `from <owner>/build/<slug>`;
  - `spec-pr.sh` and `sdlc-spec-from-intent.yml`: CI's spec PR comes from `spec/<slug>`;
  - `work-on.sh`: picks the next stage's branch and moves the copy;
  - `cli.py` (`new-change` prints the branches), the intent, plan and build skills, `routing.md`, six docs, and five evals.

What constrains the choice:
- **Force pushes are blocked** (hook and branch rules). Once a PR is squash-merged, its branch can't be rewritten and pushed again.
- **Each gate needs the earlier stage on main.** The plan gate wants the spec merged, and the build wants the plan merged. So stages can't stack on one long-lived branch.
- **The agent writes the PR title and change.toml.** A gate that trusts either alone can be talked round. The files a PR changes are what the gate is about.
- **change.toml already exists in every change folder** (#272). Its `status` is open, done or withdrawn, the build PR sets `done`, `make next` trusts it, and `make sync-changes` corrects it.
- **Consumers** (spellbound3d, pc-shop-godot, sdlc-sandbox) have open and merged work on stage branches, and they sync on their own schedule.
- **`bootstrap-github.sh` sets `delete_branch_on_merge`**, but a repo can turn it off.

## Decision

Kieron's four decisions (15 Dec 2026, #401):

1. **One branch name per change, one PR per stage.** The branch is the change's slug with no stage: `0007-early-export`. Each stage's PR comes from it and merges to main. The next stage starts a new branch with the same name from main.
2. **A PR's stage comes from the files it changes.** Kieron then suggested change.toml as the place the stage is declared, so the design below has change.toml say the stage and the files prove it.
3. **The old stage names keep working for a transition** of one or two releases, then they're dropped.
4. **This ADR comes before any code.**

The design that follows:

- **Starting the next stage.** Once a stage's PR has merged, the local branch is reset to `origin/main` under the same name (`git switch -C <slug> origin/main`). This is local only. The checks before it are the ones `work-on.sh` makes before a move today: no uncommitted files, no open PR, and the copy's commits are in the merged PR. With `delete_branch_on_merge` on, GitHub has deleted the remote branch, so the next push creates it again with no force. With it off, the remote branch still holds the old commits, so instead the next stage merges `origin/main` into the branch and pushes normally. `work-on.sh` and the build skill do this, never a force push.
- **One open PR per change at a time.** A branch name has at most one open PR, which the stage order already requires. Parallel milestones keep their own names (`<slug>-m<n>`, #395, #396).
- **change.toml gets a `stage` field:** `intent` (or `bug`), `spec`, `plan` or `build`, the last stage that has merged or that this PR delivers. Each stage's PR sets it, as the build PR now sets `status = "done"`, so merging makes it true on main. `make new-change` writes `stage = "intent"`. `make next` and routing read the next step from it, and `make sync-changes` corrects it from the folder's files, as it does for `status`. `status` keeps its meaning (open, done, withdrawn), and a build PR sets both `stage = "build"` and `status = "done"`.
- **What the PR's files say** (paths under `changes/<slug>/`, plus code, meaning anything but `changes/`, `docs/` and top-level `*.md`, as `check-plan-first.sh` already defines it):

  | Changed | Stage |
  |---|---|
  | intent.md (and change.toml), nothing else | intent |
  | spec.md, no code | spec |
  | plan.md (and build.md), no code | plan |
  | code, with plan.md on main or in the PR | build |
  | code, with bug.md and spec.md, no plan.md | bug fast path |
  | code, with none of these | refused, as a build with no plan is today |

  One function computes this, in `.sdlc/src/sdlc`. CI checks that the PR's change.toml `stage` is the stage its files give, and fails with both shown when they differ. The plan check, the tests-first check and validate read the stage from that function, never from the branch name. The plan gate hook can't see a PR, so it keeps reading the copy, as it does now.
- **The PR title** keeps the conventional-commit type, which drives the version, and the change's slug as its scope. It no longer has to name the stage.
- **"Which stage has merged?"** comes from change.toml on main: `stage`, and `status = "done"` for a build. The merge-commit search on `from <owner>/build/<slug>` stays only for changes from before #272, and a change.toml with no `stage` gets one from `make sync-changes FIX=1`.
- **CI's spec PR** comes from the change's branch name. If that name has an open PR (a person's own spec), CI skips it, as it now skips an open `spec/<slug>` PR.
- **Transition.** For one or two releases, every reader accepts both forms. A stage-named branch (`plan/<slug>`) is read as before, and also checked against the files, which warns on a mismatch. New branches use the plain slug. Then a release drops the stage names, with a `!` title and release notes saying so.

## Alternatives considered

- **Stage PRs stacked on one long-lived branch.** Each gate needs the earlier stage on main, and stacking would merge stages together.
- **The stage from the PR title.** It lives outside the repo, so `make next` can't read it from main, and the agent writes it.
- **The stage from the files alone, with nothing declared.** It works for CI, but `make next` would have to infer the stage from which files exist, which a missing or extra file can mislead. A declared stage that CI checks against the files gives both.
- **Keeping stage branches** and only opening copies that can't move (#400). That already ships, and it removes the pain. But the stage name stays in every reader, and #185-style mismatches stay possible.

## Consequences

- A copy never moves between branch names: one `git switch -C` from main per stage, in place.
- A PR's stage can't be wrong because of a typo in its branch name, which #185 had to guard against.
- The fast path no longer depends on the branch's name, only on bug.md and spec.md being there and plan.md not.
- One more thing for CI to compute: the stage from the file list. It is cheap, and the plan check already does most of it.
- One more field in change.toml to keep right. CI checks it on every PR, and the sweep corrects it, as for `status`.
- Every reader in *Context* changes, as do the skills, the docs and five evals. Effort L, over several PRs. Consumers keep working through the transition.
- A repo with `delete_branch_on_merge` off gets merge commits from main on the change's branch, which is harmless.

## Revisit when

- GitHub or a consumer needs two open PRs for one change at the same time, outside milestones.
- A repo can't use `delete_branch_on_merge` and the merge-from-main fallback causes conflicts.
- CI's stage-against-files check fails on 3 or more of the last 20 change PRs, or a PR merges whose only change to change.toml is its `stage`, made to get past that check.
- A stage is added or removed (a design stage, say), which changes the files-to-stage table.

## Plan

1. A shared stage-from-files function, with tests. change.toml gains `stage` (optional during the transition), `make sync-changes` fills it, and CI checks each PR's change.toml stage against its files. Both naming forms are accepted.
2. `check-plan-first.sh`, `check-tests-first.sh`, `roadmap.py`, `routing.py` and `make next` read the stage from the files and change.toml. Branch names become optional.
3. `work-on.sh`, `new-change`, CI's spec PR and the skills use the plain slug, and `work-on.sh` starts each stage with `switch -C` from main. Evals updated.
4. A later release drops the stage names.
