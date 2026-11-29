"""The review job's 'Mark the review as done' step (#319): a review that only waits on a person's
decision fails `claude-review` but ends the job green, since the person's approval updates the
status without rerunning the job. A review that itself failed still ends the job red."""

import json
import os
import shutil

import pytest

from conftest import REPO, run
from test_review_dependabot import steps

SESSION = [{"type": "result", "subtype": "success", "num_turns": 10, "permission_denials": [{}]}]


def done_step(
    tmp_path, posted=0, findings=0, decided=(0, "no descopes to approve"), session=SESSION, log=None
):
    """Run the step with stub scripts exiting with the given codes; return (exit, status posted).
    `session` is the execution output (None: the model never ran); `log` collects stdout."""
    scripts = tmp_path / ".sdlc" / "scripts"
    scripts.mkdir(parents=True)
    shutil.copy(REPO / ".sdlc/scripts/review-denials.sh", scripts)
    temp = tmp_path / "runner-temp"
    temp.mkdir()
    if session is not None:
        (temp / "claude-execution-output.json").write_text(json.dumps(session))
    rc, out = decided
    for name, code, text in [
        ("review-posted.sh", posted, ""),
        ("review-findings.sh", findings, "1 Important finding has no thread"),
        ("descopes-decided.sh", rc, out),
    ]:
        (scripts / name).write_text(f"#!/usr/bin/env bash\nprintf '%s' '{text}'\nexit {code}\n")
        (scripts / name).chmod(0o755)
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    calls = tmp_path / "gh-calls"
    (bin_ / "gh").write_text(f'#!/usr/bin/env bash\necho "$*" >> {calls}\n')
    (bin_ / "gh").chmod(0o755)
    gh_out = tmp_path / "out"
    gh_out.touch()
    env = {
        "PATH": f"{bin_}:{os.environ['PATH']}",
        "GITHUB_OUTPUT": str(gh_out),
        "GITHUB_REPOSITORY": "o/r",
        "PR": "7",
        "HEAD_SHA": "abc",
        "WHY": "",
        "SINCE": "2026-11-29T00:00:00Z",
        "RUNNER_TEMP": str(temp),
    }
    result = run(
        ["bash", "-e", "-c", steps()["Mark the review as done"]["run"]], cwd=tmp_path, env=env
    )
    if log is not None:
        log.append(result.stdout)
    return result.returncode, calls.read_text() if calls.exists() else ""


def test_all_decided_is_green_and_success(tmp_path):
    code, gh = done_step(tmp_path)
    assert code == 0
    assert "state=success" in gh and "The Claude review is posted" in gh


def test_waiting_on_a_person_fails_the_status_but_not_the_job(tmp_path):
    reason = "CI change: needs approval: reply Approved: <name>, <date>"
    code, gh = done_step(tmp_path, decided=(1, reason))
    assert code == 0
    assert "state=failure" in gh and reason in gh


@pytest.mark.parametrize("rc", [2, 3])
def test_a_descope_check_that_could_not_run_fails_both(tmp_path, rc):
    code, gh = done_step(tmp_path, decided=(rc, "partial output"))
    assert code == 1
    assert "state=failure" in gh and "The descope check could not run" in gh
    assert "partial output" not in gh


def test_no_summary_fails_both_and_says_why_on_the_run(tmp_path):
    log = []
    code, gh = done_step(tmp_path, posted=1, log=log)
    assert code == 1 and "The review ran but posted no summary" in gh
    # #157: the run's page says it too, with how the session ended, never silently.
    assert "::error title=No review posted::The review ran but posted no summary" in log[0]
    assert "the last review: success after 10 turn(s), 1 refused tool call(s)" in log[0]


def test_a_review_that_never_started_says_so(tmp_path):
    # spellbound3d PR 245 (21 Nov): the action skipped itself before any session, and the status
    # said the review "ran". With no session output, it says the review never started.
    log = []
    code, gh = done_step(tmp_path, posted=1, session=None, log=log)
    assert code == 1 and "The review never started" in gh and "ran but" not in gh
    assert "::error title=No review posted::The review never started" in log[0]


def test_unthreaded_findings_fail_both(tmp_path):
    code, gh = done_step(tmp_path, findings=1)
    assert code == 1 and "has no thread" in gh
