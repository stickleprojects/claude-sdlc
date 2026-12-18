"""check-tests-first.sh (#340): CI fails a fast-path bug PR whose failing tests don't come before
the fix, unless the PR body's `## Tests not committed first` section stands in for the order."""

import pytest

from conftest import REPO, commit, git, init_repo, run

SCRIPT = REPO / ".sdlc/scripts/check-tests-first.sh"
SLUG = "0005-z"
SECTION = "## Tests not committed first\n\nA checkpoint held both. On main's code:\n\nFAILED\n"


@pytest.fixture
def tree(tmp_path):
    """A PR checkout: bug 0005-z on the fast path (bug.md and spec.md, no plan.md)."""
    for rel in ("changes/0005-z/bug.md", "changes/0005-z/spec.md"):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text("x\n")
    return tmp_path


def applies(tree, branch):
    return run(["bash", str(SCRIPT), "applies", branch], cwd=tree)


def check(tmp_path, commits, body=None, slug=SLUG):
    """Run the order check on commits given as [(subject, [paths])], oldest first."""
    text = "".join(f"commit {s}\n\n" + "".join(f"{p}\n" for p in paths) for s, paths in commits)
    env = {}
    if body is not None:
        (tmp_path / "body.md").write_text(body)
        env["SDLC_PR_BODY_FILE"] = str(tmp_path / "body.md")
    return run(["bash", str(SCRIPT), slug], cwd=tmp_path, input=text, env=env)


BUG = ("bug(0005-z): report and spec", ["changes/0005-z/bug.md", "changes/0005-z/spec.md"])
TEST = ("test(0005-z): failing test for the crash", ["tests/test_z.py"])
FIX = ("fix(0005-z): stop the crash", ["src/z.py", "docs/z.md"])
WIP = ("wip(0005-z): checkpoint", ["tests/test_z.py", "src/z.py"])


# --- applies: only a bug on the fast path -----------------------------------------------------


def test_it_applies_to_a_fast_path_bug_and_prints_its_slug(tree):
    result = applies(tree, "build/0005-z")
    assert result.returncode == 0 and result.stdout.strip() == SLUG


@pytest.mark.parametrize(
    "branch", ["fix/0005-z", "build/z", "build/0005-z-extra", "build/0006-y", "", "main"]
)
def test_it_doesnt_apply_off_the_bugs_build_branch(tree, branch):
    assert applies(tree, branch).returncode == 1


def test_it_doesnt_apply_once_the_bug_has_a_plan(tree):
    (tree / "changes/0005-z/plan.md").write_text("# plan\n")  # the full path
    assert applies(tree, "build/0005-z").returncode == 1


@pytest.mark.parametrize("missing", ["bug.md", "spec.md"])
def test_it_doesnt_apply_without_the_bug_and_its_spec(tree, missing):
    (tree / "changes/0005-z" / missing).unlink()
    assert applies(tree, "build/0005-z").returncode == 1


# --- the order ---------------------------------------------------------------------------------


def test_tests_committed_before_the_fix_pass(tmp_path):
    result = check(tmp_path, [BUG, TEST, FIX])
    assert result.returncode == 0, result.stdout
    assert "test(0005-z): failing test for the crash" in result.stdout
    assert "fix(0005-z): stop the crash" in result.stdout


def test_a_checkpoint_holding_the_tests_and_the_fix_fails(tmp_path):
    result = check(tmp_path, [BUG, WIP], body="Fixes the crash.\n")
    assert result.returncode == 1
    assert "::error::0005-z is a bug fix, but no test(0005-z): commit" in result.stdout
    assert "(wip(0005-z): checkpoint)" in result.stdout
    assert "'## Tests not committed first'" in result.stdout


@pytest.mark.parametrize(
    "commits",
    [
        [BUG, FIX, TEST],
        [BUG, ("test(0005-z): failing test and fix", ["tests/test_z.py", "src/z.py"]), FIX],
        [BUG, ("test(0006-y): another change's test", ["tests/test_z.py"]), FIX],
        [BUG, ("test: failing test", ["tests/test_z.py"]), FIX],
    ],
    ids=["test after fix", "test commit with code", "other slug", "no slug"],
)
def test_no_test_first_commit_fails(tmp_path, commits):
    assert check(tmp_path, commits).returncode == 1


@pytest.mark.parametrize(
    "body",
    [SECTION, "Fixes it.\n\n### Tests not committed first\n\nmain: FAILED\n"],
    ids=["h2", "h3"],
)
def test_the_body_section_stands_in_for_the_order(tmp_path, body):
    result = check(tmp_path, [BUG, WIP], body=body)
    assert result.returncode == 0 and "the review checks" in result.stdout


@pytest.mark.parametrize(
    "body",
    ["Tests not committed first: see below.\n", "See ## Tests not committed first\n", ""],
    ids=["not a heading", "mid-line", "empty"],
)
def test_only_a_heading_counts(tmp_path, body):
    assert check(tmp_path, [BUG, WIP], body=body).returncode == 1


@pytest.mark.parametrize(
    "commits",
    [
        [BUG],
        [BUG, ("docs(0005-z): note", ["docs/z.md", "readme.md"])],
        [BUG, ("test(0005-z): failing tests", ["tests/test_z.py", "src/z.test.ts"])],
        [],
    ],
    ids=["artifacts", "docs", "tests only", "no commits"],
)
def test_a_pr_that_changes_no_code_passes(tmp_path, commits):
    result = check(tmp_path, commits)
    assert result.returncode == 0 and "no commit changes code" in result.stdout


def test_commits_before_the_tests_that_change_no_code_dont_break_the_order(tmp_path):
    docs = ("docs(0005-z): note", ["docs/z.md"])
    assert check(tmp_path, [BUG, docs, TEST, FIX]).returncode == 0


def test_the_test_file_rule_is_tests_lockeds(tmp_path):
    """One rule for both scripts: a path tests-locked.sh locks is never code here."""
    for path in ("app/tests/a.py", "src/a.spec.ts", "pkg/a_test.go", "e2e/flow.ts"):
        commits = [BUG, ("test(0005-z): failing", [path]), FIX]
        assert check(tmp_path, commits).returncode == 0, path
    assert is_test_path_body(SCRIPT) == is_test_path_body(REPO / ".sdlc/scripts/tests-locked.sh")


def is_test_path_body(path):
    """The body of a script's is_test_path function."""
    text = path.read_text()
    start = text.index("is_test_path() {")
    return text[start : text.index("\n}\n", start)]


def test_it_reads_what_git_log_prints(tmp_path):
    """The input is `git log --reverse --no-merges --format='commit %s' --name-only`, so a
    person can run the check on their branch as CI does."""
    repo = tmp_path / "repo"
    init_repo(repo)
    commit(repo, "chore: start", {"src/z.py": "x = 1\n"})
    git(repo, "checkout", "-q", "-b", "build/0005-z")
    commit(repo, "bug(0005-z): report", {"changes/0005-z/bug.md": "# bug\n"})
    commit(repo, "test(0005-z): failing test", {"tests/test_z.py": "assert False\n"})
    commit(repo, "fix(0005-z): fix", {"src/z.py": "x = 2\n"})
    log = git(
        repo, "log", "--reverse", "--no-merges", "--format=commit %s", "--name-only", "main.."
    )
    result = run(["bash", str(SCRIPT), SLUG], cwd=repo, input=log + "\n")
    assert result.returncode == 0 and "come before the fix" in result.stdout


# --- CI wiring ---------------------------------------------------------------------------------


def test_the_pr_title_job_runs_the_check_on_fast_path_bugs_only():
    workflow = (REPO / ".github/workflows/sdlc-pr-title.yml").read_text()
    step = workflow.split("- name: A bug's failing tests come first")[1]
    assert "set -o pipefail" in step, "a failed API call fails the step, not the order check"
    assert '.sdlc/scripts/check-tests-first.sh applies "$HEAD_REF"' in step
    assert step.index("applies") < step.index("pulls/$PR/commits"), "the API only when it applies"
    assert "select(.parents | length == 1)" in step, "merges bring main's code in"
    assert 'SDLC_PR_BODY_FILE="$RUNNER_TEMP/body.md"' in step
    assert '.sdlc/scripts/check-tests-first.sh "$slug" < "$RUNNER_TEMP/commits.txt"' in step
    assert 'printf \'%s\\n\' "$BODY" > "$RUNNER_TEMP/body.md"' in workflow.split(step)[0]
    assert "edited" in workflow.split("types:")[1].split("\n")[0], "a body edit reruns it"


def test_it_applies_to_the_bugs_plain_branch_but_not_a_milestones(tree):
    """ADR 0002: the change's own branch name, with no stage in it."""
    result = applies(tree, "0005-z")
    assert result.returncode == 0 and result.stdout.strip() == SLUG
    assert applies(tree, "0005-z-m2").returncode == 1
    assert applies(tree, "z").returncode == 1
