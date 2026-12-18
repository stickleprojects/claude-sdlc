# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

This repo implements the AI-native SDLC playbook: changes flow intent.md → spec.md → plan.md → code → PR. See `readme.md` for the overview and `.sdlc/docs/roles.md` for who does what.

## Commands

```
make setup       # install deps (uv sync)
make check       # lint + test + validate; the one command that must exit 0 before a PR
                 # (a docs-only branch skips test; the slow scenario tests run only when the
                 # branch changes something besides docs and other tests, see
                 # scripts/scenario-needed.sh; FULL=1 runs everything, as CI on main and the
                 # release do)
make fmt         # format; FILES="a.py b.py" limits it to those files
make test        # uv run pytest -q
make local-check # the local check before a PR: check, then coverage if defined, or CLAUDE.md's `Local check:` line (#253)
uv run pytest tests/artifacts/test_chain.py::test_next_slug_increments   # a single test
make new-change NAME=<kebab-name>   # start a change
make status      # stage each change has reached
make next REF=origin/main   # each change's next step and the skill that owns it
make sync-changes   # check each change.toml (title, status) against its folder and git; FIX=1 corrects
make clauses CHANGE=0002    # a spec as one JSON block per requirement (the clause check reads it)
make evals       # agent evals (calls the model; in CI it uses CLAUDE_CODE_OAUTH_TOKEN)
scripts/next-version.sh --explain   # the version the next release would get
.sdlc/scripts/work-on.sh 0063    # a change's own copy of the code, with Claude in it (#279)
.sdlc/scripts/tidy-worktrees.py  # finished copies to remove (--go removes them)
make lock-actions  # after changing any `uses:` in a workflow: relock .github/workflows/actions.lock (#143)
```

A healthy `make check` ends with `ok: N change(s) valid`.

## What this repo is

Change tracking: issues

The framework itself. Its changes are tracked as GitHub issues (label `pipeline`), not `changes/` folders; .sdlc/REVIEW.md reads the line above. Product work happens in consumer repos (e.g. stickleprojects/sdlc-sandbox), which pull framework-owned files with `.sdlc/scripts/sync-sdlc.sh`. The list of framework-owned paths is in that script. Changing a framework-owned path, a `make` target name or an artifact's required sections affects every consumer: say so in the PR, and use a `!` title if it's a breaking change.

- Tests: `tests/test_hooks.py` and `tests/scripts/` (one file per script) are unit tests for the hooks and scripts. `tests/test_scenario.py` installs the framework into a throwaway consumer repo (`tests/fixtures/consumer/`) and runs a change through it. When you change a hook, script, skill or the sync manifest, add a case there.
- PR titles follow conventional commits (`feat:`, `fix:`, `ci:`, …, `!` for breaking changes). They drive the version and the release notes.

## Architecture

- **Layout (#133):** everything synced to consumers lives in `.sdlc/`, and `scripts/` holds only the framework's own scripts (release, `docs-only.sh` for `make check`) plus a shim for older syncs. Claude Code and GitHub need a few files in their own folders:
  - a stub per skill (the frontmatter and one line that runs `.sdlc/scripts/resolve.sh`) and one for the verifier. Here they live in `.sdlc/claude/skills/sdlc-<name>/SKILL.md` and `.sdlc/claude/agents/sdlc-verifier.md`, and the sync installs them into a consumer's `.claude/skills/` and `.claude/agents/` (#205). This repo doesn't load them, so its own `.claude/skills/` holds only skills for working on the framework. When someone asks for `/sdlc-pr <N>` here, follow `.sdlc/skills/pr/SKILL.md` through the resolver. A skill's body lives in `.sdlc/skills/<name>/SKILL.md`, so edit the body there and the name or description in the stub;
  - `.claude/settings.json`, whose hooks all call `.sdlc/hooks/dispatch.sh <event>`. A new hook is a row in `.sdlc/hooks/hooks.tsv`, never a settings change;
  - the workflows.

  Framework make targets go in `.sdlc/sdlc.mk`, not in a consumer's Makefile. A consumer changes framework files through overrides in `.sdlc-local/` (`.sdlc/src/sdlc/resolve.py`, `.sdlc/docs/overrides.md`), so anything that reads a skill, template, prompt or `REVIEW.md` must read it through the resolver.
- **Stack contract:** hooks, CI and evals call only the `make` targets above, never `uv`, `ruff` or `pytest` directly. Language-specific details live only in `Makefile` and `.github/actions/setup-stack/`. Keep it that way: `test_ci_hooks_scripts_and_evals_call_only_make_targets` in `tests/scripts/test_stack_contract.py` fails on a direct call (#169).
- **Agent adapter:** CI and evals call AI only through `.sdlc/scripts/agent.sh`. Don't call `claude -p` from workflows directly. (`claude-code-action` in the review and mention workflows is the one exception.)
- **Artifact chain:** `changes/NNNN-name/{intent,spec,plan}.md`. The required `##` sections are defined in `.sdlc/src/sdlc/artifacts.py` (`CHAIN`) and must match `.sdlc/templates/`. A test enforces this. Change both together.
- **Change metadata (#272):** `changes/NNNN-name/change.toml` holds number, slug, title, stage (ADR 0002: optional for now; `.sdlc/src/sdlc/stages.py`, checked against each PR's files by `check-stage.sh` in CI), status (`open`, `done`, `withdrawn`) and an optional PR (`.sdlc/src/sdlc/meta.py`, `.sdlc/docs/change-file.md`). The build PR sets `done`; `make next` trusts it over git history; `make sync-changes` (`sweep.py`) corrects it.
- **Optional build plan:** `changes/NNNN-name/build.md`, written by `/sdlc-build` for builds of more than one session. It sits outside `CHAIN`; `check_build` validates it when present (sections from `.sdlc/templates/build.md`, no approval with open questions). Small plans are built without one.
- **Skills:** six entry skills people remember (`sdlc-intent`, `sdlc-plan`, `sdlc-build`, `sdlc-pr`, `sdlc-next`, and `sdlc` for updating the pipeline itself) route by a change's state (`.sdlc/src/sdlc/routing.py`, `.sdlc/skills/routing.md`) to internal ones (`sdlc-spec`, `sdlc-po-review`, `sdlc-review-findings`, `sdlc-agent-identity`, `sdlc-security-policy`, all `user-invocable: false`). A new skill is one or the other; `tests/test_routing.py` enforces it. Policy skills (e.g. `sdlc-security-policy`) are advisory; rules that must always hold need a hook or CI check.
- **Rules index (#201):** every rule in `.sdlc/REVIEW.md`, the skills and the verifier ends its line with a `<!-- rule: <id> -->` marker and has a row in `.sdlc/docs/rules.md` saying what holds it (a hook, a check, an eval, a test, or nothing). `tests/test_rules_index.py` keeps them in step, so test a rule through its marker and its holder, never by asserting its wording. A text check on a prompt is for wiring only: the prompt names a script, command, variable or section that exists, or writes a token that code or another prompt reads (`Descope: needs approval`, the hidden findings count). Before adding a rule, look for one that already says it. Each prompt has a word budget in `scripts/prompt-budget.tsv`; `make check` warns when one grows past it.
- **Scope rules:** `.sdlc/skills/scope.md` (silence is not permission, a rule's scope is a minimum, descopes need a person's approval, test at the criterion's level) is shared by the plan, build, spec and review skills, the verifier and `.sdlc/REVIEW.md`. Change it there, not in each one.

## Guardrails (hooks in .claude/settings.json)

- You can't edit `.sdlc/hooks/*`, `.claude/settings.json`, lockfiles or `.env*`. Propose those changes for a human instead.
- A bug fix's failing test locks once it's committed (`test(<slug>): …` on a change with `bug.md`): the files that commit touched can't be edited, while new tests elsewhere still can (`.sdlc/scripts/tests-locked.sh`). `SDLC_LOCK_TESTS=1` locks every test file. Fix the code, not the test.
- No code before the plan (`.sdlc/hooks/plan-gate.sh`): on a branch or worktree named after a change, code edits wait until `changes/<slug>/plan.md` is committed (a bug with `bug.md` and `spec.md` committed on the change's branch (`<slug>`, or the old `build/<slug>`) is the exception, #148). On `main`, only `changes/`, `docs/` and top-level `*.md` can be edited: start a branch first. `SDLC_PLAN_GATE=0` turns it off. CI holds the same rule (`.sdlc/scripts/check-plan-first.sh` in the `pr-title` job), since shell writes don't go through the hook.
- `make deploy-prod`, `git push` to main and force pushes are blocked. Push a branch and open a PR.
- Merging and approving PRs (`gh pr merge`, `gh pr review --approve`, the merge and review APIs) are blocked: a human merges. When a PR is ready, say so and stop.
- Writing `Approved:` into a PR review thread (`gh api` to `pulls/…/comments`, a review-thread mutation, or a body file they send) is blocked, even quoted as an example: `descopes-decided.sh` reads it anywhere in a reply as the person's approval, and in solo mode Claude posts as them (#356). Say "approve it in this thread" instead.
- Edited files are auto-formatted after each edit through `make fmt FILES=...`.

## Conventions

- One stage at a time. Don't write a spec while drafting an intent, or code before `plan.md` is committed. The one exception is a bug on the fast path (#148), where one PR carries the bug, its spec and the fix.
- When the same mistake happens twice, add the correction here.

## Known mistakes

- A test that runs `make` inherits the outer make's variables. `make check FULL=1` (CI on main, the release) passes `FULL=1` to every make below it through `MAKEFLAGS`, where it beats the test's own environment. Passing locally under plain `make check` doesn't prove the test. That broke main in #165 and again in #245. A test that runs make sets `MAKEFLAGS`, `MAKELEVEL` and `FULL` to empty in the child's env (`tests/scripts/test_docs_only_check.py`, `tests/scripts/test_pr_check_target.py`), and is checked with `MAKEFLAGS=FULL=1 uv run pytest <file>`. The same goes for the environment: make reads it as make variables, so a CI job's `PR` reached a test's `make sync-changes` (#313). The workflows also pass this repo's own repo variables into the `make check` step, so a test of a script that reads one (`SDLC_PR_DOCS_SKIP=off` here) inherits it: such a test blanks them (`CLEAN_SETTINGS` in `tests/scripts/helpers.py`), and is checked with the variables exported, as CI sets them (#343). The scenario tests' `make` helper sets sdlc.mk's inputs (`SDLC_MK_INPUTS`) to empty, and a workflow sets such a variable only on the step that reads it.

- A new script must be committed as `100755`. On Linux runners a non-executable hook fails silently, which turns the guardrail off. For every new script, `chmod +x <file>` on disk **and** run `git update-index --chmod=+x <file>`, then check the commit with `git ls-tree HEAD <file>`. On ext4 (`core.fileMode` true), a later `git add -A` re-stages the file's disk mode over `update-index`. That shipped `review-threads.sh` as `100644` in #227, and a `make check` run before the commit didn't see it. On NTFS, `chmod` has no effect, so `update-index` is the only way.
