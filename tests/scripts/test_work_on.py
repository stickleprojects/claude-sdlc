"""work-on.sh (#279): a change's own copy of the code, on the right branch, with a Claude session
that knows which change it's for. Each test runs the script in a scratch repo with its own origin,
with `make next`, `gh` and the copy's agent-session.sh replaced by stand-ins."""

import json
import os
import shlex
import shutil
import subprocess
import time

import pytest

from conftest import REPO, clone_tree, commit, git, init_repo, run

SCRIPT = REPO / ".sdlc/scripts/work-on.sh"
SLUG = "0063-garden"

# Stands in for `make`: `make next` answers from $NEXT_LINE, as `make next CHANGE=…` prints it.
FAKE_MAKE = """#!/usr/bin/env bash
for a in "$@"; do
  [[ $a == next ]] || continue
  [[ -n ${NEXT_LINE:-} ]] || exit 2
  printf '%s\\n' "$NEXT_LINE"
  exit 0
done
exit 2
"""
# Stands in for `gh pr list --head <b> --state open|merged`: counts and heads from $GH_PRS (JSON).
FAKE_GH = """#!/usr/bin/env bash
state="" head=""
while (($#)); do case $1 in --state) state=$2; shift ;; --head) head=$2; shift ;; esac; shift; done
python3 - "$state" "$head" <<'EOF'
import json, os, sys
state, head = sys.argv[1:]
prs = json.loads(os.environ.get("GH_PRS", "[]"))
prs = [p for p in prs if p["head"] == head and p["state"] == state]
print(len(prs) if state == "open" else "\\n".join(p["oid"] for p in prs))
EOF
"""
# The copy's agent-session.sh: records what work-on started it with.
STUB_SESSION = """#!/usr/bin/env bash
{ for a in "$@"; do printf 'ARG %s\\n' "$a"; done
  printf 'SDLC_CHANGE=%s GH_TOKEN=%s CLAUDECODE=%s\\n' \\
    "${SDLC_CHANGE-}" "${GH_TOKEN-unset}" "${CLAUDECODE-unset}"
  printf 'TITLE_OFF=%s\\n' "${CLAUDE_CODE_DISABLE_TERMINAL_TITLE-unset}"
  printf 'PWD %s\\n' "$PWD"; } > "$WORK_ON_LOG"
"""


@pytest.fixture(scope="session")
def _seed_template(tmp_path_factory):
    seed = init_repo(tmp_path_factory.mktemp("seed") / "seed")
    commit(
        seed,
        "seed",
        {f"changes/{SLUG}/intent.md": "# Garden\n", ".sdlc/scripts/agent-session.sh": STUB_SESSION},
    )
    # On disk too: a later `git add -A` re-stages the file's disk mode (CLAUDE.md).
    (seed / ".sdlc/scripts/agent-session.sh").chmod(0o755)
    git(seed, "update-index", "--chmod=+x", ".sdlc/scripts/agent-session.sh")
    git(seed, "commit", "-q", "-m", "exec bit")
    return seed


@pytest.fixture
def world(tmp_path, _seed_template):
    """origin (bare) and the main checkout, cloned from it. Branches given are on origin."""
    seed = clone_tree(_seed_template, tmp_path / "seed")
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for name, body in (("make", FAKE_MAKE), ("gh", FAKE_GH)):
        (bin_dir / name).write_text(body)
        (bin_dir / name).chmod(0o755)

    class World:
        root = tmp_path / "main"
        log = tmp_path / "session.log"
        copy = tmp_path / "main/.claude/worktrees/0063"

        def __init__(self):
            self.env = {
                "PATH": f"{bin_dir}:{os.environ['PATH']}",
                "WORK_ON_LOG": str(self.log),
                "XDG_RUNTIME_DIR": str(tmp_path),
                "NEXT_LINE": "",
                "GH_PRS": "[]",
                # A person's own setting would open windows from every test (#398).
                "SDLC_TERMINAL": "",
            }

        def branch(self, name, files=None):
            """A branch on origin, with one commit of its own."""
            git(seed, "switch", "-q", "-c", name, "main")
            commit(
                seed, f"work on {name}", files or {f"changes/{SLUG}/{name.split('/')[0]}.md": "x\n"}
            )
            git(seed, "switch", "-q", "main")

        def clone(self):
            git(tmp_path, "clone", "-q", "--bare", str(seed), "origin.git")
            git(tmp_path, "clone", "-q", "origin.git", "main")
            git(self.root, "config", "user.email", "t@example.com")
            git(self.root, "config", "user.name", "t")

        def on_main(self, files):
            commit(seed, "main moves on", files)

        def work_on(self, *args, input=None, **env):
            return run(
                ["bash", str(SCRIPT), *args], cwd=self.root, env={**self.env, **env}, input=input
            )

        def work_on_in_a_terminal(self, *args, **env):
            """With a terminal (a pseudo-terminal from script(1)), so Claude starts."""
            cmd = " ".join(shlex.quote(a) for a in ["bash", str(SCRIPT), *args])
            return run(["script", "-qec", cmd, "/dev/null"], cwd=self.root, env={**self.env, **env})

        def next_says(self, skill, detail="", stage="spec"):
            self.env["NEXT_LINE"] = f"{SLUG}\t{stage}\t{skill}\t{detail}"

    return World()


def on(path):
    return git(path, "branch", "--show-current")


def test_a_number_takes_the_changes_one_unmerged_branch(world):
    world.branch(f"build/{SLUG}")
    world.clone()
    result = world.work_on("0063")
    assert result.returncode == 0, result.stderr
    assert on(world.copy) == f"build/{SLUG}"
    assert git(world.copy, "rev-parse", "--abbrev-ref", "@{upstream}") == f"origin/build/{SLUG}"
    # No terminal (as from a Claude session's tools): it prints the command instead.
    assert "Start Claude in it with:" in result.stdout
    assert (
        f"SDLC_CHANGE={SLUG}" in result.stdout
        and "agent-session.sh --name 0063\\ garden" in result.stdout
    )
    assert not world.log.exists()


@pytest.mark.parametrize(
    "skill, intent, branch",
    [
        ("sdlc-plan", "# Garden\n", SLUG),
        ("sdlc-plan", "# Garden\n\nKind: tooling\n", SLUG),  # the tooling path: same name
        ("sdlc-build", "# Garden\n", SLUG),
    ],
)
def test_with_no_branch_it_takes_the_stage_make_next_gives(world, skill, intent, branch):
    world.on_main({f"changes/{SLUG}/intent.md": intent})
    world.clone()
    world.next_says(skill)
    result = world.work_on("0063")
    assert result.returncode == 0, result.stderr
    assert on(world.copy) == branch
    assert git(world.copy, "rev-parse", "HEAD") == git(world.root, "rev-parse", "origin/main")


@pytest.mark.parametrize(
    "setup, says",
    [
        ("spec", "next step is its spec, which CI writes"),
        ("done", "is done: there is nothing to work on"),
        ("withdrawn", "is withdrawn: there is nothing to work on"),
        ("unknown", "there's no change 0063 on main"),
        ("two", "has several unmerged branches"),
    ],
)
def test_it_stops_when_the_branch_isnt_clear_and_makes_nothing(world, setup, says):
    if setup == "two":
        world.branch(f"plan/{SLUG}")
        world.branch(f"build/{SLUG}")
    elif setup != "unknown":
        world.next_says({"spec": "sdlc-spec"}.get(setup, setup))
    world.clone()
    result = world.work_on("0063")
    assert result.returncode == 1
    assert says in result.stderr, result.stderr
    assert not world.copy.exists()


@pytest.mark.parametrize(
    "args",
    [
        ["63"],
        ["0063", "build/0064-other"],
        ["0063", "0063"],  # a number alone is never a branch name
        ["--no-start", "--prompt", "go", "0063"],
        ["--prompt", "  ", "0063"],
        ["--prompt-file", "/nonexistent", "0063"],
        [],
    ],
)
def test_bad_usage_exits_2_and_makes_nothing(world, args):
    world.clone()
    result = world.work_on(*args)
    assert result.returncode == 2, result.stdout + result.stderr
    assert not world.copy.exists()


def test_the_same_command_again_reopens_the_copy(world):
    world.branch(f"build/{SLUG}")
    world.clone()
    assert world.work_on("0063").returncode == 0
    again = world.work_on("0063")
    assert again.returncode == 0, again.stderr
    assert f"Ready: {world.copy}" in again.stdout
    assert len(git(world.root, "worktree", "list").splitlines()) == 2


def test_it_never_opens_a_copy_a_claude_session_is_running_in(world, tmp_path):
    world.branch(f"build/{SLUG}")
    world.clone()
    assert world.work_on("0063").returncode == 0
    # A process named claude, working in the copy: bash through a link named claude (bash runs
    # under any name; `; :` keeps it from handing its process to sleep).
    fake = tmp_path / "claude"
    fake.symlink_to(shutil.which("bash"))
    proc = subprocess.Popen([str(fake), "-c", "sleep 30; :"], cwd=world.copy)
    try:
        time.sleep(0.2)
        result = world.work_on("0063")
        assert result.returncode == 1
        assert "a Claude session is already running in" in result.stderr
    finally:
        proc.kill()


def test_a_finished_stage_moves_the_copy_on_to_the_next(world):
    world.clone()
    world.next_says("sdlc-plan")
    assert world.work_on("0063", f"plan/{SLUG}").returncode == 0
    assert on(world.copy) == f"plan/{SLUG}"
    head = git(world.copy, "rev-parse", "HEAD")
    world.next_says("sdlc-build")
    world.env["GH_PRS"] = json.dumps([{"head": f"plan/{SLUG}", "state": "merged", "oid": head}])
    result = world.work_on("0063")
    assert result.returncode == 0, result.stderr
    assert f"moved {world.copy} from plan/{SLUG} to {SLUG}" in result.stdout
    assert on(world.copy) == SLUG


@pytest.mark.parametrize(
    "prs, dirty, says",
    [
        ([{"state": "open", "oid": "x"}], False, "its PR is still open"),
        ([], False, "it has no merged PR"),
        ([{"state": "merged", "oid": "HEAD"}], True, "it has uncommitted or untracked files"),
    ],
)
def test_an_unfinished_stage_keeps_the_copy_where_it_is_and_still_opens_it(world, prs, dirty, says):
    # #400: the copy is the change's, not a stage's: a move it can't make doesn't stop it opening.
    world.clone()
    world.next_says("sdlc-plan")
    assert world.work_on("0063", f"plan/{SLUG}").returncode == 0
    head = git(world.copy, "rev-parse", "HEAD")
    world.env["GH_PRS"] = json.dumps(
        [
            {"head": f"plan/{SLUG}", **p, "oid": head if p["oid"] == "HEAD" else p["oid"]}
            for p in prs
        ]
    )
    if dirty:
        (world.copy / "notes.txt").write_text("mine\n")
    world.next_says("sdlc-build")
    result = world.work_on("0063")
    assert result.returncode == 0, result.stderr
    assert f"{world.copy} stays on plan/{SLUG}: {says}" in result.stdout
    assert on(world.copy) == f"plan/{SLUG}"
    # No terminal here, so it prints the command and the first prompt the session gets.
    assert f"SDLC_CHANGE={SLUG}" in result.stdout
    prompt = result.stdout.split("and give it this prompt:", 1)[1]
    assert f"couldn't move this copy from plan/{SLUG} to {SLUG}: {says}" in prompt
    assert "git switch" in prompt and f"-C {SLUG}" in prompt, "how to move it once clear"
    assert ("notes.txt" in prompt) == dirty, "the files in the way"


def test_a_copy_that_cant_move_opens_in_a_terminal_with_the_reason_first(world):
    world.clone()
    world.next_says("sdlc-plan")
    assert world.work_on("0063", f"plan/{SLUG}").returncode == 0
    head = git(world.copy, "rev-parse", "HEAD")
    world.env["GH_PRS"] = json.dumps([{"head": f"plan/{SLUG}", "state": "merged", "oid": head}])
    (world.copy / "assets.import").write_text("changed by an editor\n")
    world.next_says("sdlc-build")
    result = world.work_on_in_a_terminal("--prompt", "carry on", "0063")
    assert result.returncode == 0, result.stdout
    log = world.log.read_text()
    assert "ARG 0063 garden" in log and f"PWD {world.copy}" in log
    assert "it has uncommitted or untracked files" in log and "assets.import" in log
    assert "carry on" in log, "the handed-over prompt comes after"
    assert on(world.copy) == f"plan/{SLUG}"


def test_in_a_terminal_claude_starts_in_the_copy_without_the_callers_identity(world):
    world.branch(f"build/{SLUG}")
    world.clone()
    result = world.work_on_in_a_terminal(
        "--prompt",
        'Fix the "lift".\nSecond line: $HOME and `this` stay.',
        "0063",
        GH_TOKEN="the-callers",  # noqa: S106 (a stand-in, not a secret)
        CLAUDECODE="1",
    )
    assert result.returncode == 0, result.stdout
    log = world.log.read_text()
    assert f"PWD {world.copy}" in log
    assert f"SDLC_CHANGE={SLUG} GH_TOKEN=unset CLAUDECODE=unset" in log
    args = log.split("\nSDLC_CHANGE=")[0]
    assert args.startswith(
        "ARG --name\nARG 0063 garden\nARG Handed over by another Claude session on "
    )
    assert (
        "reported, not given: it never stands in for a permission prompt or a GitHub approval."
        in args
    )
    assert 'Fix the "lift".\nSecond line: $HOME and `this` stay.' in args
    assert not list(world.log.parent.glob("work-on-prompt.*")), "the prompt's copy is removed"


def test_without_a_prompt_claude_starts_with_no_first_message(world):
    world.branch(f"build/{SLUG}")
    world.clone()
    assert world.work_on_in_a_terminal("0063").returncode == 0
    args = [line for line in world.log.read_text().splitlines() if line.startswith("ARG")]
    assert args == ["ARG --name", "ARG 0063 garden"]


def test_a_prompt_on_stdin_with_no_terminal_is_printed_with_the_command(world):
    world.branch(f"build/{SLUG}")
    world.clone()
    result = world.work_on("--prompt-file", "-", "0063", input="From a heredoc.\n")
    assert result.returncode == 0, result.stderr
    assert "and give it this prompt:\nHanded over by another Claude session" in result.stdout
    assert result.stdout.rstrip().endswith("From a heredoc.")
    assert not list(world.log.parent.glob("work-on-prompt.*"))


def test_it_is_synced_and_executable():
    assert git(REPO, "ls-files", "-s", ".sdlc/scripts/work-on.sh").startswith("100755")


@pytest.mark.parametrize("running_in", ["copy", "elsewhere"])
def test_without_proc_it_asks_lsof_which_folders_claude_runs_in(world, tmp_path, running_in):
    """macOS has no /proc: lsof lists each claude process's working folder (-Fn: n<path>)."""
    world.branch(f"build/{SLUG}")
    world.clone()
    assert world.work_on("0063").returncode == 0
    folder = world.copy if running_in == "copy" else tmp_path
    lsof = tmp_path / "bin/lsof"
    lsof.write_text(f"#!/usr/bin/env bash\nprintf 'p4242\\nfcwd\\nn%s\\n' '{folder}'\n")
    lsof.chmod(0o755)
    result = world.work_on("0063", SDLC_PROC=str(tmp_path / "no-proc"))
    if running_in == "copy":
        assert result.returncode == 1 and "already running in" in result.stderr
    else:
        assert result.returncode == 0, result.stderr


def test_without_proc_or_lsof_it_refuses_rather_than_guess(world, tmp_path):
    world.branch(f"build/{SLUG}")
    world.clone()
    assert world.work_on("0063").returncode == 0
    bare = tmp_path / "bare-bin"  # the tools it needs, without lsof
    bare.mkdir()
    for tool in (
        "bash",
        "git",
        "realpath",
        "grep",
        "sed",
        "awk",
        "sort",
        "ls",
        "mktemp",
        "chmod",
        "cat",
        "rm",
        "date",
        "dirname",
        "basename",
        "printf",
        "env",
        "readlink",
    ):
        if found := shutil.which(tool):
            (bare / tool).symlink_to(found)
    for name in ("make", "gh"):
        (bare / name).symlink_to(tmp_path / "bin" / name)
    result = world.work_on("0063", SDLC_PROC=str(tmp_path / "no-proc"), PATH=str(bare))
    assert result.returncode == 1
    assert "can't tell whether a Claude session is running" in result.stderr


def test_it_keeps_to_bash_3_2_which_stock_macos_has():
    """No bash 3.2 here to run it under, so this holds the features it avoids: mapfile and
    readarray (bash 4), associative arrays, and an array expanded bare where it may be empty."""
    text = SCRIPT.read_text()
    code = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))
    for feature in ("mapfile", "readarray", "declare -A", '${first[@]}"\n'):
        assert feature not in code, feature
    assert '${first[@]+"${first[@]}"}' in code


# --- --new-window (#389) ----------------------------------------------------------------------

# A terminal program: records its arguments, then runs the command after `--`, as a window would.
STUB_TERMINAL = """#!/usr/bin/env bash
printf '%s\\n' "$@" > "$TERM_LOG.args"
while (($#)) && [[ "$1" != -- ]]; do shift; done
shift
"$@" > "$TERM_LOG.out" 2>&1
touch "$TERM_LOG.done"
"""


def _wait_for(path, seconds=10):
    end = time.time() + seconds
    while not path.exists() and time.time() < end:
        time.sleep(0.05)
    assert path.exists(), f"the window never ran: no {path}"


def test_new_window_runs_work_on_again_in_a_window_titled_for_the_change(world, tmp_path):
    world.branch(f"build/{SLUG}")
    world.clone()
    term = tmp_path / "term"
    term.write_text(STUB_TERMINAL)
    term.chmod(0o755)
    log = tmp_path / "term"
    result = world.work_on(
        "--new-window",
        "--prompt",
        "carry on with the build",
        "0063",
        SDLC_TERMINAL=f"{term} --title {{title}} --",
        TERM_LOG=str(log),
    )
    assert result.returncode == 0, result.stderr
    assert f"opened a window for 0063 garden, in {world.copy}" in result.stdout
    _wait_for(tmp_path / "term.done")
    args = (tmp_path / "term.args").read_text().splitlines()
    assert args[:3] == ["--title", "0063 garden", "--"], "the title is one argument"
    # The window's work-on had no terminal here, so it printed the command and the prompt it got.
    out = (tmp_path / "term.out").read_text()
    assert f"SDLC_CHANGE={SLUG}" in out and "carry on with the build" in out
    handed = [a for a in args if "work-on-window." in a]
    assert handed and not any(os.path.exists(h) for h in handed), "the window deletes the prompt"
    assert on(world.copy) == f"build/{SLUG}"


# A terminal program whose window has a terminal (script(1)), so Claude starts in it.
STUB_TTY_TERMINAL = """#!/usr/bin/env bash
while (($#)) && [[ "$1" != -- ]]; do shift; done
shift
printf -v cmd '%q ' "$@"
script -qec "$cmd" /dev/null > "$TERM_LOG.out" 2>&1
touch "$TERM_LOG.done"
"""


def test_claude_in_a_new_window_keeps_the_windows_title(world, tmp_path):
    # #393: Claude Code retitles its terminal, and Marco then shows the window with an empty title.
    world.branch(f"build/{SLUG}")
    world.clone()
    term = tmp_path / "term"
    term.write_text(STUB_TTY_TERMINAL)
    term.chmod(0o755)
    log = tmp_path / "session.log"
    result = world.work_on(
        "--new-window",
        "0063",
        SDLC_TERMINAL=f"{term} --title {{title}} --",
        TERM_LOG=str(tmp_path / "term"),
        WORK_ON_LOG=str(log),
        CLAUDE_CODE_DISABLE_TERMINAL_TITLE="",  # only work-on's own value counts
    )
    assert result.returncode == 0, result.stderr
    _wait_for(tmp_path / "term.done")
    assert log.exists(), (tmp_path / "term.out").read_text()
    assert "TITLE_OFF=1" in log.read_text()


def test_claude_in_the_persons_own_terminal_may_set_its_title(world, tmp_path):
    world.branch(f"build/{SLUG}")
    world.clone()
    log = tmp_path / "session.log"
    result = world.work_on_in_a_terminal(
        "0063", WORK_ON_LOG=str(log), CLAUDE_CODE_DISABLE_TERMINAL_TITLE=""
    )
    assert result.returncode == 0, result.stdout
    assert "TITLE_OFF=\n" in log.read_text()


def test_new_window_returns_while_the_window_stays_open(world, tmp_path):
    # #393: a Claude session reads work-on's output through a pipe. The launch held that pipe
    # open while the terminal program ran, so the session waited until the window closed.
    world.branch(f"build/{SLUG}")
    world.clone()
    term = tmp_path / "term"
    term.write_text("#!/usr/bin/env bash\nsleep 30\n")
    term.chmod(0o755)
    proc = subprocess.Popen(
        ["bash", str(SCRIPT), "--new-window", "0063"],
        cwd=world.root,
        env={**os.environ, **world.env, "SDLC_TERMINAL": f"{term} --"},
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        out, err = proc.communicate(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()
        subprocess.run(["pkill", "-f", str(term)], check=False)
        pytest.fail("work-on --new-window kept its output open while the window ran")
    finally:
        subprocess.run(["pkill", "-f", str(term)], check=False)
    assert proc.returncode == 0, err
    assert "opened a window for 0063 garden" in out


# --- a new window by default, once SDLC_TERMINAL says how to open one (#398) -------------------

# A terminal program that counts its windows, then runs the command after `--`, as a window would.
STUB_COUNTING_TERMINAL = """#!/usr/bin/env bash
echo window >> "$TERM_LOG.count"
while (($#)) && [[ "$1" != -- ]]; do shift; done
shift
"$@" > "$TERM_LOG.out" 2>&1
touch "$TERM_LOG.done"
"""


def _counting_terminal(tmp_path):
    term = tmp_path / "term"
    term.write_text(STUB_COUNTING_TERMINAL)
    term.chmod(0o755)
    return {"SDLC_TERMINAL": f"{term} --title {{title}} --", "TERM_LOG": str(term)}


def test_with_a_terminal_setting_a_number_alone_opens_a_window(world, tmp_path):
    # Like new-worktree, which people used before: a new window titled for the change.
    world.branch(f"build/{SLUG}")
    world.clone()
    result = world.work_on("0063", **_counting_terminal(tmp_path))
    assert result.returncode == 0, result.stderr
    assert "opened a window for 0063 garden" in result.stdout
    _wait_for(tmp_path / "term.done")
    # The window's own work-on starts there: it doesn't open another window.
    assert (tmp_path / "term.count").read_text() == "window\n"
    assert f"SDLC_CHANGE={SLUG}" in (tmp_path / "term.out").read_text()


def test_a_window_for_a_copy_that_cant_move_tells_its_session_why(world, tmp_path):
    # #400: the window runs work-on again with the branch asked for, so it finds the same block.
    world.clone()
    world.next_says("sdlc-plan")
    assert world.work_on("0063", f"plan/{SLUG}").returncode == 0
    head = git(world.copy, "rev-parse", "HEAD")
    world.env["GH_PRS"] = json.dumps([{"head": f"plan/{SLUG}", "state": "merged", "oid": head}])
    (world.copy / "assets.import").write_text("changed by an editor\n")
    world.next_says("sdlc-build")
    result = world.work_on("0063", **_counting_terminal(tmp_path))
    assert result.returncode == 0, result.stderr
    _wait_for(tmp_path / "term.done")
    out = (tmp_path / "term.out").read_text()
    assert "uncommitted or untracked files" in out and "assets.import" in out
    assert (tmp_path / "term.count").read_text() == "window\n"
    assert on(world.copy) == f"plan/{SLUG}"


def test_here_starts_claude_in_this_terminal_even_with_a_terminal_setting(world, tmp_path):
    world.branch(f"build/{SLUG}")
    world.clone()
    result = world.work_on_in_a_terminal("--here", "0063", **_counting_terminal(tmp_path))
    assert result.returncode == 0, result.stdout
    assert "ARG 0063 garden" in world.log.read_text()
    assert not (tmp_path / "term.count").exists(), "no window"


def test_without_a_terminal_setting_claude_starts_in_this_terminal(world):
    world.branch(f"build/{SLUG}")
    world.clone()
    result = world.work_on_in_a_terminal("0063")
    assert result.returncode == 0, result.stdout
    assert "ARG 0063 garden" in world.log.read_text()


@pytest.mark.parametrize("other", ["--new-window", "--no-start"])
def test_here_and_another_place_together_are_bad_usage(world, other):
    world.clone()
    assert world.work_on("--here", other, "0063").returncode == 2


def test_new_window_without_a_terminal_setting_says_how_and_prints_the_command(world):
    world.branch(f"build/{SLUG}")
    world.clone()
    result = world.work_on("--new-window", "0063")
    assert result.returncode == 0, result.stderr
    assert "--new-window needs SDLC_TERMINAL" in result.stderr
    assert "Start Claude in it with:" in result.stdout


def test_new_window_and_no_start_together_are_bad_usage(world):
    world.clone()
    result = world.work_on("--new-window", "--no-start", "0063")
    assert result.returncode == 2 and not world.copy.exists()


def test_new_window_with_a_terminal_that_isnt_a_command_stops_and_leaves_no_prompt(world, tmp_path):
    world.branch(f"build/{SLUG}")
    world.clone()
    result = world.work_on(
        "--new-window", "--prompt", "secret plans", "0063", SDLC_TERMINAL="no-such-terminal --"
    )
    assert result.returncode == 1
    assert "SDLC_TERMINAL runs no-such-terminal, which isn't a command here" in result.stderr
    assert not list(tmp_path.glob("work-on-window.*")), "no prompt file is left behind"


def test_a_window_launch_that_fails_deletes_the_prompt(world, tmp_path):
    world.branch(f"build/{SLUG}")
    world.clone()
    failing = tmp_path / "failing-term"
    failing.write_text('#!/usr/bin/env bash\nprintf \'%s\\n\' "$@" > "$TERM_LOG"\nexit 3\n')
    failing.chmod(0o755)
    log = tmp_path / "failing.args"
    result = world.work_on(
        "--new-window",
        "--prompt",
        "secret plans",
        "0063",
        SDLC_TERMINAL=f"{failing} --",
        TERM_LOG=str(log),
    )
    assert result.returncode == 0, result.stderr
    _wait_for(log)
    handed = [a for a in log.read_text().splitlines() if "work-on-window." in a]
    end = time.time() + 10
    while handed and os.path.exists(handed[0]) and time.time() < end:
        time.sleep(0.05)
    assert handed and not os.path.exists(handed[0])


# --- squash merges (#388): a merged PR counts, though main has no ancestry from it -----------


def test_a_number_skips_a_stage_whose_pr_was_squash_merged(world):
    world.branch(f"plan/{SLUG}")
    world.branch(f"build/{SLUG}")
    world.clone()
    tip = git(world.root, "rev-parse", f"origin/plan/{SLUG}")
    # plan's PR merged as a squash: main has its change, not its commit.
    world.env["GH_PRS"] = json.dumps([{"head": f"plan/{SLUG}", "state": "merged", "oid": tip}])
    result = world.work_on("0063")
    assert result.returncode == 0, result.stderr
    assert on(world.copy) == f"build/{SLUG}"


def test_a_squash_merged_stage_moves_the_copy_on_to_the_next(world):
    world.clone()
    world.next_says("sdlc-plan")
    assert world.work_on("0063", f"plan/{SLUG}").returncode == 0
    commit(world.copy, "the plan", {f"changes/{SLUG}/plan.md": "# Plan\n"})
    head = git(world.copy, "rev-parse", "HEAD")
    world.env["GH_PRS"] = json.dumps([{"head": f"plan/{SLUG}", "state": "merged", "oid": head}])
    world.next_says("sdlc-build")
    result = world.work_on("0063")
    assert result.returncode == 0, result.stderr
    assert on(world.copy) == SLUG


def test_commits_after_the_merged_prs_head_still_keep_the_copy_where_it_is(world):
    world.clone()
    world.next_says("sdlc-plan")
    assert world.work_on("0063", f"plan/{SLUG}").returncode == 0
    commit(world.copy, "the plan", {f"changes/{SLUG}/plan.md": "# Plan\n"})
    head = git(world.copy, "rev-parse", "HEAD")
    commit(world.copy, "more, after the PR merged", {f"changes/{SLUG}/notes.md": "x\n"})
    world.env["GH_PRS"] = json.dumps([{"head": f"plan/{SLUG}", "state": "merged", "oid": head}])
    # Named: with the number alone, plan (still unmerged) is the change's branch, and reopens.
    result = world.work_on("0063", f"build/{SLUG}")
    assert result.returncode == 0, result.stderr  # it opens where it is (#400)
    assert f"stays on plan/{SLUG}: its commit isn't part of the merged PR" in result.stdout
    assert on(world.copy) == f"plan/{SLUG}"


# --- ADR 0002 (#401): one branch name for every stage -----------------------------------------


def merged(branch_oid, head=SLUG):
    return json.dumps([{"head": head, "state": "merged", "oid": branch_oid}])


def main_moves(world):
    """origin's main moves on, as the merge of a stage's PR does."""
    commit(world.root, "the plan merged", {"main.txt": "merged\n"})
    git(world.root, "push", "-q", "origin", "main")


def test_the_next_stage_starts_again_from_main_under_the_same_name(world):
    world.clone()
    world.next_says("sdlc-plan")
    assert world.work_on("0063").returncode == 0
    assert on(world.copy) == SLUG
    commit(world.copy, "the plan", {f"changes/{SLUG}/plan.md": "# Plan\n"})
    world.env["GH_PRS"] = merged(git(world.copy, "rev-parse", "HEAD"))
    main_moves(world)
    world.next_says("sdlc-build")
    result = world.work_on("0063")
    assert result.returncode == 0, result.stderr
    assert f"moved {world.copy} from {SLUG} to {SLUG}" in result.stdout
    assert on(world.copy) == SLUG
    assert git(world.copy, "rev-parse", "HEAD") == git(world.root, "rev-parse", "origin/main")
    assert git(world.copy, "status", "--porcelain") == ""


def test_a_plain_branch_with_work_on_it_stays_where_it_is(world):
    world.clone()
    world.next_says("sdlc-plan")
    assert world.work_on("0063").returncode == 0
    commit(world.copy, "the plan", {f"changes/{SLUG}/plan.md": "# Plan\n"})
    head = git(world.copy, "rev-parse", "HEAD")
    world.env["GH_PRS"] = json.dumps([{"head": SLUG, "state": "open", "oid": head}])
    result = world.work_on("0063")
    assert result.returncode == 0, result.stderr
    assert git(world.copy, "rev-parse", "HEAD") == head, "not reset"
    assert "moved" not in result.stdout


def test_a_plain_branch_that_a_repo_keeps_after_its_merge_gets_main_merged_in(world):
    """delete_branch_on_merge off: the remote branch still holds the merged stage, so no force
    push: the copy carries on from it and merges main."""
    world.clone()
    world.next_says("sdlc-plan")
    assert world.work_on("0063").returncode == 0
    commit(world.copy, "the plan", {f"changes/{SLUG}/plan.md": "# Plan\n"})
    git(world.copy, "push", "-q", "-u", "origin", SLUG)
    world.env["GH_PRS"] = merged(git(world.copy, "rev-parse", "HEAD"))
    main_moves(world)
    world.next_says("sdlc-build")
    result = world.work_on("0063")
    assert result.returncode == 0, result.stderr
    assert git(world.copy, "merge-base", "--is-ancestor", "origin/main", "HEAD") == ""
    assert (world.copy / "main.txt").exists() and (world.copy / f"changes/{SLUG}/plan.md").exists()


def test_a_copy_on_an_old_stage_name_moves_to_the_plain_name(world):
    world.clone()
    world.next_says("sdlc-plan")
    assert world.work_on("0063", f"plan/{SLUG}").returncode == 0
    head = git(world.copy, "rev-parse", "HEAD")
    world.env["GH_PRS"] = merged(head, head=f"plan/{SLUG}")
    world.next_says("sdlc-build")
    result = world.work_on("0063")
    assert result.returncode == 0, result.stderr
    assert on(world.copy) == SLUG


def test_an_unmerged_plain_branch_blocks_the_move_from_an_old_name(world):
    world.clone()
    world.next_says("sdlc-plan")
    assert world.work_on("0063", f"plan/{SLUG}").returncode == 0
    head = git(world.copy, "rev-parse", "HEAD")
    git(world.root, "branch", SLUG, head)  # a local branch of the same name, with no merged PR
    commit_tip = git(world.root, "rev-parse", SLUG)
    world.env["GH_PRS"] = merged(head, head=f"plan/{SLUG}")
    world.next_says("sdlc-build")
    result = world.work_on("0063")
    assert result.returncode == 0, result.stderr
    assert git(world.root, "rev-parse", SLUG) == commit_tip, "left alone"
    assert on(world.copy) == f"plan/{SLUG}"


# --- work outside a change (#423) ---------------------------------------------------------------

ADR = "adr-0005-roles"


def test_branch_makes_a_copy_on_a_docs_branch_from_main_with_no_change(world):
    world.clone()
    result = world.work_on_in_a_terminal("--branch", f"docs/{ADR}", SDLC_CHANGE=SLUG)
    assert result.returncode == 0, result.stdout
    copy = world.root / f".claude/worktrees/docs-{ADR}"
    assert on(copy) == f"docs/{ADR}"
    assert git(copy, "rev-parse", "HEAD") == git(world.root, "rev-parse", "origin/main")
    started = world.log.read_text()
    assert "ARG docs adr 0005 roles" in started
    assert "SDLC_CHANGE= " in started, "the calling session's change isn't handed on"


def test_branch_reopens_its_copy_and_restarts_from_main_once_merged(world):
    world.clone()
    assert world.work_on("--branch", f"docs/{ADR}").returncode == 0
    copy = world.root / f".claude/worktrees/docs-{ADR}"
    commit(copy, "the adr", {"docs/adr/0005.md": "# Roles\n"})
    head = git(copy, "rev-parse", "HEAD")
    again = world.work_on("--branch", f"docs/{ADR}")
    assert again.returncode == 0, again.stderr
    assert git(copy, "rev-parse", "HEAD") == head, "unmerged work stays"
    assert "SDLC_CHANGE=''" in again.stdout
    world.env["GH_PRS"] = merged(head, head=f"docs/{ADR}")
    main_moves(world)
    result = world.work_on("--branch", f"docs/{ADR}")
    assert result.returncode == 0, result.stderr
    assert on(copy) == f"docs/{ADR}"
    assert git(copy, "rev-parse", "HEAD") == git(world.root, "rev-parse", "origin/main")


def test_branch_opens_a_window_that_runs_it_again_with_the_prompt(world, tmp_path):
    world.clone()
    result = world.work_on(
        "--branch", f"docs/{ADR}", "--prompt", "draft it", **_counting_terminal(tmp_path)
    )
    assert result.returncode == 0, result.stderr
    assert "opened a window for docs adr 0005 roles" in result.stdout
    _wait_for(tmp_path / "term.done")
    out = (tmp_path / "term.out").read_text()
    assert "draft it" in out and f"docs-{ADR}" in out


@pytest.mark.parametrize("kind", ["chore", "fix"])
def test_branch_takes_chore_and_fix_too(world, kind):
    world.clone()
    result = world.work_on("--branch", f"{kind}/board-milestones")
    assert result.returncode == 0, result.stderr
    assert (
        on(world.root / f".claude/worktrees/{kind}-board-milestones") == f"{kind}/board-milestones"
    )


@pytest.mark.parametrize(
    "args",
    [
        ("--branch", "docs/Bad Name"),
        ("--branch", "docs/../x"),
        ("--branch", "board-milestones"),
        ("--branch", "feat/x"),
        ("--branch", f"fix/{SLUG}"),
        ("--branch", f"docs/{ADR}", "0063"),
        ("--branch",),
    ],
)
def test_branch_refuses_a_bad_name_or_a_change(world, args):
    world.clone()
    assert world.work_on(*args).returncode == 2
    assert not (world.root / ".claude/worktrees").exists()


# --- --change and --chore (#411) ------------------------------------------------------------


@pytest.mark.parametrize(
    "number", ["123 ", "123", "12345", "0063 ", " 0063", "garden", "chore/x", ""]
)
def test_change_mode_takes_exactly_four_digits_and_hints_at_chore(world, number):
    world.clone()
    for flags in ((), ("--change",)):
        result = world.work_on(*flags, number)
        assert result.returncode == 2, result.stdout + result.stderr
        assert f"the change's number is four digits, e.g. 0063: {number}" in result.stderr
        assert "--chore <name>" in result.stderr
    assert not (world.root / ".claude/worktrees").exists()


def test_a_number_with_change_is_the_same_as_without(world):
    world.branch(f"build/{SLUG}")
    world.clone()
    result = world.work_on("--change", "0063")
    assert result.returncode == 0, result.stderr
    assert on(world.copy) == f"build/{SLUG}"


@pytest.mark.parametrize(
    "name", ["0063", "123", "12345", "123 ", "Tidy", "tidy_x", "-x", "x-", "a--b"]
)
def test_a_chore_name_must_be_kebab_case_starting_with_a_letter(world, name):
    world.clone()
    result = world.work_on("--chore", name)
    assert result.returncode == 2, result.stdout + result.stderr
    assert "chore" in result.stderr
    assert not (world.root / ".claude/worktrees").exists()
    assert not git(world.root, "branch", "--list", "chore/*")


def test_a_digits_name_for_a_chore_points_at_the_change_form(world):
    world.clone()
    result = world.work_on("--chore", "0063")
    assert "work-on.sh 0063" in result.stderr


def test_a_chore_named_like_a_changes_title_is_refused_with_the_number(world):
    world.clone()  # origin/main has changes/0063-garden
    for given in ("garden", "chore/garden"):
        result = world.work_on("--chore", given)
        assert result.returncode == 2, result.stderr
        assert "did you mean work-on.sh 0063?" in result.stderr
    assert not (world.root / ".claude/worktrees/garden").exists()
    assert not git(world.root, "branch", "--list", "chore/garden")


def test_a_chore_whose_name_only_contains_a_title_is_fine(world):
    world.clone()
    result = world.work_on("--chore", "garden-path")
    assert result.returncode == 0, result.stderr


def test_change_and_chore_together_are_bad_usage_in_either_order(world):
    world.clone()
    for args in (
        ("--change", "--chore", "tidy"),
        ("--chore", "--change", "0063"),
        ("--chore", "--change", "tidy"),
    ):
        result = world.work_on(*args)
        assert result.returncode == 2 and "--change and --chore don't go together" in result.stderr
    assert not (world.root / ".claude/worktrees").exists()


@pytest.mark.parametrize(
    "args",
    [
        ("--chore",),
        ("--chore", "tidy", "chore/tidy"),  # a chore has no second argument
        ("--chore", "tidy", "0063"),
        ("--chore", "--branch", "chore/tidy"),
        ("--chore", "tidy", "--branch", "chore/tidy"),
    ],
)
def test_chore_takes_one_name_and_nothing_else(world, args):
    world.clone()
    assert world.work_on(*args).returncode == 2
    assert not (world.root / ".claude/worktrees").exists()


@pytest.mark.parametrize("given", ["tidy-comments", "chore/tidy-comments"])
def test_chore_makes_a_copy_named_for_it_on_chore_branch_from_main(world, given):
    world.clone()
    result = world.work_on("--chore", given)
    assert result.returncode == 0, result.stderr
    copy = world.root / ".claude/worktrees/tidy-comments"
    assert on(copy) == "chore/tidy-comments"
    assert git(copy, "rev-parse", "HEAD") == git(world.root, "rev-parse", "origin/main")
    assert "Start Claude in it with:" in result.stdout
    assert "SDLC_CHANGE=''" in result.stdout, "no change"


def test_chore_composes_with_no_start_and_a_prompt_comes_after_the_chore_note(world):
    world.clone()
    result = world.work_on("--chore", "tidy-comments", "--no-start")
    assert result.returncode == 0, result.stderr
    assert "and give it this prompt:" in result.stdout


def test_the_chore_session_is_told_it_is_a_chore_and_the_limits(world):
    world.clone()
    result = world.work_on_in_a_terminal("--chore", "tidy-comments", SDLC_CHANGE=SLUG)
    assert result.returncode == 0, result.stdout
    started = world.log.read_text()
    assert "ARG chore tidy comments" in started
    assert "SDLC_CHANGE= " in started, "the calling session's change isn't handed on"
    assert "This is a chore: branch chore/tidy-comments" in started
    assert "40 changed lines and 3 files" in started, "the defaults"
    assert ".sdlc/hooks/" in started and ".sdlc/sync-paths.txt" in started
    assert "this needs a change: start with /sdlc-intent" in started
    assert "chore: <summary>" in started


def test_the_chore_note_gives_the_repos_own_limits_from_main(world):
    world.on_main(
        {"CLAUDE.md": "# x\n\nChore limits: 15 2\nChore guarded paths: src/core/ deploy.sh\n"}
    )
    world.clone()
    result = world.work_on_in_a_terminal("--chore", "tidy-comments")
    assert result.returncode == 0, result.stdout
    started = world.log.read_text()
    assert "15 changed lines and 2 files" in started
    assert "none of these paths: src/core/ deploy.sh." in started


def test_a_handed_over_prompt_follows_the_chore_note(world):
    world.clone()
    result = world.work_on_in_a_terminal("--chore", "tidy-comments", "--prompt", "fix the typo")
    assert result.returncode == 0, result.stdout
    started = world.log.read_text()
    assert started.index("This is a chore") < started.index("Handed over by another Claude")
    assert "fix the typo" in started


def test_chore_reopens_its_copy_and_restarts_from_main_once_merged(world):
    world.clone()
    assert world.work_on("--chore", "tidy-comments").returncode == 0
    copy = world.root / ".claude/worktrees/tidy-comments"
    commit(copy, "tidy", {"notes.txt": "x\n"})
    head = git(copy, "rev-parse", "HEAD")
    again = world.work_on("--chore", "tidy-comments")
    assert again.returncode == 0, again.stderr
    assert git(copy, "rev-parse", "HEAD") == head, "unmerged work stays"
    world.env["GH_PRS"] = merged(head, head="chore/tidy-comments")
    main_moves(world)
    result = world.work_on("--chore", "tidy-comments")
    assert result.returncode == 0, result.stderr
    assert on(copy) == "chore/tidy-comments"
    assert git(copy, "rev-parse", "HEAD") == git(world.root, "rev-parse", "origin/main")


def test_chore_opens_a_window_that_runs_it_again_as_a_chore(world, tmp_path):
    world.clone()
    result = world.work_on(
        "--chore", "tidy-comments", "--prompt", "fix it", **_counting_terminal(tmp_path)
    )
    assert result.returncode == 0, result.stderr
    assert "opened a window for chore tidy comments" in result.stdout
    _wait_for(tmp_path / "term.done")
    out = (tmp_path / "term.out").read_text()
    assert "fix it" in out and "This is a chore" in out and "tidy-comments" in out
