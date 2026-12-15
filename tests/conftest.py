import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]


def run(cmd, cwd=REPO, env=None, input=None, check=False):
    """Run a command, returning CompletedProcess with text output."""
    full_env = {**os.environ, **(env or {})}
    return subprocess.run(
        cmd, cwd=cwd, env=full_env, input=input, text=True, capture_output=True, check=check
    )


def hook(name, payload, env=None, cwd=REPO):
    """Invoke a Claude Code hook script with a JSON payload on stdin."""
    return run(
        ["bash", str(REPO / ".sdlc" / "hooks" / name)],
        cwd=cwd,
        env={"CLAUDE_PROJECT_DIR": str(cwd), **(env or {})},
        input=json.dumps(payload),
    )


def git(cwd, *args):
    return run(["git", *args], cwd=cwd, check=True).stdout.strip()


def init_repo(path):
    path.mkdir(parents=True, exist_ok=True)
    git(path, "init", "-q", "-b", "main")
    git(path, "config", "user.email", "test@example.com")
    git(path, "config", "user.name", "test")
    git(path, "config", "commit.gpgsign", "false")
    return path


def commit(path, message, files=None):
    for name, content in (files or {}).items():
        target = path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content)
    git(path, "add", "-A")
    git(path, "commit", "-q", "--allow-empty", "-m", message)


def copy_working_tree(snap: Path) -> None:
    """Copy the framework's working tree into snap, with the modes git records."""
    files = run(["git", "ls-files", "-co", "--exclude-standard", "-z"], check=True).stdout
    # Modes come from git's index, not the disk: on NTFS every file looks executable.
    staged = run(["git", "ls-files", "-s", "-z"], check=True).stdout
    executable = {
        line.split("\t", 1)[1] for line in filter(None, staged.split("\0")) if line[:6] == "100755"
    }
    for rel in filter(None, files.split("\0")):
        src = REPO / rel
        if src.is_file():
            dst = snap / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dst)
            dst.chmod(0o755 if rel in executable else 0o644)


def clone_tree(template: Path, dest: Path) -> Path:
    """A private copy of a prepared repo: same files, modes and history, no shared writes."""
    shutil.copytree(template, dest, symlinks=True)
    return dest


@pytest.fixture(scope="session")
def _framework_template(tmp_path_factory):
    """Built once per run: a git repo holding the working tree, tagged v0.0.1. Never handed out."""
    snap = init_repo(tmp_path_factory.mktemp("template") / "framework")
    copy_working_tree(snap)
    commit(snap, "snapshot")
    git(snap, "tag", "v0.0.1")
    return snap


@pytest.fixture
def framework_snapshot(tmp_path, _framework_template):
    """A git repo holding the framework's current working tree, tagged v0.0.1 (a fresh copy)."""
    return clone_tree(_framework_template, tmp_path / "framework")
