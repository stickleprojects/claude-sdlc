"""`.sdlc/runner-requirements.txt` (#232): what the synced workflows and the scripts they run take
from the runner, in the format agreed with aws-build-runner's bake (MACHINE-REQUIREMENTS.md).

The coverage test reads the commands the workflows' `run:` steps call, follows every
`.sdlc/scripts` or `.sdlc/hooks` file they name (and the ones those name), and needs each command
that's a program on this machine to be listed, or to be in every Ubuntu image."""

import os
import re
import shutil
import subprocess

import pytest

from conftest import REPO, run
from test_check_after_review import load

from .helpers import synced

FILE = REPO / ".sdlc/runner-requirements.txt"
VERSION = re.compile(r"^\d+(\.\d+)*$")

# In every Ubuntu image, so not listed (the file says so).
BASE = {
    # coreutils
    "base64", "basename", "cat", "chmod", "comm", "cp", "cut", "date", "dirname", "env", "head",
    "id", "ln", "ls", "mkdir", "mktemp", "mv", "printf", "readlink", "realpath", "rm", "sha256sum",
    "sleep", "sort", "stat", "tail", "tee", "touch", "tr", "true", "uniq", "wc", "xargs",
    # the rest of the base system
    "awk", "cmp", "diff", "find", "grep", "paste", "sed",
}  # fmt: skip
# Words the scan reads as commands that aren't run as programs by the CI paths.
NOT_RUN_IN_CI = {
    # Only on a person's machine: agent-identity.sh's keyring store (`keyring:` refs).
    "secret-tool",
    # Installed by the job itself (install-claude.sh, #136), so not taken from the machine.
    "claude",
}

# Words the scan misreads, each for a reason it can't see past.
NOISE = {
    "install",  # agent-identity.sh's message "secret-tool not found; install libsecret-tools…"
    "who",  # a jq function in review-threads.sh's multi-line jq program
}

SCRIPT = re.compile(r"(\.sdlc/(?:scripts|hooks|evals)/[\w.-]+)")
COMMAND = re.compile(
    r"(?:^|[|;&(`]|\$\(|!|\b(?:then|do|else|if|elif|while|until|exec|command|time)\s)"
    r"\s*(?:[A-Za-z_]\w*=\S*\s+)*([a-z][\w.+-]*)(?![\w.+-]*(?:=|\)|:|\())"
)


def records():
    """Each line's fields, comments and blank lines left out, as the bake reads it."""
    out = []
    for raw in FILE.read_text(encoding="utf-8").splitlines():
        line = raw.split("#", 1)[0].strip()
        if line:
            out.append(line.split())
    return out


def tools():
    return {r[1]: r for r in records() if r[0] == "tool"}


def test_it_is_synced():
    assert synced(".sdlc/runner-requirements.txt")


def test_every_line_is_a_known_record_with_its_fields():
    for r in records():
        assert r[0] in ("tool", "sha256"), f"unknown record kind (the bake refuses it): {r}"
        if r[0] == "tool":
            assert len(r) == 4, r
            name, minimum, install = r[1:]
            assert minimum == "-" or VERSION.match(minimum), r
            if install == "-":  # a minimum only: another list installs it
                assert minimum != "-", f"{name}: an install of - needs a minimum to state"
                continue
            kind, _, value = install.partition(":")
            assert kind in ("exact", "distro", "with") and value, r
        else:
            assert len(r) == 4 and re.fullmatch(r"[0-9a-f]{64}", r[3]), r


def test_each_exact_tool_has_one_hash_for_its_version_and_its_minimum_is_below_it():
    hashes = [r for r in records() if r[0] == "sha256"]
    for name, (_, _, minimum, install) in tools().items():
        kind, _, value = install.partition(":")
        if kind == "with":
            assert value in tools(), f"{name} comes with {value}, which isn't listed"
        if kind != "exact":
            continue
        mine = [h for h in hashes if h[1] == name]
        assert len(mine) == 1 and value in mine[0][2], f"{name}: one sha256 line naming {value}"
        if minimum != "-":
            as_tuple = lambda v: tuple(int(x) for x in v.split("."))  # noqa: E731
            assert as_tuple(minimum) <= as_tuple(value), name
    assert {h[1] for h in hashes} <= set(tools())


def install_claude_pin():
    """The version install-claude.sh installs when CLAUDE_CODE_VERSION isn't set."""
    env = {k: v for k, v in os.environ.items() if k != "CLAUDE_CODE_VERSION"}
    out = run(["bash", str(REPO / ".sdlc/scripts/install-claude.sh"), "--version"], env=env)
    assert out.returncode == 0, out.stderr
    return out.stdout.strip()


def test_the_claude_code_version_it_names_is_the_one_install_claude_pins():
    """The node minimum is Claude Code's engines at that version: a bump checks it again."""
    assert f"Claude Code {install_claude_pin()} needs node" in FILE.read_text()


def claude_pin_problems(recs, pinned):
    """Where a baked Claude Code (`tool claude … exact:<v>`) and its sha256 line disagree with the
    version install-claude.sh installs. A runner image's setup reads install-claude.sh's version
    until one of the two is retired (aws-build-runner), so the two must name the same one."""
    problems = []
    for r in recs:
        if r[0] == "tool" and r[1] == "claude":
            kind, _, version = r[3].partition(":")
            if kind == "exact" and version != pinned:
                problems.append(f"tool claude is exact:{version}, install-claude.sh pins {pinned}")
        if r[0] == "sha256" and r[1] == "claude" and f"-{pinned}." not in r[2]:
            problems.append(f"sha256 claude names {r[2]}, not install-claude.sh's {pinned}")
    return problems


def test_a_baked_claude_code_is_the_version_install_claude_pins():
    assert claude_pin_problems(records(), install_claude_pin()) == []


@pytest.mark.parametrize(
    ("lines", "found"),
    [
        (["tool claude 2.1.322 exact:2.1.322", "sha256 claude c-2.1.322.tgz ab"], []),
        (
            ["tool claude 2.1.322 exact:2.1.400", "sha256 claude c-2.1.322.tgz ab"],
            ["exact:2.1.400"],
        ),
        (["tool claude 2.1.322 exact:2.1.322", "sha256 claude c-2.1.400.tgz ab"], ["c-2.1.400"]),
        (["tool claude - -"], []),
    ],
)
def test_the_claude_pin_check_catches_a_mismatch(lines, found):
    """Not vacuous while the file has no claude line: the check is tried on lines that have one."""
    problems = claude_pin_problems([line.split() for line in lines], "2.1.322")
    assert len(problems) == len(found)
    assert all(f in p for f, p in zip(found, problems, strict=True))


def commands(text):
    """The words in command position in some shell, with heredocs, single-quoted strings (jq
    programs, mostly) and comments taken out first. Double-quoted strings stay: they hold $(…)."""
    text = re.sub(r"<<-?\s*'?(\w+)'?[^\n]*\n.*?\n\s*\1\b", "", text, flags=re.S)
    text = re.sub(r"\\\n\s*", " ", text)  # a continued line is one command
    text = re.sub(r"\(\([^()]*\)\)", "", text)  # arithmetic, ((…)) and $((…))
    lines = []
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("#"):
            continue
        line = re.sub(r"\s#.*$", "", line)
        # An apostrophe in a message ("can't") would pair with a quote on a later line.
        line = re.sub(r'"[^"]*"', lambda m: m[0].replace("'", ""), line)
        lines.append(line)
    # Single-quoted strings, across lines: a jq or awk program can span several.
    text = re.sub(r"'[^']*'", "''", "\n".join(lines))
    return {m[1] for line in text.splitlines() for m in COMMAND.finditer(line)}


def functions(texts):
    """The shell functions the scanned scripts define: calls to them aren't programs."""
    return {
        m[1] for t in texts for m in re.finditer(r"^\s*(?:function\s+)?([\w-]+)\s*\(\)", t, re.M)
    }


def ci_shell():
    """The workflows' run: steps, the framework's make targets they run (.sdlc/sdlc.mk), and every
    script, hook or eval runner they reach."""
    texts = [(REPO / ".sdlc/sdlc.mk").read_text()]
    # The synced workflows: the sync skips this repo's own (release.yml, actions-lock.yml).
    for wf in sorted((REPO / ".github/workflows").glob("sdlc-*.yml")):
        for job in (load(wf).get("jobs") or {}).values():
            texts += [s["run"] for s in job.get("steps", []) if "run" in s]
    seen, todo = set(), list(texts)
    while todo:
        text = todo.pop()
        yield text
        for path in SCRIPT.findall(text):
            if path not in seen and (REPO / path).is_file():
                seen.add(path)
                todo.append((REPO / path).read_text())


def test_every_program_the_ci_paths_call_is_listed():
    builtins = set(
        subprocess.run(
            ["bash", "-c", "compgen -b; compgen -k"], capture_output=True, text=True
        ).stdout.split()
    )
    texts = list(ci_shell())
    called = set().union(*(commands(t) for t in texts)) - functions(texts)
    programs = {c for c in called if c not in builtins and shutil.which(c)}
    missing = programs - set(tools()) - BASE - NOT_RUN_IN_CI - NOISE
    assert not missing, f"called by a synced workflow or its scripts, not listed: {sorted(missing)}"


@pytest.mark.parametrize("name", sorted(NOT_RUN_IN_CI | {"gh", "jq", "node"}))
def test_the_scan_sees_the_programs_it_is_meant_to(name):
    """The scan isn't vacuous: the listed tools, and the ones left out on purpose, are found."""
    called = set().union(*(commands(t) for t in ci_shell()))
    if name == "node":  # node is reached through npm (with:node)
        name = "npm"
    assert name in called


def test_the_listed_tools_are_used():
    called = set().union(*(commands(t) for t in ci_shell()))
    unused = {t for t in tools() if t not in called and t not in ("node", "bash")}
    assert not unused, f"listed but not called by the CI paths: {sorted(unused)}"
