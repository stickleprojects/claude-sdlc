import os

import pytest

from conftest import REPO, run

from .helpers import change_toml

# --- CI: no code before the plan (#44) -------------------------------------------------------


@pytest.fixture
def plan_tree(tmp_path):
    """A PR checkout: change 0003-x with a spec, bug 0005-z with bug.md and spec.md."""
    for rel in ("changes/0003-x/spec.md", "changes/0005-z/bug.md", "changes/0005-z/spec.md"):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text("x\n")
    for slug in ("0003-x", "0005-z"):
        (tmp_path / "changes" / slug / "change.toml").write_text(change_toml(slug))
    return tmp_path


def plan_first(tree, branch, files):
    return run(
        ["bash", str(REPO / ".sdlc/scripts/check-plan-first.sh"), branch],
        cwd=tree,
        input="".join(f"{f}\n" for f in files),
    )


@pytest.mark.parametrize("branch", ["build/0003-x", "plan/0003-x", "fix/0003-x"])
def test_plan_first_fails_a_change_branch_with_code_and_no_plan(plan_tree, branch):
    result = plan_first(plan_tree, branch, ["changes/0003-x/build.md", "src/a.py"])
    assert result.returncode == 1
    assert "::error::This PR changes code (src/a.py, …) for 0003-x, which has no plan.md" in (
        result.stdout
    )
    assert "/sdlc-plan" in result.stdout


def test_plan_first_passes_once_the_plan_is_in_the_tree(plan_tree):
    (plan_tree / "changes/0003-x/plan.md").write_text("# plan\n")  # on the branch, or merged
    result = plan_first(plan_tree, "build/0003-x", ["src/a.py"])
    assert result.returncode == 0 and "has its plan.md" in result.stdout


def test_plan_first_holds_a_milestone_branch_like_its_build_branch(plan_tree):
    # #395: CI said build/0005-coding-standards-m7 "isn't a change's branch" and passed its code.
    result = plan_first(plan_tree, "build/0003-x-m7", ["src/a.py"])
    assert result.returncode == 1
    assert "for 0003-x, which has no plan.md" in result.stdout
    (plan_tree / "changes/0003-x/plan.md").write_text("# plan\n")
    result = plan_first(plan_tree, "build/0003-x-m7", ["src/a.py"])
    assert result.returncode == 0 and "0003-x has its plan.md" in result.stdout


def test_plan_first_doesnt_ask_a_milestone_pr_to_mark_the_change_done(plan_tree):
    # One milestone of several ships with it; change.toml says done only once the last merges.
    (plan_tree / "changes/0003-x/plan.md").write_text("# plan\n")
    (plan_tree / "changes/0003-x/change.toml").write_text(change_toml("0003-x", "open"))
    assert plan_first(plan_tree, "build/0003-x-m2", ["src/a.py"]).returncode == 0
    assert plan_first(plan_tree, "build/0003-x", ["src/a.py"]).returncode == 1


@pytest.mark.parametrize(
    "files",
    [
        ["changes/0003-x/plan.md"],
        ["changes/0003-x/spec.md", "docs/roadmap.md", "readme.md"],
        [],
    ],
    ids=["plan PR", "docs", "nothing"],
)
def test_plan_first_passes_artifacts_and_docs(plan_tree, files):
    assert plan_first(plan_tree, "plan/0003-x", files).returncode == 0


def test_plan_first_counts_nested_markdown_as_code(plan_tree):
    assert plan_first(plan_tree, "build/0003-x", ["src/README.md"]).returncode == 1


def test_plan_first_allows_the_bug_fast_path_only_on_build(plan_tree):
    ok = plan_first(plan_tree, "build/0005-z", ["tests/test_z.py", "src/z.py"])
    assert ok.returncode == 0 and "fast path" in ok.stdout
    assert plan_first(plan_tree, "fix/0005-z", ["src/z.py"]).returncode == 1
    (plan_tree / "changes/0005-z/spec.md").unlink()
    assert plan_first(plan_tree, "build/0005-z", ["src/z.py"]).returncode == 1, "no spec yet"


@pytest.mark.parametrize("branch", ["chore/bump", "fix/flaky", "build/0009-gone", ""])
def test_plan_first_skips_branches_that_arent_a_change(plan_tree, branch):
    result = plan_first(plan_tree, branch, ["src/a.py"])
    assert result.returncode == 0 and "isn't a change's branch" in result.stdout


def test_plan_first_lets_a_chore_branch_through_even_when_its_name_is_a_changes_title(plan_tree):
    """#411: chore/x is not #185's unnumbered change branch (build/x for changes/0003-x)."""
    assert plan_first(plan_tree, "build/x", ["src/a.py"]).returncode == 1  # #185 still refuses
    result = plan_first(plan_tree, "chore/x", ["src/a.py"])
    assert result.returncode == 0 and "isn't a change's branch" in result.stdout
    assert plan_first(plan_tree, "chore/z", ["src/a.py"]).returncode == 0


@pytest.mark.parametrize("branch", ["chore/sync-sdlc-0a1b2c3", "chore/sdlc-trial-0a1b2c3"])
def test_plan_first_passes_a_sync_or_trial_branch_with_code(plan_tree, branch):
    result = plan_first(plan_tree, branch, ["src/a.py", ".sdlc/hooks/x.sh"])
    assert result.returncode == 0 and "isn't a change's branch" in result.stdout


def test_the_pr_title_job_holds_a_chore_to_its_limits_from_mains_settings():
    workflow = (REPO / ".github/workflows/sdlc-pr-title.yml").read_text()
    assert '.sdlc/scripts/check-chore.sh "$HEAD_REF" "$TITLE" "$BASE_SHA"' in workflow
    assert (
        'SDLC_CLAUDE_MD="$RUNNER_TEMP/base-claude.md"' in workflow.split("A chore stays small")[1]
    )
    assert "rc == 4" in workflow, "over the cap only is a person's call, not a pr-title failure"


def test_the_pr_title_job_runs_the_plan_check():
    workflow = (REPO / ".github/workflows/sdlc-pr-title.yml").read_text()
    assert "HEAD_REF: ${{ github.event.pull_request.head.ref }}" in workflow
    assert '.sdlc/scripts/check-plan-first.sh "$HEAD_REF" < "$RUNNER_TEMP/files.txt"' in workflow
    assert 'git show "$BASE_SHA:CLAUDE.md"' in workflow, "main's setting, not the PR's (#160)"
    assert 'SDLC_CLAUDE_MD="$RUNNER_TEMP/base-claude.md"' in workflow


@pytest.mark.parametrize("line", ["Bug path: full", "- Bug path: full", "Bug path: full  "])
def test_plan_first_refuses_the_fast_path_when_the_repo_turns_it_off(plan_tree, line):
    """#160: `Bug path: full` in CLAUDE.md means a bug needs its plan.md, CI included."""
    (plan_tree / "CLAUDE.md").write_text(f"# Project\n\n{line}\n")
    result = plan_first(plan_tree, "build/0005-z", ["src/z.py"])
    assert result.returncode == 1 and "says 'Bug path: full'" in result.stdout
    (plan_tree / "changes/0005-z/plan.md").write_text("x\n")
    assert plan_first(plan_tree, "build/0005-z", ["src/z.py"]).returncode == 0, "planned is fine"


@pytest.mark.parametrize("text", ["Bug path: fast\n", "Bug paths: full are described\n", ""])
def test_plan_first_keeps_the_fast_path_unless_full_is_set(plan_tree, text):
    (plan_tree / "CLAUDE.md").write_text(text)
    assert plan_first(plan_tree, "build/0005-z", ["src/z.py"]).returncode == 0


def test_plan_first_reads_the_claude_md_ci_gives_it(plan_tree, tmp_path):
    """CI passes main's CLAUDE.md: a PR whose own CLAUDE.md drops the line is still refused."""
    (plan_tree / "CLAUDE.md").write_text("Bug path: fast\n")
    main_copy = tmp_path / "base-claude.md"
    main_copy.write_text("Bug path: full\n")
    result = run(
        ["bash", str(REPO / ".sdlc/scripts/check-plan-first.sh"), "build/0005-z"],
        cwd=plan_tree,
        input="src/z.py\n",
        env={**os.environ, "SDLC_CLAUDE_MD": str(main_copy)},
    )
    assert result.returncode == 1 and "Bug path: full" in result.stdout


@pytest.mark.parametrize("prefix", ["build", "plan", "spec", "bug"])
def test_plan_first_fails_a_change_branch_without_its_number(plan_tree, prefix):
    """#185: build/z for changes/0005-z matched nothing, so its code passed unchecked."""
    result = plan_first(plan_tree, f"{prefix}/z", ["changes/0005-z/bug.md", "src/z.py"])
    assert result.returncode == 1
    assert f"The branch {prefix}/z leaves out the change number" in result.stdout
    assert f"Push it as {prefix}/0005-z" in result.stdout


@pytest.mark.parametrize(
    ("branch", "files"),
    [
        ("build/z", ["changes/0005-z/bug.md"]),  # no code: nothing for the plan check to miss
        ("build/other", ["src/z.py"]),  # no change folder ends in -other
        ("fix/z", ["src/z.py"]),  # maintenance prefixes aren't a change's branches
        ("build/z-more", ["src/z.py"]),  # 0005-z doesn't match a longer name
    ],
)
def test_plan_first_leaves_other_unnumbered_branches_alone(plan_tree, branch, files):
    result = plan_first(plan_tree, branch, files)
    assert result.returncode == 0 and "isn't a change's branch" in result.stdout


# --- ADR 0002 (#401): the change's own branch name, with no stage in it ---------------------


def test_plan_first_holds_the_plain_branch_like_a_build_branch(plan_tree):
    assert plan_first(plan_tree, "0003-x", ["src/a.py"]).returncode == 1, "no plan"
    (plan_tree / "changes/0003-x/plan.md").write_text("# plan\n")
    ok = plan_first(plan_tree, "0003-x", ["src/a.py"])
    assert ok.returncode == 0 and "0003-x has its plan.md" in ok.stdout
    (plan_tree / "changes/0003-x/change.toml").write_text(change_toml("0003-x", "open"))
    assert plan_first(plan_tree, "0003-x", ["src/a.py"]).returncode == 1, "a build says done"
    assert plan_first(plan_tree, "0003-x-m2", ["src/a.py"]).returncode == 0, "a milestone needn't"


def test_plan_first_allows_the_bug_fast_path_on_the_plain_branch(plan_tree):
    ok = plan_first(plan_tree, "0005-z", ["tests/test_z.py", "src/z.py"])
    assert ok.returncode == 0 and "fast path" in ok.stdout
    (plan_tree / "changes/0005-z/spec.md").unlink()
    assert plan_first(plan_tree, "0005-z", ["src/z.py"]).returncode == 1, "no spec yet"


def test_plan_first_fails_the_plain_branch_without_its_number(plan_tree):
    result = plan_first(plan_tree, "z", ["src/z.py"])
    assert result.returncode == 1
    assert "The branch z leaves out the change number" in result.stdout
    assert "Push it as 0005-z" in result.stdout
    assert plan_first(plan_tree, "z", ["docs/z.md"]).returncode == 0, "no code, nothing to miss"
