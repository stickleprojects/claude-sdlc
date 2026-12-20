<!-- The frontmatter for this skill is in .claude/skills/sdlc-sdlc/SKILL.md, which Claude Code reads. Projects change this
file with an override in .sdlc-local/ (see .sdlc/docs/overrides.md), never by editing it. -->

# The pipeline: version, what's new, update

The framework's files (skills, hooks, workflows, templates, the `sdlc` CLI) come from claude-sdlc, pulled in by `.sdlc/scripts/sync-sdlc.sh`. This skill keeps a project up to date with it. It's about the framework, not a change: for where a change is and what's next, follow the routing in `.sdlc/skills/routing.md` (`/sdlc-next`).

**In the framework repo itself** (its `CLAUDE.md` says `Change tracking: issues`, and `scripts/next-version.sh` exists), there's nothing to sync. Say so, and point at `scripts/next-version.sh --explain` and the release workflow instead.

## 1. Where the repo is

```
cat .sdlc/version 2>/dev/null || cat .sdlc-version   # line 1: <owner/repo>@<ref>, line 2: the commit
```

Versions before v0.11 kept this in `.sdlc-version` at the root. Neither file means the framework was never synced here: point at the readme's *Getting started* in claude-sdlc and stop.

Find the latest release of that repo (`SDLC_REPO` overrides it, default `stickleprojects/claude-sdlc`):

```
gh api repos/<owner/repo>/releases/latest --jq .tag_name
gh api 'repos/<owner/repo>/releases?per_page=50' --jq '.[] | "\(.tag_name)\t\(.published_at)"'
```

Tell the person in one or two lines: the version they're on (a ref such as `main` is a commit between releases; say which release it's after), the latest release, and how many releases lie between.

## 2. What's new

Read the notes of every release after theirs (`gh api repos/<owner/repo>/releases/tags/<tag> --jq .body`) and summarise them in plain language, in this order:

1. **Breaking changes** (the `⚠ Breaking changes` section): what the project must change, for example a renamed `make` target or a new required artifact section. Check this repo for each one (`grep` the Makefile, `changes/`) and say whether it's affected.
2. **Optional features** (sections titled `Optional: …`): what each one is, that nothing changes until the team adopts it, and how to adopt it. Check whether the repo already uses it, for example whether `docs/adr/` exists for architecture decision records. Leave out each feature the project has declined: a `[[features.declined]]` entry in `.sdlc.toml` whose `feature` is the heading's text after `Optional: ` (ignore case). Don't mention them here; section 5 lists them once the update is done. <!-- rule: sdlc.declined-not-offered -->
3. **Upgrade steps** (a section titled `Upgrade steps` in a release's notes): work the release asks Claude to do in this repo as part of the update, such as adding a `make` target or bringing in-flight work up to a new rule. Say what each step will touch here; you do them in section 3.
4. **Features and fixes:** one line each, only the ones a user of the pipeline would notice.

Then ask with AskUserQuestion: update to the latest release (recommended), to a specific release, to `main` (unreleased, for trying a fix early), or stop.

## 3. Update on a branch

1. **Clean tree first.** The sync refuses uncommitted changes. If `git status --porcelain` shows any, say what they are and ask the person to commit or stash them. Never stash or discard their work yourself. <!-- rule: sdlc.clean-tree -->
2. **Branch from the latest main:**
   ```
   git fetch origin && git switch -c chore/sync-sdlc-<version> origin/main
   ```
3. **Sync:** `make sync-sdlc REF=<version>`. In a repo whose Makefile has no `sync-sdlc` target, run `bash .sdlc/scripts/sync-sdlc.sh <version>`.
4. **Read the output and act on each part:**
   - *kept your local changes … merged in*: list the files. These had local edits, and the framework's changes were merged in. Say that their edits survived.
   - *CONFLICT … `<<<<<<<` markers*: go through each file with the person. Show both sides (theirs, then the framework's), explain what each does, recommend one, and ask. Edit the file to the decision, remove the markers, and `git add` it. <!-- rule: sdlc.conflicts-with-person -->
   - *CONFLICT … `.sdlc-new`*: the framework's version is beside their file. Merge it by hand the same way, delete the `.sdlc-new` file and `git add` the result.
   - *kept (the framework dropped these…)*: the file is theirs now. Mention it. No action is needed.
   - *ran the upgrade scripts of the new releases*: a release's mechanical upgrade (`.sdlc/migrations/<version>.sh`), such as moving an override to a renamed path. Its changes are staged. Say what each one changed (`git diff --cached --stat`).
   - *ERROR: these upgrade scripts failed*: show the person the script's output, fix the cause with them (it's in their files, never in `.sdlc/`), run the script again with `bash <file>`, and `git add` the result.
   - *upgrade steps to do*: the sync wrote them to `.sdlc/upgrade-pending.md`. Do them in step 5.
   - *your Makefile doesn't include the pipeline's targets*: add `include .sdlc/sdlc.mk` near the top of the Makefile. It brings `new-change status next sync-changes clauses exec-bits evals sync-sdlc`, so the project never adds those by hand.
   - *your Makefile defines targets .sdlc/sdlc.mk now provides*: delete the project's copies of the targets it names, once the include is there. If one does something extra for this project, keep that in a target with its own name.
   - *your Makefile doesn't define these targets*: the stack-contract ones (`setup fmt lint test validate check`) must exist for the pipeline to work. Propose each recipe for this repo's stack, following its existing targets. The optional ones (`coverage`, `deploy-dev`, …) only matter for what they name, so ask before adding them.
   - *secrets and variables the workflows use*: the sync checked the GitHub repo by name (values are never readable). No such section means everything is set, or the check was skipped because there's no GitHub `origin` or `gh` isn't logged in. If it was skipped, say so.
     - *MISSING (required)*: the named workflows fail until it's set. Tell the person how (`.sdlc/scripts/bootstrap-github.sh`, or the repo's *Settings → Secrets and variables → Actions*). Never ask for or handle the value yourself. Open the sync PR as a draft until it's set. <!-- rule: sdlc.never-handle-secrets -->
     - *ERROR* or *WARNING* about the agent App: the line says what fails. Point at `.sdlc/docs/setup-agent-apps.md` and ask whether to finish setting the App up or remove the parts that are set. The slug alone (a *note*) works: nothing to do.
     - *not set (optional)*: one line on what they lose (spec PRs need the *Approve and run workflows* click) and the link. Nothing to do unless they want the App.
     - *not checked*: their `gh` login can't read the names (admin or maintain access is needed). Say it wasn't checked; don't report anything as missing.
5. **Upgrade steps:** do each release's `Upgrade steps`, oldest release first, with the person, as the notes say. The sync copied them into `.sdlc/upgrade-pending.md`, under a `# <version>` heading per release; read them there (the release notes from section 2 say the same). When every step is done, or has been handed to the PR or person that owns it, delete `.sdlc/upgrade-pending.md`: `make check` fails while it exists, so a sync PR can't merge with its upgrade half done. Never delete it with a step skipped; if the person wants one left, say in the sync PR which step and why. Each step says where its changes go: files the sync PR itself should carry (a `make` target) go on this branch; changes to a change's artifacts (an in-flight spec or plan) go on that change's own branch or PR, never in the sync PR, so each is reviewed by whoever owns it. Anything a step finds that needs a decision (a new acceptance criterion is the product owner's; a plan or build gap is the engineer's) is listed for them, never decided by you. Leave finished work alone unless a step says otherwise. <!-- rule: sdlc.upgrade-steps -->
6. **Check:** `make check` must exit 0. If it fails because of the new version (say, a new validation rule that existing artifacts break), explain the failure in plain terms and fix the artifacts with the person. Don't edit framework files to make it pass. <!-- rule: sdlc.no-framework-edits -->

## 4. Open the sync PR

Commit what the sync staged, plus the files you resolved, (`git diff --cached --name-only` lists them). Follow the `sdlc-agent-identity` skill for the commit trailer and the PR signature.

- **Title:** `chore: sync claude-sdlc <old> → <new>`. If a breaking change needed edits here, use `chore!:` and say so.
- **Body:**
  - first, the line `sync check: …` the sync printed, and the lists under it that are not empty (it says whether the PR is exactly the release). If the sync printed none, run `.sdlc/scripts/sync-identical.sh origin/main HEAD`. <!-- rule: sdlc.sync-check-first -->
  - the versions from → to, with links to their release notes
  - the breaking changes and what was changed here for each
  - files where local edits were merged, and each conflict with how it was resolved
  - make targets added
  - each upgrade step: what it changed here, the PRs it opened or pushed to for in-flight work, and what it found that waits on a decision
  - the secrets and variables report: anything required that's missing (and that the PR is a draft until it's set), a half-set-up App, the optional ones not set, an auto-merge warning (main no longer qualifies; the fix is `.sdlc/scripts/bootstrap-github.sh --mode team`), any action the repo's allowed actions leave out (those workflows fail at startup until a person adds it under Settings > Actions > General, so the PR is a draft until then), or that it wasn't checked
  - the optional features in these releases: adopted, declined (with the reason from `.sdlc.toml`), or neither, so the team can decide
  - `make check` passing

Push, open the PR, run `.sdlc/scripts/auto-merge.sh <N>` on it (the `sdlc-agent-identity` skill), and stop: a person reviews and merges it.

## 5. Afterwards

For each optional feature the repo hasn't adopted or declined, offer in one line to start it, for example drafting proposed ADRs for the decisions this repo has already made, for the tech lead to accept. Don't start one without a yes.

Then list the optional features in these releases that the project has declined, without offering them, so nobody wonders where they went. Use this wording, one line per feature with who declined it, when, and their reason: <!-- rule: sdlc.list-declined -->

> Not offered, since you've said no to these before:
> - architecture decision records (ADRs): declined by Sam on 6 Nov 2026 ("a short-lived prototype; the plan's Risks line is enough")
>
> To reconsider one, delete its entry in `.sdlc.toml` and run `/sdlc` again.

Leave the list out when nothing in these releases was declined.

When the person says no, ask with AskUserQuestion which they mean: <!-- rule: sdlc.not-now-or-not-for-us -->
- **Not now:** nothing is recorded, and the next update offers it again.
- **Not for us:** record it, so no update offers it again. Add an entry to `.sdlc.toml`, which belongs to the project, and which the sync never writes:
  ```toml
  [[features.declined]]
  feature = "architecture decision records (ADRs)"  # the heading's text after "Optional: ", as written
  reason = "a short-lived prototype; the plan's Risks line is enough"  # the person's reason, in their words
  by = "<who decided>"
  date = 2026-11-13
  ```
  Ask for the reason; never make one up. Commit it on the sync branch if its PR isn't merged yet, or otherwise in a small `chore:` PR of its own. `make validate` checks the entry. To adopt the feature later, delete its entry. <!-- rule: sdlc.decline-reason -->
