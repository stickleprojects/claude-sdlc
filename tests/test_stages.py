"""A change's stage: from a PR's files, from a folder, and CI's check of change.toml (ADR 0002)."""

from pathlib import Path

import pytest

from conftest import REPO, commit, init_repo
from sdlc.cli import main
from sdlc.meta import META, Meta, check_meta, read
from sdlc.stages import (
    BUG,
    BUILD,
    INTENT,
    PLAN,
    SPEC,
    FileStage,
    base_stage,
    branch_form,
    branch_slug,
    check,
    from_files,
    from_names,
    is_code,
    later,
)

SLUG = "0007-x"
C = f"changes/{SLUG}/"
PLANNED = {"intent.md", "spec.md", "plan.md", META}
FAST = {"bug.md", "spec.md", META}


@pytest.mark.parametrize(
    ("path", "code"),
    [
        ("src/a.py", True),
        ("Makefile", True),
        ("sub/README.md", True),  # only top-level *.md is prose
        ("README.md", False),
        ("docs/x.py", False),
        (f"{C}plan.md", False),
        ("", False),
    ],
)
def test_code_is_what_check_plan_first_calls_code(path, code) -> None:
    assert is_code(path) is code


@pytest.mark.parametrize(
    ("paths", "tree", "want"),
    [
        # The ADR's table, row by row.
        ([f"{C}intent.md", f"{C}{META}"], {"intent.md", META}, FileStage(INTENT)),
        ([f"{C}bug.md", f"{C}{META}"], {"bug.md", META}, FileStage(BUG)),
        ([f"{C}spec.md"], {"intent.md", "spec.md"}, FileStage(SPEC)),
        ([f"{C}plan.md"], PLANNED, FileStage(PLAN)),
        ([f"{C}build.md"], PLANNED | {"build.md"}, FileStage(PLAN)),
        (["src/a.py", f"{C}{META}"], PLANNED, FileStage(BUILD)),
        (["src/a.py"], PLANNED, FileStage(BUILD)),  # plan.md merged before, not in the PR
        ([f"{C}bug.md", f"{C}spec.md", "src/a.py"], FAST, FileStage(BUILD, fast_path=True)),
        (["src/a.py"], {"intent.md", "spec.md"}, FileStage(None, refused=True)),
        # The latest artifact wins; an earlier one edited alongside doesn't pull it back.
        ([f"{C}intent.md", f"{C}spec.md"], {"intent.md", "spec.md"}, FileStage(SPEC)),
        ([f"{C}spec.md", f"{C}plan.md"], PLANNED, FileStage(PLAN)),
        ([f"{C}bug.md", f"{C}spec.md"], FAST, FileStage(SPEC)),
        # Nothing of this change's stages: change.toml alone, docs, another change's files.
        ([f"{C}{META}"], PLANNED, FileStage(None)),
        (["docs/a.md", "README.md"], PLANNED, FileStage(None)),
        (["changes/0008-y/plan.md"], PLANNED, FileStage(None)),
    ],
)
def test_the_files_give_the_stage(paths, tree, want) -> None:
    assert from_files(SLUG, paths, tree) == want


@pytest.mark.parametrize(
    ("names", "status", "want"),
    [
        ({"intent.md"}, "open", INTENT),
        ({"bug.md"}, "open", BUG),
        ({"intent.md", "spec.md"}, "open", SPEC),
        ({"bug.md", "spec.md"}, "open", SPEC),
        (PLANNED, "open", PLAN),
        (PLANNED | {"build.md"}, "open", PLAN),  # as from_files reads build.md (PR #404)
        (PLANNED, "done", BUILD),
        (FAST, "done", BUILD),
        ({"intent.md", "plan.md"}, "withdrawn", PLAN),
        (set(), "open", None),
    ],
)
def test_a_folder_gives_the_stage_it_has_reached(names, status, want) -> None:
    assert from_names(names, status) == want


def test_later_ranks_intent_and_bug_together() -> None:
    assert later(SPEC, PLAN) == PLAN and later(BUILD, INTENT) == BUILD
    assert later(None, SPEC) == SPEC and later(SPEC, None) == SPEC and later(None, None) is None
    assert later(BUG, INTENT) == BUG


@pytest.mark.parametrize(
    ("branch", "form"),
    [
        (SLUG, ("plain", None)),
        (f"{SLUG}-m2", ("plain", None)),
        (f"plan/{SLUG}", ("old", PLAN)),
        (f"build/{SLUG}-m3", ("old", BUILD)),
        (f"spec/{SLUG}", ("old", SPEC)),
        (f"intent/{SLUG}", ("old", INTENT)),
        (f"bug/{SLUG}", ("old", BUG)),
        (f"fix/{SLUG}", ("other", None)),
        (f"{SLUG}-extra", ("other", None)),
    ],
)
def test_branch_forms(branch, form) -> None:
    assert branch_form(branch, SLUG) == form


def test_branch_slug_reads_milestones_and_needs_the_folder(tmp_path) -> None:
    (tmp_path / SLUG).mkdir()
    assert branch_slug(SLUG, tmp_path) == SLUG
    assert branch_slug(f"{SLUG}-m4", tmp_path) == SLUG
    assert branch_slug(f"build/{SLUG}", tmp_path) == SLUG
    assert branch_slug("0009-other", tmp_path) is None
    assert branch_slug("main", tmp_path) is None


def levels(verdicts) -> list[str]:
    return [v.level for v in verdicts]


def test_check_passes_a_stage_that_matches() -> None:
    [v] = check(SLUG, SLUG, [f"{C}plan.md"], PLANNED, (PLAN, "open"), SPEC)
    assert v.level == "ok" and "at plan" in v.message


def test_check_fails_a_stage_that_doesnt_match_on_the_changes_own_branch() -> None:
    [v] = check(SLUG, SLUG, [f"{C}plan.md"], PLANNED, (SPEC, "open"), SPEC)
    assert v.level == "error"
    assert "says stage spec, but the PR's files say plan" in v.message
    assert 'set stage = "plan"' in v.message and "make sync-changes CHANGE=0007-x FIX=1" in str(v)
    assert str(v).startswith("::error::")


def test_check_fails_a_build_that_leaves_the_stage_behind() -> None:
    # A build PR that only changes code: the files say build, change.toml still says plan.
    [v] = check(SLUG, f"{SLUG}-m2", ["src/a.py"], PLANNED, (PLAN, "open"), PLAN)
    assert v.level == "error" and 'set stage = "build"' in v.message


def test_check_fails_a_missing_stage_on_the_changes_own_branch() -> None:
    [v] = check(SLUG, SLUG, [f"{C}spec.md"], {"intent.md", "spec.md"}, (None, "open"), INTENT)
    assert v.level == "error" and "has no stage" in v.message


@pytest.mark.parametrize("branch", [f"plan/{SLUG}", f"fix/{SLUG}"])
def test_check_only_warns_off_the_changes_own_branch(branch) -> None:
    # Stage-named branches keep working for the transition (ADR 0002).
    assert levels(check(SLUG, branch, [f"{C}plan.md"], PLANNED, (SPEC, "open"), SPEC)) == [
        "warning"
    ]
    assert levels(check(SLUG, branch, [f"{C}plan.md"], PLANNED, (None, "open"), SPEC)) == [
        "warning"
    ]


def test_check_warns_when_a_stage_named_branch_names_another_stage() -> None:
    first, second = check(SLUG, f"plan/{SLUG}", ["src/a.py"], PLANNED, (BUILD, "done"), PLAN)
    assert first.level == "warning" and "names the plan stage" in first.message
    assert second.level == "ok"


def test_check_keeps_mains_stage_for_an_edit_to_an_earlier_artifact() -> None:
    # A retitled intent after the spec merged: change.toml stays at spec, as main has it.
    paths = [f"{C}intent.md", f"{C}{META}"]
    tree = {"intent.md", "spec.md", META}
    assert levels(check(SLUG, SLUG, paths, tree, (SPEC, "open"), SPEC)) == ["ok"]
    [v] = check(SLUG, SLUG, paths, tree, (INTENT, "open"), SPEC)
    assert v.level == "error" and "main is at spec" in v.message


def test_check_reads_the_bug_fast_path_as_a_build() -> None:
    paths = [f"{C}bug.md", f"{C}spec.md", "src/a.py"]
    [v] = check(SLUG, SLUG, paths, FAST, (BUILD, "done"), None)
    assert v.level == "ok" and "fast path" in v.message


@pytest.mark.parametrize(
    ("paths", "tree", "head", "base", "says"),
    [
        (["src/a.py"], {"intent.md", "spec.md"}, (SPEC, "open"), SPEC, "the plan check says"),
        (["docs/a.md"], PLANNED, (None, "open"), None, "delivers no stage"),
        ([f"{C}plan.md"], PLANNED, None, SPEC, "make validate"),
        ([f"{C}intent.md"], {"intent.md"}, (INTENT, "withdrawn"), PLAN, "withdrawn"),
    ],
)
def test_check_leaves_other_cases_to_their_own_checks(paths, tree, head, base, says) -> None:
    [v] = check(SLUG, SLUG, paths, tree, head, base)
    assert v.level == "ok" and says in v.message


# --- change.toml's stage: make validate, new-change and the sweep --------------------------


def folder(tmp_path: Path, names, stage, status="open") -> Path:
    d = tmp_path / SLUG
    d.mkdir()
    for name in names:
        (d / name).write_text("# Intent: A title\n" if name == "intent.md" else "x\n")
    (d / META).write_text(Meta("0007", SLUG, "A title", status, None, stage).render())
    return d


@pytest.mark.parametrize(
    ("names", "stage", "status", "why"),
    [
        ({"intent.md"}, PLAN, "open", "stage is plan, but there's no plan.md"),
        (
            {"intent.md", "spec.md"},
            BUILD,
            "open",
            "stage is build, but there's no plan.md (or bug.md and spec.md)",
        ),
        ({"intent.md", "spec.md", "plan.md"}, PLAN, "done", "status is done, but stage is plan"),
    ],
)
def test_validate_holds_the_stage_to_the_folder(tmp_path, names, stage, status, why) -> None:
    assert [
        p.message.split(": run")[0] for p in check_meta([folder(tmp_path, names, stage, status)])
    ] == [why]


@pytest.mark.parametrize(
    ("names", "stage", "status"),
    [
        ({"intent.md"}, INTENT, "open"),
        ({"intent.md", "spec.md", "plan.md"}, PLAN, "open"),
        ({"intent.md", "spec.md", "plan.md"}, BUILD, "done"),
        ({"intent.md", "spec.md", "plan.md", "build.md"}, BUILD, "open"),  # a milestone merged
        ({"bug.md", "spec.md"}, BUILD, "done"),  # the fast path
        ({"intent.md", "spec.md"}, INTENT, "open"),  # behind is the sweep's to correct
        ({"intent.md"}, None, "open"),  # optional during the transition
    ],
)
def test_validate_passes_a_stage_the_folder_holds(tmp_path, names, stage, status) -> None:
    assert check_meta([folder(tmp_path, names, stage, status)]) == []


@pytest.mark.parametrize(("kind", "stage"), [("feature", INTENT), ("bug", BUG)])
def test_new_change_starts_at_its_first_stage(tmp_path, kind, stage) -> None:
    root = tmp_path
    (root / ".sdlc/templates").mkdir(parents=True)
    for name in ("intent.md", "bug.md"):
        (root / ".sdlc/templates" / name).write_text((REPO / ".sdlc/templates" / name).read_text())
    assert main(["--root", str(root), "new", "x", "--type", kind]) == 0
    [d] = (root / "changes").iterdir()
    assert read(d).stage == stage


def test_sweep_fills_and_corrects_the_stage(tmp_path, capsys) -> None:
    root = init_repo(tmp_path / "r")
    meta = Meta("0007", SLUG, "A title", "open").render()
    commit(
        root,
        "x",
        {f"{C}intent.md": "# Intent: A title\n", f"{C}spec.md": "x\n", f"{C}{META}": meta},
    )
    assert main(["--root", str(root), "sync-changes"]) == 1
    assert "stage: None -> 'spec'" in capsys.readouterr().out
    assert main(["--root", str(root), "sync-changes", "--fix"]) == 0
    assert read(root / C).stage == SPEC
    (root / C / "plan.md").write_text("x\n")  # the plan branch: the sweep moves it on
    assert main(["--root", str(root), "sync-changes", "--fix"]) == 0
    assert read(root / C).stage == PLAN


def test_setting_done_by_hand_sets_the_build_stage(tmp_path, capsys) -> None:
    root = init_repo(tmp_path / "r")
    files = {f"{C}{n}": "# Intent: A title\n" for n in ("intent.md", "spec.md", "plan.md")}
    commit(root, "x", files | {f"{C}{META}": Meta("0007", SLUG, "A title", "open").render()})
    args = ["--root", str(root), "sync-changes", SLUG, "--status", "done", "--fix"]
    assert main(args) == 0
    assert "stage build, status done" in capsys.readouterr().out
    assert read(root / C) == Meta("0007", SLUG, "A title", "done", None, BUILD)


# --- the stage main has reached ------------------------------------------------------------


def test_base_stage_reads_mains_change_toml_then_its_files(tmp_path, monkeypatch) -> None:
    root = init_repo(tmp_path / "r")
    monkeypatch.chdir(root)
    no_stage = Meta("0007", SLUG, "A title", "open").render()
    commit(root, "a", {f"{C}intent.md": "x\n", f"{C}spec.md": "x\n", f"{C}{META}": no_stage})
    assert base_stage("HEAD", SLUG) == SPEC  # no stage yet: read from main's files
    commit(root, "b", {f"{C}{META}": Meta("0007", SLUG, "A title", "open", None, INTENT).render()})
    assert base_stage("HEAD", SLUG) == INTENT  # change.toml says, and wins
    commit(root, "c", {f"{C}{META}": "nope"})
    assert base_stage("HEAD", SLUG) == SPEC  # unreadable: the files again
    assert base_stage("HEAD", "0009-new") is None  # a change main hasn't seen
    assert base_stage(None, SLUG) is None


def test_the_sweep_agrees_with_ci_about_build_md(tmp_path) -> None:
    # PR #404 review: the sweep wrote build for a folder with plan.md and build.md, while CI reads a
    # PR that adds only build.md as plan, so that PR failed its own check after FIX=1.
    root = init_repo(tmp_path / "r")
    files = {
        f"{C}{n}": "# Intent: A title\n" for n in ("intent.md", "spec.md", "plan.md", "build.md")
    }
    meta = Meta("0007", SLUG, "A title", "open", None, PLAN).render()
    commit(root, "x", files | {f"{C}{META}": meta})
    assert main(["--root", str(root), "sync-changes", "--fix"]) == 0
    assert read(root / C).stage == PLAN
    [v] = check(SLUG, SLUG, [f"{C}build.md"], PLANNED | {"build.md"}, (PLAN, "open"), PLAN)
    assert v.level == "ok"


def test_the_sweep_keeps_a_later_stage_the_folder_holds(tmp_path) -> None:
    # A merged milestone (code and build.md) is at build; the files alone say plan.
    root = init_repo(tmp_path / "r")
    files = {
        f"{C}{n}": "# Intent: A title\n" for n in ("intent.md", "spec.md", "plan.md", "build.md")
    }
    commit(
        root,
        "x",
        files | {f"{C}{META}": Meta("0007", SLUG, "A title", "open", None, BUILD).render()},
    )
    assert main(["--root", str(root), "sync-changes", "--fix"]) == 0
    assert read(root / C).stage == BUILD
    # A stage the folder doesn't hold isn't kept: validate reports it, and the sweep corrects it.
    (root / C / "plan.md").unlink()
    (root / C / "build.md").unlink()
    assert main(["--root", str(root), "sync-changes", "--fix"]) == 0
    assert read(root / C).stage == SPEC
