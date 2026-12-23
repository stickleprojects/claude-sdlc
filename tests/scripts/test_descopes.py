import re

import pytest

from conftest import REPO

from .helpers import DESCOPE, descope_thread, note, synced


def test_descopes_with_none_pass(descopes):
    other = descope_thread(first="**Important:** a plain bug.")
    result = descopes([other])
    assert result.returncode == 0 and result.stdout.strip() == "no descopes to approve"


def test_a_descope_waits_for_a_persons_reply(descopes):
    bot_reply = note(
        "stickle-claude", "Approved: Kieron, 2026-11-13", "2026-11-13T11:00:00Z", "Bot"
    )
    for thread in (descope_thread(), descope_thread(bot_reply)):
        result = descopes([thread])
        assert result.returncode == 1
        assert result.stdout.startswith("A descope waits for a person's decision: The export")
        assert "Reply Approved: <name>, <date>, or resolve once built" in result.stdout


def test_an_approved_reply_from_a_person_decides_it_and_names_them(descopes):
    approved = note(
        "kieron", "Fine for now.\n\nApproved: Kieron, 2026-11-13", "2026-11-13T11:00:00Z"
    )
    result = descopes([descope_thread(approved)])
    assert result.returncode == 0
    assert result.stdout.strip() == "descopes decided: approved by @kieron (2026-11-13)"


def test_a_descope_sent_back_waits_for_a_review_after_the_reply(descopes):
    back = note("po", "No, build the export.", "2026-11-13T11:00:00Z")
    waiting = descopes([descope_thread(back)], reviewed="2026-11-13T10:30:00Z")
    assert waiting.returncode == 1
    assert "@po sent a descope back (The export" in waiting.stdout
    assert "add the review label" in waiting.stdout
    built = descope_thread(back, resolved=True)
    reviewed = descopes([built], reviewed="2026-11-13T12:00:00Z")
    assert reviewed.returncode == 0 and "sent back by @po, re-reviewed" in reviewed.stdout
    assert descopes([descope_thread(back)], reviewed=None).returncode == 1  # no review at all


def test_a_thread_left_open_needs_the_approved_reply(descopes):
    """#275: a reply from the person's account (an agent's, say) and a re-review that still lists
    the thread isn't a decision. Built, resolved and re-reviewed is, and so is Approved."""
    said = note("kieron", "Ran the evals, 3/3 passed. Claude Code", "2026-11-13T11:00:00Z")
    later = "2026-11-13T12:00:00Z"
    result = descopes([descope_thread(said)], reviewed=later)
    assert result.returncode == 1
    assert result.stdout.startswith("A descope still needs approval: The export")
    long = descopes([descope_thread(said, first=DESCOPE + " " + "x" * 300)], reviewed=later)
    assert len(long.stdout.strip()) <= 140
    assert descopes([descope_thread(said, resolved=True)], reviewed=later).returncode == 0
    approved = note("kieron", "Approved: Kieron, 2026-11-13", "2026-11-13T13:00:00Z")
    result = descopes([descope_thread(said, approved)], reviewed=later)
    assert result.returncode == 0 and "approved by @kieron" in result.stdout
    status = ("failure", "A descope still needs approval: x")
    cleared = descopes([descope_thread(said, approved)], status=status, script="status")
    assert "state=success" in cleared.posted


def test_resolving_without_a_reply_or_before_a_review_doesnt_settle_it(descopes):
    assert descopes([descope_thread(resolved=True)]).returncode == 1
    said = note("kieron", "Built.", "2026-11-13T11:00:00Z")
    early = descopes([descope_thread(said, resolved=True)], reviewed="2026-11-13T10:30:00Z")
    assert early.returncode == 1


def test_every_descope_must_be_decided(descopes):
    approved = note("kieron", "Approved: Kieron, 2026-11-13", "2026-11-13T11:00:00Z")
    result = descopes([descope_thread(approved), descope_thread()])
    assert result.returncode == 1
    others = descope_thread(first=DESCOPE, by="someone")  # not the reviewer's thread
    assert descopes([descope_thread(approved), others]).returncode == 0


def test_descopes_fail_closed_when_unreadable(descopes):
    assert descopes([], readable=False).returncode == 3


def test_descope_reasons_fit_a_status(descopes):
    long = descope_thread(first=DESCOPE + " " + "x" * 300)
    assert len(descopes([long]).stdout.strip()) <= 140


@pytest.mark.parametrize(
    ("status", "threads", "posted"),
    [
        (("success", "The Claude review is posted"), [descope_thread()], "state=failure"),
        (("failure", "A descope waits for a person's decision: x"), [], "state=success"),
        (
            ("failure", "A descope waits for a person's decision: x"),
            [descope_thread()],
            "state=failure",
        ),
        (("success", "The Claude review is posted"), [], ""),  # nothing to change
        (("pending", "The Claude review is running"), [descope_thread()], ""),  # the review's
        (("pending", "Not reviewed: add the review label"), [], ""),  # not ours to clear
        (("failure", "The review ran but posted no summary"), [], ""),
    ],
)
def test_descopes_status_moves_only_between_posted_and_a_descope(descopes, status, threads, posted):
    result = descopes(threads, status=status, script="status")
    assert result.returncode == 0, result.stderr
    if posted:
        assert posted in result.posted and "context=claude-review" in result.posted
    else:
        assert result.posted == ""


def test_descopes_status_says_who_approved_when_it_clears(descopes):
    approved = note("kieron", "Approved: Kieron, 2026-11-13", "2026-11-13T11:00:00Z")
    status = ("failure", "A descope waits for a person's decision: x")
    result = descopes([descope_thread(approved)], status=status, script="status")
    assert "description=The Claude review is posted; descopes decided: approved by @kieron" in (
        result.posted
    )


def test_descopes_status_fails_when_it_cannot_check(descopes):
    result = descopes([], readable=False, script="status")
    assert result.returncode == 1 and result.posted == ""


def test_the_review_and_each_reply_check_the_descopes():
    review = (REPO / ".github/workflows/sdlc-claude-review.yml").read_text()
    done = review.split("name: Mark the review as done", 1)[1].split(
        "name: Mark the review as failed"
    )[0]
    assert done.index("review-findings.sh") < done.index('.sdlc/scripts/descopes-decided.sh "$PR"')
    workflow = (REPO / ".github/workflows/sdlc-descopes.yml").read_text()
    assert "pull_request_review:\n    types: [submitted, dismissed]" in workflow
    assert "pull_request_review_comment:\n    types: [created]" in workflow
    assert "github.event.comment.user.type == 'User'" in workflow
    assert '.sdlc/scripts/descopes-status.sh "$PR" "$HEAD_SHA"' in workflow
    assert "statuses: write" in workflow
    assert synced(".sdlc/scripts/descopes-decided.sh") and synced(
        ".sdlc/scripts/descopes-status.sh"
    )


def test_the_descopes_check_runs_mains_scripts_not_the_prs():
    """#310: it can set claude-review, so a PR's edited descopes-status.sh mustn't be what runs."""
    workflow = (REPO / ".github/workflows/sdlc-descopes.yml").read_text()
    steps = workflow.split("steps:", 1)[1]
    checkout = steps.split("- run:", 1)[0]
    assert "uses: actions/checkout@" in checkout
    assert "ref: ${{ github.event.repository.default_branch }}" in checkout
    assert "persist-credentials: false" in checkout
    assert steps.count("actions/checkout@") == 1, "no second checkout of the PR"


def test_the_review_rules_and_skill_use_the_lead_in_the_script_reads():
    """descopes-decided.sh finds a descope thread by its lead-in; both prompts must write it."""
    assert "Descope: needs approval" in (REPO / ".sdlc/scripts/descopes-decided.sh").read_text()
    for path in (".sdlc/REVIEW.md", ".sdlc/skills/review-findings/SKILL.md"):
        assert "Descope: needs approval" in (REPO / path).read_text(), path


def test_the_review_rules_write_the_checked_list_the_script_reads():
    """#365: the gate settles a person-resolved descope only from the summary's checked list."""
    assert "descopes-checked:" in (REPO / ".sdlc/scripts/descopes-decided.sh").read_text()
    assert "<!-- descopes-checked: <ids> -->" in (REPO / ".sdlc/REVIEW.md").read_text()


SESSION = (
    "**Important (product owner decides; engineer for plan amendments):** Session decisions: "
    "needs approval. Three descopes decided in the session (#218)."
)


def test_one_reply_approves_a_session_decisions_thread(descopes):
    approved = note("kieron", "Approved: Kieron, 18 Nov", "2026-11-18T07:00:00Z")
    result = descopes([descope_thread(approved, first=SESSION)])
    assert result.returncode == 0
    assert (
        result.stdout.strip()
        == "descopes decided: session decisions approved by @kieron (2026-11-18)"
    )


def test_a_session_decisions_thread_waits_for_a_person_not_the_app(descopes):
    app = note("stickle-claude", "Approved: Kieron, 18 Nov", "2026-11-18T07:00:00Z", "Bot")
    for thread in (descope_thread(first=SESSION), descope_thread(app, first=SESSION)):
        result = descopes([thread])
        assert result.returncode == 1
        assert result.stdout.startswith("A session decision waits for a person's decision: Three")


def test_a_session_decisions_thread_sent_back_waits_for_a_re_review(descopes):
    back = note("kieron", "No, build the export after all.", "2026-11-18T07:00:00Z")
    result = descopes([descope_thread(back, first=SESSION)], reviewed="2026-11-18T06:00:00Z")
    assert result.returncode == 1 and "sent a session decision back" in result.stdout


def test_an_older_plan_changes_thread_still_counts(descopes):
    old = (
        "**Important (engineer decides; product owner for spec clauses):** "
        "Plan changes: needs approval."
    )
    assert descopes([descope_thread(first=old)]).returncode == 1
    approved = note("kieron", "Approved: Kieron, 18 Nov", "2026-11-18T07:00:00Z")
    assert descopes([descope_thread(approved, first=old)]).returncode == 0


def test_the_session_decisions_lead_in_is_written_where_the_script_reads_it():
    assert (
        "Session decisions: needs approval"
        in (REPO / ".sdlc/scripts/descopes-decided.sh").read_text()
    )
    for path in (
        ".sdlc/REVIEW.md",
        ".sdlc/skills/build/SKILL.md",
        ".sdlc/skills/review-findings/SKILL.md",
    ):
        assert "Session decisions: needs approval" in (REPO / path).read_text(), path
    assert "## Descopes decided in session" in (REPO / ".sdlc/skills/build/SKILL.md").read_text()
    assert "## Descopes decided in session" in (REPO / ".sdlc/REVIEW.md").read_text()


def test_descopes_status_clears_a_session_decision_once_approved(descopes):
    approved = note("kieron", "Approved: Kieron, 18 Nov", "2026-11-18T07:00:00Z")
    status = ("failure", "A session decision waits for a person's decision: Three items")
    result = descopes([descope_thread(approved, first=SESSION)], status=status, script="status")
    assert "state=success" in result.posted
    assert "session decisions approved by @kieron" in result.posted


# --- a CI change needs a person's approval (ADR 0001, #293) -----------------------------------

CI_CHANGE = (
    "**CI change: needs approval.** This PR changes 1 file that set CI's rules:\n\n"
    "- `.github/workflows/sdlc-ci.yml`\n\nRead the change."
)


def ci_thread(*replies, resolved=False):
    return descope_thread(*replies, first=CI_CHANGE, by="github-actions", resolved=resolved)


@pytest.mark.parametrize(
    "files, named",
    [
        ([f".github/workflows/sdlc-{n}.yml" for n in "abcde"], "sdlc-a.yml, "),
        ([".github/workflows/" + "x" * 90 + ".yml"], "1 file(s)"),
        ([], "approval. Reply"),
    ],
)
def test_a_ci_status_fits_140_characters_and_ends_with_the_hint(descopes, files, named):
    lines = "".join(f"- `{f}`\n" for f in files)
    body = f"**CI change: needs approval.** This PR changes files:\n\n{lines}"
    out = descopes([descope_thread(first=body, by="github-actions")]).stdout.strip()
    assert len(out) <= 140
    assert named in out
    assert out.endswith(". Reply Approved: <name>, <date>")
    if len(files) > 1:
        assert re.search(r" \+\d more\.", out)


def test_a_ci_change_waits_for_a_persons_approved_reply(descopes):
    app = note("stickle-claude", "Approved: Kieron, 27 Nov", "2026-11-27T11:00:00Z", "Bot")
    for thread in (ci_thread(), ci_thread(app)):
        result = descopes([thread])
        assert result.returncode == 1
        assert result.stdout.startswith(CI_STATUS[1])
        assert result.stdout.strip().endswith("Reply Approved: <name>, <date>")
        assert len(result.stdout.strip()) <= 140
    approved = note("kieron", "Read it.\n\nApproved: Kieron, 27 Nov", "2026-11-27T11:00:00Z")
    result = descopes([ci_thread(approved)])
    assert result.returncode == 0
    assert result.stdout.strip() == "descopes decided: CI change approved by @kieron (2026-11-27)"


def test_a_ci_change_isnt_settled_by_a_reply_resolve_and_re_review(descopes):
    """A descope can be sent back and built; a CI change has nothing to build, so only Approved."""
    said = note("kieron", "Looks fine.", "2026-11-27T11:00:00Z")
    result = descopes([ci_thread(said, resolved=True)], reviewed="2026-11-27T12:00:00Z")
    assert result.returncode == 1 and "A CI change needs a person's approval" in result.stdout


def test_only_the_review_job_posts_a_ci_change_thread(descopes):
    """The job posts it as github-actions; one from claude[bot] or anyone else isn't read."""
    for by in ("claude", "someone"):
        other = descope_thread(first=CI_CHANGE, by=by)
        assert descopes([other]).stdout.strip() == "no descopes to approve", by
    approved = note("kieron", "Approved: Kieron, 27 Nov", "2026-11-27T11:00:00Z")
    assert descopes([descope_thread(approved), ci_thread()]).returncode == 1


def test_a_descope_from_either_reviewer_login_is_read(descopes):
    """ADR 0001: the review posts as github-actions now; claude[bot] posted the earlier ones."""
    for by in ("github-actions", "claude"):
        result = descopes([descope_thread(by=by)])
        assert result.returncode == 1, by
        assert result.stdout.startswith("A descope waits for a person's decision"), result.stdout


def test_descopes_status_clears_a_ci_change_once_approved(descopes):
    status = ("failure", "A CI change needs a person's approval: .github/workflows/sdlc-ci.yml")
    waiting = descopes([ci_thread()], status=status, script="status")
    assert "state=failure" in waiting.posted
    approved = note("kieron", "Approved: Kieron, 27 Nov", "2026-11-27T11:00:00Z")
    cleared = descopes([ci_thread(approved)], status=status, script="status")
    assert "state=success" in cleared.posted and "CI change approved by @kieron" in cleared.posted


# --- an approving review plus a reply settles a CI change (#318) -------------------------------

POSTED = "2026-11-13T10:00:00Z"  # when descope_thread's first comment, the CI thread, was posted


def review(who="po", state="APPROVED", commit="abc1234", at="2026-11-13T12:00:00Z", kind="User"):
    return {
        "user": {"login": who, "type": kind},
        "state": state,
        "commit_id": commit,
        "submitted_at": at,
    }


READ_IT = note("po", "Read the workflow change.", "2026-11-13T11:00:00Z")


def test_a_reply_and_an_approving_review_of_the_head_settle_a_ci_change(descopes):
    result = descopes([ci_thread(READ_IT)], reviews=[review()])
    assert result.returncode == 0, result.stdout + result.stderr
    assert (
        result.stdout.strip() == "descopes decided: CI change approved by @po (2026-11-13)'s review"
    )


LATER = "2026-11-13T13:00:00Z"  # after the approving review()
OTHER = note("other", "ok", "2026-11-13T11:00:00Z")
AUTHOR = note("author", "ok", "2026-11-13T11:00:00Z")


@pytest.mark.parametrize(
    ("replies", "reviews"),
    [
        ((), [review()]),  # approved the PR but never replied in the thread
        ((READ_IT,), []),  # replied, no review
        ((READ_IT,), [review(state="COMMENTED")]),  # a comment isn't an approval
        ((READ_IT,), [review(commit="old0000")]),  # approved an earlier head
        ((READ_IT,), [review(at="2026-11-13T09:00:00Z")]),  # before the thread was posted
        ((READ_IT,), [review(), review(state="CHANGES_REQUESTED", at=LATER)]),
        ((READ_IT,), [review(), review(state="DISMISSED", at=LATER)]),
        ((OTHER,), [review()]),  # the reply and the review are from different people
        ((AUTHOR,), [review(who="author")]),  # the PR's author
        ((READ_IT,), [review(kind="Bot")]),  # an App's approval
    ],
    ids=[
        "no reply", "no review", "comment only", "older head", "before the thread",
        "changes requested later", "dismissed", "another person replied", "the author", "a bot",
    ],
)  # fmt: skip
def test_a_ci_change_needs_both_from_one_person_on_the_head(descopes, replies, reviews):
    result = descopes([ci_thread(*replies)], reviews=reviews)
    assert result.returncode == 1, result.stdout
    assert result.stdout.startswith("A CI change needs a person's approval")


def test_unreadable_reviews_fail_closed(descopes):
    result = descopes([ci_thread(READ_IT)], reviews_readable=False)
    assert result.returncode == 3 and "can't read PR #7's reviews" in result.stderr


def test_reviews_are_read_only_for_an_unapproved_ci_change(descopes, tmp_path):
    approved = note("kieron", "Approved: Kieron, 27 Nov", "2026-11-27T11:00:00Z")
    assert descopes([ci_thread(approved), descope_thread(approved)]).returncode == 0
    assert "pulls/7" not in (tmp_path / "calls").read_text()


@pytest.mark.parametrize(
    "marker",
    [
        "CI change: needs approval",
        "Descope: needs approval",
        "Session decisions: needs approval",
        "Plan changes: needs approval",
    ],
)
def test_a_finding_that_quotes_a_marker_is_not_that_thread(descopes, marker):
    # #334: a finding about these scripts quotes their markers; only the thread's start counts.
    quoted = f"**Important (engineer decides):** The check posts no new `{marker}` thread here."
    for by in ("github-actions", "claude"):
        result = descopes([descope_thread(first=quoted, by=by)])
        assert result.returncode == 0, (by, result.stdout)
        assert result.stdout.strip() == "no descopes to approve"


# --- a person's resolve settles a descope after a re-review (#365) ---------------------------

PERSON = ("kieron", "User")


def test_a_descope_a_person_resolved_is_settled_once_a_review_ran_after_its_last_comment(descopes):
    # #391: the agent replied that it tried it for real, and Kieron resolved the thread.
    agent = note("claude-sdlc-claude", "Tried for real: it works.", "2026-11-13T11:00:00Z", "Bot")
    thread = descope_thread(agent, resolved_by=PERSON)
    result = descopes([thread], reviewed="2026-11-13T12:00:00Z", checked="55, 101")
    assert result.returncode == 0, result.stdout
    assert result.stdout.strip() == "descopes decided: resolved by @kieron, re-reviewed"


def test_a_later_review_that_doesnt_list_a_resolved_descope_doesnt_settle_it(descopes):
    # The PR #392 review: GitHub gives no resolve time, so a review after the last comment may
    # still have run before the resolve. Only the review's own list shows it saw the resolve.
    thread = descope_thread(resolved_by=PERSON)
    for checked in ("", "55", "1010"):
        result = descopes([thread], reviewed="2026-11-13T12:00:00Z", checked=checked)
        assert result.returncode == 1, checked
        assert result.stdout.startswith("@kieron resolved a descope"), checked


def test_a_descope_a_person_resolved_before_any_re_review_waits_for_one(descopes):
    agent = note("claude-sdlc-claude", "Built.", "2026-11-13T11:00:00Z", "Bot")
    thread = descope_thread(agent, resolved_by=PERSON)
    result = descopes([thread], reviewed="2026-11-13T10:30:00Z", checked="101")
    assert result.returncode == 1
    assert result.stdout.startswith("@kieron resolved a descope (The export")
    assert "add the review label" in result.stdout
    assert descopes([descope_thread(resolved_by=PERSON)], reviewed=None).returncode == 1


def test_a_descope_the_agents_app_resolved_is_not_settled(descopes):
    later = "2026-11-13T12:00:00Z"
    for by in (("claude-sdlc-claude", "Bot"), None):
        thread = descope_thread(resolved=True, resolved_by=by)
        result = descopes([thread], reviewed=later)
        assert result.returncode == 1, by
        assert result.stdout.startswith("A descope waits for a person's decision")


def test_a_persons_resolve_doesnt_settle_session_decisions(descopes):
    first = "**Important:** Session decisions: needs approval. Two amendments."
    thread = descope_thread(first=first, resolved_by=PERSON)
    result = descopes([thread], reviewed="2026-11-13T12:00:00Z")
    assert result.returncode == 1
    assert "or send it back" in result.stdout


# --- a CI change a person resolved without approving says what's missing (#406) ----------------

CI_STATUS = ("failure", "A CI change needs a person's approval: .github/workflows/sdlc-ci.yml")


def resolved_ci_thread(*replies, by=PERSON):
    return descope_thread(*replies, first=CI_CHANGE, by="github-actions", resolved_by=by)


def test_a_resolved_ci_change_with_no_approval_says_so_in_a_status_sized_line(descopes):
    result = descopes([resolved_ci_thread()])
    assert result.returncode == 1
    assert result.stdout.strip() == (
        "@kieron resolved the CI-change thread but hasn't approved it: "
        "reply in it, then approve the PR"
    )
    assert len(result.stdout.strip()) <= 140
    longest = ("x" * 39, "User")  # GitHub's longest login
    assert len(descopes([resolved_ci_thread(by=longest)]).stdout.strip()) <= 140
    assert "replies" not in result.posted  # decided.sh alone never posts


def test_a_ci_change_the_app_resolved_keeps_the_generic_message(descopes):
    result = descopes([resolved_ci_thread(by=("claude-sdlc-claude", "Bot"))])
    assert result.returncode == 1
    assert result.stdout.startswith("A CI change needs a person's approval")


def test_the_status_check_replies_once_in_a_resolved_ci_change_thread(descopes):
    result = descopes([resolved_ci_thread()], status=CI_STATUS, script="status")
    assert "state=failure" in result.posted and "resolved the CI-change thread" in result.posted
    assert result.posted.count("comments/101/replies") == 1
    assert result.posted.count("<!-- ci-change-resolved -->") == 1
    assert "@kieron resolving this thread doesn't approve the CI change" in result.posted
    assert (
        "Approved:" not in result.posted.split("comments/101/replies")[1]
    )  # never the token (#356)


def test_the_reply_isnt_posted_twice(descopes):
    done = note(
        "github-actions",
        "@kieron resolving…\n\n<!-- ci-change-resolved -->",
        "2026-11-13T11:00:00Z",
        "Bot",
    )
    status = (
        "failure",
        "@kieron resolved the CI-change thread but hasn't approved it: reply in it",
    )
    result = descopes([resolved_ci_thread(done)], status=status, script="status")
    assert "state=failure" in result.posted  # still red, the status is ours
    assert "comments/101/replies" not in result.posted


def test_a_resolved_ci_change_is_settled_by_a_reply_and_an_approving_review(descopes):
    result = descopes([resolved_ci_thread(READ_IT)], reviews=[review()])
    assert result.returncode == 0, result.stdout
    assert "CI change approved by @po" in result.stdout
    status = (
        "failure",
        "@kieron resolved the CI-change thread but hasn't approved it: reply in it",
    )
    cleared = descopes(
        [resolved_ci_thread(READ_IT)], reviews=[review()], status=status, script="status"
    )
    assert "state=success" in cleared.posted and "comments/101/replies" not in cleared.posted


def test_a_resolved_ci_change_is_settled_by_an_approved_reply(descopes):
    approved = note("kieron", "Read it.\n\nApproved: Kieron, 18 Dec", "2026-11-13T11:00:00Z")
    result = descopes([resolved_ci_thread(approved)])
    assert result.returncode == 0
    assert "CI change approved by @kieron" in result.stdout


# --- a chore over its cap needs a person's approval (#411) --------------------------------------

CHORE_CAP = (
    "**Chore over cap: needs approval.** This chore changes 51 line(s), over its limit.\n\n"
    "Read the diff."
)


def chore_thread(*replies, by="github-actions", resolved=False, resolved_by=None):
    return descope_thread(
        *replies, first=CHORE_CAP, by=by, resolved=resolved, resolved_by=resolved_by
    )


def test_an_over_cap_chore_holds_the_merge_until_a_person_approves(descopes):
    result = descopes([chore_thread()])
    assert result.returncode == 1
    assert result.stdout.strip() == (
        "A chore is over its cap: start with /sdlc-intent for a change, or reply "
        "Approved: <name>, <date>"
    )
    assert len(result.stdout.strip()) <= 140


def test_a_person_approves_an_over_cap_chore(descopes):
    approved = note(
        "kieron", "Fine, it's one rename.\n\nApproved: Kieron, 2026-12-19", "2026-11-13T11:00:00Z"
    )
    result = descopes([chore_thread(approved)])
    assert result.returncode == 0, result.stdout
    assert result.stdout.strip() == "descopes decided: chore cap approved by @kieron (2026-11-13)"


def test_resolving_or_a_plain_reply_doesnt_approve_an_over_cap_chore(descopes):
    said = note("kieron", "Looks small to me.", "2026-11-13T11:00:00Z")
    assert descopes([chore_thread(said)], reviewed="2026-11-13T12:00:00Z").returncode == 1
    resolved = descopes(
        [chore_thread(resolved=True, resolved_by=PERSON)], reviewed="2026-11-13T12:00:00Z"
    )
    assert resolved.returncode == 1
    assert resolved.stdout.strip() == (
        "@kieron resolved the chore-cap thread but hasn't approved it: "
        "reply in it, then approve the PR"
    )
    assert "replies" not in resolved.posted, "the CI-change note isn't posted for a chore"


def test_an_agent_cant_approve_an_over_cap_chore_by_posting_the_thread_itself(descopes):
    """Only the job's login starts the thread: the reviewer's copy (or a person's) is no gate."""
    approved = note("kieron", "Approved: Kieron, 2026-12-19", "2026-11-13T11:00:00Z")
    assert (
        descopes([chore_thread(approved, by="claude")]).stdout.strip() == "no descopes to approve"
    )


def test_a_person_s_reply_and_approving_review_settles_an_over_cap_chore(descopes):
    result = descopes([chore_thread(READ_IT)], reviews=[review()])
    assert result.returncode == 0, result.stdout
    assert "chore cap approved by @po" in result.stdout


def test_the_status_check_owns_an_over_cap_chore_status(descopes):
    status = ("failure", "A chore is over its cap: start with /sdlc-intent for a change, or reply")
    approved = note("kieron", "Approved: Kieron, 2026-12-19", "2026-11-13T11:00:00Z")
    cleared = descopes([chore_thread(approved)], status=status, script="status")
    assert "state=success" in cleared.posted
