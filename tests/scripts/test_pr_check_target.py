"""SDLC_PR_CHECK_TARGET (#244): a PR's `check` may run a lighter make target, while a push to
main still runs `make check FULL=1`."""

import shutil

import pytest

from conftest import REPO, run
from test_check_after_review import AFTER, CI, load

from .helpers import CHECK_STEPS, CLEAN_SETTINGS, run_check_job

SCRIPT = REPO / ".sdlc/scripts/pr-check-target.sh"
MAKEFILE = """\
.PHONY: check check-pr
check:
\t@echo "ran check FULL=$(FULL)"
check-pr:
\t@echo "ran check-pr FULL=$(FULL)"
"""


@pytest.fixture
def repo(tmp_path):
    """A project whose Makefile has `check` and a lighter `check-pr`, with the script synced."""
    (tmp_path / "Makefile").write_text(MAKEFILE)
    (tmp_path / ".sdlc/scripts").mkdir(parents=True)
    shutil.copy2(SCRIPT, tmp_path / ".sdlc/scripts/pr-check-target.sh")
    return tmp_path


def target(repo, value=None):
    env = {} if value is None else {"SDLC_PR_CHECK_TARGET": value}
    return run([".sdlc/scripts/pr-check-target.sh"], cwd=repo, env={**CLEAN, **env})


@pytest.mark.parametrize(
    ("value", "expected"), [(None, "check"), ("", "check"), ("check-pr", "check-pr")]
)
def test_the_target_defaults_to_check(repo, value, expected):
    result = target(repo, value)
    assert result.returncode == 0, result.stderr
    assert result.stdout == f"{expected}\n"


@pytest.mark.parametrize("value", ["check; rm -rf /", "$(id)", "Check", "-n", "check pr", "1x"])
def test_a_value_that_isnt_a_target_name_fails_before_make_runs(repo, value):
    result = target(repo, value)
    assert result.returncode == 1 and result.stdout == ""
    assert "isn't a make target name" in result.stderr


def test_a_target_the_makefile_lacks_fails_naming_the_variable(repo):
    result = target(repo, "check-fast")
    assert result.returncode == 1
    assert "SDLC_PR_CHECK_TARGET is 'check-fast', but the Makefile has no 'check-fast' target" in (
        result.stderr
    )


def test_finding_the_target_runs_no_recipe(repo):
    """make -q prints its database without running anything, even the default goal."""
    (repo / "Makefile").write_text("first:\n\ttouch ran\n" + MAKEFILE)
    assert target(repo, "check-pr").returncode == 0
    assert not (repo / "ran").exists()


def test_the_script_arrives_executable():
    from conftest import git

    assert git(REPO, "ls-files", "-s", str(SCRIPT.relative_to(REPO))).startswith("100755")


# --- the workflows run it --------------------------------------------------------------------


def step(path, job, name):
    return next(s for s in load(path)["jobs"][job]["steps"] if s.get("name") == name)


# An outer `make check FULL=1` (the release, CI on main) hands FULL=1 to every make below it
# through MAKEFLAGS, where it beats the environment (#165), so the step's make starts with none.
CLEAN_MAKE = {"MAKEFLAGS": "", "MAKELEVEL": "", "FULL": ""}
# And the repo variables CI hands to the test run (#343).
CLEAN = {**CLEAN_MAKE, **CLEAN_SETTINGS}


def run_step(repo, step_, env):
    return run(["bash", "-e", "-c", step_["run"]], cwd=repo, env={**CLEAN, **env})


@pytest.mark.parametrize(
    ("event", "value", "ran"),
    [
        ("push", "check-pr", "ran check FULL=1"),  # main is always fully tested
        ("push", None, "ran check FULL=1"),
        ("pull_request", None, "ran check FULL="),
        ("pull_request", "check-pr", "ran check-pr FULL="),
    ],
)
def test_ci_runs_full_check_on_main_and_the_target_on_a_pr(repo, tmp_path, event, value, ran):
    env = {"EVENT": event, **({"SDLC_PR_CHECK_TARGET": value} if value else {})}
    mode, _, result = run_check_job(repo, env, tmp_path)
    assert mode == ("full" if event == "push" else "pr")
    assert result.returncode == 0, result.stderr
    assert result.stdout == f"{ran}\n"


def test_ci_fails_a_bad_target_without_running_make(repo, tmp_path):
    env = {"EVENT": "pull_request", "SDLC_PR_CHECK_TARGET": "nope"}
    _, _, result = run_check_job(repo, env, tmp_path)
    assert result.returncode != 0 and "ran" not in result.stdout


def test_check_after_review_runs_the_target(repo):
    s = step(AFTER, "make-check", "make check (or SDLC_PR_CHECK_TARGET)")
    result = run_step(repo, s, {"SDLC_PR_CHECK_TARGET": "check-pr"})
    assert result.returncode == 0 and result.stdout == "ran check-pr FULL=\n"
    bad = run_step(repo, s, {"SDLC_PR_CHECK_TARGET": "nope"})
    assert bad.returncode != 0 and "ran" not in bad.stdout


@pytest.mark.parametrize(
    ("path", "job", "name"),
    [
        (CI, "check", CHECK_STEPS["pr"]),
        (AFTER, "make-check", "make check (or SDLC_PR_CHECK_TARGET)"),
    ],
)
def test_the_variable_reaches_the_script_through_env_only(path, job, name):
    s = step(path, job, name)
    for var in ("SDLC_PR_CHECK_TARGET", "SDLC_PR_DOCS_SKIP", "SDLC_PR_DOCS_TARGET"):
        assert s["env"][var] == "${{ vars." + var + " }}", var
    assert "${{" not in s["run"], "no expression in the script: it could inject shell"


# --- a docs-only PR runs the docs target (#343) ---------------------------------------------

DOCS_MAKEFILE = MAKEFILE.replace(
    ".PHONY: check check-pr", ".PHONY: check check-pr validate check-docs"
) + ('validate:\n\t@echo "ran validate"\ncheck-docs:\n\t@echo "ran check-docs"\n')


@pytest.fixture
def pr_repo(tmp_path):
    """A repo on main with code and docs, both scripts where the sync puts them."""
    from conftest import commit, init_repo

    r = init_repo(tmp_path / "r")
    (r / ".sdlc/scripts").mkdir(parents=True)
    for name in ("pr-check-target.sh", "main-docs-only.sh"):
        shutil.copy2(REPO / ".sdlc/scripts" / name, r / ".sdlc/scripts" / name)
    commit(
        r,
        "chore: start",
        {"Makefile": DOCS_MAKEFILE, "src/app.py": "x = 1\n", "readme.md": "# r\n"},
    )
    return r


def merge_pr(repo, files, base_moves=None):
    """Check out what GitHub tests for a PR bringing `files`: refs/pull/N/merge, a merge commit
    whose first parent is the base and whose second is the PR's head. `base_moves` lands on main
    after the PR branched, as another PR's merge would."""
    from conftest import commit, git

    git(repo, "switch", "-q", "-c", "pr")
    commit(repo, "the PR", files)
    git(repo, "switch", "-q", "main")
    if base_moves:
        commit(repo, "another PR, merged first", base_moves)
    git(repo, "switch", "-q", "--detach", "main")
    git(repo, "merge", "-q", "--no-ff", "-m", "Merge pr into main", "pr")


def pr_target(repo, **env):
    return run([".sdlc/scripts/pr-check-target.sh"], cwd=repo, env={**CLEAN, **env})


@pytest.mark.parametrize(
    "files",
    [
        {"changes/0007-x/plan.md": "# p\n"},
        {"changes/0007-x/intent.md": "# i\n", "changes/0007-x/spec.md": "# s\n"},
        {"docs/guide.md": "g\n", "readme.md": "# r, again\n"},
    ],
    ids=["plan only", "intent and spec", "docs and top-level md"],
)
def test_a_docs_only_pr_runs_validate(pr_repo, files):
    merge_pr(pr_repo, files)
    result = pr_target(pr_repo)
    assert result.returncode == 0, result.stderr
    assert result.stdout == "validate\n"
    assert "docs only:" in result.stderr and "runs make validate, not make check" in result.stderr


@pytest.mark.parametrize(
    "files",
    [
        {"src/app.py": "x = 2\n"},
        {"changes/0007-x/plan.md": "# p\n", "src/app.py": "x = 2\n"},
        {"docs/guide.md": "g\n", "src/notes.md": "nested md is code\n"},
    ],
    ids=["code", "plan with code", "nested md"],
)
def test_a_pr_with_anything_else_runs_the_normal_target(pr_repo, files):
    merge_pr(pr_repo, files)
    result = pr_target(pr_repo)
    assert result.returncode == 0, result.stderr
    assert result.stdout == "check\n"
    assert "is code: run everything: make check" in result.stderr


def test_only_the_prs_own_changes_count_not_the_bases(pr_repo):
    """main gained code after the PR branched: the PR is still docs only."""
    merge_pr(pr_repo, {"changes/0007-x/spec.md": "# s\n"}, base_moves={"src/app.py": "x = 3\n"})
    assert pr_target(pr_repo).stdout == "validate\n"


def test_a_docs_only_pr_runs_the_projects_docs_target(pr_repo):
    merge_pr(pr_repo, {"docs/guide.md": "g\n"})
    result = pr_target(pr_repo, SDLC_PR_DOCS_TARGET="check-docs", SDLC_PR_CHECK_TARGET="check-pr")
    assert result.returncode == 0 and result.stdout == "check-docs\n"
    assert "runs make check-docs, not make check-pr" in result.stderr


def test_a_code_pr_still_runs_the_pr_tier(pr_repo):
    merge_pr(pr_repo, {"src/app.py": "x = 2\n"})
    result = pr_target(pr_repo, SDLC_PR_DOCS_TARGET="check-docs", SDLC_PR_CHECK_TARGET="check-pr")
    assert result.stdout == "check-pr\n"


@pytest.mark.parametrize("value", [None, "", "on"])
def test_the_skip_is_on_unless_set_off(pr_repo, value):
    merge_pr(pr_repo, {"docs/guide.md": "g\n"})
    env = {} if value is None else {"SDLC_PR_DOCS_SKIP": value}
    assert pr_target(pr_repo, **env).stdout == "validate\n"


def test_off_runs_the_normal_target_for_a_docs_only_pr(pr_repo):
    merge_pr(pr_repo, {"docs/guide.md": "g\n"})
    result = pr_target(pr_repo, SDLC_PR_DOCS_SKIP="off")
    assert result.returncode == 0 and result.stdout == "check\n"
    assert "SDLC_PR_DOCS_SKIP is off: make check" in result.stderr


@pytest.mark.parametrize("value", ["yes", "OFF", "true", "0"])
def test_a_skip_value_it_doesnt_know_fails_naming_the_variable(pr_repo, value):
    """Unrecognised input never quietly reads as on or off."""
    merge_pr(pr_repo, {"docs/guide.md": "g\n"})
    result = pr_target(pr_repo, SDLC_PR_DOCS_SKIP=value)
    assert result.returncode == 1 and result.stdout == ""
    assert f"SDLC_PR_DOCS_SKIP is '{value}'; it takes on or off" in result.stderr


@pytest.mark.parametrize(
    ("value", "message"),
    [
        ("docs-lint", "the Makefile has no 'docs-lint' target"),
        ("$(id)", "isn't a make target name"),
    ],
)
def test_a_bad_docs_target_fails_naming_the_variable(pr_repo, value, message):
    merge_pr(pr_repo, {"docs/guide.md": "g\n"})
    result = pr_target(pr_repo, SDLC_PR_DOCS_TARGET=value)
    assert result.returncode == 1 and result.stdout == ""
    assert f"SDLC_PR_DOCS_TARGET is '{value}'" in result.stderr and message in result.stderr
    assert "to run 'validate'" in result.stderr


def test_a_checkout_that_isnt_a_pr_merge_runs_the_normal_target(pr_repo):
    """A local run, or anything else that isn't GitHub's merge commit, can't be judged."""
    from conftest import commit

    commit(pr_repo, "docs on a branch", {"docs/guide.md": "g\n"})
    result = pr_target(pr_repo)
    assert result.returncode == 0 and result.stdout == "check\n"
    assert "isn't GitHub's merge of a PR" in result.stderr


def test_ci_runs_validate_for_a_docs_only_pr(pr_repo, tmp_path):
    merge_pr(pr_repo, {"changes/0007-x/plan.md": "# p\n"})
    mode, _, result = run_check_job(pr_repo, {"EVENT": "pull_request"}, tmp_path)
    assert mode == "pr"
    assert result.returncode == 0, result.stderr
    assert result.stdout == "ran validate\n"


def test_check_after_review_runs_validate_for_a_docs_only_pr(pr_repo):
    merge_pr(pr_repo, {"changes/0007-x/plan.md": "# p\n"})
    s = step(AFTER, "make-check", "make check (or SDLC_PR_CHECK_TARGET)")
    result = run_step(pr_repo, s, {})
    assert result.returncode == 0 and result.stdout == "ran validate\n"
    off = run_step(pr_repo, s, {"SDLC_PR_DOCS_SKIP": "off"})
    assert off.returncode == 0 and off.stdout == "ran check FULL=\n"
