"""current-change.sh: which change a copy of the code is for (#279)."""

import pytest

from conftest import REPO, commit, git, init_repo, run


@pytest.fixture
def repo(tmp_path):
    repo = init_repo(tmp_path / "r")
    files = {f"changes/{s}/intent.md": "# i\n" for s in ("0003-x", "0005-a", "0005-b")}
    commit(repo, "changes", files)
    return repo


def current(cwd, env=None):
    script = str(REPO / ".sdlc/scripts/current-change.sh")
    result = run([script], cwd=cwd, env={"SDLC_CHANGE": "", **(env or {})})
    assert result.returncode == 0, result.stderr
    return result.stdout.strip()


def worktree(repo, folder, branch):
    path = repo.parent / folder
    git(repo, "worktree", "add", "-q", "-b", branch, str(path))
    return path


@pytest.mark.parametrize("branch", ["build/0003-x", "plan/0003-x", "fix/0003-x"])
def test_the_branch_names_the_change(repo, branch):
    git(repo, "switch", "-q", "-c", branch)
    assert current(repo) == "0003-x"
    assert current(repo / "changes") == "0003-x", "from a folder below the top too"


@pytest.mark.parametrize("branch", ["main", "chore/bump", "build/0009-gone"])
def test_no_change(repo, branch):
    if branch != "main":
        git(repo, "switch", "-q", "-c", branch)
    assert current(repo) == ""


@pytest.mark.parametrize(
    ("folder", "slug"),
    [("0003", "0003-x"), ("0003-x", "0003-x"), ("0005", ""), ("0009", ""), ("copy-0003", "")],
)
def test_the_folder_names_the_change_when_the_branch_does_not(repo, folder, slug):
    assert current(worktree(repo, folder, "wip")) == slug


def test_the_branch_beats_the_folder(repo):
    assert current(worktree(repo, "0003", "build/0005-a")) == "0005-a"


def test_the_branch_beats_sdlc_change(repo):
    # #395: a session's SDLC_CHANGE reaches subagents working in other copies of the code; the
    # copy's own branch says which change it is for.
    git(repo, "switch", "-q", "-c", "build/0003-x")
    assert current(repo, {"SDLC_CHANGE": "0005-a"}) == "0003-x"


@pytest.mark.parametrize("branch", ["main", "chore/bump", "wip"])
def test_sdlc_change_names_the_change_when_the_copy_does_not(repo, branch):
    if branch != "main":
        git(repo, "switch", "-q", "-c", branch)
    assert current(repo, {"SDLC_CHANGE": "0005-a"}) == "0005-a"


def test_sdlc_change_that_is_no_change_is_ignored(repo):
    # #395: SDLC_CHANGE=0005-coding-standards-m1, from a milestone worktree, isn't a change.
    assert current(repo, {"SDLC_CHANGE": "0003-x-m1"}) == ""
    git(repo, "switch", "-q", "-c", "build/0003-x")
    assert current(repo, {"SDLC_CHANGE": "0009-gone"}) == "0003-x"


# --- a milestone's own branch and copy (#395) --------------------------------------------------


@pytest.mark.parametrize("branch", ["build/0003-x-m7", "build/0003-x-m12"])
def test_a_milestone_branch_names_its_change(repo, branch):
    git(repo, "switch", "-q", "-c", branch)
    assert current(repo) == "0003-x"


@pytest.mark.parametrize(
    ("folder", "slug"), [("0003-m7", "0003-x"), ("0003-x-m7", "0003-x"), ("0005-m2", "")]
)
def test_a_milestone_folder_names_its_change(repo, folder, slug):
    assert current(worktree(repo, folder, "wip")) == slug


@pytest.mark.parametrize("branch", ["build/0003-x-m", "build/0003-x-mx", "build/0003-x-7"])
def test_only_an_m_and_a_number_end_a_milestone_branch(repo, branch):
    git(repo, "switch", "-q", "-c", branch)
    assert current(repo) == ""


def test_outside_a_repo(tmp_path):
    assert current(tmp_path) == ""
