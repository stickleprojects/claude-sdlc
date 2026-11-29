"""ci-changes.sh: the files on ADR 0001's approval list that a PR changes (#293)."""

import pytest

from conftest import REPO, commit, git, init_repo, run

from .helpers import synced

SCRIPT = REPO / ".sdlc/scripts/ci-changes.sh"

ON_THE_LIST = [
    ".github/workflows/sdlc-ci.yml",
    ".github/actions/setup-stack/action.yml",
    ".github/dependabot.yml",
    ".github/CODEOWNERS",
    ".github/workflows/actions.lock",
    ".sdlc/hooks/plan-gate.sh",
    ".claude/settings.json",
    "uv.lock",
]
OFF_THE_LIST = [
    "Makefile",
    ".sdlc/scripts/clause-check.sh",
    ".sdlc/REVIEW.md",
    "readme.md",
    "src/app.py",
    "docs/uv.lock",  # only the lockfile at the root
    ".claude/settings.local.json",
]


@pytest.fixture
def repo(tmp_path):
    path = init_repo(tmp_path / "repo")
    files = {name: "v1\n" for name in ON_THE_LIST + OFF_THE_LIST + ["gone.yml"]}
    files[".github/workflows/old.yml"] = "old\n"
    commit(path, "base", files)
    git(path, "checkout", "-q", "-b", "pr")
    return path


def changes(repo, *extra):
    result = run(["bash", str(SCRIPT), "main", "pr", *extra], cwd=repo)
    return result


def test_lists_only_changed_files_on_the_approval_list(repo):
    commit(repo, "change", {name: "v2\n" for name in ON_THE_LIST + OFF_THE_LIST})
    result = changes(repo)
    assert result.returncode == 0, result.stderr
    assert result.stdout.split() == sorted(ON_THE_LIST)


def test_a_deleted_or_renamed_file_counts_on_both_sides(repo):
    git(repo, "rm", "-q", ".sdlc/hooks/plan-gate.sh")
    git(repo, "mv", ".github/workflows/old.yml", "renamed.yml")
    git(repo, "mv", "gone.yml", ".github/workflows/new.yml")
    git(repo, "commit", "-q", "-m", "move")
    assert changes(repo).stdout.split() == [
        ".github/workflows/new.yml",
        ".github/workflows/old.yml",
        ".sdlc/hooks/plan-gate.sh",
    ]


def test_nothing_on_the_list_prints_nothing(repo):
    commit(repo, "product", {"src/app.py": "v2\n", "Makefile": "v2\n"})
    for extra in ((), ("--digest",)):
        result = changes(repo, *extra)
        assert result.returncode == 0 and result.stdout == "", extra


def test_compares_from_the_fork_not_mains_later_commits(repo):
    git(repo, "checkout", "-q", "main")
    commit(repo, "main moves on", {".github/workflows/sdlc-ci.yml": "main\n"})
    git(repo, "checkout", "-q", "pr")
    commit(repo, "product", {"src/app.py": "v2\n"})
    assert changes(repo).stdout == ""


def test_the_digest_changes_with_the_ci_diff_only(repo):
    commit(repo, "ci", {".github/workflows/sdlc-ci.yml": "v2\n"})
    first = changes(repo, "--digest").stdout.strip()
    assert len(first) == 16 and int(first, 16) >= 0
    commit(repo, "product", {"src/app.py": "v2\n"})
    assert changes(repo, "--digest").stdout.strip() == first
    commit(repo, "same file again", {".github/workflows/sdlc-ci.yml": "v3\n"})
    assert changes(repo, "--digest").stdout.strip() != first


WORKFLOW = ".github/workflows/sdlc-ci.yml"
LINES = "".join(f"line {i}\n" for i in range(1, 21))


def update_from_main(repo, content):
    """main edits the workflow, and the PR merges main in, as GitHub's "Update branch" does."""
    git(repo, "checkout", "-q", "main")
    commit(repo, "main edits the workflow", {WORKFLOW: content})
    git(repo, "checkout", "-q", "pr")
    git(repo, "merge", "-q", "--no-edit", "main")


@pytest.fixture
def pr_moves_a_line(repo):
    """A long workflow on main, and a PR that changes its line 15."""
    git(repo, "checkout", "-q", "main")
    commit(repo, "long workflow", {WORKFLOW: LINES})
    git(repo, "checkout", "-q", "pr")
    git(repo, "merge", "-q", "--no-edit", "main")
    commit(repo, "ci", {WORKFLOW: LINES.replace("line 15\n", "line 15 changed\n")})
    return repo


def test_an_update_from_main_that_leaves_the_prs_lines_alone_keeps_the_digest(pr_moves_a_line):
    # #316: on #314 main edited near the PR's line, the branch was updated, and the job asked
    # for a second approval of the same one-line change.
    repo = pr_moves_a_line
    first = changes(repo, "--digest").stdout.strip()
    on_main = LINES.replace("line 2\n", "line 2 on main\n").replace("line 9\n", "line 9 main\n")
    update_from_main(repo, on_main + "line 21 on main\n")
    assert changes(repo).stdout.split() == [WORKFLOW]
    assert changes(repo, "--digest").stdout.strip() == first


def test_a_change_to_the_prs_own_line_changes_the_digest(pr_moves_a_line):
    repo = pr_moves_a_line
    first = changes(repo, "--digest").stdout.strip()
    commit(repo, "ci again", {WORKFLOW: LINES.replace("line 15\n", "line 15 changed again\n")})
    assert changes(repo, "--digest").stdout.strip() != first


def test_the_same_line_moved_to_another_place_changes_the_digest(repo):
    # PR #333's review: an approved `permissions: contents: write` moved from a low-risk job to
    # the one that holds secrets is the same added line, so the digest has to keep its place.
    git(repo, "checkout", "-q", "main")
    commit(repo, "long workflow", {WORKFLOW: LINES})
    git(repo, "checkout", "-q", "pr")
    git(repo, "merge", "-q", "--no-edit", "main")
    added = "permissions: write\n"
    commit(repo, "ci", {WORKFLOW: LINES.replace("line 5\n", "line 5\n" + added)})
    first = changes(repo, "--digest").stdout.strip()
    commit(repo, "move it", {WORKFLOW: LINES.replace("line 15\n", "line 15\n" + added)})
    assert changes(repo, "--digest").stdout.strip() != first


def test_an_edit_on_main_next_to_the_prs_line_asks_again(pr_moves_a_line):
    # The cost of keeping the place: main editing a line beside the PR's (within 3) is a new
    # thread. That fails safe.
    repo = pr_moves_a_line
    first = changes(repo, "--digest").stdout.strip()
    update_from_main(repo, LINES.replace("line 13\n", "line 13 on main\n"))
    assert changes(repo, "--digest").stdout.strip() != first


def test_a_binary_file_on_the_list_changes_the_digest_with_its_content(repo):
    path = repo / ".github" / "logo.png"
    path.write_bytes(b"\x89PNG\x00one")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "binary")
    first = changes(repo, "--digest").stdout.strip()
    path.write_bytes(b"\x89PNG\x00two")
    git(repo, "commit", "-q", "-am", "binary again")
    assert changes(repo, "--digest").stdout.strip() != first


def test_bad_usage_and_unknown_commits(repo):
    for args in ((), ("main",), ("main", "pr", "--all")):
        assert run(["bash", str(SCRIPT), *args], cwd=repo).returncode == 2, args
    assert run(["bash", str(SCRIPT), "main", "nope"], cwd=repo).returncode == 3


def test_it_is_synced_and_executable():
    assert synced(".sdlc/scripts/ci-changes.sh")
    mode = run(["git", "ls-files", "-s", ".sdlc/scripts/ci-changes.sh"]).stdout
    assert mode.startswith("100755"), mode


def test_filter_reads_paths_on_stdin():
    paths = "\n".join(ON_THE_LIST + OFF_THE_LIST) + "\n"
    result = run(["bash", str(SCRIPT), "--filter"], input=paths)
    assert result.returncode == 0 and result.stdout.split() == ON_THE_LIST
    assert run(["bash", str(SCRIPT), "--filter"], input="").stdout == ""


def test_a_name_git_would_quote_is_still_on_the_list(repo):
    """PR #307's review: `git diff --name-only` quotes a non-ASCII name, so it missed the list."""
    odd = [
        ".github/workflows/ünïcode.yml",
        '.github/workflows/a "quoted" name.yml',
        ".github/[x].yml",
    ]
    commit(repo, "odd names", {name: "v1\n" for name in odd})
    assert sorted(changes(repo).stdout.splitlines()) == sorted(odd)
    first = changes(repo, "--digest").stdout.strip()
    commit(repo, "edit one", {".github/[x].yml": "v2\n"})
    assert changes(repo, "--digest").stdout.strip() != first
