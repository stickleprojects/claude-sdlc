"""CI: change.toml says the stage the PR's files deliver (ADR 0002, #401).

sdlc.stages is tested in tests/test_stages.py; these run the script as the workflow does, in a
PR's checkout (the merge commit) with main's commit fetched."""

import os

import pytest

from conftest import REPO, commit, git, init_repo, run
from sdlc.meta import Meta

from .helpers import synced

SLUG = "0007-x"
C = f"changes/{SLUG}/"
SCRIPT = ".sdlc/scripts/check-stage.sh"


def toml(stage, status="open") -> str:
    return Meta("0007", SLUG, "A title", status, None, stage).render()


@pytest.fixture
def pr(tmp_path):
    """main has 0007-x's spec merged (stage spec); the PR's checkout adds its plan on top."""
    root = init_repo(tmp_path / "r")
    commit(
        root,
        "spec",
        {
            f"{C}intent.md": "# Intent: A title\n",
            f"{C}spec.md": "x\n",
            f"{C}change.toml": toml("spec"),
        },
    )
    base = git(root, "rev-parse", "HEAD")
    return root, base


def check_stage(root, branch, files, base=None):
    args = ["bash", str(REPO / SCRIPT), branch, *([base] if base else [])]
    return run(args, cwd=root, input="".join(f"{f}\n" for f in files))


def test_the_script_is_executable_and_synced() -> None:
    assert os.access(REPO / SCRIPT, os.X_OK)
    mode = git(REPO, "ls-files", "-s", SCRIPT).split()[0] if git(REPO, "ls-files", SCRIPT) else None
    assert mode in (None, "100755"), "commit it as 100755 (CLAUDE.md, Known mistakes)"
    assert synced(SCRIPT)


def test_a_plan_pr_that_says_plan_passes(pr) -> None:
    root, base = pr
    commit(root, "plan", {f"{C}plan.md": "x\n", f"{C}change.toml": toml("plan")})
    result = check_stage(root, SLUG, [f"{C}plan.md", f"{C}change.toml"], base)
    assert result.returncode == 0, result.stdout
    assert f"ok: {SLUG} is at plan" in result.stdout


def test_a_plan_pr_that_still_says_spec_fails_on_the_changes_own_branch(pr) -> None:
    root, base = pr
    commit(root, "plan", {f"{C}plan.md": "x\n"})
    result = check_stage(root, SLUG, [f"{C}plan.md"], base)
    assert result.returncode == 1
    assert "::error::changes/0007-x/change.toml says stage spec, but the PR's files say plan" in (
        result.stdout
    )


def test_a_stage_named_branch_only_warns(pr) -> None:
    root, base = pr
    commit(root, "plan", {f"{C}plan.md": "x\n"})
    result = check_stage(root, f"plan/{SLUG}", [f"{C}plan.md"], base)
    assert result.returncode == 0 and "::warning::" in result.stdout


def test_mains_stage_holds_for_an_edit_to_an_earlier_artifact(pr) -> None:
    root, base = pr
    commit(root, "retitle", {f"{C}intent.md": "# Intent: Another title\n"})
    files = [f"{C}intent.md"]
    assert check_stage(root, SLUG, files, base).returncode == 0
    # Without main's commit the files alone say intent, which change.toml's spec doesn't match.
    result = check_stage(root, SLUG, files)
    assert result.returncode == 1 and "says stage spec" in result.stdout


def test_branches_that_arent_a_changes_pass(pr) -> None:
    root, base = pr
    result = check_stage(root, "fix/400-something", ["src/a.py"], base)
    assert result.returncode == 0 and "isn't a change's branch" in result.stdout


def test_an_unreadable_change_toml_fails(pr) -> None:
    root, base = pr
    (root / C / "change.toml").write_text("nope")
    result = check_stage(root, SLUG, [f"{C}change.toml"], base)
    assert result.returncode == 1 and "::error::" in result.stdout


def test_the_workflow_runs_it_with_mains_commit() -> None:
    workflow = (REPO / ".github/workflows/sdlc-pr-title.yml").read_text()
    assert f'{SCRIPT} "$HEAD_REF" "$BASE_SHA" < "$RUNNER_TEMP/files.txt"' in workflow
