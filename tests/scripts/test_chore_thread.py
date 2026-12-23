"""chore-thread.sh: the review job asks a person to approve a chore over its cap (#411)."""

import json
import os

import pytest

from conftest import REPO, commit, git, init_repo, run

from .helpers import synced

SCRIPT = REPO / ".sdlc/scripts/chore-thread.sh"

FAKE_GH = r"""#!/usr/bin/env bash
# PR #7's review comments from $D/comments.json; a POST is logged, and fails for paths in $D/refuse.
echo "$*" >> "$D/calls"
args=("$@") jqf="" path="" body=""
for ((i = 0; i < ${#args[@]}; i++)); do
  case "${args[i]}" in
    --jq) jqf="${args[i+1]}" ;;
    -f) case "${args[i+1]}" in
          path=*) path="${args[i+1]#path=}" ;;
          body=*) body="${args[i+1]#body=}" ;;
        esac ;;
  esac
done
[[ "$2" == repos/o/r/pulls/7/comments ]] || { echo "unexpected: $2" >&2; exit 1; }
if [[ -z "$path" ]]; then
  [[ -e "$D/unreadable" ]] && exit 1
  jq -r "$jqf" "$D/comments.json"
  exit
fi
grep -qxF "$path" "$D/refuse" 2>/dev/null && exit 1
printf '%s' "$body" > "$D/posted-body"
echo "$path" >> "$D/posted-on"
"""


@pytest.fixture
def thread(tmp_path):
    repo = init_repo(tmp_path / "repo")
    commit(repo, "base", {"src/app.py": "v1\n", ".sdlc/hooks/gate.sh": "v1\n"})
    git(repo, "checkout", "-q", "-b", "chore/tidy")
    fake = tmp_path / "bin"
    fake.mkdir()
    (fake / "gh").write_text(FAKE_GH)
    (fake / "gh").chmod(0o755)
    state = tmp_path / "gh"
    state.mkdir()

    def go(comments=(), refuse=(), unreadable=False, branch="chore/tidy", title="chore: tidy"):
        (state / "comments.json").write_text(json.dumps(list(comments)))
        (state / "refuse").write_text("".join(f"{p}\n" for p in refuse))
        for name in ("calls", "posted-body", "posted-on", "unreadable"):
            (state / name).unlink(missing_ok=True)
        if unreadable:
            (state / "unreadable").touch()
        head = git(repo, "rev-parse", "HEAD")
        env = {
            "PATH": f"{fake}:{os.environ['PATH']}",
            "D": str(state),
            "GITHUB_REPOSITORY": "o/r",
            "SDLC_CLAUDE_MD": str(tmp_path / "none.md"),
        }
        cmd = ["bash", str(SCRIPT), "7", "main", head, branch, title]
        result = run(cmd, cwd=repo, env=env)
        read = lambda n: (state / n).read_text() if (state / n).exists() else ""  # noqa: E731
        return result, read("posted-body"), read("posted-on").split()

    return repo, go


def test_a_small_chore_gets_no_thread(thread):
    repo, go = thread
    commit(repo, "tidy", {"src/app.py": "v2\n"})
    result, body, _ = go()
    assert result.returncode == 0 and body == "" and "nothing to ask" in result.stdout


def test_a_chore_over_the_cap_gets_one_thread_the_decider_reads(thread):
    repo, go = thread
    commit(repo, "big", {"src/app.py": "".join(f"{i}\n" for i in range(50))})
    result, body, on = go()
    assert result.returncode == 0, result.stderr
    assert body.startswith("**Chore over cap: needs approval.** This chore changes 51 line(s)")
    assert "Approved: <name>, <date>" in body and "/sdlc-intent" in body
    assert "<!-- chore-cap: " in body and on == ["src/app.py"]
    assert not body.startswith("**Important"), "no review finding: descopes-decided.sh holds it"


def test_the_same_size_isnt_asked_twice_but_a_new_one_is(thread):
    repo, go = thread
    commit(repo, "big", {"src/app.py": "".join(f"{i}\n" for i in range(50))})
    _, body, _ = go()
    earlier = {"user": {"login": "github-actions[bot]"}, "body": body}
    result, again, _ = go([earlier])
    assert result.returncode == 0 and again == "" and "already has its thread" in result.stdout
    _, quoted, _ = go([{**earlier, "user": {"login": "claude[bot]"}}])
    assert quoted != "", "a quoted marker from another login doesn't count"
    commit(repo, "bigger", {"src/app.py": "".join(f"{i}\n" for i in range(60))})
    _, new, _ = go([earlier])
    assert new != "" and new != body


@pytest.mark.parametrize(
    ("branch", "title", "path"),
    [
        ("chore/tidy", "chore: tidy", ".sdlc/hooks/gate.sh"),  # guarded: never approvable
        ("chore/tidy", "fix: tidy", "src/app.py"),  # title is wrong
        ("fix/tidy", "fix: tidy", "src/app.py"),  # not a chore branch
        ("main", "chore: x", "src/app.py"),
    ],
)
def test_no_thread_where_a_person_cant_approve_it(thread, branch, title, path):
    repo, go = thread
    commit(repo, "big", {path: "".join(f"{i}\n" for i in range(60))})
    result, body, _ = go(branch=branch, title=title)
    assert result.returncode == 0 and body == ""


@pytest.mark.parametrize("branch", ["chore/sync-sdlc-0a1b2c3", "chore/sdlc-trial-0a1b2c3"])
def test_a_sync_or_trial_branch_gets_no_thread(thread, branch):
    repo, go = thread
    commit(repo, "sync", {"src/app.py": "".join(f"{i}\n" for i in range(90))})
    result, body, _ = go(branch=branch)
    assert result.returncode == 0 and body == ""


def test_it_tries_the_next_file_and_fails_when_none_takes_it(thread):
    repo, go = thread
    commit(repo, "big", {f"src/f{i}.py": "x\n" for i in range(4)})
    result, _, on = go(refuse=["src/f0.py"])
    assert result.returncode == 0 and on == ["src/f1.py"]
    result, _, _ = go(refuse=[f"src/f{i}.py" for i in range(4)])
    assert result.returncode == 1 and "couldn't post" in result.stderr


def test_it_fails_closed_when_the_comments_cant_be_read(thread):
    repo, go = thread
    commit(repo, "big", {"src/app.py": "".join(f"{i}\n" for i in range(50))})
    result, body, _ = go(unreadable=True)
    assert result.returncode == 1 and body == ""


def test_usage():
    assert run(["bash", str(SCRIPT), "7", "main"]).returncode == 2
    assert run(["bash", str(SCRIPT), "x", "main", "a" * 40, "chore/x"]).returncode == 2


def test_its_thread_is_the_one_descopes_decided_reads():
    script = SCRIPT.read_text()
    decided = (REPO / ".sdlc/scripts/descopes-decided.sh").read_text()
    assert (
        "Chore over cap: needs approval" in script and "Chore over cap: needs approval" in decided
    )
    assert "CI_BOT:-github-actions[bot]" in script and "CI_BOT:-github-actions[bot]" in decided
    assert synced(".sdlc/scripts/chore-thread.sh") and synced(".sdlc/scripts/check-chore.sh")
    for name in ("chore-thread.sh", "check-chore.sh"):
        mode = run(["git", "ls-files", "-s", f".sdlc/scripts/{name}"]).stdout
        assert mode.startswith("100755"), mode
