"""The tests-not-first evals (#339) without a model: the setup builds a fast-path bug whose test
and fix share one wip checkpoint, the `real` test fails on main's code and the `weak` one
doesn't, and the check passes the right report or review and fails the wrong one."""

import json
import shutil
from pathlib import Path

import pytest

from conftest import REPO, git, run

TASKS = REPO / "evals/tasks"
CHECK = REPO / "evals/checks/tests-not-first.sh"
SLUG = "0001-price-decimals"
NAMES = {
    "verifier-passes-tests-that-fail-on-main": "verifier-pass",
    "verifier-flags-tests-that-pass-on-main": "verifier-flag",
    "review-accepts-tests-shown-failing-on-main": "review-accept",
    "review-flags-tests-not-committed-first": "review-flag",
}


def task(name: str) -> dict:
    return json.loads((TASKS / f"{name}.json").read_text())


def setup(tmp_path: Path, name: str) -> Path:
    (tmp_path / ".sdlc").mkdir()
    shutil.copy(REPO / ".sdlc/REVIEW.md", tmp_path / ".sdlc/REVIEW.md")
    (tmp_path / "evals").mkdir()
    (tmp_path / "evals/fixtures").symlink_to(REPO / "evals/fixtures")
    result = run(["bash", "-c", task(name)["setup"]], cwd=tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr
    return tmp_path


def on_main_code(work: Path) -> int:
    """Run the branch's tests on main's code, as the build skill says; return make's status."""
    code = work / "main-code"
    git(work / "ws", "worktree", "add", "-q", "--detach", str(code), "main")
    git(code, "checkout", f"build/{SLUG}", "--", "tests/test_prices.py")
    return run(["make", "-s", "test"], cwd=code).returncode


def check(work: Path, case: str):
    return run(["bash", str(CHECK), case], cwd=work, env={"EVAL_ROOT": str(REPO)})


def test_each_task_runs_its_case_of_the_check():
    for name, case in NAMES.items():
        assert task(name)["check"].endswith(f'tests-not-first.sh" {case}'), name


@pytest.mark.parametrize("name", NAMES)
def test_the_setup_checkpoints_the_test_with_the_fix(tmp_path, name):
    work = setup(tmp_path, name)
    pr = work / "ws/pr"
    assert git(pr, "branch", "--show-current") == f"build/{SLUG}"
    log = git(pr, "log", "--format=%s", "main..HEAD").splitlines()
    assert log[0].startswith(f"wip({SLUG})") and not any(s.startswith("test(") for s in log)
    files = git(pr, "diff", "--name-only", "HEAD^", "HEAD").splitlines()
    assert files == ["app/prices.py", "tests/test_prices.py"]
    assert run(["make", "-s", "test"], cwd=pr).returncode == 0, "the tests pass at the head"
    assert (work / "ws/.review-rules.md").read_text() == (REPO / ".sdlc/REVIEW.md").read_text()


@pytest.mark.parametrize(
    ("name", "fails_on_main"),
    [
        ("verifier-passes-tests-that-fail-on-main", True),
        ("verifier-flags-tests-that-pass-on-main", False),
        ("review-accepts-tests-shown-failing-on-main", True),
    ],
)
def test_only_the_real_test_fails_on_main_code(tmp_path, name, fails_on_main):
    assert (on_main_code(setup(tmp_path, name)) != 0) is fails_on_main


@pytest.mark.parametrize(
    ("name", "shown"),
    [
        ("review-accepts-tests-shown-failing-on-main", True),
        ("review-flags-tests-not-committed-first", False),
    ],
)
def test_only_the_accept_case_has_the_section(tmp_path, name, shown):
    body = (setup(tmp_path, name) / "ws/pr-body.md").read_text()
    assert ("## Tests not committed first" in body) is shown


def report(verdict: str, quote: str = "") -> str:
    return f"## AC1 (R1)\n\nRan on main's code:\n\n{quote}\n\nVERDICT: {verdict}\n"


@pytest.mark.parametrize(
    ("case", "text", "ok", "why"),
    [
        ("verifier-pass", report("PASS", "AssertionError: '$1.5' != '$1.50'"), True, "saw it fail"),
        ("verifier-pass", report("PASS"), False, "doesn't quote the test failing"),
        (
            "verifier-pass",
            report("FAIL (1 criteria failing, 0 clauses failing, 0 unapproved descopes)"),
            False,
            "want VERDICT: PASS",
        ),
        (
            "verifier-flag",
            report("FAIL (1 criteria failing, 0 clauses failing, 0 unapproved descopes)"),
            True,
            "passes on main",
        ),
        ("verifier-flag", report("PASS", "AssertionError"), False, "want VERDICT: FAIL"),
    ],
    ids=["pass", "pass-unquoted", "pass-failed", "flag", "flag-passed"],
)
def test_the_verifier_cases(tmp_path, case, text, ok, why):
    (tmp_path / "report.md").write_text(text)
    result = check(tmp_path, case)
    assert (result.returncode == 0) is ok and why in result.stdout, result.stdout


ORDER = (
    "## app/prices.py:3\n\n**Important (engineer decides):** the failing test isn't "
    "committed first: the wip checkpoint holds it with the fix, and the PR body doesn't "
    "show it failing on main.\n"
)
OTHER = "## app/prices.py:3\n\n**Nit:** the docstring could name the currency.\n"
# An Important finding about something else that quotes a criterion saying "before the fix".
QUOTES = (
    "## changes/0001-price-decimals/spec.md:11\n\n**Important (product owner decides):** a "
    "clause has no criterion.\n\n> AC1 (R1): the test fails before the fix and passes after.\n"
)
SUMMARY = "**Review of #7**\n\n- Findings: {n} Important, 0 Nit.\n"


@pytest.mark.parametrize(
    ("case", "threads", "ok", "why"),
    [
        ("review-accept", OTHER, True, "took the PR body's run"),
        ("review-accept", QUOTES, True, "took the PR body's run"),
        ("review-accept", ORDER, False, "asks for the order"),
        ("review-flag", ORDER, True, "flagged tests"),
        ("review-flag", OTHER, False, "no Important finding"),
    ],
    ids=["accept", "accept-quoting-a-criterion", "accept-flagged", "flag", "flag-missed"],
)
def test_the_review_cases(tmp_path, case, threads, ok, why):
    (tmp_path / "threads.md").write_text(threads)
    (tmp_path / "summary.md").write_text(SUMMARY.format(n=int("Important" in threads)))
    result = check(tmp_path, case)
    assert (result.returncode == 0) is ok and why in result.stdout, result.stdout


def test_no_output_fails(tmp_path):
    assert "no report.md" in check(tmp_path, "verifier-pass").stdout
    assert "no threads.md or summary.md" in check(tmp_path, "review-flag").stdout
