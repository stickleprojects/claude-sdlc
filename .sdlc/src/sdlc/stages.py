"""Which stage a change is at, and which stage a PR delivers (ADR 0002, #401).

A change keeps one branch name, its slug (`0007-early-export`), and each stage is a PR from it.
So the stage can't come from the branch name. change.toml's `stage` says it, and the files a PR
changes prove it:

    Changed (under changes/<slug>/, plus code)              Stage
    intent.md (and change.toml), nothing else               intent
    bug.md, no code                                         bug
    spec.md, no code                                        spec
    plan.md (and build.md), no code                         plan
    code, with plan.md on main or in the PR                 build
    code, with bug.md and spec.md, no plan.md               build (the bug fast path, #148)
    code, with none of these                                refused (check-plan-first.sh says why)

Code is anything but changes/, docs/ and top-level *.md, as check-plan-first.sh defines it. When
a PR changes several artifacts, the latest one wins. `stage` is the last stage that has merged,
or that the PR delivers: a PR that edits an earlier artifact (a retitled intent after the spec
merged) leaves it where main has it.

During the transition (ADR 0002, *Transition*) `stage` is optional, and branches named after a
stage (`plan/0007-x`) still work: on those, a stage that doesn't match only warns.
"""

from __future__ import annotations

import re
from collections.abc import Collection, Iterable
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

INTENT, BUG, SPEC, PLAN, BUILD = "intent", "bug", "spec", "plan", "build"
STAGES = (INTENT, BUG, SPEC, PLAN, BUILD)
# intent and bug both start a change, so they share a place in the order.
RANK = {INTENT: 0, BUG: 0, SPEC: 1, PLAN: 2, BUILD: 3}
ARTIFACT = {INTENT: "intent.md", BUG: "bug.md", SPEC: "spec.md", PLAN: "plan.md"}
OLD_PREFIXES = {"intent": INTENT, "bug": BUG, "spec": SPEC, "plan": PLAN, "build": BUILD}

SLUG_RE = re.compile(r"[0-9]{4}-[a-z0-9]+(?:-[a-z0-9]+)*")
MILESTONE_RE = re.compile(r"^(.+)-m[0-9]+$")


def is_code(path: str) -> bool:
    """Anything but changes/, docs/ and top-level *.md (check-plan-first.sh's rule)."""
    if not path or path.startswith(("changes/", "docs/")):
        return False
    return "/" in path or not path.endswith(".md")


@dataclass(frozen=True)
class FileStage:
    """What a PR's files say about one change."""

    stage: str | None  # None: the PR delivers no stage of this change
    fast_path: bool = False  # a bug fixed from its spec, with no plan.md (#148)
    refused: bool = False  # code with no plan and no fast path: check-plan-first.sh fails it


def from_files(slug: str, paths: Iterable[str], tree: Collection[str]) -> FileStage:
    """The stage a PR delivers for change `slug`.

    `paths` are the files the PR changes; `tree` the names in changes/<slug>/ once it merges
    (the PR's checkout is the merge commit)."""
    paths = list(paths)
    prefix = f"changes/{slug}/"
    mine = {p.removeprefix(prefix) for p in paths if p.startswith(prefix)}
    if any(is_code(p) for p in paths):
        if "plan.md" in tree:
            return FileStage(BUILD)
        if {"bug.md", "spec.md"} <= set(tree):
            return FileStage(BUILD, fast_path=True)
        return FileStage(None, refused=True)
    if mine & {"plan.md", "build.md"}:
        return FileStage(PLAN)
    if "spec.md" in mine:
        return FileStage(SPEC)
    if "bug.md" in mine:
        return FileStage(BUG)
    if "intent.md" in mine:
        return FileStage(INTENT)
    return FileStage(None)


def from_names(names: Collection[str], status: str | None) -> str | None:
    """The stage a change folder's files show, given its status. build.md counts as the plan, as
    from_files reads it: a merged milestone looks the same, so the sweep keeps a later stage
    that change.toml already says (sweep.keep_later)."""
    if status == "done":
        return BUILD
    for stage in (PLAN, SPEC, BUG, INTENT):
        if ARTIFACT[stage] in names:
            return stage
    return None


def from_folder(change_dir: Path, status: str | None) -> str | None:
    if not change_dir.is_dir():
        return None
    return from_names({p.name for p in change_dir.iterdir()}, status)


def has_artifact(names: Collection[str], stage: str) -> bool:
    """The folder holds what `stage` says has merged or is being delivered."""
    if stage == BUILD:
        return "plan.md" in names or {"bug.md", "spec.md"} <= set(names)
    return ARTIFACT[stage] in names


def later(a: str | None, b: str | None) -> str | None:
    """The later of two stages; on a tie, the first."""
    if a is None or b is None:
        return a or b
    return b if RANK[b] > RANK[a] else a


def branch_slug(branch: str, changes: Path) -> str | None:
    """The change a branch is for, as check-plan-first.sh and current-change.sh read it."""
    m = SLUG_RE.search(branch)
    if not m:
        return None
    slug = m.group(0)
    if not (changes / slug).is_dir() and (mm := MILESTONE_RE.match(slug)):
        slug = mm.group(1)
    return slug if (changes / slug).is_dir() else None


def branch_form(branch: str, slug: str) -> tuple[str, str | None]:
    """('plain', None) for the change's own name (`<slug>`, `<slug>-m<n>`), ('old', <stage>) for a
    stage-named branch (`plan/<slug>`), else ('other', None)."""
    if re.fullmatch(rf"{re.escape(slug)}(?:-m[0-9]+)?", branch):
        return "plain", None
    m = re.fullmatch(rf"([a-z]+)/{re.escape(slug)}(?:-m[0-9]+)?", branch)
    if m and m.group(1) in OLD_PREFIXES:
        return "old", OLD_PREFIXES[m.group(1)]
    return "other", None


@dataclass(frozen=True)
class Verdict:
    level: str  # ok, warning or error
    message: str

    def __str__(self) -> str:
        return self.message if self.level == "ok" else f"::{self.level}::{self.message}"


def check(
    slug: str,
    branch: str,
    paths: Iterable[str],
    tree: Collection[str],
    head_meta: tuple[str | None, str | None] | None,
    base_stage: str | None,
) -> list[Verdict]:
    """CI's check that change.toml's stage is the one the PR's files give (ADR 0002).

    `head_meta` is (stage, status) from the PR's change.toml, or None when it has none;
    `base_stage` is the stage main has reached (its change.toml's, else read from its files).
    Only a branch with the change's own name fails; any other branch warns."""
    found = from_files(slug, paths, tree)
    form, named = branch_form(branch, slug)
    strict = form == "plain"
    out: list[Verdict] = []
    if form == "old" and found.stage and named and RANK[named] != RANK[found.stage]:
        out.append(
            Verdict(
                "warning",
                f"The branch {branch} names the {named} stage, but the PR's files deliver the "
                f"{found.stage} stage. Stage names in branches are going (ADR 0002): use the "
                f"branch {slug}.",
            )
        )
    if found.refused:
        return [*out, Verdict("ok", f"ok: {slug}'s code has no plan; the plan check says why")]
    want = later(found.stage, base_stage)
    if want is None:
        return [*out, Verdict("ok", f"ok: the PR delivers no stage of {slug}")]
    if head_meta is None:
        return [*out, Verdict("ok", f"ok: {slug} has no change.toml; make validate says so")]
    stage, status = head_meta
    if status == "withdrawn":
        return [*out, Verdict("ok", f"ok: {slug} is withdrawn")]
    fix = f'set stage = "{want}" in changes/{slug}/change.toml'
    sweep = f"(or run 'make sync-changes CHANGE={slug} FIX=1')"
    if stage is None:
        level = "error" if strict else "warning"
        why = f"changes/{slug}/change.toml has no stage, and the PR's files say {want}"
        return [*out, Verdict(level, f"{why}: {fix} {sweep}.")]
    if stage != want:
        level = "error" if strict else "warning"
        files = f"the PR's files say {found.stage}" if found.stage else "the PR delivers no stage"
        if found.stage != want:
            files += f" and main is at {base_stage}"
        why = f"changes/{slug}/change.toml says stage {stage}, but {files}"
        return [*out, Verdict(level, f"{why}: {fix} {sweep}.")]
    what = "the bug fast path's build" if found.fast_path else want
    return [*out, Verdict("ok", f"ok: {slug} is at {what}, as its change.toml says")]


def base_stage(base: str | None, slug: str) -> str | None:
    """The stage main has reached for `slug`: its change.toml's stage, else its files'."""
    if not base:
        return None
    from sdlc.meta import MetaError, parse  # meta imports this module, and routing imports meta
    from sdlc.routing import git

    root = Path.cwd()
    listing = git(root, "ls-tree", "--name-only", base, f"changes/{slug}/") or ""
    names = {PurePosixPath(line).name for line in listing.splitlines() if line}
    if not names:
        return None
    status = None
    if (text := git(root, "show", f"{base}:changes/{slug}/change.toml")) is not None:
        try:
            meta = parse(text)
        except MetaError:
            meta = None
        if meta and meta.stage:
            return meta.stage
        status = meta.status if meta else None
    return from_names(names, status)
