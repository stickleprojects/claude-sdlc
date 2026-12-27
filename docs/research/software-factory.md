# Software factories, claude-sdlc and the dungeon crawler method

**Status: for review and discussion. Nothing is decided.**

27 December 2026. Research by a Claude session in claude-sdlc. Vendor and project claims are theirs, not tested by us. "Unverified" means no primary source confirmed it.

## Summary

- A **software factory** is a system where AI agents take specs to shipped software. In a **dark** factory no person writes or reads the code. In a **light** one, people still hold some gates.
- **claude-sdlc is a light factory's quality line without its conveyor belt.** The artifacts, gates and AI review are strong. Nothing picks up the next piece of work by itself.
- **The dungeon crawler method is the conveyor belt with a thinner quality line.** A coordinator feeds builders; you are the only code reviewer.
- On Dan Shapiro's [five levels](https://www.danshapiro.com/blog/2026/01/the-five-levels-from-spicy-autocomplete-to-the-software-factory/) (3: you review the code; 4: you write specs and check tests pass; 5: dark) both sit around 3 to 4. Which one depends on how closely you read the diffs.
- **Recommendation:** don't go dark. Add an optional dispatcher and independent verification to the SDLC, and trial AI review on dungeon crawler before any wider migration.

## The concept

Shapiro named the top level a "dark factory": a black box that turns specs into software. The best-known case is [StrongDM's](https://factory.strongdm.ai/): people neither write nor review code. It replaces review with:

- **holdout scenarios**: end-to-end stories the building agent can't see;
- **satisfaction**: the share of runs that would satisfy a user, instead of pass or fail;
- **digital twins**: local clones of the outside services, to test against.

StrongDM publishes no quantitative results. [Simon Willison](https://simonwillison.net/2026/Feb/7/software-factory/) flags the token cost (about $20k per engineer per month) and that proof without review is unproven.

Other evidence points to the same caution:

- [METR](https://metr.org/notes/2026-03-10-many-swe-bench-passing-prs-would-not-be-merged-into-main/): about half of test-passing benchmark PRs would not be merged by maintainers (small sample, older models).
- [A study reported second-hand](https://complexdiscovery.com/harvard-researchers-find-ai-coding-agents-shifted-the-bottleneck-to-code-review/) (not peer reviewed): PRs up 35.7%, resolved issues up much less, and review became the bottleneck.
- [Stanford CodeX](https://law.stanford.edu/2026/02/08/built-by-agents-tested-by-agents-trusted-by-whom/): when one model writes both code and tests, the tests are less independent.

## Top 3 open source

| | [Gas City](https://github.com/gastownhall/gascity) (successor to Gas Town) | [Fabro](https://github.com/fabro-sh/fabro) | [Orchestrator](https://github.com/OrchestratorInc/agent-orchestrator) (was ComposioHQ's) |
|---|---|---|---|
| Licence, stars | MIT, 1.7k (Gas Town 19.2k) | MIT, 2.0k | Apache-2.0, 16.2k |
| Flow | work item → plan, split, build in parallel, review, PR | a graph you draw: plan, human approve, build, test, fix loop, PR | tell an orchestrator agent; one worker, worktree and PR per piece |
| Gates | three review lanes, checked by script, up to 6 rounds; optional lanes may pass "degraded" | your test commands, LLM judge, human nodes | your CI and PR review; failures go back to the owning worker |
| You | hand in work, watch a dashboard | design the graph, answer gates, review | answer "needs you", approve |
| Weakness | heavy to run | young; only as good as your graph | supervision only, no spec discipline |

Left out: [OpenHands](https://github.com/OpenHands/OpenHands) (a close fourth: an agent platform you would build a factory on), [Paperclip](https://github.com/paperclipai/paperclip) (manages business goals, not PRs), spec-kit and BMAD (methods, not unattended runners), MetaGPT (no release since 2024).

## Top 3 commercial

| | [Factory](https://factory.com/pricing) | [Devin](https://devin.ai/pricing) | [8090 Software Factory](https://docs.8090.ai/) |
|---|---|---|---|
| Price | $20 to $200 a month; teams $60 + $40 a person | $20 to $200; teams $80 and up; usage quotas | $200 a seat a month, plus tokens and a 20% fee |
| Flow | [Workstreams](https://docs.factory.com/workstreams/overview): goal → areas → agents → PRs | ticket → cloud machine → PR → [its own review and auto-fix](https://docs.devin.ai/work-with-devin/devin-review) → merge | requirements → blueprints → work orders → your own coding agent |
| Gates | CI and feedback go back to the agent; you review | AI review, required checks, optional auto-merge | flags code that drifts from the spec; browser acceptance tests |
| Weakness | its orchestration product was [just replaced](https://docs.factory.com/missions/overview) | one vendor writes and reviews | a spec and traceability layer, not a builder |

None of the six ships StrongDM's full recipe. Most keep a person at the PR. What sets a factory apart is the verification you give it.

Also seen: [Copilot's cloud agent](https://docs.github.com/en/copilot/concepts/agents/cloud-agent/about-cloud-agent) (one task, one PR: an agent, not a factory) and [Claude Code agent teams](https://code.claude.com/docs/en/agent-teams) (experimental; a lead, teammates and a shared task list).

## How we work

**claude-sdlc.** Intent → spec → plan → code → PR, each a file in git merged by a person. CI drafts the spec and reviews PRs; hooks block code before the plan, and agent merges and approvals; a verifier checks each acceptance criterion; evals test the agents before each release. In this repo: 212 PRs merged since 1 November, median 0.6 hours open. The framework itself tracks changes as issues, not through the full chain.

**Dungeon crawler** (as dc-lead-4 described it). A coordinator session delegates to at most two builders, each with one branch and PR. Design docs and a dated `DECISIONS.md` steer the work. CI requires 90% coverage per suite, a packaged desktop run with screenshots and an Android build; screenshot baselines and replay detectors catch regressions. There is no AI reviewer. You approve every PR and judge feel and balance by playing. 82 PRs merged of 87, median 0.4 hours open, 90th percentile 6 hours.

## Comparison

| Factory trait | claude-sdlc | Dungeon crawler |
|---|---|---|
| Specs drive the build | Strong: enforced | Partial: design docs, by convention |
| Work dispatches itself | No: you start each step | Yes: the coordinator queues |
| Parallel builders | By hand (`work-on.sh`) | Yes, up to 2 |
| Independent review | AI review plus verifier | None before you |
| Holdout scenarios | No | No |
| Exercising the running product | Depends on the project's tests | Good: packaged run, screenshots, AI player (still limited) |
| Guardrails | Hooks and branch rules | Branch rules; the rest convention |
| Evals on the agents | Yes | No |
| Production feedback loop | Not built (#15) | You playing |
| Cost per change tracked | No | No |
| Reusable in another repo | Yes: synced, versioned | No |

### Pros and cons

| | Pros | Cons |
|---|---|---|
| claude-sdlc | Portable; decisions have owners; nothing lives only in chat; guardrails hold | Up to four merges for one feature; no dispatcher; heavier for small work |
| Dungeon crawler | Fast; works while you're away; little ceremony; play stops fit a game | Much rests on convention; you are the only reviewer; coordinator context grows; doc-file conflicts; two agents nearly shared a worktree |

## Recommendations

For claude-sdlc, in order:

1. **An optional dispatcher.** A coordinator skill that reads `make next`, starts builders in their own copies, caps work waiting on you, and records who holds each one. Copy dungeon crawler's limits (2 builders, stop at 3 PRs waiting).
2. **Holdout acceptance scenarios, as a trial.** Scenarios written with the spec, run by CI, hidden from the building agent. This is the step that would justify reading less code. Hiding them inside one repo is hard, so spike it first.
3. **Fewer stops for small work.** Build on the chore tier, the bug fast path and the risk tiers (#104, #256). Auto-merge today still needs your approval, so letting routine code merge without it would be a new feature and a real loss of safety.
4. **Track cost and time per change** (#255).
5. **Don't adopt one of the six.** Borrow ideas (Fabro's explicit gates, Gas City's separate review lanes). Switching would give up the guardrails you have.

For dungeon crawler:

1. Add an AI review before a PR reaches you.
2. One decision file per change, to end the `DECISIONS.md` and `ROADMAP.md` conflicts.
3. A claim record per worktree.
4. Keep the play stops and screenshot baselines. The SDLC should learn from them.

## Would dungeon crawler migrate?

dc-lead-4 says **partly**. It read `adopt.md`, parts of the readme and the fast-path docs, not the review rules, skills or hooks.

| Take | Leave |
|---|---|
| Merge/approve and protected-path hooks | The four-PR chain as the default |
| AI review, marked stale after a push | The plan gate on every change |
| Approval for descopes and CI changes | Specs for balance numbers and tuning |
| Intent → spec → plan for big or unsettled work only | |

**Its case against a full move:**

- **The design firms up while you watch it being built.** One lava step changed about five times mid-build. A spec gate would catch some of that early, or turn each change into another PR to merge.
- **It would block you more, not less,** unless risk tiers come first. Auto-merge still needs your approval.
- **Cost:** 16 to 36 merges a day, each with a review run, plus re-runs. Strict up-to-date branches would serialise merges.
- **It is a public repo,** so the review's secret and fork PRs need a careful look first.
- **No home for play stops** in per-change folders.
- **CPU:** client tests need over 5 GB and run alone, so make targets must follow the CPU rules.

**What it wants changed first:** risk-tiered merges, a tuning path with no artifacts, a roadmap with playtest stops, spec changes inside the build PR, and review cost controls.

**What it says the SDLC should copy:** play stops that each name the question they answer, "what was not verified" in every PR, one dated line per decision, the dispatcher's queue and limits, CPU slots, wait deadlines, screenshot baselines and replays with planted faults. The dispatcher needs claim records and context handover.

### Where we agree and differ

I agree with partly, and with its order. Its point that a dispatcher and lighter gates need risk tiers first is stronger than my first ordering, so for a dungeon crawler move I'd take its sequence:

1. **AI review only, advisory,** on the next 5 to 10 PRs. Count real findings, false ones, added minutes and usage. If it finds little, stop. The sync installs the whole framework, so check first how to run the review alone.
2. **Then the hooks.**
3. **Then one full intent → plan run** on a big item, such as the balancing AI, compared with a plan doc.

It estimates a few hours of agent time for setup, plus your app install and token steps.

One difference remains: I'd build spec amendment and risk tiers in the SDLC only if the trial shows the review is worth having.

## Position to discuss

- **How close we are:** claude-sdlc is a light factory with strong gates and AI review, but nothing dispatches work by itself. Dungeon crawler has the dispatcher and much thinner independent checking.
- **Dungeon crawler:** trial the AI review on its own, advisory, on 5 to 10 PRs. If it finds real problems, add the hooks, then try the full flow on one big item.
- **SDLC:** consider an optional dispatcher, risk-tiered merging and hidden acceptance tests, without adopting any of the six outside products.

## Questions for you

1. How closely do you read diffs before merging? That decides whether review or your time is the real constraint.
2. Would you let data, docs and test-only changes merge without your approval?
3. Shall I raise issues for the SDLC recommendations?

## Not checked

- None of the six products was run.
- Gas City's merge behaviour, and who clicks merge in Orchestrator.
- Dungeon crawler's repo: its method is dc-lead-4's own account.
