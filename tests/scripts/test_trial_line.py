"""scripts/trial-line.sh: the release's consumer trial line comes from the trial PR (#419)."""

import json
import os

import pytest

from conftest import REPO, run

SHA = "5df79ee90488efb923fe6aa16b9cc6151d514c81"
TITLE = "chore: trial sync of claude-sdlc 5df79ee (do not merge)"

# A gh that answers the three calls the script makes from files named by the environment.
FAKE_GH = r"""#!/usr/bin/env bash
jqx=.
args=("$@")
for ((i = 0; i < $#; i++)); do [[ "${args[i]}" == --jq ]] && jqx="${args[i+1]}"; done
case "$1 $2" in
  "pr list") file="$FAKE_LIST" ;;
  "pr view") file="$FAKE_VIEW" ;;
  "api repos/o/c/commits/abc123/statuses") file="$FAKE_STATUSES" ;;
  "api repos/o/c/contents/.sdlc/version") file="$FAKE_VERSION" ;;
  "api repos/x/y/contents/.sdlc/version") file="$FAKE_VERSION" ;;
  "api repos/x/y/commits/abc123/statuses") file="$FAKE_STATUSES" ;;
  *) echo "unexpected: $*" >&2; exit 1 ;;
esac
[[ -e "$file" ]] || { echo "gh: HTTP 502" >&2; exit 1; }
jq -r "$jqx" "$file"
"""

SUMMARY = "## Review\n<!-- review-findings: important=0 nit=2 -->"


@pytest.fixture
def line(tmp_path):
    fake = tmp_path / "bin"
    fake.mkdir()
    (fake / "gh").write_text(FAKE_GH)
    (fake / "gh").chmod(0o755)

    def go(
        prs=({"number": 12, "title": TITLE},),
        check="SUCCESS",
        status=("success", "The Claude review is posted"),
        comments=(SUMMARY,),
        sha=SHA,
        readable=True,
        state="CLOSED",
        pinned="stickleprojects/claude-sdlc@v0.25.0\n0811158\n",
        repo=None,
    ):
        (tmp_path / "list.json").write_text(json.dumps(list(prs)))
        rollup = [{"name": "check", "conclusion": check}] if check else []
        (tmp_path / "view.json").write_text(
            json.dumps(
                {
                    "statusCheckRollup": rollup,
                    "comments": [{"body": c} for c in comments],
                    "headRefOid": "abc123",
                    "state": state,
                }
            )
        )
        statuses = (
            [{"context": "claude-review", "state": status[0], "description": status[1]}]
            if status
            else []
        )
        import base64

        content = base64.b64encode(pinned.encode()).decode()
        (tmp_path / "version.json").write_text(json.dumps({"content": content}))
        (tmp_path / "statuses.json").write_text(json.dumps(statuses))
        env = {
            "PATH": f"{fake}:{os.environ['PATH']}",
            "SDLC_TRIAL_REPO": "o/c",
            "FAKE_LIST": str(tmp_path / "list.json"),
            "FAKE_VIEW": str(tmp_path / ("view.json" if readable else "gone.json")),
            "FAKE_STATUSES": str(tmp_path / "statuses.json"),
            "FAKE_VERSION": str(tmp_path / "version.json"),
        }
        return run([str(REPO / "scripts/trial-line.sh"), sha, *([repo] if repo else [])], env=env)

    return go


def test_the_line_comes_from_the_trial_pr_and_names_its_commit(line):
    result = line()
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == (
        "o/c#12 (claude-sdlc 5df79ee): CI check passed; "
        "PR closed; the consumer's main pins 5df79ee: no; "
        "claude-review success: The Claude review is posted; review findings: 0 important, 2 nit"
    )
    # The release checks the line against the commit it tags (check-trial-sha.sh).
    ok = run([str(REPO / "scripts/check-trial-sha.sh"), result.stdout.strip(), SHA])
    assert ok.returncode == 0, ok.stderr


def test_merged_and_pinned_are_read_from_the_consumer(line):
    pinned = line(
        state="MERGED", pinned="stickleprojects/claude-sdlc@5df79ee90488efb\n5df79ee90488\n"
    )
    assert "PR merged; the consumer's main pins 5df79ee: yes" in pinned.stdout
    superseded = line(state="MERGED")  # merged, but main has since moved to another commit
    assert "PR merged; the consumer's main pins 5df79ee: no" in superseded.stdout
    assert "PR open;" in line(state="OPEN").stdout


def test_the_consumer_is_the_second_argument_and_defaults_to_the_sandbox(line):
    other = line(repo="x/y")
    assert other.returncode == 0, other.stderr
    assert other.stdout.startswith("x/y#12 (claude-sdlc 5df79ee)")
    # No argument and no env: stickleprojects/sdlc-sandbox, as the release skill says.
    text = (REPO / "scripts/trial-line.sh").read_text()
    assert "${2:-${SDLC_TRIAL_REPO:-stickleprojects/sdlc-sandbox}}" in text


def test_a_red_or_missing_review_is_stated_not_hidden(line):
    red = line(status=("failure", "A CI change needs a person's approval"), comments=())
    assert red.returncode == 0
    assert "claude-review failure: A CI change needs a person's approval" in red.stdout
    assert "no review summary" in red.stdout
    missing = line(status=None)
    assert missing.returncode == 0 and "claude-review: not run" in missing.stdout


def test_no_trial_pr_for_the_commit_fails_saying_what_to_run(line):
    other = {"number": 9, "title": "chore: trial sync of claude-sdlc 1111111 (do not merge)"}
    result = line(prs=(other,))
    assert result.returncode == 1
    assert "no trial PR in o/c for 5df79ee" in result.stderr
    assert "step 2 of the /release skill" in result.stderr


def test_the_newest_trial_pr_for_the_commit_wins(line):
    result = line(prs=({"number": 12, "title": TITLE}, {"number": 15, "title": TITLE}))
    assert result.stdout.startswith("o/c#15 (claude-sdlc 5df79ee)")


@pytest.mark.parametrize("check", ["FAILURE", "CANCELLED", None])
def test_a_trial_whose_ci_check_didnt_pass_fails(line, check):
    result = line(check=check)
    assert result.returncode == 1
    assert "CI check is" in result.stderr and "not success" in result.stderr


def test_unreadable_pr_fails_closed(line):
    result = line(readable=False)
    assert result.returncode == 1
    assert "can't read o/c#12" in result.stderr
