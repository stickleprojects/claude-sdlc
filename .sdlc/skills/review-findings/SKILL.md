<!-- The frontmatter for this skill is in .claude/skills/sdlc-review-findings/SKILL.md, which Claude Code reads. Projects change this
file with an override in .sdlc-local/ (see .sdlc/docs/overrides.md), never by editing it. -->

# Work through the review findings on a PR

The person talks to you in the terminal; they don't need to use GitHub for feedback. You walk them through the findings, make the changes, push, and answer every thread on GitHub.

For an `intent:`, `bug:` or `spec:` PR, use the `sdlc-po-review` skill instead (`/sdlc-pr` picks it). It follows the shared rules below.

## 1. Load the PR

```
gh api repos/{owner}/{repo}/pulls/<N>                    # title, head branch
gh api repos/{owner}/{repo}/pulls/<N>/comments           # inline findings and replies
gh api repos/{owner}/{repo}/issues/<N>/comments          # the review summary and any @claude comments
gh api repos/{owner}/{repo}/pulls/<N>/files
```

Check out the PR's head branch and pull it.

## 2. Go through each open finding, one at a time

Take descope findings first (`.sdlc/skills/scope.md`), then the rest by severity. Before the first finding, show the engineer the PR's descopes, the plan's Descopes and Risks, and its human checks, quoted, so they see what needs a decision before the details. <!-- rule: findings.descopes-first -->

Skip a finding that is already resolved: one with a reply saying how it was handled, or one the latest summary marks resolved. Skip one the bot owns (see [One actor per finding](#one-actor-per-finding)).

For each remaining finding:

1. **Quote** the code or text it refers to, and the finding.
2. **Explain** what would go wrong, and when.
3. **Recommend** a fix.
4. **Ask** for a decision with AskUserQuestion: fix as recommended, fix another way, or dismiss with a reason.

Collect every decision first. Then make the changes. <!-- rule: findings.decide-then-change -->

## 3. Apply, push and reply

1. Make the changes. For a clause or design finding, fix the whole requirement it names and the plan text that depends on it, not only the clause or line quoted (#172). Run `make local-check`; it must exit 0. <!-- rule: findings.fix-whole-requirement -->
2. Follow [Before you push](#before-you-push), then commit the files you changed by explicit path and push.
3. Reply on every thread you handled, then resolve it ([Reply and resolve](#reply-and-resolve)).
4. Tell the person what changed, which threads are resolved, any you couldn't resolve, and that a fresh review is on its way.

---

# Shared rules for review threads

## One actor per finding

Follow the `sdlc-agent-identity` skill's rules 3 and 4 (`.sdlc/skills/agent-identity/SKILL.md`): leave a finding the bot owns, and tell the person which ones you skipped; before every push, fetch and merge in anything someone else pushed.

## Before you push

Fetch and merge first (*One actor per finding*). Then, so the next review doesn't find what this push left stale (spellbound3d#183, #173):

1. **Nothing out of date.** Run `make next REF=origin/main` and act on anything it reports for this change: a build.md, plan or spec the push makes stale is fixed in the same push.
2. **Every changed requirement traced.** For each requirement or criterion the push adds or rewords, run `make clauses CHANGE=<slug>` (its `unreadable_criteria` must be empty) and check that each of its clauses traces to a criterion, to the design text that depends on it (the plan's Approach and Steps) and to a test. Fix the whole requirement, not only the clause a finding named. <!-- rule: findings.requirements-traced -->
3. **The PR body still true.** Reread the PR body (`gh api repos/{owner}/{repo}/pulls/<N> --jq .body`) and update any statement the push makes false, such as "the spec wasn't amended" or a test count (`gh api -X PATCH repos/{owner}/{repo}/pulls/<N> -F body=@<file>`). <!-- rule: findings.pr-body-true -->

Commit and post as the `sdlc-agent-identity` skill says (explicit paths, commit trailers, no @-mentions).

## Reply and resolve

A thread is closed with a reply that says what was decided or changed. Never resolve one silently. <!-- rule: findings.reply-then-resolve -->

1. **Reply** on the thread, signed as the `sdlc-agent-identity` skill says. Under the agent's own identity (`SDLC_AGENT_IDENTITY` set), end with `— Claude`. Otherwise the reply appears under the person's GitHub account, so end it with `(posted from Claude Code)`:

   ```
   gh api repos/{owner}/{repo}/pulls/<N>/comments/<comment-id>/replies \
     -f body="Fixed in <sha>: <what changed>. — Claude"
   ```

   For a dismissed finding, say why it was kept as it is.

   **A `Descope: needs approval` or `Session decisions: needs approval` thread** is decided only by a person's reply (#132), or for a descope a person's resolve that a later review checks (#365); one reply in a Session decisions thread decides everything it lists (#218): the `claude-review` status stays failed until one is there, and a reply from a bot or the agent's App doesn't count. <!-- rule: findings.descope-person-decides -->
   - **Approved:** the reply says `Approved: <name>, <date>`, with the name of the person who approved it, in their words. Only the person posts it, on the thread themselves, under either identity: ask them to, and leave the thread unresolved. Never write that token in a thread reply, not even as an example, since the check reads it anywhere in a reply and under the person's account yours would count (#356, the production-gate hook blocks it). Write "approve it in this thread" instead.
   - **Sent back:** reply with what will be built, and resolve the thread only once it is. The next review checks the work (add the `review` label), and the status clears when that review has run. A thread left open, such as one you only answered, still needs the person's `Approved:` (#275).
2. **Resolve** the thread with the GraphQL `resolveReviewThread` mutation. First find the thread id for the comment:

   ```
   gh api graphql -F owner={owner} -F repo={repo} -F n=<N> -f query='
     query($owner:String!, $repo:String!, $n:Int!) {
       repository(owner:$owner, name:$repo) { pullRequest(number:$n) {
         reviewThreads(first:100) { nodes { id isResolved comments(first:1) { nodes { databaseId } } } }
       } } }'
   gh api graphql -f id=<thread-id> -f query='
     mutation($id:ID!) { resolveReviewThread(input:{threadId:$id}) { thread { isResolved } } }'
   ```

   **If GraphQL fails**, for example with the Projects (classic) deprecation error some orgs get, leave the thread unresolved. Tell the person which threads to resolve by hand on GitHub; your reply is already on each one. <!-- rule: findings.graphql-fallback -->
3. **Ask for a fresh review** of the push with `.sdlc/scripts/request-review.sh <N>`, never by adding the `review` label yourself. In a repo with auto-merge on, the push has already started a review, and adding the label would cancel it (#105). The script waits for GitHub to show the push, then adds the label only when the push didn't start a review. If nothing was pushed since the last review (only replies or resolved threads), add `--again` (#287). Pass on the line it prints, both to the person and in your reply on the PR, so whoever reads the PR's checks knows which review run to expect. <!-- rule: findings.request-review -->
