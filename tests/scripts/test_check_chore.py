"""check-chore.sh: a chore/<name> PR stays small, off guarded paths, keeps its tests (#411)."""

import pytest

from conftest import REPO, commit, git, init_repo, run

SCRIPT = REPO / ".sdlc/scripts/check-chore.sh"
BASE_FILES = {
    "src/app.py": "".join(f"line {i}\n" for i in range(30)),
    "src/b.py": "b\n",
    "tests/test_app.py": "def test_a():\n    pass\n",
    ".sdlc/hooks/gate.sh": "x\n",
    ".github/workflows/ci.yml": "x\n",
    ".sdlc/sdlc.mk": "x\n",
    ".sdlc/templates/spec.md": "x\n",
    ".sdlc/src/sdlc/artifacts.py": "x\n",
    ".sdlc/sync-paths.txt": "x\n",
    "docs/a.md": "a\n",
    "pkg/tests/x.py": "t\n",
    "src/test_thing.py": "t\n",
    "src/a_test.go": "t\n",
    "web/a.test.ts": "t\n",
}


@pytest.fixture
def repo(tmp_path):
    repo = init_repo(tmp_path / "repo")
    commit(repo, "base", BASE_FILES)
    git(repo, "checkout", "-q", "-b", "chore/tidy")
    return repo


def check(
    repo, files, branch="chore/tidy", title="chore: tidy a comment", claude_md=None, delete=()
):
    git(repo, "reset", "-q", "--hard", "main")  # each check starts from the same branch point
    for rel in delete:
        (repo / rel).unlink()
    commit(repo, "the chore", files)
    env = {"MAKEFLAGS": "", "MAKELEVEL": "", "FULL": ""}
    if claude_md is not None:
        (repo / "settings.md").write_text(claude_md)
        env["SDLC_CLAUDE_MD"] = str(repo / "settings.md")
    else:
        env["SDLC_CLAUDE_MD"] = str(repo / "none.md")
    return run(["bash", str(SCRIPT), branch, title, "main"], cwd=repo, env=env)


def lines(n, text="new"):
    return "".join(f"{text} {i}\n" for i in range(n))


def test_a_small_chore_passes(repo):
    result = check(repo, {"src/b.py": "b2\n"})
    assert result.returncode == 0, result.stdout
    assert "ok: chore/tidy is a chore: 2 line(s) in 1 file(s), within 40 and 3" in result.stdout


@pytest.mark.parametrize("branch", ["fix/tidy", "build/0003-x", "0003-x", "main", ""])
def test_other_branches_arent_checked(repo, branch):
    result = check(repo, {".sdlc/hooks/gate.sh": "y\n"}, branch=branch, title="fix: x")
    assert result.returncode == 0 and "isn't a chore branch" in result.stdout


def test_a_chore_branch_named_like_a_changes_title_is_still_a_chore(repo):
    (repo / "changes/0007-tidy").mkdir(parents=True)
    commit(repo, "a change", {"changes/0007-tidy/intent.md": "x\n"})
    result = check(repo, {"src/b.py": "b2\n"})
    assert result.returncode == 0 and "is a chore" in result.stdout


def test_the_line_limit_counts_added_and_deleted_lines_and_exits_4(repo):
    at_limit = check(repo, {"src/app.py": lines(10)})
    assert at_limit.returncode == 0, "30 deleted + 10 added is 40, at the limit"
    assert check(repo, {"src/app.py": lines(11)}).returncode == 4, "41 is over"
    over = check(repo, {"src/app.py": lines(41)})
    assert over.returncode == 4
    assert "over its limit of 40 line(s) and 3 file(s)" in over.stdout
    assert "this needs a change: start with /sdlc-intent" in over.stdout


def test_the_file_limit_exits_4(repo):
    files = {f"src/f{i}.py": "x\n" for i in range(4)}
    over = check(repo, files)
    assert over.returncode == 4 and "4 line(s) in 4 file(s)" in over.stdout


def test_the_limits_are_a_setting_read_from_claude_md(repo):
    result = check(repo, {"src/app.py": lines(41)}, claude_md="# x\n\nChore limits: 100 5\n")
    assert result.returncode == 0 and "within 100 and 5" in result.stdout
    tight = check(repo, {"src/b.py": "b3\nb4\n"}, claude_md="- Chore limits: 1 3\n")
    assert tight.returncode == 4


def test_a_malformed_limits_line_fails(repo):
    result = check(repo, {"src/b.py": "b2\n"}, claude_md="Chore limits: lots\n")
    assert result.returncode == 1 and "should give two numbers" in result.stdout


@pytest.mark.parametrize(
    "path",
    [
        ".sdlc/hooks/gate.sh",
        ".sdlc/hooks/new-hook.sh",
        ".github/workflows/ci.yml",
        ".sdlc/sdlc.mk",
        ".sdlc/templates/spec.md",
        ".sdlc/src/sdlc/artifacts.py",
        ".sdlc/sync-paths.txt",
    ],
)
def test_each_default_guarded_path_fails_and_is_never_approvable(repo, path):
    result = check(repo, {path: "changed\n"})
    assert result.returncode == 1, result.stdout
    assert "can't change a guarded path" in result.stdout
    assert "this needs a change: start with /sdlc-intent" in result.stdout


def test_a_guarded_path_that_is_also_over_the_cap_still_fails_hard(repo):
    result = check(repo, {".sdlc/hooks/gate.sh": lines(80)})
    assert result.returncode == 1, "never 4: a person can't approve a hook edit as a chore"


def test_a_file_that_only_looks_like_a_guarded_prefix_is_not_guarded(repo):
    result = check(repo, {".sdlc/hooks-notes.md": "x\n", ".github/workflows-x/a.yml": "x\n"})
    assert result.returncode == 0, result.stdout


def test_the_guarded_paths_are_a_setting_that_replaces_the_defaults(repo):
    md = "Chore guarded paths: src/b.py docs/\n"
    assert check(repo, {"src/b.py": "z\n"}, claude_md=md).returncode == 1
    assert check(repo, {"docs/a.md": "z\n"}, claude_md=md).returncode == 1
    assert check(repo, {".sdlc/hooks/gate.sh": "z\n"}, claude_md=md).returncode == 0


def test_the_test_proxy_allows_adding_and_changing_tests(repo):
    added = check(repo, {"tests/test_new.py": "def test_b():\n    pass\n"})
    assert added.returncode == 0, added.stdout
    changed = check(repo, {"tests/test_app.py": "def test_a():\n    assert True\n"})
    assert changed.returncode == 0, changed.stdout


@pytest.mark.parametrize(
    "path",
    ["tests/test_app.py", "pkg/tests/x.py", "src/test_thing.py", "src/a_test.go", "web/a.test.ts"],
)
def test_the_test_proxy_refuses_deleting_a_test_file(repo, path):
    result = check(repo, {}, delete=[path])
    assert result.returncode == 1, result.stdout
    assert "can't delete a test file" in result.stdout
    assert "this needs a change: start with /sdlc-intent" in result.stdout


def test_deleting_other_files_is_fine(repo):
    result = check(repo, {}, delete=["src/b.py"])
    assert result.returncode == 0, result.stdout


@pytest.mark.parametrize(
    "title", ["fix: tidy", "feat: tidy", "chore!: tidy", "tidy", "chore: ", "chore tidy"]
)
def test_the_title_must_be_a_chore(repo, title):
    result = check(repo, {"src/b.py": "b2\n"}, title=title)
    assert result.returncode == 1 and "title must be 'chore: <summary>'" in result.stdout


def test_a_scoped_chore_title_is_fine(repo):
    assert check(repo, {"src/b.py": "b2\n"}, title="chore(deps): bump x").returncode == 0


def test_a_title_failure_beats_the_cap(repo):
    assert check(repo, {"src/app.py": lines(60)}, title="fix: x").returncode == 1


def test_it_reads_a_merge_commit_as_the_pr_does(repo):
    """CI checks out the PR's merge commit: its diff against base is the PR's (HEAD, no 4th arg)."""
    check(repo, {"src/app.py": lines(60)})
    git(repo, "checkout", "-q", "main")
    git(repo, "merge", "-q", "--no-ff", "-m", "merge", "chore/tidy")
    base = git(repo, "rev-parse", "HEAD^1")
    env = {"SDLC_CLAUDE_MD": str(repo / "none.md")}
    result = run(["bash", str(SCRIPT), "chore/tidy", "chore: x", base], cwd=repo, env=env)
    assert result.returncode == 4, result.stdout


@pytest.mark.parametrize("branch", ["chore/sync-sdlc-0a1b2c3", "chore/sdlc-trial-0a1b2c3"])
def test_a_sync_or_trial_branch_is_exempt_even_big_and_on_guarded_paths(repo, branch):
    files = {".sdlc/hooks/gate.sh": lines(90), ".github/workflows/ci.yml": lines(90)}
    result = check(repo, files, branch=branch, title="chore: sync pipeline")
    assert result.returncode == 0, result.stdout
    assert "framework sync or trial" in result.stdout


@pytest.mark.parametrize(
    "branch",
    [
        "chore/syncish",
        "chore/sync-sdlc",
        "chore/sync-sdlc-",
        "chore/sdlc-trial",
        "chore/sdlc-trials",
        "chore/my-sync-sdlc-x",
    ],
)
def test_near_misses_of_the_exempt_names_are_still_held(repo, branch):
    result = check(repo, {".sdlc/hooks/gate.sh": "y\n"}, branch=branch)
    assert result.returncode == 1 and "guarded path" in result.stdout


def test_usage():
    assert run(["bash", str(SCRIPT), "chore/x", "chore: x"]).returncode == 2


def test_the_script_is_executable_in_git():
    mode = run(["git", "ls-files", "-s", ".sdlc/scripts/check-chore.sh"]).stdout
    assert mode.startswith("100755"), mode
