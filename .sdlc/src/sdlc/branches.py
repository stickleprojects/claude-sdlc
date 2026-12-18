"""What kind of branch a name is (ADR 0002, #401): the one definition of a legal branch name.

A change keeps one branch name, its slug (`0007-early-export`), for every stage. During the
transition the old stage-named forms (`plan/0007-early-export`) still work. Every reader that
asks "is this a change's branch?" asks here: the plan gate, the CI checks, validate and routing.

`kind(branch, changes)` returns one line, as `sdlc branch-kind <branch>` prints it:

    change <slug> <form> [milestone]   the branch is for an existing change/<slug>/ folder.
                                       form: `plain` (0007-x), `old:<stage>` (plan/0007-x) or
                                       `other` (fix/0007-x, anything else with the slug in it).
                                       `milestone` when it is a milestone's own branch (#395).
    unnumbered <hint>                  the branch leaves out the change number (`price-decimals`
                                       or `build/price-decimals` for changes/0007-price-decimals,
                                       #185); <hint> is the name to use instead.
    chore <name>                       `<prefix>/<name>` with no change in it (fix/flaky).
    other                              anything else (main, a detached head, an empty name).
"""

from __future__ import annotations

import re
from pathlib import Path

from sdlc.stages import OLD_PREFIXES, branch_form, branch_slug

NAME_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
RESERVED = {"main", "master"}


def kind(branch: str, changes: Path) -> str:
    slug = branch_slug(branch, changes)
    if slug is not None:
        form, stage = branch_form(branch, slug)
        words = ["change", slug, f"old:{stage}" if form == "old" else form]
        if re.search(rf"{re.escape(slug)}-m[0-9]+$", branch):
            words.append("milestone")
        return " ".join(words)
    m = re.fullmatch(rf"(?:({'|'.join(OLD_PREFIXES)})/)?({NAME_RE.pattern})", branch)
    if m and m.group(2) not in RESERVED and changes.is_dir():
        for folder in sorted(changes.glob(f"[0-9][0-9][0-9][0-9]-{m.group(2)}")):
            if folder.is_dir():
                return f"unnumbered {m.group(1) + '/' if m.group(1) else ''}{folder.name}"
    prefix, _, name = branch.partition("/")
    if name and re.fullmatch(NAME_RE, prefix):
        return f"chore {name}"
    return "other"
