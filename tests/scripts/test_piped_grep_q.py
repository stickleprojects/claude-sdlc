"""No script under `set -o pipefail` ends a pipeline in `grep -q` (#366). grep -q exits at its first
match, so a writer still writing gets SIGPIPE and the pipeline fails at random. Use
`grep … >/dev/null`, which reads all its input."""

import re

from conftest import REPO

PIPED_GREP_Q = re.compile(r"(?<!\|)\|(?!\|)\s*grep\s+-[a-zA-Z]*q")  # a pipe, not ||
SCRIPTS = [
    *(REPO / ".sdlc/scripts").glob("*.sh"),
    *(REPO / ".sdlc/hooks").glob("*.sh"),
    *(REPO / "scripts").glob("*.sh"),
]


def test_no_pipeline_under_pipefail_ends_in_grep_q():
    found = [
        f"{path.relative_to(REPO)}:{n}"
        for path in SCRIPTS
        if "pipefail" in (text := path.read_text())
        for n, line in enumerate(text.splitlines(), 1)
        if PIPED_GREP_Q.search(line) and not line.lstrip().startswith("#")
    ]
    assert not found, f"grep -q at the end of a pipeline, under pipefail: {found}"


def test_the_guard_sees_the_pattern():
    assert PIPED_GREP_Q.search("a | grep -qvE x")
    assert PIPED_GREP_Q.search("a |grep -qxF -- y")
    assert not PIPED_GREP_Q.search("a | grep -vE x >/dev/null")
    assert not PIPED_GREP_Q.search('grep -q x <<<"$y"')
    assert not PIPED_GREP_Q.search("a || grep -q x <<<y"), "|| is not a pipe"
