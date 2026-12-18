<!-- The frontmatter for this skill is in .claude/skills/sdlc-build/SKILL.md, which Claude Code reads. Projects change this
file with an override in .sdlc-local/ (see .sdlc/docs/overrides.md), never by editing it. -->

# Build a change

How much ceremony a build gets depends on its size:

- **Small** (most bug fixes, copy changes, a few files): built in **this session**, straight from plan.md, ending in one PR. No build.md, no milestones, no approval round. The plan was already approved. A bug on the fast path is small too, built from its spec with no plan.md (section 3c).
- **Large** (more than one session's work): first a **build plan**, `changes/<slug>/build.md`, which splits the plan into milestones. The person reviews it as a file and approves it. Then one milestone per session, and one PR at the end.

Milestones are sessions, not PRs. Every build, small or large, ends in exactly one PR. <!-- rule: build.one-pr -->

For a large build the chat holds nothing between sessions. All state lives in git: the change's branch `<slug>` (ADR 0002; the old `build/<slug>` still works) and `changes/<slug>/build.md`.

## Ways this skill runs

- **Single (`/sdlc-build`, `/sdlc-build 0001`):** this session does one unit of work, then stops. A unit is: a whole small build; writing and approving the build plan; one milestone; or repairing what the previous session left unfinished. For the next unit the person starts a new conversation (or types `/clear`) and runs `/sdlc-build` again.
- **All (`/sdlc-build all`, `/sdlc-build all 0001`):** this session doesn't write code. It runs each unit in a fresh subagent until the PR is open or something needs the person. See [Running every milestone](#running-every-milestone-sdlc-build-all). A small build just runs in this session.
- **Worker:** a subagent started by `/sdlc-build all`. It does one milestone and never asks the person directly. See [Worker mode](#worker-mode).

Ask whenever something is ambiguous, but **one decision at a time**. Use AskUserQuestion for a single decision with your recommendation first (a worker returns the question instead). Never use it to review a list, a breakdown or a document: put that in a file and ask the person to read the file. Never guess on: <!-- rule: build.one-decision-at-a-time -->
- which change to build;
- what to do with leftover work;
- a plan that doesn't hold up.

## Rules for every session

- **spec.md is never edited on a build branch,** unless the repo opts in to plan amendments (below). <!-- rule: build.no-spec-edit -->
- **plan.md isn't edited here either.** If the plan is wrong or can't be built, stop and ask, offering to send the change back to plan (`/sdlc-plan`, which amends it through a plan PR; build.md then goes back to draft). A small implementation detail can be recorded as a deviation for the engineer. Anything that changes behaviour or a Verification row needs a plan PR first. <!-- rule: build.no-plan-edit -->
- **When the repo opts in to plan amendments** (`gh variable get SDLC_BUILD_AMENDS_PLAN` prints `on`, #174): a decision the person makes during the build that changes the plan, or a spec clause, can go into the build PR instead of a plan or spec PR. Record it in build.md's Deviations as it happens: what changes, who decided, when, and their words, quoted. Then amend plan.md (and spec.md for a clause) on the build branch, and list each amendment under `## Plan changes` in the PR body. The review raises them all in its one "Session decisions: needs approval" thread, and the person approves them with one reply on GitHub. Never treat the build.md record as the approval. Without the setting, the two rules above hold. <!-- rule: build.plan-amendments -->
- **A descope the person decides in this session (#218):** record it in build.md's Deviations as it happens (what is left out, who decided, when, their words), and list it under `## Descopes decided in session` in the PR body with the requirement and what was delivered. The review puts these and any plan amendments in one "Session decisions: needs approval" thread, which the person approves with one reply on GitHub. The record is never the approval. Leave needs-approval threads unresolved. <!-- rule: build.session-decisions -->
- **Follow `.sdlc/skills/scope.md`.** Silence is not permission, and a rule's scope is a minimum. Never leave something undone, untested or unchecked (a descope) unless plan.md's **Descopes** records it with an `Approved:` line, or the engineer has answered it as a deviation. That includes descopes carried forward from earlier milestones or neighbouring code ("not tested, like the rest of …"): each new piece of work meets the bar on its own. Test each criterion at the level it describes; a UI criterion is tested through the UI. Meet every row of the definition of done that plan.md's `Definition of done:` line names (`.sdlc/templates/definition-of-done.md`, with the repo's `docs/definition-of-done.md` on top). In a single session, ask; a worker returns `BLOCKED`. <!-- rule: build.scope -->
- **Follow CLAUDE.md**, including any repo-specific rules about data, fixtures and outbound actions. <!-- rule: build.claude-md -->
- **Follow the `sdlc-agent-identity` skill** whenever you commit, push, open the PR or post on GitHub: the `Requested-by:` trailer, signing with `— Claude` (or `(posted from Claude Code)` when acting as the person), no @-mentions, and fetch-and-merge before every push.
- **Check `git status` before each commit.**
- **Commit and push after each plan step,** so a dropped session loses little. <!-- rule: build.commit-each-step -->
  - Code commits: `feat(<slug>): <what>` (in a large build, `feat(<slug>): M<n> <what>`).
  - Commits that only change build.md: `chore(<slug>): <what>`.

  These messages reach `main` when the PR merges with a merge commit. That's why they don't use `build(...)`, which in conventional commits means build-system changes.
- **Merge, never rebase, on the change's branch.** build.md records commit shas, and a rebase rewrites them all, so every `done` milestone would reopen. Bring in `origin/main` with `git merge`. <!-- rule: build.merge-never-rebase -->
- **Bug fixes: the failing test comes first, then it's locked.** If the plan's first step is a failing test (per the `sdlc-plan` skill): <!-- rule: build.failing-test-locked -->
  1. The first commit is the failing test on its own: `test(<slug>): failing test for <symptom>`. Push it. For a change with `bug.md`, that commit locks the files it touched: the protect-paths hook asks `.sdlc/scripts/tests-locked.sh` on every edit. New tests in other files (coverage, regression guards) can still be written.
  2. Those test files must not change. In a large build, record them in build.md's **Locked tests** line (`<sha>`: the files) and add `git diff --exit-code <sha> -- <files>` to the **Done when** of every milestone. The checks then catch an edit in every later session, whatever the session's environment.
  3. In a small build, run that same `git diff --exit-code` before opening the PR.
  4. If the repo has its own lock as well (a mechanism CLAUDE.md names), use it too. The `git diff` check also catches an edit made some other way than the edit tools, such as `sed`. If the test itself is wrong, stop and ask; never edit it to get past the check.
- **If a bug's failing tests weren't committed first** (a pushed commit holds them with the fix): never rewrite the branch. Show they fail without the fix: `d="$(mktemp -d)"; git worktree add --detach "$d" origin/main; git -C "$d" checkout <slug> -- <test files>`, run each criterion's test in `$d`, then remove the worktree. Each must fail there; one that passes doesn't show the bug, so fix it. In the PR body, with the deviations, add `## Tests not committed first`: how it happened, then each command and its failure output. <!-- rule: build.tests-not-first -->
- **Flaky tests are bugs. Fix them; don't rerun past them.** A test is flaky if it fails and then passes on a rerun with no change, or passes on its own but fails in the full suite. When you see one: <!-- rule: build.flaky-tests -->
  1. **Reproduce it.** Run it repeatedly, for example 20 times: on its own, in the full suite, and under load (parallel workers, a cold cache).
  2. **Find the cause.** Usually timing (real timers, sleeps, tight timeouts), state shared between tests, the real clock, async work that isn't awaited, network, or a cold cache.
  3. **Fix the cause, not the symptom:** fake timers, waiting on the condition, isolated state, a fixed clock. A longer timeout or a retry is a fix only if you've shown that the slow path is slow by design.
  4. **Show it's fixed.** The same repeated run passes every time.

  **Try at least three different approaches before giving up.** If it's still flaky after that, record it under **Flaky tests** in build.md (or in the PR body for a small build): the test, how it fails, how often, each approach and its result, and `Engineer decides: yes`. Never skip a test, quarantine it or wrap it in retries without the engineer's agreement.
- **Coverage runs before every merge, in every language.** `make coverage` runs each test suite with coverage and fails when a suite is below its threshold. The thresholds live in the stack's own config (for example `pyproject.toml`, `package.json`). `make local-check` runs it unless the repo's `Local check:` line leaves it to the PR's CI; then report what local-check's last line says (`coverage: in CI`). <!-- rule: build.coverage -->
  - **No `make coverage` yet:** a large build's first milestone adds it for every language in the stack (the tool as a pinned dev dependency, the thresholds, coverage output in `.gitignore`). Default thresholds: 90% lines and 80% branches per suite. A small build doesn't add it; it says in the PR that the repo has no coverage target.
  - **Below a threshold: write the missing tests.** Never lower a threshold or add an exclusion to get green. Generated code, test helpers and the tests themselves may be excluded; record each exclusion as a deviation with `Engineer decides: yes`. <!-- rule: build.never-lower-threshold -->
- **Stay inside the current unit.** Don't start the next milestone, even with time left. <!-- rule: build.one-unit -->
- **If context is getting heavy before a milestone is done:** commit and push what is finished and tested, write precise notes in build.md (what's done, what's next, any decision half-made), leave the milestone `in progress`, and stop. On a change with `bug.md`, the failing tests get their own `test(<slug>): …` commit before any checkpoint holds the fix: never checkpoint them together. <!-- rule: build.checkpoint -->
- **Open the PR with `gh api`** (REST, as the `sdlc-agent-identity` skill says): `gh api repos/{owner}/{repo}/pulls -f title=… -f head=<slug> -f base=main -f body=…`, and check the result.

## 1. Work out which change to build

1. `git fetch --prune origin`.
2. **If the person named a change** (`0001` or `0001-role-browser`), use it, unless it isn't ready to build: not planned yet (offer `/sdlc-plan`), or already built and merged (say so). If `.sdlc/scripts/current-change.sh` prints another change, warn as routing's *Pick the change* says.
3. **If none was named, run `.sdlc/scripts/current-change.sh` first** and follow routing's *Pick the change*: build the change it prints without asking, saying which. If it isn't ready to build, say why, as in step 2.
4. **Otherwise, list the candidates.** A candidate is a folder `changes/<slug>/` where all of these hold:
   - `plan.md` exists on `origin/main`;
   - its build hasn't merged: `changes/<slug>/change.toml` on `origin/main` doesn't say `done`. For a change from before #272, with no `stage`, no merged PR from `build/<slug>` or from `<slug>` that brought code: check with `gh api 'repos/{owner}/{repo}/pulls?state=closed&head={owner}:<slug>'` and look at `merged_at` and the PR's files (the one name also carried the intent and plan PRs).

   A bug on the fast path is a candidate too: `origin/<slug>` (or the old `origin/build/<slug>`) has the change's `bug.md` and `spec.md` committed, there's no `plan.md`, and no PR from it that brought code has merged. Build it as in [Bug fast path](#3c-bug-fast-path-no-planmd).

   So is a tooling change (`Kind: tooling`): run `.sdlc/scripts/resolve.sh skills/tooling.md` and follow it.
   - **One candidate:** use it, and say which.
   - **Several:** ask which. Put any already in progress (an `origin/<slug>` branch with unmerged work exists) first.
   - **None:** don't just stop. Follow routing step 4 in `.sdlc/skills/routing.md`: if a change is ready to plan (its spec merged), say so and offer to run `/sdlc-plan` for it; otherwise say what each change is waiting on.

   `make next REF=origin/main` (see the routing file) lists every change's next step, which gives you the candidates directly.
5. **Check the plan is approved.** It must be merged on `origin/main` (a fast-path bug has no plan: its bug and spec are approved with its PR). If an open PR changes this change's `spec.md` or `plan.md`, ask whether to wait for it or build against what's on `main`. <!-- rule: build.plan-approved -->

## 2. Get onto the branch and check what the last session left

1. **Get onto the branch.** If `origin/<slug>` (or the old `origin/build/<slug>`) holds unmerged work, check it out and fast-forward to it. Otherwise start `<slug>` from `origin/main` (`git switch -C <slug> origin/main` when the plan's PR from that name has merged). Coming from another branch, first check it's safe to leave (*Getting onto the stage's branch* in `.sdlc/skills/routing.md`).
2. **Uncommitted changes** mean the last session stopped mid-step. Show `git status`, `git diff --stat` and any in-progress notes from build.md, then ask: **keep and continue** (the tests must pass before anything is committed), **stash**, or **discard** (after showing what would be lost).
3. **Local commits not on origin:** say so, and push them once the checks pass.
4. **The spec or plan changed on main after the build plan was made.** Check with `git log <built-against sha>..origin/main -- changes/<slug>/spec.md changes/<slug>/plan.md`. If either changed, show what changed, merge `origin/main` into the branch, and update build.md for it as a draft (section 4): changed milestones need approving again.

Then:
- **No build.md, and nothing built yet:** size the build (section 3). A fast-path bug (no plan.md) goes to section 3c.
- **build.md is a draft** (`Status: draft, awaiting approval`): it isn't approved. Never build from it. Go to section 4.
- **build.md is approved:** section 5.
- **`Status: PR open`:** see [When build.md says PR open](#when-buildmd-says-pr-open).

## 3. Size the build

Read CLAUDE.md, then `intent.md` (or `bug.md`), `spec.md` and `plan.md` in full. Decide whether this is one session's work.

Size it by how much work there is and how well it's understood, not by how many files or artefacts it adds (#160). The plan's review already weighed the risk: a build plan only splits work that won't fit in one session. <!-- rule: build.sizing -->

**Small: build it now** when you expect to build, test and open the PR comfortably within this session. As a guide, that's a plan of up to about four steps whose approach is settled. A fix that touches ten files, adds assets, data files or fixtures, or changes a format that only this change's code reads can still be small. Changing a message, fixing a bug with a known cause or adjusting a style is small. When it's borderline, prefer small: a build that runs out of room can still write a build plan from where it got to.

**Large: write a build plan** when it won't fit: more steps than one session can build and test, a step that's a session's work on its own, or an approach uncertain enough (an unknown cause, a spike to try first) that the work may restart. Say which you chose and why in one line, then go on. In `/sdlc-build all`, a small build runs in the orchestrator's session itself.

### 3a. Small: one session, one PR

1. Build the plan's steps in order, committing and pushing after each (`feat(<slug>): <what>`; the bug-fix test first, as above).
2. Run `make local-check` and every command in the plan's Verification section. All must pass. For a bug fix, also the `git diff --exit-code` on the test.
3. Finish as in section 6: the verifier, then the PR. The PR body says it was built in one session without a build plan.
4. Report: what was built, the test counts and coverage, any deviation, and the PR link.

If it turns out bigger than it looked, stop at the end of a finished, passing step, commit and push, then write a build plan (3b) whose first milestone records what is already done.

### 3b. Large: write the build plan as a draft file

1. **Split the plan's Steps into milestones.** Each milestone is what one fresh session can build, test, commit and push, usually one to three plan steps, with its own passing tests.
   - **Aim for two to eight milestones.** One milestone means the build is small: use 3a. More than eight means the change is probably too big; add a question recommending it be split into several changes, and let the person decide.
2. **Plan for something to show.** Give each milestone a **Demo** line: what a person can see or click once it's done, or "nothing, backend only". Fill in **First demo** in the header. If nothing visible arrives until more than half the milestones are done, prefer a vertical-slice order (a thin path through every layer first, then fill in). If you keep a backend-first order, add a question saying so, with the slice as the alternative.
3. **For each milestone, record:**
   - a one-line **Goal**;
   - the plan steps it covers;
   - the acceptance criteria whose Verification rows it makes pass, marking partial ones;
   - **Done when:** `make local-check`, plus the exact commands from those Verification rows (and the locked-test diff for a bug fix). It runs every test so far (unless a `Local check:` line names a lighter check), so a milestone that breaks earlier work fails its own check.
4. **Set up coverage.** If there's no `make coverage` target, the first milestone adds it, and `make local-check` runs it from then on. Record the thresholds, and where coverage runs, in the **Coverage** line.
5. **Check criteria coverage.** Every acceptance criterion in spec.md must be fully passed by some milestone. Then **check each milestone's Goal and Demo against the requirements its criteria cite** (`make clauses CHANGE=<slug>` lists each requirement with its criteria): a Goal or Demo that delivers less than a requirement's wording ("shows a diagram" for "generates a scene") narrows the requirement. Raise each one as a question now (deliver the whole requirement, or record a descope for the engineer to approve), not at the end (#106). The last milestone always includes `make local-check`, the `sdlc-verifier` subagent and the PR. <!-- rule: build.milestone-goals-match-requirements -->
6. **Collect everything the person must decide** in **Questions before approval**, each with its options and your recommendation:
   - a plan gap, or a plan that's contradictory or not buildable as written (options: pause for a plan PR, or record a deviation);
   - any reading you had to take of an ambiguous plan;
   - every deviation from the plan, each one separately;
   - every descope (`scope.md`) in the plan without an `Approved:` line, and any the build would add, each one separately;
   - more than eight milestones, or a backend-first order.

   Never put a decision in a milestone's notes, and never fold one into "approve". Anything that would change the spec belongs to the product owner: say so and stop, without writing the draft. <!-- rule: build.no-hidden-decisions -->
7. **Write `changes/<slug>/build.md`** from `.sdlc/templates/build.md`, on the change's branch, with `Status: draft, awaiting approval`, `Approved: not yet` and the `origin/main` sha it was built against.
8. **Run `make validate`, then commit and push the draft** on its own (`chore(<slug>): draft build plan`). It's committed so that a session that ends now loses nothing; its draft status stops any session building from it. <!-- rule: build.draft-never-built -->
9. **Ask for approval of the file** (section 4).

### 3c. Bug fast path (no plan.md)

A bug whose `bug.md` and short `spec.md` are committed on the change's branch, with no `plan.md` (`/sdlc-intent` chose the fast path, #148). Its bug, spec and fix are approved together, in one PR. It's always a small build:

1. **The spec's acceptance criteria are the steps.** Write a failing test for each first, and commit them alone as `test(<slug>): failing tests for <symptoms>` (the lock rule above), then push. Then make the fix in `fix(<slug>): <what>` commits, plus the docs the change needs, pushing after each. If the tests weren't committed first, follow *If a bug's failing tests weren't committed first* above. <!-- rule: build.fast-path-tests-first -->
2. **If it turns out too big for one PR** (it needs a design decision, a new dependency or a plan), stop at a passing step, commit and push, and tell the person. The way back is the full path: the bug and spec go in as their own PR (`bug.md` alone on the branch, with the code moved to a scratch branch), and the plan can reuse that code. Don't decide that alone.
3. Finish as in section 6. The PR body opens with the bug in a sentence and says that approving the PR ships the fix: the product owner checks the bug and spec, and an engineer checks the code. <!-- rule: build.fast-path-pr-body -->

## 4. Approving the build plan

1. **Ask the person to review the file, not the chat.** Give them its path and a short summary only: the number of milestones, the first demo, the coverage thresholds, and how many questions wait for them. Then ask them to read build.md and either approve it or say what to change. They may edit the file themselves.
   - Don't repeat the breakdown or the questions in the chat, and don't put them in AskUserQuestion.
   - Wait for their reply. Apply each change (re-read the file first if they edited it), commit and push it, and ask again. Repeat until they approve.
   - Each answer to a question moves to where it belongs (a milestone, or **Deviations**). **Questions before approval** reads `None.` before approval.
2. **On approval:** set `Status: in progress` and `Approved: <their name>, <date>`. Run `make validate` (it fails on an approval with open questions), commit `chore(<slug>): approve build plan`, and push. <!-- rule: build.approval-no-open-questions -->
3. **Stop.** In a single session, tell the person: start a new conversation, then run `/sdlc-build`. In `/sdlc-build all`, go on to the loop.

## 5. build.md is approved: check the previous session, then do the next milestone

1. **Check the finished milestones.** For each milestone marked `done`, its recorded commit must be on `origin/<slug>` and an ancestor of `HEAD`.
2. **Re-run the checks.** Run `make setup` if dependencies are missing. Then run `make local-check` and the **Done when** commands of every `done` milestone.
   - **A build.md written before these rules** (no **Questions before approval**, **First demo**, **Demo** lines or **Coverage** line, or a Done when without `make local-check`): bring it up to date before new work, from `.sdlc/templates/build.md`. Add `Approved:` with the person who approved the original breakdown if build.md or the git log says who; otherwise ask. Commit as `chore(<slug>): update the build plan to the template`.
3. **If anything fails, or a recorded commit is missing:** mark that milestone `reopened` with the reason. This session's work is to fix it: fix, re-run the checks, commit `feat(<slug>): M<n> fix <what>`, update build.md and push. Don't start new work until everything already done is green again. <!-- rule: build.repair-first -->
4. **Flaky tests that earlier sessions noted** and nobody fixed or handed over are repair work for this session, before new work.
5. **Pick the milestone:** one marked `in progress` (continue from its notes and commits), otherwise the first `todo`. Say which, and what it covers, before starting.
6. **Build it, step by step, from the plan.** Commit and push after each step. Keep the milestone's notes current. Record each deviation under **Deviations** with its reason and whether the engineer needs to decide.
7. **Finish the milestone.** Run its **Done when** commands; all must pass. Mark it `done` with the last code commit's short sha, the date, the test count and the coverage per suite (or `coverage: in CI`). Add a line to the session log. Commit build.md, push.
8. **Report in a few lines:** what was built, what a person can now see (its Demo), the test counts and coverage, any deviations or questions, the next milestone, and "Start a new conversation, then run `/sdlc-build`" (a single session only; a worker returns its report instead).

## 6. Finishing: verify and open the PR

For a small build after its steps, and for a large build as part of its last milestone:

1. **Mark the change done:** run `make sync-changes CHANGE=<slug> STATUS=done FIX=1` and commit `changes/<slug>/change.toml` in this PR, so merging makes it true (#272). <!-- rule: build.change-done -->
   **If the repo has a roadmap** (`docs/roadmap.md`), mark the change's row `✅ done` in this PR. If that finishes its milestone (every row done or withdrawn) and every exit criterion is met, ask the person whether to mark the milestone ``· ✅ `done` `` too, ticking each criterion with how it was met; don't tick one on your own judgement. `make check` fails while the row disagrees with the build. <!-- rule: build.roadmap-row -->
2. **Run `make local-check`.** It must exit 0.
3. **Run the `sdlc-verifier` subagent** on `changes/<slug>`. `VERDICT: PENDING` (only human checks left) is a clean result: the PR lists them. Fix any FAIL that's within the plan. If a fix would change the plan or the spec, stop and ask. <!-- rule: build.verifier -->
   - **Descope: needs approval** (a large gap between a requirement and what was built, with no approval): build what the requirement says if the plan covers it. If it doesn't, don't stop for a sign-off. Open the PR with each such gap first in its body under **Descope: needs approval**, quoting the requirement and what was delivered instead; the review raises it for the product owner. A worker in `/sdlc-build all` returns it in its report rather than opening the PR itself.
4. **Open the PR** with `gh api` (see the rules above), then run `.sdlc/scripts/auto-merge.sh <N>` on it (the `sdlc-agent-identity` skill).
   - Title: `feat(<slug>): <summary>` (a change with `bug.md`: `fix(<slug>): <summary>`; a tooling change: as `skills/tooling.md` says).
   - Body, in this order, so the reviewer sees what needs a decision first: **Descope: needs approval** with each of the verifier's unapproved large gaps, or "None"; the descopes, each quoted with who approved it; `## Descopes decided in session`, if any; the deviations; a **To check by hand** list with each of the plan's human checks (`Human check:` entries), for the owner to try before merging, or "None"; then what was built; the verifier's per-criterion results; the coverage per suite against its threshold, or `coverage: in CI`. End it with the attribution line the session asks for. <!-- rule: build.pr-body-order -->
   - Don't add the `review` label. The review already runs when the PR opens.
5. **Large build:** record the PR in build.md (`Status: PR open (#N)`), commit and push.

## When build.md says PR open

Report the PR's state: checks, and the latest review summary with its open findings. Don't start new work.

- **Merged:** the build is complete. The PR's merged state is the record; build.md isn't updated.
- **Review findings need code changes and the person asks this session to make them:** treat them as a `reopened` milestone. Make the fix, run the checks, push, then run `.sdlc/scripts/request-review.sh <N>` so the latest push gets reviewed without cancelling a review the push already started (#105), and pass on the line it prints.

## Running every milestone (`/sdlc-build all`)

This session is the **orchestrator**. It starts one worker subagent per milestone, reads each report, and starts the next. Each worker begins with an empty context, as a new conversation would.

1. **Work out the change** (section 1), asking the person as usual.
2. **No build.md:** size the build here (section 3). A small build is built here (3a), and that's the whole run. A large build's plan is written and approved here (3b and 4), because it needs the person. Then go on to step 3.
   **A draft build.md:** get it approved here first (section 4).
3. **Run the loop.** Start each worker with the Agent tool, `subagent_type: general-purpose`, `model: sonnet`, in the foreground, with this prompt:

   ```
   You are a /sdlc-build worker for change <slug>. Read .sdlc/skills/build/SKILL.md and follow it in
   worker mode: do exactly one unit of work, then return the report it describes.
   <any answers from the person, or verifier results, for this unit>
   ```

   Then act on the first line of its report:
   - **`DONE`:** `git fetch` and confirm build.md on `origin/<slug>` marks that milestone `done` and its commit is on the branch. Tell the person in one line any descopes and anything marked `Engineer decides: yes` first, then what was built, what they can now see, the test counts and the coverage. Start the next worker.
   - **`BLOCKED`:** ask the person the worker's question with AskUserQuestion, recommendation first. Start a new worker with the answer in its prompt.
   - **`READY-FOR-VERIFY`:** run the `sdlc-verifier` subagent on `changes/<slug>` from this session (workers can't start subagents). An unapproved descope: ask the person about each one first (build it, or approve it), and pass the answers on. Any other FAIL: start a worker with the report to fix the FAILs within the plan, at most two rounds, then ask the person. No FAIL: open the PR from this session (section 6 steps 4–5, with the per-criterion results): it holds the person's answers and decisions from the whole run, which the PR body records, and a worker sees only its own unit (#170). Start a worker with the results and those decisions instead only when this session is short of room. <!-- rule: build.all-orchestrator-opens-pr -->
   - **`PR-OPEN`:** the build is finished.
   - **`FAILED`:** stop and show the person the report.
4. **Stop when** the PR is open; a worker reports `FAILED`; two workers in a row leave build.md unchanged; or the number of workers reaches the number of milestones plus three. <!-- rule: build.all-stop-conditions -->
5. **Final report:** first the descopes, anything marked `Engineer decides: yes` and the plan's manual end-to-end steps; then each milestone done in this run with its commit, the test counts and the PR link; and what's left for the person: review the PR, run those steps, merge.

## Worker mode

A worker follows sections 1, 2, 5 and 6 like a single session, with these differences:

- **The change is the one named in the prompt.**
- **No build.md, or a draft one:** return `BLOCKED`, saying the build plan is missing or not approved. Never build from a draft.
- **Never use AskUserQuestion.** Wherever this skill says to ask: commit and push only what is finished and passing, write the half-made decision into the milestone's notes, commit and push that, and return `BLOCKED`. <!-- rule: build.worker-never-asks -->
- **A descope nobody approved:** if the milestone would leave something undone, untested or unchecked (`scope.md`) that plan.md's Descopes doesn't approve and no answer in your prompt covers, return `BLOCKED`. Don't take the plan's or an earlier worker's word for it, and don't report `DONE` with it written into the notes. Options: build it to the bar (recommended unless it's far outside the plan), approve the descope, or send the change back to `/sdlc-plan`. <!-- rule: build.worker-descope-blocked -->
- **Uncommitted changes from a previous session:** return `BLOCKED` with keep, stash and discard as options and your recommendation.
- **The last milestone:** do its own steps and section 6 steps 1–2, then return `READY-FOR-VERIFY`. Mark the roadmap row done, but not the milestone: say in Detail if the milestone looks finished, for the person to decide. With the verifier's FAILs in the prompt, fix those within the plan and return `READY-FOR-VERIFY` again. With a clean result in the prompt (the orchestrator usually opens the PR itself), do section 6 steps 4–5 and return `PR-OPEN`.
- **Return this report**, and nothing after it:

  ```
  <DONE | BLOCKED | READY-FOR-VERIFY | PR-OPEN | FAILED>
  Unit: <M<n> name, or "repair M<n>", or "flaky test fix">
  Commits: <short shas pushed in this unit>
  Tests: <counts from the Done when run>
  Coverage: <per suite, against its threshold>
  Demo: <what a person can now see, or "nothing, backend only">
  Descopes: <each one with who approved it, or "none">
  Engineer decides: <deviations or flaky tests marked yes, or "none">
  Question (BLOCKED only): <one question>
  Options (BLOCKED only): <2–4 options, recommended one first, each with its consequence>
  Detail: <a few lines; for FAILED, the failing command and its output tail>
  ```
