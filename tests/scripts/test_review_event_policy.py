"""review-event-policy.sh: a public repo needs an Actions event policy for the review (#352)."""

import json

import pytest

from conftest import REPO, run

SCRIPT = REPO / ".sdlc/scripts/review-event-policy.sh"
WORKFLOW = ".github/workflows/sdlc-claude-review.yml"

# Answers from files in $FAKE_GH_DIR: repo (whether it's private), policies (the list), policy-<id>.
# A missing file is a failed call, as gh fails without admin. A POST records its body.
FAKE_GH = r"""#!/usr/bin/env bash
d="$FAKE_GH_DIR"
case "$*" in
  "api -X POST repos/o/r/actions/policies --input - "*)
    cat > "$d/posted"; echo '"created policy 7: posted"' ;;
  "api repos/o/r --jq .private") cat "$d/repo" 2>/dev/null || exit 1 ;;
  "api repos/o/r/actions/policies") cat "$d/policies" 2>/dev/null || exit 1 ;;
  "api repos/o/r/actions/policies/"*) cat "$d/policy-${2##*/}" 2>/dev/null || exit 1 ;;
  *) exit 1 ;;
esac
"""


def policy(id, include=(WORKFLOW,), exclude=(), events=("pull_request_target",), **over):
    rules = [{"type": "restrict_action_events", "parameters": {"allowed_events": list(events)}}]
    p = {
        "id": id,
        "enforcement": "active",
        "conditions": {"workflow_path": {"include": list(include), "exclude": list(exclude)}},
        "rules": rules,
    }
    return {**p, **over}


@pytest.fixture
def gh(tmp_path):
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    (bin_ / "gh").write_text(FAKE_GH)
    (bin_ / "gh").chmod(0o755)
    data = tmp_path / "gh"
    data.mkdir()

    def setup(private=False, policies=()):
        if private is not None:
            (data / "repo").write_text(json.dumps(private))
        if policies is not None:
            (data / "policies").write_text(
                json.dumps({"policies": [{"id": p["id"]} for p in policies]})
            )
            for p in policies:
                (data / f"policy-{p['id']}").write_text(json.dumps(p))
        return data

    setup.env = {"PATH": f"{bin_}:/usr/bin:/bin", "FAKE_GH_DIR": str(data)}
    setup.data = data
    return setup


def check(gh):
    return run(["bash", str(SCRIPT), "check", "o/r"], env=gh.env)


def test_a_private_repo_needs_no_policy(gh):
    gh(private=True, policies=None)
    result = check(gh)
    assert result.returncode == 0, result.stdout
    assert "private" in result.stdout


def test_a_public_repo_without_a_policy_is_blocked(gh):
    gh()
    result = check(gh)
    assert result.returncode == 1
    assert "never starts" in result.stdout


def test_the_scoped_policy_lets_the_review_through(gh):
    gh(policies=[policy(1)])
    assert check(gh).returncode == 0


@pytest.mark.parametrize(
    "p, rc",
    [
        (policy(1, include=["~ALL"]), 0),  # every workflow, the event allowed
        (policy(1, include=[".github/workflows/sdlc-*.yml"]), 0),  # a glob that covers it
        (policy(1, include=[".github/workflows/**"]), 0),
        (policy(1, include=["~ALL"], exclude=[WORKFLOW]), 1),  # excluded: doesn't apply
        (policy(1, include=[".github/workflows/sdlc-ci.yml"]), 1),  # another workflow's
        (policy(1, enforcement="evaluate"), 1),  # evaluate enforces nothing
        (policy(1, include=["~ALL"], events=["push", "pull_request"]), 1),  # blocks the event
    ],
)
def test_which_policies_count(gh, p, rc):
    gh(policies=[p])
    assert check(gh).returncode == rc


def test_one_covering_policy_that_leaves_the_event_out_blocks_it(gh):
    # Each event rule over the workflow is an allowlist: one without the event blocks it.
    gh(policies=[policy(1), policy(2, include=["~ALL"], events=["push"])])
    result = check(gh)
    assert result.returncode == 1
    assert "doesn't allow pull_request_target" in result.stdout


def test_other_kinds_of_rule_dont_count(gh):
    lockfile = {
        "id": 3,
        "enforcement": "active",
        "conditions": {"workflow_path": {"include": ["~ALL"], "exclude": []}},
        "rules": [{"type": "require_lockfile"}],
    }
    gh(policies=[lockfile])
    assert check(gh).returncode == 1
    gh(policies=[lockfile, policy(1)])
    assert check(gh).returncode == 0


@pytest.mark.parametrize("missing", ["repo", "policies", "policy-1"])
def test_what_it_cant_read_is_not_checked(gh, missing):
    # Fail safe: unreadable (no admin) is "can't tell", never "blocked" or "fine".
    data = gh(policies=[policy(1)])
    (data / missing).unlink()
    assert check(gh).returncode == 2


def test_create_posts_the_narrowest_policy(gh):
    gh()
    result = run(["bash", str(SCRIPT), "create", "o/r"], env=gh.env)
    assert result.returncode == 0, result.stderr
    posted = json.loads((gh.data / "posted").read_text())
    assert posted["enforcement"] == "active"
    assert posted["conditions"]["workflow_path"] == {"include": [WORKFLOW], "exclude": []}
    assert posted["rules"] == [
        {
            "type": "restrict_action_events",
            "parameters": {"allowed_events": ["pull_request_target"]},
        }
    ]
    # What it creates is what check accepts.
    gh(policies=[{**posted, "id": 1}])
    assert check(gh).returncode == 0


def test_the_review_workflow_uses_only_the_event_the_policy_allows():
    # The policy allows one event for the review's workflow; a second trigger would be blocked.
    workflow = (REPO / WORKFLOW).read_text()
    on = workflow.split("\non:\n", 1)[1].split("\n\n", 1)[0]
    triggers = [
        line.strip().rstrip(":")
        for line in on.splitlines()
        if line.startswith("  ") and not line.startswith("    ")
    ]
    assert triggers == ["pull_request_target"]


def test_usage_errors():
    assert run(["bash", str(SCRIPT)]).returncode == 2
    assert run(["bash", str(SCRIPT), "check"]).returncode == 2
