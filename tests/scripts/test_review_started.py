"""review-started.sh: say on the PR when GitHub blocked the Claude review (#352)."""

import json

import pytest

from conftest import REPO, run

SCRIPT = REPO / ".sdlc/scripts/review-started.sh"
WORKFLOW = REPO / ".github/workflows/sdlc-review-started.yml"
HEAD = "a" * 40
STARTED = "2026-12-05T10:00:00Z"  # this run's start

# Serves $FAKE_GH_DIR/<endpoint with / and ? as _> as JSON, applying --jq as gh does; a missing
# file is a failed call. A POST to statuses is recorded. Each runs call reads the next of
# runs-1, runs-2, ... when they exist, so a run can appear after a few looks.
FAKE_GH = r"""#!/usr/bin/env bash
d="$FAKE_GH_DIR"; echo "$*" >> "$d/calls"
args=("$@"); endpoint="" jqx="" method=GET
for ((i = 1; i < ${#args[@]}; i++)); do
  case "${args[i]}" in
    --jq) jqx="${args[i+1]}"; ((i++)) ;;
    -X) method="${args[i+1]}"; ((i++)) ;;
    -f|--silent) [[ "${args[i]}" == -f ]] && ((i++)) ;;
    *) [[ -z "$endpoint" ]] && endpoint="${args[i]}" ;;
  esac
done
if [[ "$endpoint" == */statuses/* && "$*" == *"-f state="* ]]; then
  echo "$*" >> "$d/posted"; exit 0
fi
key="${endpoint//\//_}"; key="${key%%\?*}"
if [[ "$key" == *_runs && -f "$d/runs-1" ]]; then
  n=$(( $(cat "$d/n" 2>/dev/null || echo 0) + 1 )); echo "$n" > "$d/n"
  f="$d/runs-$n"; [[ -f "$f" ]] || f="$(ls "$d"/runs-* | sort -V | tail -1)"
else f="$d/$key"; fi
[[ -f "$f" ]] || exit 1
if [[ -n "$jqx" ]]; then jq -r "$jqx" "$f"; else cat "$f"; fi
"""


def review_run(conclusion="success", created="2026-12-05T10:00:05Z", id=5):
    return {
        "id": id,
        "status": "completed",
        "conclusion": conclusion,
        "created_at": created,
        "html_url": f"https://github.com/o/r/actions/runs/{id}",
    }


@pytest.fixture
def gh(tmp_path):
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    (bin_ / "gh").write_text(FAKE_GH)
    (bin_ / "gh").chmod(0o755)
    data = tmp_path / "gh"
    data.mkdir()
    (data / "repos_o_r_actions_runs_99").write_text(json.dumps({"created_at": STARTED}))

    def setup(*looks, statuses=()):
        """Each look is the list of the review's runs that call sees."""
        for n, runs in enumerate(looks, 1):
            (data / f"runs-{n}").write_text(json.dumps({"workflow_runs": runs}))
        (data / f"repos_o_r_commits_{HEAD}_statuses").write_text(json.dumps(list(statuses)))
        return data

    setup.data = data
    setup.env = {
        "PATH": f"{bin_}:/usr/bin:/bin",
        "FAKE_GH_DIR": str(data),
        "GITHUB_REPOSITORY": "o/r",
        "GITHUB_RUN_ID": "99",
        "SDLC_REVIEW_START_WAIT": "0",  # one look; the waiting test sets 2
        "SDLC_REVIEW_START_POLL": "1",
    }
    return setup


def started(gh):
    return run(["bash", str(SCRIPT), "12", HEAD], env=gh.env)


def posted(gh):
    f = gh.data / "posted"
    return f.read_text() if f.exists() else ""


def test_a_blocked_review_is_reported_on_the_pr(gh):
    gh([review_run("startup_failure")])
    result = started(gh)
    assert result.returncode == 1, "the job goes red too"
    assert "::error::The Claude review didn't start" in result.stdout
    status = posted(gh)
    assert f"repos/o/r/statuses/{HEAD}" in status
    assert "state=failure" in status and "context=claude-review" in status
    assert ".sdlc/docs/public-repos.md" in status
    assert "target_url=https://github.com/o/r/actions/runs/5" in status


@pytest.mark.parametrize("state", ["success", "in_progress", "cancelled"])
def test_a_review_that_started_is_left_to_report_for_itself(gh, state):
    gh([review_run(state)])
    result = started(gh)
    assert result.returncode == 0, result.stdout
    assert posted(gh) == ""


def test_it_waits_for_the_run_to_appear(gh):
    gh([], [], [review_run("startup_failure")])
    gh.env["SDLC_REVIEW_START_WAIT"] = "2"
    assert started(gh).returncode == 1
    assert posted(gh)


def test_no_run_within_the_wait_says_nothing(gh):
    gh([])
    result = started(gh)
    assert result.returncode == 0
    assert "no Claude review run" in result.stdout
    assert posted(gh) == ""


def test_an_old_blocked_run_doesnt_count(gh):
    # A run from before this event (an earlier push or label) isn't this event's review.
    gh([review_run("startup_failure", created="2026-12-05T09:50:00Z")])
    assert started(gh).returncode == 0
    assert posted(gh) == ""


def test_the_newest_run_decides(gh):
    gh(
        [
            review_run("success", created="2026-12-05T10:00:09Z", id=6),
            review_run("startup_failure", created="2026-12-05T10:00:01Z", id=5),
        ]
    )
    assert started(gh).returncode == 0
    assert posted(gh) == ""


def test_a_newer_review_status_is_left_alone(gh):
    gh(
        [review_run("startup_failure")],
        statuses=[{"context": "claude-review", "created_at": "2026-12-05T10:03:00Z"}],
    )
    result = started(gh)
    assert result.returncode == 1
    assert "left alone" in result.stdout
    assert posted(gh) == ""


def test_an_older_review_status_is_replaced(gh):
    gh(
        [review_run("startup_failure")],
        statuses=[{"context": "claude-review", "created_at": "2026-12-05T09:00:00Z"}],
    )
    started(gh)
    assert "state=failure" in posted(gh)


def test_it_looks_only_at_the_reviews_runs_on_this_head(gh):
    gh([review_run("startup_failure")])
    started(gh)
    calls = (gh.data / "calls").read_text()
    assert (
        f"actions/workflows/sdlc-claude-review.yml/runs?head_sha={HEAD}&event=pull_request_target"
        in calls
    )


def test_usage_errors(gh):
    assert run(["bash", str(SCRIPT), "x", HEAD], env=gh.env).returncode == 2
    assert run(["bash", str(SCRIPT), "12", "abc"], env=gh.env).returncode == 2


def test_the_workflow_follows_the_reviews_events_on_public_repos_only():
    review = (REPO / ".github/workflows/sdlc-claude-review.yml").read_text()
    text = WORKFLOW.read_text()
    # The review job's events: `reopened` runs only the auto-merge job (#384), never a review.
    assert "types: [opened, reopened, ready_for_review, labeled, synchronize]" in review
    assert "github.event.action != 'reopened' &&" in review
    assert "types: [opened, ready_for_review, labeled, synchronize]" in text
    assert "github.event.repository.private == false" in text
    assert "github.event.pull_request.head.repo.full_name == github.repository" in text
    assert "github.event.label.name == 'review'" in text
    assert '.sdlc/scripts/review-started.sh "$PR" "$HEAD_SHA"' in text
    assert "pull_request_target" not in text.split("\non:", 1)[1].split("\npermissions:", 1)[0]
