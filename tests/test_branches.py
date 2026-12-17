"""sdlc.branches (ADR 0002, #401): the one definition of a legal branch name."""

import pytest

from sdlc.branches import kind

SLUG = "0007-early-export"


@pytest.fixture
def changes(tmp_path):
    root = tmp_path / "changes"
    (root / SLUG).mkdir(parents=True)
    (root / "0005-z").mkdir()
    return root


@pytest.mark.parametrize(
    ("branch", "expected"),
    [
        (SLUG, f"change {SLUG} plain"),  # the new, stage-less name
        (f"{SLUG}-m3", f"change {SLUG} plain milestone"),
        (f"intent/{SLUG}", f"change {SLUG} old:intent"),
        (f"spec/{SLUG}", f"change {SLUG} old:spec"),
        (f"plan/{SLUG}", f"change {SLUG} old:plan"),
        (f"build/{SLUG}", f"change {SLUG} old:build"),
        (f"bug/{SLUG}", f"change {SLUG} old:bug"),
        (f"build/{SLUG}-m12", f"change {SLUG} old:build milestone"),
        (f"fix/{SLUG}", f"change {SLUG} other"),  # any branch with the slug in it, as before
    ],
)
def test_a_branch_for_an_existing_change(changes, branch, expected):
    assert kind(branch, changes) == expected


@pytest.mark.parametrize(
    ("branch", "expected"),
    [
        ("early-export", "unnumbered 0007-early-export"),  # the plain name, number left out
        ("build/early-export", "unnumbered build/0007-early-export"),
        ("plan/z", "unnumbered plan/0005-z"),
        ("spec/z", "unnumbered spec/0005-z"),
        ("bug/z", "unnumbered bug/0005-z"),
        ("intent/z", "unnumbered intent/0005-z"),
    ],
)
def test_a_branch_that_leaves_out_the_number(changes, branch, expected):
    assert kind(branch, changes) == expected  # #185


@pytest.mark.parametrize(
    ("branch", "expected"),
    [
        ("chore/bump", "chore bump"),
        ("fix/flaky", "chore flaky"),
        ("build/other", "chore other"),  # no change folder ends in -other
        ("build/z-more", "chore z-more"),  # 0005-z doesn't match a longer name
        ("build/0009-gone", "chore 0009-gone"),  # a slug with no folder
        ("main", "other"),
        ("master", "other"),
        ("", "other"),
        ("Weird Name", "other"),
    ],
)
def test_a_branch_that_isnt_a_changes(changes, branch, expected):
    assert kind(branch, changes) == expected


def test_main_is_never_taken_for_a_change_called_main(tmp_path):
    (tmp_path / "changes/0001-main").mkdir(parents=True)
    assert kind("main", tmp_path / "changes") == "other"


def test_a_repo_with_no_changes_folder_has_no_change_branches(tmp_path):
    assert kind("early-export", tmp_path / "changes") == "other"
    assert kind("fix/x", tmp_path / "changes") == "chore x"


def test_the_cli_prints_it(changes, capsys):
    from sdlc.cli import main

    assert main(["--root", str(changes.parent), "branch-kind", f"plan/{SLUG}"]) == 0
    assert capsys.readouterr().out.strip() == f"change {SLUG} old:plan"
