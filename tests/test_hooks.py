"""Layer 1: the guardrail hooks block and allow exactly what they should."""

import pytest

from conftest import REPO, hook

DEPLOY = "deploy" + "-prod"  # split so this file's own text never trips the gate


@pytest.mark.parametrize(
    ("command", "blocked"),
    [
        (f"make {DEPLOY}", True),
        (f"make {DEPLOY} RELEASE_AUTHORIZED_BY=me", True),
        ("make deploy-dev", False),
        ("git push origin main", True),
        ("git push origin HEAD:main", True),
        ("git push origin master", True),
        ("git push --force origin feat", True),
        ("git push -f origin feat", True),
        ("git push --force-with-lease origin feat", True),
        ("git fetch && git push origin main", True),
        ("cd repo; git push origin main", True),
        ("git push -u origin feat/x", False),
        ("git push -u origin feat/main-fix", False),
        ("git push", False),
        ("git merge -q --no-edit main && git push -q", False),
        ("git switch main && git pull", False),
        ("make check", False),
        # #78: running the target is blocked, however it's reached...
        (f"make -C app {DEPLOY}", True),
        (f"env X=1 make {DEPLOY}", True),
        (f"gmake {DEPLOY}", True),
        (f"$(MAKE) {DEPLOY}", True),
        (f"${{MAKE}} {DEPLOY}", True),
        (f"make -n setup {DEPLOY}", True),  # a dry run too: simpler, and fails safe
        (f"cd app && make {DEPLOY}", True),
        (f'bash -c "make {DEPLOY}"', True),
        (f"sh -c 'cd app && make {DEPLOY}'", True),
        (f'eval "make {DEPLOY}"', True),
        (f"echo {DEPLOY} | xargs make", True),
        (f'echo "$(make {DEPLOY})"', True),
        (f"bash <<'EOF'\nmake {DEPLOY}\nEOF", True),
        (f"cat <<'EOF' | sh\nmake {DEPLOY}\nEOF", True),
        # Review on #86: a quoted target, a line continuation, other interpreters.
        (f'make "{DEPLOY}"', True),
        (f"make '{DEPLOY}'", True),
        (f'make -f Makefile "{DEPLOY}"', True),
        ('make dep"loy-prod"', True),
        (f"make \\\n  {DEPLOY}", True),
        (f"make -C app \\\n {DEPLOY} X=1", True),
        (f"python3 -c \"import os; os.system('make {DEPLOY}')\"", True),
        (f"perl -e 'system(\"make {DEPLOY}\")'", True),
        (f'node -e \'require("child_process").execSync("make {DEPLOY}")\'', True),
        (f"env -S 'make {DEPLOY}'", True),
        (f"awk 'BEGIN {{ system(\"make {DEPLOY}\") }}'", True),
        (f"git status && bash <<'EOF'\nmake {DEPLOY}\nEOF", True),
        # Review round 2: git and gh run strings through config and aliases.
        (f"git -c alias.d='!make {DEPLOY}' d", True),
        (f"git -c core.pager='make {DEPLOY}' log", True),
        (f"git --config-env=core.pager=X log && X='make {DEPLOY}'", True),
        (f"git config alias.d '!make {DEPLOY}' && git d", True),
        (f"gh alias set d --shell 'make {DEPLOY}'", True),
        # Review round 3: other git subcommands and tools that run a string.
        (f"git rebase -x 'make {DEPLOY}' HEAD~1", True),
        (f"git submodule foreach 'make {DEPLOY}'", True),
        (f"git bisect run sh -c 'make {DEPLOY}'", True),
        (f"git grep -O'make {DEPLOY}' foo", True),
        (f"rg --pre 'make {DEPLOY}' x .", True),
        (f"sort --compress-program='make {DEPLOY}' f", True),
        # Review round 4: a text tool piped into something that runs it.
        (f"echo 'make {DEPLOY}' | sh", True),
        (f"printf '%s\\n' 'make {DEPLOY}' | bash", True),
        (f'echo "make {DEPLOY}" | bash -s', True),
        (f"echo 'make {DEPLOY}' | tee >(sh)", True),
        (f"git log -1 --format='make {DEPLOY}' | sh", True),
        # Review round 5: ANSI-C quoting and backslash escapes (brace expansion and a target
        # built from variables are deliberate disguises, out of scope).
        (f"make $'{DEPLOY}'", True),
        (f'make $"{DEPLOY}"', True),
        ("make deploy\\-prod", True),
        ("make dep\\loy-prod", True),
        # Review round 6: variables a text tool runs (GIT_PAGER, GIT_EDITOR, …).
        (f"GIT_PAGER='make {DEPLOY}' git log", True),
        (f'GIT_EDITOR="make {DEPLOY}" git commit', True),
        (f"env PAGER='make {DEPLOY}' git show", True),
        (f"cd app && GIT_SSH_COMMAND='make {DEPLOY}' git log", True),
        (f"GIT_PAGER=sh git log -1 --format='make {DEPLOY}'", True),  # the pager runs the output
        (f"env PAGER=sh git show -s --format='make {DEPLOY}'", True),
        # Review round 7: an unquoted heredoc runs $( and backticks in its body.
        (f"cat <<EOF\n$(make {DEPLOY})\nEOF", True),
        (f"git commit -F - <<EOF\nfix: x `make {DEPLOY}`\nEOF", True),
        (f"cat > notes.md <<EOF\nsee $(date)\nrun make {DEPLOY} later\nEOF", False),
        # Not a text tool, so its heredoc is checked as code: the cost of failing safe.
        (f"python3 - <<'EOF'\nnote = 'make {DEPLOY} needs a human'\nEOF", True),
        # ...and mentioning it isn't.
        (f'git commit -m "fix: the {DEPLOY} gate"', False),
        (f'gh pr create --title t --body "missing targets: make {DEPLOY} (optional)"', False),
        (f"gh pr create --body \"$(cat <<'EOF'\n  make {DEPLOY}  (optional: x)\nEOF\n)\"", False),
        (f"gh api repos/o/r/pulls -F body=@- <<EOF\nmissing: deploy-dev, {DEPLOY}\nEOF", False),
        (f"cat > notes.md <<EOF\nrun make {DEPLOY}\nEOF", False),
        (f"echo 'make {DEPLOY}'", False),
        (f"echo 'make {DEPLOY}' | tee notes.txt | wc -l", False),
        (f'git commit -m "fix: make {DEPLOY} gate" && make check', False),
        (f'git -C repo commit -q -m "fix: make {DEPLOY} gate"', False),
        (f"git --no-pager log --grep 'make {DEPLOY}'", False),
        (f'gh issue comment 1 --body "run make {DEPLOY} later"', False),
        (f"grep -n '{DEPLOY}' Makefile", False),
        (f"grep -n {DEPLOY} Makefile && sed -n 1,5p Makefile", False),
        (f"awk '/{DEPLOY}/' Makefile", False),
        (f"x=$(cat <<<'{DEPLOY}') && make check", False),
        # #88: a quoted string spanning several lines is one string, not a line each.
        (f'gh pr create --body "intro\nrun make {DEPLOY} later\nend"', False),
        (f'git commit -m "fix: the gate\n\nmake {DEPLOY} needs a human"', False),
        (f'gh pr create --body "it\'s fine\nmake {DEPLOY}\nend"', False),  # \' in "…" opens nothing
        (f'git commit -m "say \\"hi\\"\nmake {DEPLOY}\nend"', False),  # escaped quotes stay inside
        (f'bash -c "echo hi\nmake {DEPLOY}"', True),  # not a text tool: checked as code
        (f'echo "notes\nmake {DEPLOY}" | sh', True),  # piped on to a shell
        (f'git commit -m "a\nb" && make {DEPLOY}', True),  # after the string closes
        (f'git commit -m "a\nb"\nmake {DEPLOY}', True),
        (f'echo "unclosed\nmake {DEPLOY}', True),  # a quote that never closes: fail safe
        (f"# don't\nmake {DEPLOY}", True),  # a comment opens no quote
        (f'git commit -m "x\n$(make {DEPLOY})\ny"', True),  # $( runs inside double quotes
    ],
)
def test_production_gate(command, blocked):
    result = hook("production-gate.sh", {"tool_input": {"command": command}})
    assert result.returncode == (2 if blocked else 0), result.stderr
    if blocked:
        assert "Blocked" in result.stderr


@pytest.mark.parametrize(
    ("rel_path", "env", "blocked"),
    [
        (".claude/settings.json", {}, True),
        (".sdlc/hooks/production-gate.sh", {}, True),
        (".git/config", {}, True),
        ("uv.lock", {}, True),
        (".env", {}, True),
        (".env.local", {}, True),
        ("certs/server.pem", {}, True),
        ("tests/test_x.py", {"SDLC_LOCK_TESTS": "1"}, True),
        ("tests/test_x.py", {}, False),
        (".sdlc/src/sdlc/cli.py", {"SDLC_LOCK_TESTS": "1"}, False),
        (".sdlc/skills/intent/SKILL.md", {}, False),
        (".sdlc/docs/roles.md", {}, False),
    ],
)
def test_protect_paths(rel_path, env, blocked):
    payload = {"tool_input": {"file_path": str(REPO / rel_path)}}
    result = hook("protect-paths.sh", payload, env=env)
    assert result.returncode == (2 if blocked else 0), result.stderr


def test_protect_paths_reads_notebook_path():
    payload = {"tool_input": {"notebook_path": str(REPO / ".env")}}
    assert hook("protect-paths.sh", payload).returncode == 2


def test_protect_paths_ignores_tools_without_a_path():
    assert hook("protect-paths.sh", {"tool_input": {}}).returncode == 0


def test_format_hook_never_fails():
    payload = {"tool_input": {"file_path": str(REPO / "does-not-exist.py")}}
    assert hook("format.sh", payload).returncode == 0


MERGE = "gh pr " + "merge"  # split so this file's text never trips the gate
AUTO = "enablePullRequest" + "AutoMerge"


@pytest.mark.parametrize(
    ("command", "blocked"),
    [
        (f"{MERGE} 21", True),
        (f"{MERGE} 21 --merge --admin --delete-branch", True),
        (f"git fetch && {MERGE} 21 --squash", True),
        ("gh pr review 21 --approve", True),
        ("gh pr review 21 -a -b lgtm", True),
        ("gh api -X PUT repos/o/r/pulls/21/merge", True),
        ("gh api repos/o/r/pulls/21/reviews -f event=APPROVE", True),
        ("gh pr review 21 --comment -b 'see inline'", False),
        ("gh pr review 21 --request-changes -b 'fix x'", False),
        ("gh pr create --fill", False),
        ("gh pr view 21 --json mergeable", False),
        ("gh pr checks 21", False),
        ("gh api repos/o/r/pulls/21/comments", False),
        ("git merge --no-edit main", False),
        (f"{MERGE} 21 --auto --merge", True),
        (f"gh api graphql -f query='mutation {{ {AUTO}(input: {{pullRequestId: 1}}) }}'", True),
        (f"gh api graphql -f query='\n  mutation {{\n    {AUTO}(input: {{}})\n  }}'", True),
        (".sdlc/scripts/auto-merge.sh 21", False),
        (f"grep -n {AUTO} .sdlc/scripts/auto-merge.sh", False),
    ],
)
def test_agent_cannot_merge_or_approve(command, blocked):
    result = hook("production-gate.sh", {"tool_input": {"command": command}})
    assert result.returncode == (2 if blocked else 0), result.stderr
    if blocked:
        assert "human decision" in result.stderr or ".sdlc/scripts/auto-merge.sh" in result.stderr


APPROVAL = "Appro" + "ved:"  # split so this file's text never trips the gate
REPLY = "gh api repos/o/r/pulls/21/comments/5/replies"


@pytest.mark.parametrize(
    ("command", "blocked"),
    [
        # #356: the agent quoted the token as an example, and the gate read it as an approval.
        (f'{REPLY} -f body="or reply `{APPROVAL} <name>, <date>`"', True),
        (f"{REPLY} -f body='{APPROVAL} Kieron, 2026-12-05'", True),
        (f"gh api -X PATCH repos/o/r/pulls/comments/5 -f body='{APPROVAL} x'", True),
        (f"gh api repos/o/r/pulls/21/comments -F body=@- <<EOF\nok\n{APPROVAL} x\nEOF", True),
        (
            f"gh api graphql -f query='mutation {{ addPullRequestReviewThreadReply(input: "
            f'{{body: "{APPROVAL} x"}}) {{ comment {{ id }} }} }}\'',
            True,
        ),
        (f'{REPLY} -f body="Kieron decides: approve it in this thread"', False),
        # Not a review thread: the gate never reads these.
        (f"gh api repos/o/r/issues/21/comments -f body='{APPROVAL} x'", False),
        (f"gh pr comment 21 --body '{APPROVAL} x'", False),
        # A read that filters on the token.
        (
            f"gh api repos/o/r/pulls/21/comments --jq '.[] | select(.body | test(\"{APPROVAL}\"))'",
            False,
        ),
    ],
)
def test_agent_cannot_write_an_approval_into_a_review_thread(command, blocked):
    result = hook("production-gate.sh", {"tool_input": {"command": command}})
    assert result.returncode == (2 if blocked else 0), result.stderr
    if blocked:
        assert "descopes-decided.sh" in result.stderr and "#356" in result.stderr


@pytest.mark.parametrize("flag", ["-F body=@{f}", "--field body=@{f}", "--input {f}"])
def test_an_approval_in_a_body_file_is_caught_too(tmp_path, flag):
    (tmp_path / "reply.md").write_text(f"Done.\n{APPROVAL} Kieron, 2026-12-05\n")
    (tmp_path / "plain.md").write_text("Done.\n")
    for name, blocked in (("reply.md", True), ("plain.md", False)):
        command = f"{REPLY} {flag.format(f=name)}"
        result = hook(
            "production-gate.sh", {"tool_input": {"command": command}, "cwd": str(tmp_path)}
        )
        assert result.returncode == (2 if blocked else 0), (name, result.stderr)


def test_protect_paths_locks_a_bug_fixes_tests_after_its_failing_test(tmp_path):
    # The hook asks .sdlc/scripts/tests-locked.sh, so nobody has to set SDLC_LOCK_TESTS=1.
    import shutil

    from conftest import commit, git, init_repo

    repo = init_repo(tmp_path / "r")
    (repo / ".sdlc" / "scripts").mkdir(parents=True)
    for name in ("tests-locked.sh", "current-change.sh"):
        shutil.copy2(REPO / ".sdlc/scripts" / name, repo / ".sdlc/scripts" / name)
    commit(repo, "bug: 0003-x", {"changes/0003-x/bug.md": "# bug\n"})
    git(repo, "switch", "-q", "-c", "build/0003-x")
    payload = {"tool_input": {"file_path": str(repo / "tests/test_x.py")}}
    env = {"SDLC_LOCK_TESTS": ""}
    assert hook("protect-paths.sh", payload, env=env, cwd=repo).returncode == 0
    commit(repo, "test(0003-x): failing test for x", {"tests/test_x.py": "x\n"})
    locked = hook("protect-paths.sh", payload, env=env, cwd=repo)
    assert locked.returncode == 2 and "bug fix" in locked.stderr
    code = {"tool_input": {"file_path": str(repo / "src/x.py")}}
    assert hook("protect-paths.sh", code, env=env, cwd=repo).returncode == 0


# --- one entry point for every hook (#133) ---------------------------------------------------


def dispatch(event, payload, root=REPO):
    import json

    from conftest import run

    return run(
        ["bash", str(root / ".sdlc/hooks/dispatch.sh"), event],
        cwd=root,
        env={"CLAUDE_PROJECT_DIR": str(root)},
        input=json.dumps(payload),
    )


def test_settings_only_call_the_dispatcher():
    import json

    hooks = json.loads((REPO / ".claude/settings.json").read_text())["hooks"]
    for event, entries in hooks.items():
        commands = [h["command"] for e in entries for h in e["hooks"]]
        assert commands == [f'"$CLAUDE_PROJECT_DIR"/.sdlc/hooks/dispatch.sh {event}'], event
        assert all("matcher" not in e for e in entries), "the table matches tools, not settings"


def test_every_row_of_the_table_runs_an_executable_for_an_event_settings_send():
    import json
    import subprocess

    events = set(json.loads((REPO / ".claude/settings.json").read_text())["hooks"])
    modes = subprocess.run(
        ["git", "ls-files", "-s"], cwd=REPO, capture_output=True, text=True, check=True
    ).stdout
    executable = {line.split("\t")[1] for line in modes.splitlines() if line.startswith("100755")}
    rows = [
        line.split("\t")
        for line in (REPO / ".sdlc/hooks/hooks.tsv").read_text().splitlines()
        if line and not line.startswith("#")
    ]
    assert rows
    for event, _, command in rows:
        assert event in events, event
        assert command.split()[0] in executable, command


@pytest.mark.parametrize(
    ("event", "payload", "code"),
    [
        ("PreToolUse", {"tool_name": "Bash", "tool_input": {"command": "git push origin main"}}, 2),
        ("PreToolUse", {"tool_name": "Bash", "tool_input": {"command": "git status"}}, 0),
        ("PreToolUse", {"tool_name": "Edit", "tool_input": {"file_path": "uv.lock"}}, 2),
        (
            "PreToolUse",
            {"tool_name": "Edit", "tool_input": {"file_path": ".sdlc-local/hooks/x"}},
            2,
        ),
        ("PreToolUse", {"tool_name": "Read", "tool_input": {"file_path": "uv.lock"}}, 0),
        ("Stop", {}, 0),
    ],
)
def test_the_dispatcher_routes_by_event_and_tool(event, payload, code):
    assert dispatch(event, payload).returncode == code


def project_with_local_hooks(tmp_path, rows, scripts):
    import shutil

    from conftest import init_repo

    root = init_repo(tmp_path / "p")
    shutil.copytree(REPO / ".sdlc/hooks", root / ".sdlc/hooks")
    (root / ".sdlc/scripts").mkdir(parents=True)
    for name in ("tests-locked.sh", "current-change.sh"):
        shutil.copy2(REPO / ".sdlc/scripts" / name, root / ".sdlc/scripts" / name)
    (root / ".sdlc-local/hooks").mkdir(parents=True)
    (root / ".sdlc-local/hooks/hooks.tsv").write_text("".join(r + "\n" for r in rows))
    for name, body in scripts.items():
        script = root / ".sdlc-local/hooks" / name
        script.write_text("#!/usr/bin/env bash\n" + body)
        script.chmod(0o755)
    return root


def test_a_projects_hooks_run_after_the_framework_and_cant_unblock(tmp_path):
    root = project_with_local_hooks(
        tmp_path,
        ["PreToolUse\tBash\t.sdlc-local/hooks/ours.sh"],
        {"ours.sh": 'echo ran >> "$CLAUDE_PROJECT_DIR/ran"\nexit 0\n'},
    )
    allowed = dispatch("PreToolUse", {"tool_name": "Bash", "tool_input": {"command": "ls"}}, root)
    assert allowed.returncode == 0 and (root / "ran").read_text() == "ran\n"
    push = {"tool_name": "Bash", "tool_input": {"command": "git push origin main"}}
    blocked = dispatch("PreToolUse", push, root)
    assert blocked.returncode == 2 and (root / "ran").read_text() == "ran\n", "stopped first"


def test_a_projects_hook_can_block_and_a_failing_one_doesnt(tmp_path):
    root = project_with_local_hooks(
        tmp_path,
        [
            "PreToolUse\tBash\t.sdlc-local/hooks/broken.sh",
            "PreToolUse\tBash\t.sdlc-local/hooks/no-curl.sh",
        ],
        {
            "broken.sh": "exit 1\n",
            "no-curl.sh": 'grep -q curl && { echo "no curl here" >&2; exit 2; }\nexit 0\n',
        },
    )
    ls = dispatch("PreToolUse", {"tool_name": "Bash", "tool_input": {"command": "ls"}}, root)
    assert ls.returncode == 1, "a broken hook is reported, not a block"
    curl = dispatch("PreToolUse", {"tool_name": "Bash", "tool_input": {"command": "curl x"}}, root)
    assert curl.returncode == 2 and "no curl here" in curl.stderr


# --- no code before the plan is committed (#44) ----------------------------------------------


@pytest.fixture(scope="session")
def _plan_repo_template(tmp_path_factory):
    """Built once per run: a project on main with change 0003-x whose spec is merged."""
    from conftest import commit, git, init_repo

    repo = init_repo(tmp_path_factory.mktemp("plan") / "r")
    commit(repo, "spec(0003-x): spec", {"changes/0003-x/spec.md": "# spec\n", "src/x.py": "x\n"})
    git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    git(repo, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/main")
    return repo


@pytest.fixture
def plan_repo(tmp_path, _plan_repo_template):
    """A private copy: a project on main with change 0003-x whose spec is merged and plan isn't."""
    from conftest import clone_tree

    return clone_tree(_plan_repo_template, tmp_path / "r")


def plan_gate(repo, rel, env=None):
    payload = {"tool_name": "Edit", "tool_input": {"file_path": str(repo / rel)}}
    return hook(
        "plan-gate.sh",
        payload,
        env={"SDLC_PLAN_GATE": "", "SDLC_CHANGE": "", **(env or {})},
        cwd=repo,
    )


@pytest.mark.parametrize("branch", ["build/0003-x", "plan/0003-x", "fix/0003-x"])
def test_plan_gate_blocks_code_until_the_plan_is_committed(plan_repo, branch):
    from conftest import commit, git

    git(plan_repo, "switch", "-q", "-c", branch)
    blocked = plan_gate(plan_repo, "src/x.py")
    assert blocked.returncode == 2
    assert "0003-x has no committed plan.md" in blocked.stderr and "/sdlc-plan" in blocked.stderr
    (plan_repo / "changes/0003-x/plan.md").write_text("# a draft, not committed\n")
    assert plan_gate(plan_repo, "src/x.py").returncode == 2, "a draft doesn't count"
    commit(plan_repo, "plan(0003-x): plan")
    assert plan_gate(plan_repo, "src/x.py").returncode == 0


def test_plan_gate_holds_a_milestone_branch_like_its_build_branch(plan_repo):
    # #395: build/0005-coding-standards-m7 named no change, so the gate let any code through.
    from conftest import commit, git

    git(plan_repo, "switch", "-q", "-c", "build/0003-x-m7")
    blocked = plan_gate(plan_repo, "src/x.py")
    assert blocked.returncode == 2 and "0003-x has no committed" in blocked.stderr
    (plan_repo / "changes/0003-x/plan.md").write_text("# plan\n")
    commit(plan_repo, "plan(0003-x): plan")
    assert plan_gate(plan_repo, "src/x.py").returncode == 0


def test_plan_gate_reads_the_branch_not_a_stale_sdlc_change(plan_repo):
    # #395: a subagent inherited SDLC_CHANGE=0005-coding-standards-m1 in M7's copy.
    from conftest import commit, git

    git(plan_repo, "switch", "-q", "-c", "build/0003-x")
    (plan_repo / "changes/0003-x/plan.md").write_text("# plan\n")
    commit(plan_repo, "plan(0003-x): plan")
    for stale in ("0003-x-m1", "0009-gone"):
        assert plan_gate(plan_repo, "src/x.py", {"SDLC_CHANGE": stale}).returncode == 0, stale


@pytest.mark.parametrize(
    "rel",
    [
        "changes/0003-x/plan.md",
        "changes/0003-x/build.md",
        "docs/roadmap.md",
        "readme.md",
        "CLAUDE.md",
    ],
)
def test_plan_gate_always_allows_the_artifacts_and_docs(plan_repo, rel):
    from conftest import git

    for branch in ("main", "plan/0003-x"):
        git(plan_repo, "switch", "-q", "-C", branch)
        assert plan_gate(plan_repo, rel).returncode == 0, (branch, rel)


def test_plan_gate_allows_paths_outside_the_repo(plan_repo, tmp_path):
    payload = {"tool_name": "Write", "tool_input": {"file_path": str(tmp_path / "scratch.py")}}
    assert hook("plan-gate.sh", payload, cwd=plan_repo).returncode == 0


def test_plan_gate_blocks_code_on_main(plan_repo):
    blocked = plan_gate(plan_repo, "src/x.py")
    assert blocked.returncode == 2 and "code isn't written on main" in blocked.stderr
    assert "Start a branch first" in blocked.stderr
    nested = plan_gate(plan_repo, "tests/readme.md")  # only top-level *.md is documentation
    assert nested.returncode == 2


def test_plan_gate_finds_main_without_origin_head(plan_repo):
    from conftest import git

    git(plan_repo, "symbolic-ref", "--delete", "refs/remotes/origin/HEAD")
    assert plan_gate(plan_repo, "src/x.py").returncode == 2
    git(plan_repo, "branch", "-m", "master")
    assert plan_gate(plan_repo, "src/x.py").returncode == 2


@pytest.mark.parametrize("branch", ["chore/bump-ruff", "fix/flaky-test", "docs/logo"])
def test_plan_gate_leaves_maintenance_branches_alone(plan_repo, branch):
    from conftest import git

    git(plan_repo, "switch", "-q", "-c", branch)
    assert plan_gate(plan_repo, "src/x.py").returncode == 0


def test_plan_gate_reads_the_change_from_the_worktree_or_sdlc_change(plan_repo, tmp_path):
    from conftest import git

    worktree = tmp_path / "0003-x"
    git(plan_repo, "worktree", "add", "-q", "-b", "wip", str(worktree))
    assert plan_gate(worktree, "src/x.py").returncode == 2  # the worktree's name
    git(plan_repo, "switch", "-q", "-c", "spike")
    assert plan_gate(plan_repo, "src/x.py").returncode == 0
    named = plan_gate(plan_repo, "src/x.py", env={"SDLC_CHANGE": "0003-x"})
    assert named.returncode == 2


def test_plan_gate_reads_the_change_from_a_worktree_named_by_its_number(plan_repo, tmp_path):
    """`claude --worktree 0003` makes the folder 0003 on a branch with no slug (#279)."""
    from conftest import commit, git

    worktree = tmp_path / "0003"
    git(plan_repo, "worktree", "add", "-q", "-b", "worktree-0003", str(worktree))
    assert plan_gate(worktree, "src/x.py").returncode == 2
    commit(worktree, "plan(0003-x): plan", {"changes/0003-x/plan.md": "# plan\n"})
    assert plan_gate(worktree, "src/x.py").returncode == 0


def gate_from(project, path, env=None):
    """The plan gate as a session whose project dir is `project` sees an edit to `path`."""
    payload = {"tool_name": "Write", "tool_input": {"file_path": str(path)}}
    return hook(
        "plan-gate.sh",
        payload,
        env={"SDLC_PLAN_GATE": "", "SDLC_CHANGE": "", **(env or {})},
        cwd=project,
    )


@pytest.mark.parametrize("where", ["nested", "sibling"])
def test_plan_gate_reads_the_branch_of_the_worktree_the_file_is_in(plan_repo, tmp_path, where):
    """#260: the session's project dir is the main checkout, on main, and it edits files in a
    worktree on build/0003-x, nested in the checkout (.claude/worktrees/…) or beside it."""
    from conftest import commit, git

    wt = plan_repo / ".claude/worktrees/b" if where == "nested" else tmp_path / "beside"
    git(plan_repo, "worktree", "add", "-q", "-b", "build/0003-x", str(wt))
    # changes/ is always editable, whatever the project dir is on (a new folder included).
    assert gate_from(plan_repo, wt / "changes/0003-x/build.md").returncode == 0
    assert gate_from(plan_repo, wt / "changes/0003-x/new/notes.md").returncode == 0
    # Code waits for the worktree's own plan, not main's rule.
    blocked = gate_from(plan_repo, wt / "src/x.py")
    assert blocked.returncode == 2 and "0003-x has no committed plan.md" in blocked.stderr
    assert "Blocked edit to src/x.py" in blocked.stderr, "the path is relative to the worktree"
    commit(wt, "plan(0003-x): plan", {"changes/0003-x/plan.md": "# plan\n"})
    assert gate_from(plan_repo, wt / "src/x.py").returncode == 0
    assert gate_from(plan_repo, wt / "src/new/y.py").returncode == 0, "a new folder too"
    # The main checkout is still on main.
    assert gate_from(plan_repo, plan_repo / "src/x.py").returncode == 2


def test_plan_gate_resolves_symlinks_and_dots_in_the_path(plan_repo, tmp_path):
    link = tmp_path / "link"
    link.symlink_to(plan_repo)
    assert gate_from(plan_repo, link / "src/x.py").returncode == 2, "still main's code"
    assert gate_from(plan_repo, plan_repo / "changes/../src/x.py").returncode == 2
    assert gate_from(plan_repo, link / "changes/0003-x/plan.md").returncode == 0


def test_plan_gate_resolves_dots_below_a_folder_that_doesnt_exist(plan_repo, tmp_path):
    """#270: the rest of the path below the nearest existing folder was kept as written."""
    from conftest import git, init_repo

    for path in (
        "changes/new/../../src/x.py",
        "changes/new/./deep/../../../src/x.py",
        "docs/new/../../src/new/y.py",
        "changes/new/..//../src/x.py",
        "src/new/../x.py",
    ):
        blocked = gate_from(plan_repo, f"{plan_repo}/{path}")
        assert blocked.returncode == 2, path
        assert "Blocked edit to src/" in blocked.stderr, "named as it will be written"
    assert gate_from(plan_repo, f"{plan_repo}/src/new/../../changes/0003-x/plan.md").returncode == 0
    assert gate_from(plan_repo, f"{plan_repo}/new/../notes.md").returncode == 0, "top-level .md"
    # The dots can lead through a symlink, into another worktree or out of the project.
    (plan_repo / "changes/link").symlink_to(plan_repo / "src")
    assert gate_from(plan_repo, f"{plan_repo}/changes/new/../link/x.py").returncode == 2
    wt = plan_repo / ".claude/worktrees/b"
    git(plan_repo, "worktree", "add", "-q", "-b", "build/0003-x", str(wt))
    led = gate_from(plan_repo, f"{plan_repo}/changes/new/../../.claude/worktrees/b/src/x.py")
    assert led.returncode == 2 and "0003-x has no committed plan.md" in led.stderr
    init_repo(tmp_path / "notes")
    out = f"{plan_repo}/src/new/../../../{(tmp_path / 'notes').name}/x.py"
    assert (plan_repo.parent / "notes").is_dir(), "beside the project"
    assert gate_from(plan_repo, out).returncode == 0


@pytest.mark.parametrize("where", ["nested", "sibling"])
def test_plan_gate_bug_fast_path_works_in_a_worktree(plan_repo, tmp_path, where):
    """#148's fast path for a session whose project dir is main: the worktree's branch and
    commits decide, not the main checkout's."""
    from conftest import commit, git

    wt = plan_repo / ".claude/worktrees/b" if where == "nested" else tmp_path / "beside"
    git(plan_repo, "worktree", "add", "-q", "-b", "build/0005-z", str(wt))
    commit(wt, "bug: 0005-z", {"changes/0005-z/bug.md": "# bug\n"})
    assert gate_from(plan_repo, wt / "src/x.py").returncode == 2, "no spec yet"
    assert gate_from(plan_repo, wt / "changes/0005-z/spec.md").returncode == 0
    (wt / "changes/0005-z/spec.md").write_text("# short spec\n")
    assert gate_from(plan_repo, wt / "src/x.py").returncode == 2, "the spec isn't committed"
    commit(wt, "spec(0005-z): short spec")
    assert gate_from(plan_repo, wt / "src/x.py").returncode == 0
    assert gate_from(plan_repo, plan_repo / "src/x.py").returncode == 2, "main's own code"
    git(wt, "switch", "-q", "-c", "plan/0005-z")
    assert gate_from(plan_repo, wt / "src/x.py").returncode == 2, "only on build/<slug>"


def test_plan_gate_leaves_a_file_in_another_repo_alone(plan_repo, tmp_path):
    from conftest import init_repo

    other = init_repo(tmp_path / "notes")  # on main, but not this project
    assert gate_from(plan_repo, other / "src/x.py").returncode == 0


def test_plan_gate_before_the_spec_points_to_the_next_step(plan_repo):
    from conftest import commit, git

    commit(plan_repo, "intent: 0004-y", {"changes/0004-y/intent.md": "# intent\n"})
    git(plan_repo, "switch", "-q", "-c", "build/0004-y")
    blocked = plan_gate(plan_repo, "src/x.py")
    assert blocked.returncode == 2 and "no committed spec.md or plan.md" in blocked.stderr
    assert "/sdlc-next" in blocked.stderr


def test_plan_gate_lets_a_small_bug_be_fixed_without_a_plan(plan_repo):
    # #148's fast path: bug.md and spec.md committed on build/<slug>.
    from conftest import commit, git

    commit(plan_repo, "bug: 0005-z", {"changes/0005-z/bug.md": "# bug\n"})
    git(plan_repo, "switch", "-q", "-c", "build/0005-z")
    assert plan_gate(plan_repo, "src/x.py").returncode == 2, "no spec yet"
    (plan_repo / "changes/0005-z/spec.md").write_text("# short spec\n")
    assert plan_gate(plan_repo, "src/x.py").returncode == 2, "the spec isn't committed"
    commit(plan_repo, "spec(0005-z): short spec")
    assert plan_gate(plan_repo, "src/x.py").returncode == 0
    git(plan_repo, "switch", "-q", "-c", "plan/0005-z")
    assert plan_gate(plan_repo, "src/x.py").returncode == 2, "only on build/<slug>"


@pytest.mark.parametrize("prefix", ["build", "plan", "spec", "bug"])
def test_plan_gate_blocks_a_change_branch_without_its_number(plan_repo, prefix):
    """#185: on build/x the gate found no change for changes/0003-x and let code through."""
    from conftest import git

    git(plan_repo, "switch", "-q", "-c", f"{prefix}/x")
    blocked = plan_gate(plan_repo, "src/x.py")
    assert blocked.returncode == 2
    assert f"the branch {prefix}/x leaves out the change number" in blocked.stderr
    assert f"git branch -m {prefix}/0003-x" in blocked.stderr
    assert plan_gate(plan_repo, "changes/0003-x/plan.md").returncode == 0, "artifacts still open"


@pytest.mark.parametrize("branch", ["build/y", "build/x-more", "fix/x"])
def test_plan_gate_leaves_unnumbered_branches_with_no_change_alone(plan_repo, branch):
    from conftest import git

    git(plan_repo, "switch", "-q", "-c", branch)
    assert plan_gate(plan_repo, "src/x.py").returncode == 0


def test_plan_gate_blocks_the_plain_branch_without_its_number(plan_repo):
    """ADR 0002 (#401): the change's own name, with its number left out, is refused too."""
    from conftest import git

    git(plan_repo, "switch", "-q", "-c", "x")
    blocked = plan_gate(plan_repo, "src/x.py")
    assert blocked.returncode == 2
    assert "the branch x leaves out the change number" in blocked.stderr
    assert "git branch -m 0003-x" in blocked.stderr


def test_plan_gate_lets_a_bug_be_fixed_on_the_plain_branch(plan_repo):
    """ADR 0002: the fast path (#148) reads the files, so the plain slug works as build/<slug>."""
    from conftest import commit, git

    commit(plan_repo, "bug: 0005-z", {"changes/0005-z/bug.md": "# bug\n"})
    git(plan_repo, "switch", "-q", "-c", "0005-z")
    assert plan_gate(plan_repo, "src/x.py").returncode == 2, "no spec yet"
    (plan_repo / "changes/0005-z/spec.md").write_text("# short spec\n")
    commit(plan_repo, "spec(0005-z): short spec")
    assert plan_gate(plan_repo, "src/x.py").returncode == 0


def test_plan_gate_holds_a_plain_branch_until_the_plan_is_committed(plan_repo):
    from conftest import git

    git(plan_repo, "switch", "-q", "-c", "0003-x")  # spec.md only, no bug.md
    assert plan_gate(plan_repo, "src/x.py").returncode == 2


def test_plan_gate_is_not_a_fast_path_for_a_feature(plan_repo):
    from conftest import git

    git(plan_repo, "switch", "-q", "-c", "build/0003-x")  # spec.md, but intent-based: no bug.md
    assert plan_gate(plan_repo, "src/x.py").returncode == 2


def test_plan_gate_can_be_turned_off_and_skips_a_detached_head(plan_repo):
    from conftest import git

    assert plan_gate(plan_repo, "src/x.py", env={"SDLC_PLAN_GATE": "0"}).returncode == 0
    git(plan_repo, "switch", "-q", "--detach")
    assert plan_gate(plan_repo, "src/x.py").returncode == 0


def test_plan_gate_reads_notebook_path_and_ignores_tools_without_one(plan_repo):
    notebook = {"tool_input": {"notebook_path": str(plan_repo / "src/n.ipynb")}}
    assert hook("plan-gate.sh", notebook, env={"SDLC_PLAN_GATE": ""}, cwd=plan_repo).returncode == 2
    assert hook("plan-gate.sh", {"tool_input": {}}, cwd=plan_repo).returncode == 0


def test_the_dispatcher_runs_the_plan_gate(plan_repo):
    import shutil

    shutil.copytree(REPO / ".sdlc/hooks", plan_repo / ".sdlc/hooks")
    (plan_repo / ".sdlc/scripts").mkdir(parents=True)
    for name in ("tests-locked.sh", "current-change.sh"):
        shutil.copy2(REPO / ".sdlc/scripts" / name, plan_repo / ".sdlc/scripts" / name)
    payload = {"tool_name": "Write", "tool_input": {"file_path": str(plan_repo / "src/x.py")}}
    assert dispatch("PreToolUse", payload, plan_repo).returncode == 2


def test_plan_gate_leaves_a_chore_branch_alone_even_when_its_name_is_a_changes_title(plan_repo):
    """#411: chore/<name> is never #185's unnumbered change branch, whatever the name."""
    from conftest import git

    git(plan_repo, "switch", "-q", "-c", "chore/x")  # changes/0003-x exists in plan_repo
    assert plan_gate(plan_repo, "src/x.py").returncode == 0
    git(plan_repo, "switch", "-q", "-c", "build/x")
    assert plan_gate(plan_repo, "src/x.py").returncode == 2, "#185 still blocks the old form"
