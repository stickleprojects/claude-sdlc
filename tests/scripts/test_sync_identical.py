"""sync-identical.sh: is a sync PR exactly the release it says it is? (#233)

A tiny framework (the real sync script and file list, a few files) is synced into a consumer
at v1.0.0 on main, then to v1.1.0 on a branch. The check runs from this repo's copy, as CI runs
main's, with the consumer as the working directory.
"""

import os
import shutil

import pytest

from conftest import REPO, commit, git, init_repo, run

SCRIPT = REPO / ".sdlc/scripts/sync-identical.sh"

V1 = {
    ".sdlc/docs/a.md": "a\n",
    ".sdlc/docs/b.md": "b1\nb2\nb3\nb4\nb5\n",
    ".sdlc/docs/c.md": "c\n",
    ".sdlc/docs/old.md": "old\n",
    ".sdlc/scripts/run.sh": "#!/bin/sh\necho 1\n",
    ".github/workflows/ci.yml": "name: ci\n",
    ".github/workflows/release.yml": "name: release\n",
    ".claude/settings.json": "{}\n",
}


def framework(tmp_path):
    """A framework repo: its own sync script and file list, v1.0.0 and v1.1.0 tagged."""
    fw = init_repo(tmp_path / "fw")
    files = dict(V1)
    for rel in (".sdlc/scripts/sync-sdlc.sh", ".sdlc/scripts/sync-identical.sh"):
        files[rel] = (REPO / rel).read_text()
    files[".sdlc/sync-paths.txt"] = (REPO / ".sdlc/sync-paths.txt").read_text()
    commit(fw, "feat: v1", files)
    for rel in (".sdlc/scripts/sync-sdlc.sh", ".sdlc/scripts/sync-identical.sh"):
        (fw / rel).chmod(0o755)
    (fw / ".sdlc/scripts/run.sh").chmod(0o755)
    git(fw, "add", "-A")
    git(fw, "commit", "-q", "-m", "chore: modes")
    git(fw, "tag", "v1.0.0")
    (fw / ".sdlc/docs/old.md").unlink()
    commit(
        fw,
        "feat: v1.1",
        {
            ".sdlc/docs/a.md": "a changed\n",
            ".sdlc/docs/b.md": "b1\nb2\nb3\nb4\nb5\nb6\n",
            ".sdlc/docs/new.md": "new\n",
            ".github/workflows/ci.yml": "name: ci v2\n",
        },
    )
    git(fw, "tag", "v1.1.0")
    return fw


def sync(consumer, fw, ref):
    result = run(
        ["bash", ".sdlc/scripts/sync-sdlc.sh", ref], cwd=consumer, env={"SDLC_SOURCE": str(fw)}
    )
    assert result.returncode == 0, result.stdout + result.stderr
    return result


@pytest.fixture
def world(tmp_path):
    """(consumer on main at v1.0.0, framework). Nothing is on a branch yet."""
    fw = framework(tmp_path)
    consumer = init_repo(tmp_path / "consumer")
    (consumer / ".sdlc/scripts").mkdir(parents=True)
    shutil.copy(REPO / ".sdlc/scripts/sync-sdlc.sh", consumer / ".sdlc/scripts/sync-sdlc.sh")
    commit(consumer, "chore: skeleton", {"Makefile": "all:\n"})
    sync(consumer, fw, "v1.0.0")
    commit(consumer, "chore: sync v1.0.0")
    return consumer, fw


def pr(consumer, fw, ref="v1.1.0", before=None, after=None):
    """Sync to ref on a branch, commit it, and run the check against main."""
    git(consumer, "switch", "-q", "-c", "sync")
    sync(consumer, fw, ref)
    if after:
        after(consumer)
    git(consumer, "add", "-A")
    git(consumer, "commit", "-q", "-m", "chore: sync")
    return check(consumer)


def check(consumer, *args, env=None):
    return run(
        ["bash", str(SCRIPT), *args, "main", "sync"],
        cwd=consumer,
        env={"SDLC_SOURCE": str(consumer.parent / "fw"), **(env or {})},
    )


def edit(rel, text, mode=None):
    def do(consumer):
        (consumer / rel).parent.mkdir(parents=True, exist_ok=True)
        (consumer / rel).write_text(text)
        if mode:
            (consumer / rel).chmod(mode)

    return do


def test_a_clean_sync_is_identical(world):
    consumer, fw = world
    result = pr(consumer, fw)
    first = result.stdout.splitlines()[0]
    assert result.returncode == 0, result.stdout
    assert first.startswith("sync check: identical to v1.1.0"), result.stdout
    assert "1 removed by the release" in first


def test_the_script_is_executable_in_git():
    assert git(REPO, "ls-files", "-s", ".sdlc/scripts/sync-identical.sh").startswith("100755")


def test_all_lists_the_identical_files(world):
    consumer, fw = world
    pr(consumer, fw)
    result = check(consumer, "--all")
    assert ".sdlc/docs/a.md" in result.stdout.split("identical to the release:")[1]


def test_a_changed_byte_names_the_file(world):
    consumer, fw = world
    result = pr(consumer, fw, after=edit(".sdlc/docs/a.md", "a changed!\n"))
    assert result.returncode == 1
    assert "NOT proven identical to v1.1.0: 1 differ from the release" in result.stdout
    assert "differ from the release:\n  .sdlc/docs/a.md\n" in result.stdout


def test_a_changed_executable_bit_differs(world):
    consumer, fw = world
    result = pr(consumer, fw, after=lambda c: (c / ".sdlc/scripts/run.sh").chmod(0o644))
    assert result.returncode == 1
    assert "differ from the release:\n  .sdlc/scripts/run.sh\n" in result.stdout


def test_a_release_file_deleted_by_the_pr_is_missing(world):
    consumer, fw = world
    result = pr(consumer, fw, after=lambda c: (c / ".sdlc/docs/c.md").unlink())
    assert result.returncode == 1
    assert "framework files missing:\n  .sdlc/docs/c.md\n" in result.stdout


def test_a_file_the_release_dropped_is_removed_not_a_difference(world):
    consumer, fw = world
    result = pr(consumer, fw)
    assert "removed because the release dropped them:\n  .sdlc/docs/old.md" in result.stdout
    assert not (consumer / ".sdlc/docs/old.md").exists()


def test_an_earlier_local_edit_merged_in_correctly_is_reported_and_passes(world):
    consumer, fw = world
    (consumer / ".sdlc/docs/b.md").write_text("mine\nb1\nb2\nb3\nb4\nb5\n")
    commit(consumer, "docs: local edit")
    result = pr(consumer, fw)
    assert result.returncode == 0, result.stdout
    assert "1 earlier local edits merged correctly" in result.stdout.splitlines()[0]
    assert "earlier local edits, merged in correctly:\n  .sdlc/docs/b.md" in result.stdout


def test_a_botched_merge_of_a_local_edit_differs(world):
    consumer, fw = world
    (consumer / ".sdlc/docs/b.md").write_text("mine\nb1\nb2\nb3\nb4\nb5\n")
    commit(consumer, "docs: local edit")
    result = pr(consumer, fw, after=edit(".sdlc/docs/b.md", "mine\nb1\nb2\nb3\nb4\nb5\nextra\n"))
    assert result.returncode == 1
    assert "differ from the release:\n  .sdlc/docs/b.md" in result.stdout


def test_a_local_edit_already_on_main_is_a_note_not_a_failure(world):
    consumer, fw = world
    (consumer / ".sdlc/docs/c.md").write_text("c mine\n")
    commit(consumer, "docs: local edit")
    result = pr(consumer, fw)
    assert result.returncode == 0, result.stdout
    assert "local edits already on the base branch" in result.stdout
    assert "  .sdlc/docs/c.md" in result.stdout


def test_an_override_is_reported_as_an_override_not_a_difference(world):
    consumer, fw = world
    (consumer / ".sdlc-local/docs").mkdir(parents=True)
    (consumer / ".sdlc-local/docs/a.md").write_text("their a\n")
    commit(consumer, "chore: override")
    result = pr(consumer, fw)
    assert result.returncode == 0, result.stdout
    assert "overrides in .sdlc-local/ of files the release changed" in result.stdout
    assert "  .sdlc-local/docs/a.md" in result.stdout
    assert "differ from the release" not in result.stdout


def test_a_file_the_consumer_added_in_a_framework_folder_is_ignored(world):
    consumer, fw = world
    commit(consumer, "ci: mine", {".github/workflows/mine.yml": "name: mine\n"})
    result = pr(consumer, fw)
    assert result.returncode == 0, result.stdout
    assert "mine.yml" not in result.stdout


def test_a_file_the_pr_adds_in_a_framework_folder_is_not_part_of_the_release(world):
    consumer, fw = world
    result = pr(consumer, fw, after=edit(".github/workflows/extra.yml", "name: extra\n"))
    assert result.returncode == 1
    assert "not part of the release (changed by this PR):\n  .github/workflows/extra.yml" in (
        result.stdout
    )


def test_a_makefile_edit_is_not_part_of_the_release(world):
    consumer, fw = world
    result = pr(consumer, fw, after=edit("Makefile", "all:\n\techo hi\n"))
    assert result.returncode == 1
    assert "1 not part of the release" in result.stdout
    assert "  Makefile" in result.stdout


def test_a_wrong_commit_in_the_version_record_is_reported(world):
    consumer, fw = world
    result = pr(
        consumer,
        fw,
        after=edit(".sdlc/version", f"stickleprojects/claude-sdlc@v1.1.0\n{'0' * 40}\n"),
    )
    assert result.returncode == 1
    assert "version records" in result.stdout and "names " + "0" * 40 in result.stdout


def test_a_changed_file_list_is_reported(world):
    consumer, fw = world
    result = pr(consumer, fw, after=edit(".sdlc/files", ".sdlc/docs/a.md\n"))
    assert result.returncode == 1
    assert ".sdlc/files differs from the release's file list" in result.stdout


def test_the_repo_comes_from_main_not_the_pr(world):
    consumer, fw = world
    sha = git(fw, "rev-parse", "v1.1.0")
    result = pr(consumer, fw, after=edit(".sdlc/version", f"someone/else@v1.1.0\n{sha}\n"))
    assert result.returncode == 1
    assert "names the repo someone/else, not stickleprojects/claude-sdlc" in result.stdout


def test_a_ref_that_is_not_a_release_tag_is_said_to_be_so(world):
    consumer, fw = world
    result = pr(consumer, fw, ref="main")
    assert result.returncode == 0, result.stdout
    assert "main is not a release tag" in result.stdout


def test_a_ref_the_framework_does_not_have_cannot_be_checked(world):
    consumer, fw = world
    sha = git(fw, "rev-parse", "v1.1.0")
    result = pr(
        consumer, fw, after=edit(".sdlc/version", f"stickleprojects/claude-sdlc@v9.9.9\n{sha}\n")
    )
    assert result.returncode == 2
    assert result.stdout.startswith("sync check: could not run: ")


def test_a_pr_without_a_version_record_cannot_be_checked(world):
    consumer, fw = world
    git(consumer, "switch", "-q", "-c", "sync")
    git(consumer, "rm", "-q", ".sdlc/version")
    git(consumer, "commit", "-q", "-m", "chore: drop")
    result = check(consumer)
    assert result.returncode == 2
    assert "head has no .sdlc/version" in result.stdout


def test_a_root_the_release_adds_is_not_proven_by_the_older_list(world):
    consumer, fw = world
    text = (fw / ".sdlc/sync-paths.txt").read_text() + "path newroot newroot\n"
    commit(fw, "feat: new root", {".sdlc/sync-paths.txt": text, "newroot/f.txt": "f\n"})
    git(fw, "tag", "v1.2.0")
    result = pr(consumer, fw, ref="v1.2.0")
    assert result.returncode == 1
    assert "not part of the release (changed by this PR):\n  newroot/f.txt" in result.stdout
    assert "the release's file list differs from this checker's" in result.stdout


def test_nothing_from_the_pr_is_run(world, tmp_path):
    consumer, fw = world
    marker = tmp_path / "ran"
    evil = f"#!/bin/sh\ntouch {marker}\n"
    result = pr(
        consumer,
        fw,
        after=lambda c: (
            edit(".sdlc/scripts/sync-identical.sh", evil, 0o755)(c),
            edit(".sdlc/sync-paths.txt", evil)(c),
        ),
    )
    assert not marker.exists()
    assert result.returncode == 1


def test_a_first_sync_is_checked_with_the_default_repo(tmp_path):
    fw = framework(tmp_path)
    consumer = init_repo(tmp_path / "consumer")
    (consumer / ".sdlc/scripts").mkdir(parents=True)
    shutil.copy(REPO / ".sdlc/scripts/sync-sdlc.sh", consumer / ".sdlc/scripts/sync-sdlc.sh")
    commit(consumer, "chore: skeleton", {"Makefile": "all:\n"})
    result = pr(consumer, fw, ref="v1.1.0")
    assert result.returncode == 0, result.stdout
    assert result.stdout.startswith("sync check: identical to v1.1.0")
    assert os.path.exists(consumer / ".sdlc/version")


def test_the_sync_prints_the_result(world):
    consumer, fw = world
    git(consumer, "switch", "-q", "-c", "sync")
    result = sync(consumer, fw, "v1.1.0")
    assert "sync check: identical to v1.1.0" in result.stdout
