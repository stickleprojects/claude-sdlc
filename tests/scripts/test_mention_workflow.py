"""The @claude mention workflow on a fork's PR (#306): it runs nothing of the fork's.

A review comment on a fork's PR is skipped before any step, since its checkout would be the
fork's merge commit. A conversation comment's event doesn't say where the branch is, so the job
checks out main and the action skips a fork's PR itself (allow_fork_prs)."""

import pytest

from conftest import REPO
from test_check_after_review import load

from .helpers import gh_expr

WORKFLOW = REPO / ".github/workflows/sdlc-claude-mention.yml"


def respond_job():
    return load(WORKFLOW)["jobs"]["respond"]


def comment(user_type="User", association="COLLABORATOR", body="@claude fix this"):
    return {"user": {"type": user_type}, "author_association": association, "body": body}


def runs(event_name, payload):
    ctx = {"github": {"event_name": event_name, "repository": "o/r", "event": payload}}
    return bool(gh_expr(" ".join(respond_job()["if"].split()), ctx))


def pr(head_repo):
    return {"number": 7, "head": {"repo": {"full_name": head_repo}}}


@pytest.mark.parametrize(
    ("event_name", "payload", "expected"),
    [
        # A conversation comment, on an issue or a PR: the event has no pull_request.
        ("issue_comment", {"comment": comment(), "issue": {"number": 7}}, True),
        (
            "issue_comment",
            {"comment": comment(), "issue": {"number": 7, "pull_request": {"url": "u"}}},
            True,
        ),
        # A review comment: runs on this repo's PR, never on a fork's.
        ("pull_request_review_comment", {"comment": comment(), "pull_request": pr("o/r")}, True),
        (
            "pull_request_review_comment",
            {"comment": comment(), "pull_request": pr("fork/r")},
            False,
        ),
        (
            "pull_request_review_comment",
            {"comment": comment(association="OWNER"), "pull_request": pr("fork/r")},
            False,
        ),
        # The guards that were there before still hold.
        ("issue_comment", {"comment": comment(user_type="Bot"), "issue": {"number": 7}}, False),
        (
            "issue_comment",
            {"comment": comment(association="CONTRIBUTOR"), "issue": {"number": 7}},
            False,
        ),
        ("issue_comment", {"comment": comment(body="thanks"), "issue": {"number": 7}}, False),
        ("issue_comment", {"comment": comment(body="@Claude look"), "issue": {"number": 7}}, True),
    ],
    ids=[
        "issue comment",
        "PR conversation comment",
        "review comment, same repo",
        "review comment, fork",
        "review comment by the owner, fork",
        "bot",
        "not a collaborator",
        "no mention",
        "mention in another case",
    ],
)
def test_which_comments_start_the_mention_job(event_name, payload, expected):
    assert runs(event_name, payload) is expected


def test_the_action_refuses_a_forks_pr_itself():
    """A conversation comment on a fork's PR reaches the action, which must skip it before it
    checks out the fork's code with this job's secrets. The default is false; the workflow says so
    explicitly, so turning it on is a visible CI change."""
    steps = respond_job()["steps"]
    action = [
        s for s in steps if str(s.get("uses", "")).startswith("anthropics/claude-code-action")
    ]
    assert len(action) == 1
    assert str(action[0]["with"]["allow_fork_prs"]) == "false"


def test_the_job_checks_out_nothing_but_the_events_own_ref():
    """Only one checkout, with no ref: main for a conversation comment, and for a review comment
    the PR's merge commit, which the job condition limits to this repo's PRs."""
    checkouts = [
        s for s in respond_job()["steps"] if str(s.get("uses", "")).startswith("actions/checkout")
    ]
    assert len(checkouts) == 1
    assert "ref" not in (checkouts[0].get("with") or {})
