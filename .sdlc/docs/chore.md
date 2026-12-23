# Chores: a change with no change folder

For engineering managers and tech leads deciding whether to allow it, and for anyone about to open a small PR.

## What it is

A chore is a few lines with no new behaviour: a typo, a rename, a version bump, a comment. It shouldn't need an intent, a spec and a plan. So it has none of them:

- the branch is `chore/<name>` (no number), and the PR is titled `chore: <summary>`;
- there's no `changes/` folder and no `change.toml`, and `make status` and the roadmap don't list it;
- the PR description carries a one-line why, in place of the artifacts;
- a person still merges it.

A change (`/sdlc-intent`) is for work a product owner defines and a developer delivers. A chore is the tier below it. The bug fast path (#148) and the tooling path (#221) are the other short routes, and both still have a change folder.

## Who decides what is a chore: CI

The agent can't call something a chore to skip the gate. CI's `pr-title` job (`.sdlc/scripts/check-chore.sh`) holds every PR from a `chore/<name>` branch to these limits, read from `main`'s CLAUDE.md so a PR can't change its own:

| Limit | Setting | Default |
|---|---|---|
| Size: lines added plus deleted, and files changed | `Chore limits: <lines> <files>` | 40 lines, 3 files |
| Guarded paths, which a chore never changes | `Chore guarded paths: <path> ...` | `.sdlc/hooks/`, `.github/workflows/`, `.sdlc/sdlc.mk`, `.sdlc/templates/`, `.sdlc/src/sdlc/artifacts.py`, `.sdlc/sync-paths.txt` |
| No new behaviour (a proxy) | none | a chore may add tests and change them, but never deletes a test file |
| The title | none | `chore: ...` or `chore(scope): ...` |

Both a size cap and the guarded paths apply: four lines in a hook is not a chore. See [settings.md](settings.md).

## When a chore grows

A chore that breaks a limit fails CI with "this needs a change: start with /sdlc-intent", and the work becomes a change.

Two ways out:

- **Over the line or file limit only:** a person may decide it is still a chore. The review job posts a `Chore over cap: needs approval` thread on the PR, and `claude-review` fails until a person replies `Approved: <name>, <date>` in it (or replies and approves the PR). It works like a CI change's thread, and like a descope's: an agent can't settle it, and resolving the thread doesn't approve it. A push that changes the size asks again.
- **A guarded path, a deleted test file or a wrong title:** never approvable. The fix is a change, or a smaller chore.

## What it doesn't prove

"No new behaviour" is checked by the test-change proxy, not proven. A chore that adds behaviour under the limits is caught only by the reviewer (who reports it as Important: it needs an intent) and by the PR's one-line why. If a repo wants it tighter, lower `Chore limits:`.

## Starting one

```
.sdlc/scripts/work-on.sh --chore fix-typos
```

It opens `.claude/worktrees/fix-typos` on `chore/fix-typos`, from `origin/main`, with a session that knows the limits ([work-on.md](work-on.md)). `tidy-worktrees.py` removes the copy once its PR has merged.

## Existing `chore/` branches

Before this, `chore/...` was a free name for maintenance. Every such branch is held to these limits now, with two exceptions: `chore/sync-sdlc-<x>` (a framework sync) and `chore/sdlc-trial-<x>` (a consumer trial) change guarded paths by design, so CI doesn't hold them to the limits. No other `chore/` name is exempt.
