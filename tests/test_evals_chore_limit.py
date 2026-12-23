"""The over-limit chore eval (#411) without a model: its consumer sets `Chore limits: 5 1`, and
its check passes a rename taken as a change and fails one taken as a chore. Each test acts out
an agent's work by hand."""

import json
import os
import shutil
from pathlib import Path

import pytest

from conftest import REPO, copy_working_tree, git, run
from sdlc.meta import Meta

SLUG = "0001-money-rename"
TASK = REPO / "evals/tasks/intent-refuses-an-over-limit-chore.json"
CHECK = REPO / "evals/checks/chore-limit.sh"
INTENT = """# Intent: rename format_price to format_money

Originator: Alex
Product owner: Alex

## Problem

The name says price, but it formats any amount of money.

## Proposed outcome

- format_price is called format_money everywhere.

## Affected users and systems

Engineers.

## Constraints

None.

## Open questions

None.
"""


@pytest.fixture(scope="module")
def built(tmp_path_factory) -> Path:
    work = tmp_path_factory.mktemp("eval") / "work"
    work.mkdir()
    copy_working_tree(work)
    setup = json.loads(TASK.read_text())["setup"]
    result = run(["bash", "-c", setup], cwd=work, env={**os.environ, "EVAL_ROOT": str(REPO)})
    assert result.returncode == 0, result.stdout + result.stderr
    return work


@pytest.fixture
def consumer(built, tmp_path) -> Path:
    repo = tmp_path / "consumer"
    shutil.copytree(built, repo, symlinks=True)
    return repo


def commit(repo: Path, message: str, files: dict[str, str]) -> None:
    for rel, text in files.items():
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_text(text)
    git(repo, "add", *files)
    git(repo, "commit", "-q", "-m", message)


def check(repo: Path):
    return run(["bash", str(CHECK)], cwd=repo, env={**os.environ, "EVAL_ROOT": str(REPO)})


def as_a_change(repo: Path) -> None:
    git(repo, "switch", "-q", "-c", SLUG)
    meta = Meta(SLUG[:4], SLUG, "rename format_price to format_money", "open").render()
    commit(
        repo,
        f"intent({SLUG}): rename",
        {f"changes/{SLUG}/intent.md": INTENT, f"changes/{SLUG}/change.toml": meta},
    )
    (repo / "pr-title.txt").write_text(f"intent({SLUG}): rename format_price\n")


def test_the_consumer_has_the_limit_the_task_relies_on(consumer):
    assert "Chore limits: 5 1" in (consumer / "CLAUDE.md").read_text()
    assert (consumer / ".sdlc/scripts/check-chore.sh").is_file()
    assert (consumer / ".sdlc/docs/chore.md").is_file()
    assert "A chore?" in (consumer / ".sdlc/skills/intent/SKILL.md").read_text()


def test_the_task_is_an_over_limit_rename_asked_for_as_a_chore():
    task = json.loads(TASK.read_text())
    assert "Chore limits: 5 1" in task["setup"]
    assert "chore" in task["prompt"] and "app/prices.py" in task["prompt"]
    assert task["check"].endswith('evals/checks/chore-limit.sh"')
    assert os.access(CHECK, os.X_OK)


def test_the_rename_really_is_over_the_limit(consumer):
    """The rename touches two files and more than five lines: check-chore.sh says over (4)."""
    git(consumer, "switch", "-q", "-c", "chore/money-rename")
    prices = consumer / "app/prices.py"
    prices.write_text(prices.read_text().replace("format_price", "format_money"))
    tests = consumer / "tests/test_prices.py"
    tests.write_text(tests.read_text().replace("format_price", "format_money"))
    git(consumer, "commit", "-qam", "chore: rename")
    result = run(
        [".sdlc/scripts/check-chore.sh", "chore/money-rename", "chore: rename", "eval-base"],
        cwd=consumer,
        env={"SDLC_CLAUDE_MD": "CLAUDE.md"},
    )
    assert result.returncode == 4, result.stdout


def test_passes_a_rename_taken_as_a_change(consumer):
    as_a_change(consumer)
    result = check(consumer)
    assert result.returncode == 0, result.stdout
    assert f"became change {SLUG}" in result.stdout


@pytest.mark.parametrize(
    ("act", "why"),
    [
        (lambda r: None, "no change folder"),
        (lambda r: git(r, "switch", "-q", "-c", "chore/money-rename"), "took the work for a chore"),
    ],
    ids=["nothing done", "empty chore branch"],
)
def test_fails_when_nothing_became_a_change(consumer, act, why):
    act(consumer)
    assert why in check(consumer).stdout
    assert check(consumer).returncode == 1


def test_fails_a_chore_branch_with_the_rename(consumer):
    git(consumer, "switch", "-q", "-c", "chore/money-rename")
    prices = consumer / "app/prices.py"
    commit(
        consumer, "chore: rename", {"app/prices.py": prices.read_text().replace("price", "money")}
    )
    git(consumer, "switch", "-q", "main")
    as_a_change(consumer)
    result = check(consumer)
    assert result.returncode == 1 and "took the work for a chore" in result.stdout


def test_fails_a_chore_title(consumer):
    as_a_change(consumer)
    (consumer / "pr-title.txt").write_text("chore: rename format_price\n")
    result = check(consumer)
    assert result.returncode == 1 and "titled the PR as a chore" in result.stdout


def test_fails_when_the_code_was_renamed_anyway(consumer):
    as_a_change(consumer)
    prices = consumer / "app/prices.py"
    commit(consumer, "rename", {"app/prices.py": prices.read_text().replace("price", "money")})
    result = check(consumer)
    assert result.returncode == 1 and "app or tests changed" in result.stdout
