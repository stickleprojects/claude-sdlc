# Public repos: the review's event policy

On a **public** repo, GitHub blocks workflows triggered by `pull_request_target` unless an Actions event policy allows them (enforced from 2 Dec 2026, [GitHub's docs](https://docs.github.com/en/actions/reference/security/securely-using-pull_request_target)). The Claude review is such a workflow, so without the policy it never starts. Private and internal repos aren't affected.

## How it fails

- The review's run ends in `startup_failure` with no jobs and no log. The cause shows only as an annotation on the run page in a browser: the API and `gh run view` say only "a workflow file issue".
- `claude-review` never gets a status, so a PR that requires it can't merge.
- Nothing appears on the PR.

## The fix

`.sdlc/scripts/bootstrap-github.sh` (step 10) adds the policy when the repo is public and has none, and `--dry-run` prints what it would add. `make sync-sdlc` reports a public repo without it as an `ERROR`. Both use `.sdlc/scripts/review-event-policy.sh`, which can also be run on its own:

```
.sdlc/scripts/review-event-policy.sh check  <owner/repo>   # does the review's event get through?
.sdlc/scripts/review-event-policy.sh create <owner/repo>   # add the policy (needs admin)
.sdlc/scripts/review-event-policy.sh body                  # print it
```

The policy is the narrowest that works:

- **Scope:** the workflow path `.github/workflows/sdlc-claude-review.yml` only.
- **Rule:** *Restrict events*, allowing only `pull_request_target`, the one event that workflow uses.

An event rule is an allowlist for the workflows it covers, so a policy over every workflow would have to list every event the framework uses (`push`, `pull_request`, `pull_request_review`, `pull_request_review_comment`, `issue_comment`, `workflow_run`, `workflow_dispatch` as well), and a new one would break the first workflow that used it. To add it by hand instead, use **Settings → Actions → Policies** with that scope and rule.

## Why letting this event through is safe here

`pull_request_target` runs with the repo's secrets and a token that can write, so GitHub blocks it by default. The review was built for it ([ADR 0001](https://github.com/stickleprojects/claude-sdlc/blob/main/docs/adr/0001-review-runs-from-main.md)):

- it runs main's copy of the workflow, so a PR can't change how its own review runs;
- the job's `if` refuses a fork's PR before any step runs;
- it reads the PR's files but never runs them: no `make`, script or action from the PR's checkout.

The policy lets only that workflow use the event. Another workflow that adds `pull_request_target` is still blocked until someone widens the policy.

## Checks

- The sync and the check need a login that can read the repo's Actions policies (an admin's). Without one, the sync lists it under "not checked (needs admin)".
- A policy set on the organization also covers the repo. The check reads the repo's list of policies, and whether that list includes the organization's isn't confirmed, so it may report one missing that the organization supplies. Then look at the run page of the next review.
