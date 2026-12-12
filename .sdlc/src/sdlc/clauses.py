"""`sdlc clauses`: a spec split into one block per requirement (#47, #106).

Each block holds a requirement's text, the acceptance criteria that cite it, and the plan.md
and build.md lines that cite it or its criteria. The clause check (`.sdlc/scripts/clause-check.sh`)
sends one block at a time to a model, which finds the clauses nothing tests, plans or
delivers. This module does no judgement: it only reads text and IDs, so it is cheap and
unit-tested.
"""

from __future__ import annotations

import re
import subprocess
from dataclasses import asdict, dataclass, field
from pathlib import Path

from sdlc.artifacts import BUILD, COMMENT_RE, LIST_MARKER_RE, section

# `- R1. text`, `R1: text`, `1. **R1** text`, `- **R14a.** text` and the like, at line start.
REQUIREMENT_RE = re.compile(
    r"^(?:[-*+]|\d+[.)])?\s*(?:\*\*)?(R\d+[a-z]?)\b(?:\*\*)?[.:)]?(?:\*\*)?\s*(.*)$"
)
# `- AC1 (R1): text`, `- A1 (R1). text`, or an untestable clause: `- Untestable (R3): ...`. A
# criterion inserted between two others may take one lowercase letter, as requirements do: `AC6a`
# (#374). The letter is case-sensitive, so `AC6A` doesn't read as a criterion; nor does `AC6.1`.
CRITERION_LINE_RE = re.compile(
    r"^\s*[-*]\s+(?:\*\*)?(AC?\d+(?-i:[a-z])?|Untestable)\b(?!\.\d)(?:\*\*)?\s*(.*)$",
    re.IGNORECASE,
)
# A top-level bullet under ## Acceptance criteria that starts like a criterion ID (`AC` and a
# digit, perhaps after a separator, or `A` straight before a digit): if CRITERION_LINE_RE can't
# read it, it is reported, never dropped (#374). Prose such as `- A 404 is returned` isn't one.
CRITERION_LIKE_RE = re.compile(r"^[-*]\s+(?:\*\*)?(?:AC[\s._-]?\d|A\d)", re.IGNORECASE)
# A group label between requirements, such as `**Tests**`, ends the requirement above it.
GROUP_LABEL_RE = re.compile(r"^\*\*[^*]+\*\*:?$")
# A top-level list entry: a marker then a space, so a group label like `**Search**` isn't one.
LIST_ENTRY_RE = re.compile(r"^(?:[-*+]|\d+[.)])\s+\S")
RANGE_RE = re.compile(r"\b(R|AC|A)(\d+)\s*(?:–|—|-|to)\s*(?:\1)?(\d+)\b")
ID_RE = re.compile(r"\b(R|AC|A)(\d+[a-z]?)\b")
# A `##` section or a `###` milestone heading: the section a cited line sits in.
SECTION_RE = re.compile(r"^#{2,3}\s+(.+?)\s*$")


class ClauseError(Exception):
    """The spec can't be split: no requirements could be read from it."""


@dataclass
class Criterion:
    id: str
    text: str


@dataclass
class PlanLine:
    section: str
    text: str


@dataclass
class Block:
    id: str
    text: str
    criteria: list[Criterion] = field(default_factory=list)
    plan: list[PlanLine] = field(default_factory=list)
    build: list[PlanLine] = field(default_factory=list)


def cited(text: str) -> set[str]:
    """Every R, AC and A ID a line cites, with ranges (`R1–R3`) expanded."""
    ids = {f"{p}{n}" for p, n in ID_RE.findall(text)}
    for prefix, start, end in RANGE_RE.findall(text):
        lo, hi = int(start), int(end)
        if lo <= hi and hi - lo < 200:
            ids.update(f"{prefix}{n}" for n in range(lo, hi + 1))
    return ids


def _entries(body: str, start: re.Pattern[str]) -> list[tuple[str, str]]:
    """(id, text) for each line `start` matches, joined with the lines that continue it: indented
    lines, and lines straight after it that don't start a new list entry or a group label."""
    entries: list[tuple[str, str]] = []
    open_entry = gap = False
    for line in body.splitlines():
        if m := start.match(line):
            entries.append((m.group(1), m.group(2).strip()))
            open_entry, gap = True, False
        elif not open_entry:
            continue
        elif not line.strip():
            gap = True
        elif line[:1].isspace() or not (
            gap or LIST_MARKER_RE.match(line) or GROUP_LABEL_RE.match(line.strip())
        ):
            eid, text = entries[-1]
            entries[-1] = (eid, f"{text} {line.strip()}".strip())
        else:
            open_entry = False  # a new list entry or label ends the one above
    return entries


def _cited_lines(text: str) -> list[tuple[str, str, set[str]]]:
    """(section, line, IDs it cites) for each line of a plan or build plan that cites an ID."""
    out = []
    heading = ""
    for line in COMMENT_RE.sub("", text).splitlines():
        if m := SECTION_RE.match(line):
            heading = m.group(1).strip()
            continue
        if ids := cited(line):
            out.append((heading, line.strip(), ids))
    return out


# A milestone's Goal and Demo lines in build.md: what it says it delivers.
DELIVERS_RE = re.compile(r"^\s*-\s+\*\*(Goal|Demo):\*\*")


def _build_lines(build: str) -> list[tuple[str, str, set[str]]]:
    """Like _cited_lines, and a milestone that cites an ID also brings its Goal and Demo lines
    with those IDs, since they say what the milestone delivers but rarely cite anything."""
    out = []
    by_section: dict[str, list[str]] = {}
    for line in COMMENT_RE.sub("", build).splitlines():
        if m := SECTION_RE.match(line):
            heading = m.group(1).strip()
            by_section.setdefault(heading, [])
        elif by_section:
            by_section[heading].append(line.strip())
    for heading, lines in by_section.items():
        ids = set().union(*(cited(line) for line in lines)) if lines else set()
        for line in lines:
            if own := cited(line):
                out.append((heading, line, own))
            elif ids and DELIVERS_RE.match(line):
                out.append((heading, line, ids))
    return out


def unreadable(spec: str) -> list[str]:
    """Lines under ## Requirements that look like a requirement but can't be read as one: a
    top-level list entry that isn't `R<n>`, or an `R<n>` with no text. Reported so they read as
    unchecked, never as having nothing to check (PR #107 review). Indented lines continue the
    entry above them, and prose that isn't a list entry is left alone."""
    out = []
    for line in COMMENT_RE.sub("", section(spec, "Requirements")).splitlines():
        if line[:1].isspace() or not line.strip():
            continue
        m = REQUIREMENT_RE.match(line)
        if (m and not m.group(2).strip()) or (not m and LIST_ENTRY_RE.match(line)):
            out.append(line.strip())
    return out


def unreadable_criteria(spec: str) -> list[str]:
    """Top-level bullets under ## Acceptance criteria that start like a criterion ID but can't be
    read as one, such as `- AC6A` or `- AC 6`. Without this, such a criterion was left out of its
    requirement's block without a word, so the requirement looked untested (#374)."""
    return [
        line.strip()
        for line in COMMENT_RE.sub("", section(spec, "Acceptance criteria")).splitlines()
        if CRITERION_LIKE_RE.match(line) and not CRITERION_LINE_RE.match(line)
    ]


def criterion_id(raw: str) -> str:
    """A criterion ID as plans cite it: the prefix in capitals, a letter suffix in lowercase."""
    if raw.lower() == "untestable":
        return "Untestable"
    m = re.match(r"(AC?)(\d+)([a-z]?)$", raw, re.IGNORECASE)
    return f"{m.group(1).upper()}{m.group(2)}{m.group(3)}" if m else raw


def blocks(spec: str, plan: str | None = None, build: str | None = None) -> list[Block]:
    """One block per requirement in the spec's Requirements section.

    Raises ClauseError when no requirement can be read, so a spec in a form this doesn't
    recognise fails the check instead of reading as "nothing to check". Lines that can't be
    read when others can are listed by `unreadable`.
    """
    found = [
        Block(rid, text)
        for rid, text in _entries(section(spec, "Requirements"), REQUIREMENT_RE)
        if text
    ]
    if not found:
        raise ClauseError(
            "no requirements could be read from ## Requirements; expected lines such as "
            "'- R1. <requirement>'"
        )
    by_id = {b.id: b for b in found}
    criteria_of: dict[str, set[str]] = {b.id: set() for b in found}
    for cid, text in _entries(section(spec, "Acceptance criteria"), CRITERION_LINE_RE):
        cid = criterion_id(cid)
        for rid in sorted(i for i in cited(text) if i.startswith("R") and i in by_id):
            by_id[rid].criteria.append(Criterion(cid, text))
            if cid != "Untestable":
                criteria_of[rid].add(cid)
    for kind, lines in (("plan", _cited_lines(plan or "")), ("build", _build_lines(build or ""))):
        for heading, line, ids in lines:
            for b in found:
                if b.id in ids or ids & criteria_of[b.id]:
                    getattr(b, kind).append(PlanLine(heading, line))
    return found


def _git_show(root: Path, ref: str, path: Path) -> str | None:
    try:
        rel = path.resolve().relative_to(root.resolve())
    except ValueError:
        return None
    result = subprocess.run(  # noqa: S603 - list args, no shell (#135)
        ["git", "show", f"{ref}:{rel.as_posix()}"],  # noqa: S607 - git from PATH, as every script here runs it
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    return result.stdout if result.returncode == 0 else None


# What each stage's check reads from a block: only a change to these makes it check the block
# again (#257). No stage compares the whole block.
STAGE_FIELDS = {
    "spec": ("id", "text", "criteria"),
    "plan": ("id", "text", "criteria", "plan"),
    "build": ("id", "text", "criteria", "plan", "build"),
}


def change_blocks(
    root: Path, change_dir: Path, ref: str | None = None, stage: str | None = None
) -> tuple[list[dict], list[str], list[str]]:
    """The change's blocks as plain dicts, its unreadable requirement lines and its unreadable
    criterion lines (#374). With `ref`, only
    the blocks that are new or differ from the ones at that ref, so an amendment PR checks only
    what it touched. With `stage` too, only what that stage reads counts as a difference (a new
    build.md doesn't make the plan check read every requirement again, #257). Likewise only the
    unreadable lines that are new since the ref."""
    spec_path, plan_path = change_dir / "spec.md", change_dir / "plan.md"
    build_path = change_dir / BUILD
    if not spec_path.exists():
        raise ClauseError(f"{spec_path} doesn't exist")

    def read(path: Path) -> str | None:
        return path.read_text(encoding="utf-8") if path.exists() else None

    spec = spec_path.read_text(encoding="utf-8")
    current = [asdict(b) for b in blocks(spec, read(plan_path), read(build_path))]
    lost, lost_criteria = unreadable(spec), unreadable_criteria(spec)
    if ref is None:
        return current, lost, lost_criteria
    old_spec = _git_show(root, ref, spec_path)
    if old_spec is None:
        return current, lost, lost_criteria
    # Only lines the change adds: done work isn't reported again on every amendment.
    lost = [line for line in lost if line not in unreadable(old_spec)]
    lost_criteria = [line for line in lost_criteria if line not in unreadable_criteria(old_spec)]
    try:
        old_blocks = blocks(
            old_spec, _git_show(root, ref, plan_path), _git_show(root, ref, build_path)
        )
        old = {b.id: asdict(b) for b in old_blocks}
    except ClauseError:
        return current, lost, lost_criteria
    fields = STAGE_FIELDS.get(stage or "build", STAGE_FIELDS["build"])

    def seen(b: dict) -> dict:
        return {k: b.get(k) for k in fields}

    changed = [b for b in current if b["id"] not in old or seen(old[b["id"]]) != seen(b)]
    return changed, lost, lost_criteria
