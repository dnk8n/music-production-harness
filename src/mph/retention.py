"""Keeping only what is fresh, and freeing the rest (spec/components/retention.md).

Everything under ``data_dir`` that mph can make again is fair game; nothing
else is. ``plan`` works out what could go and why, without touching a file,
so ``mph prune`` can show it first. ``apply`` deletes exactly what a plan
lists, and only inside the kinds of folder this module owns:

- ``renders/<id>/<hash>/``: a superseded render keeps only ``report.json``
  (REQ-RET-02), and its delivered file too if it played by chance, for the
  newest few of its take (REQ-RET-08); a fresh one loses only its ``work/``
  folder (REQ-RET-03).
- ``renders/<id>/<anything else>``: a render that never finished.
- ``cache/<hh>/<hash>.wav``: a derivative no fresh render uses (REQ-RET-04).
- ``releases/<id>/private/<take>/<hash>/``: what a release left out, once a newer one of
  the same take replaced it (REQ-RET-09).
- ``renoise/jobs/*``: job files the bridge left behind.
- ``renoise/scratch/*``: songs the bridge saved so Renoise never asks to (REQ-REN-08).

Sources, stashes, downloads, the catalogue DB and synthdefs are never listed.
Anything changed in the last hour is left alone, so a render in progress is safe.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import time
from collections import Counter
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from mph.config import Retention

RENDERS = "renders"
CACHE = "cache"
RELEASES = "releases"
PRIVATE = "private"  # in a release's own folder: what it left out (REQ-RET-09)
JOBS = Path("renoise") / "jobs"
SCRATCH = Path("renoise") / "scratch"
RELEASED = re.compile(rf"[^/]+/{PRIVATE}/[^/]+/[^/]+")  # a track, a take and a score hash
REPORT = "report.json"
STEMS = "stems"
WORK = "work"
MAIN = "main"  # the variant of reports written before variants existed
SETTLE_S = 3600.0  # leave anything younger than this alone (a render may be running)

SUPERSEDED = "superseded render"
WORK_FILES = "render work files"
UNFINISHED = "unfinished render"
CACHED = "unused cached derivative"
RELEASE_FILES = "private files of a release"
JOB_FILES = "leftover Renoise job"
SCRATCH_SONGS = "Renoise scratch song"
KINDS = (
    SUPERSEDED, WORK_FILES, UNFINISHED, CACHED, RELEASE_FILES, JOB_FILES, SCRATCH_SONGS,
)  # fmt: skip


@dataclass(frozen=True, slots=True)
class Item:
    """One thing to delete. For a superseded render, ``path`` is the render
    folder and everything in it but ``report.json`` goes, and but ``keep``:
    the delivered file of a render that played by chance (REQ-RET-08)."""

    path: Path
    kind: str
    size: int
    why: str
    keep: frozenset[str] = frozenset()


@dataclass(slots=True)
class Plan:
    items: list[Item] = field(default_factory=list)
    kept_renders: int = 0
    renders_size: int = 0  # everything under renders/ now
    releases_size: int = 0  # what releases keep besides (REQ-RET-09),
    kept_private: int = 0  # and how much of that will be theirs alone once the items are gone
    kept_chance: int = 0  # superseded renders that keep their delivered file (REQ-RET-08)

    @property
    def size(self) -> int:
        return sum(i.size for i in self.items)

    def by_kind(self) -> list[tuple[str, int, int]]:
        """(kind, count, bytes) for every kind with something in it."""
        out = []
        for kind in KINDS:
            chosen = [i for i in self.items if i.kind == kind]
            if chosen:
                out.append((kind, len(chosen), sum(i.size for i in chosen)))
        return out


@dataclass(frozen=True, slots=True)
class Render:
    folder: Path
    benchmark: str
    variant: str
    rendered_at: str
    kit: frozenset[str]
    chance: bool = False  # a voice in it played by chance (REQ-AUD-05, REQ-RET-08)
    delivery: str = ""  # its delivered file's name


# --- measuring ----------------------------------------------------------------------


def _files(paths: Iterable[Path]) -> Iterator[os.stat_result]:
    """What the disk says of each file under ``paths``, not following links."""
    for path in paths:
        if path.is_symlink() or path.is_file():
            yield path.lstat()
        elif path.is_dir():
            yield from (p.lstat() for p in path.rglob("*") if p.is_symlink() or p.is_file())


def size_of(*paths: Path) -> int:
    """Bytes on disk under ``paths``: a file with two names there takes its room once."""
    return sum({(f.st_dev, f.st_ino): f.st_size for f in _files(paths)}.values())


class Room:
    """What deleting one thing after another gives back. A file with two names gives its own
    room back only when the second goes too (REQ-RET-09)."""

    def __init__(self) -> None:
        self._gone: Counter[tuple[int, int]] = Counter()

    def freed(self, *paths: Path) -> int:
        """The bytes that ``paths`` give back, once all that was asked for before is gone."""
        size = 0
        for file in _files(paths):
            name = (file.st_dev, file.st_ino)
            self._gone[name] += 1
            size += file.st_size if self._gone[name] == file.st_nlink else 0
        return size


def _newest_change(path: Path) -> float:
    if not path.is_dir() or path.is_symlink():
        return path.lstat().st_mtime
    times = [path.lstat().st_mtime, *(p.lstat().st_mtime for p in path.rglob("*"))]
    return max(times)


UNITS = ((1e9, "GB"), (1e6, "MB"), (1e3, "KB"))


def human(size: int) -> str:
    """Decimal units, as macOS Finder shows them."""
    for scale, unit in UNITS:
        if size >= scale:
            return f"{size / scale:.1f} {unit}"
    return f"{size} B"


# --- what is fresh ------------------------------------------------------------------


def _read_report(folder: Path) -> dict[str, Any] | None:
    try:
        found = json.loads((folder / REPORT).read_text("utf-8"))
    except (OSError, ValueError):
        return None
    return found if isinstance(found, dict) else None


def renders(data_dir: Path) -> tuple[list[Render], list[Path]]:
    """Finished renders (with a report), and folders that never finished."""
    found, unfinished = [], []
    root = data_dir / RENDERS
    for bench in sorted(p for p in root.glob("*") if p.is_dir() and not p.is_symlink()):
        for folder in sorted(p for p in bench.iterdir() if not p.is_symlink()):
            report = _read_report(folder) if folder.is_dir() else None
            if report is None:
                unfinished.append(folder)
                continue
            entries = [k for k in report.get("kit", []) if isinstance(k, dict)]
            kit = frozenset(str(k["hash"]) for k in entries if k.get("hash"))
            files = report.get("files")
            delivery = files.get("delivery") if isinstance(files, dict) else None
            found.append(
                Render(
                    folder,
                    bench.name,
                    str(report.get("variant") or MAIN),
                    str(report.get("rendered_at", "")),
                    kit,
                    chance=any(k.get("chance") is True for k in entries),
                    delivery=delivery if isinstance(delivery, str) else "",
                )
            )
    return found, unfinished


def split_fresh(found: Iterable[Render], keep: int) -> tuple[list[Render], list[Render]]:
    """REQ-RET-01: the newest ``keep`` renders of each benchmark variant are fresh.
    A ``main`` render is from before takes were equal, so no take plays it."""
    groups: dict[tuple[str, str], list[Render]] = {}
    fresh: list[Render] = []
    stale: list[Render] = []
    for render in found:
        if render.variant == MAIN:
            stale.append(render)
            continue
        groups.setdefault((render.benchmark, render.variant), []).append(render)
    for group in groups.values():
        group.sort(key=lambda r: (r.rendered_at, r.folder.name), reverse=True)
        fresh += group[:keep]
        stale += group[keep:]
    return fresh, stale


def kept_by_chance(found: Iterable[Render], keep: int) -> set[Path]:
    """REQ-RET-08: the newest ``keep`` renders of each take that played by
    chance, whose delivered files stay when they are pruned."""
    groups: dict[tuple[str, str], list[Render]] = {}
    for render in (r for r in found if r.chance and r.delivery and r.variant != MAIN):
        groups.setdefault((render.benchmark, render.variant), []).append(render)
    kept: set[Path] = set()
    for group in groups.values():
        group.sort(key=lambda r: (r.rendered_at, r.folder.name), reverse=True)
        kept |= {r.folder for r in group[:keep]}
    return kept


def _audio(folder: Path, keep: frozenset[str] = frozenset()) -> Iterator[Path]:
    """Everything in a render folder except its report, and except ``keep``."""
    return (p for p in folder.iterdir() if p.name != REPORT and p.name not in keep)


# --- the plan -----------------------------------------------------------------------


def plan(
    data_dir: Path,
    policy: Retention,
    *,
    keep: int | None = None,
    now: Callable[[], float] = time.time,
    only: tuple[str, str] | None = None,
) -> Plan:
    """What pruning would delete. ``only`` limits it to one benchmark variant's
    renders (used straight after a render); caches and jobs are then left alone."""
    keep = policy.keep_renders if keep is None else keep
    settled = now() - SETTLE_S

    def old(path: Path) -> bool:
        return _newest_change(path) < settled

    found, unfinished = renders(data_dir)
    if only is not None:
        found = [r for r in found if (r.benchmark, r.variant) == only]
        unfinished = []
    fresh, stale = split_fresh(found, keep)
    renders_size = size_of(data_dir / RENDERS)
    result = Plan(kept_renders=len(fresh), renders_size=renders_size)
    chance = kept_by_chance(found, policy.keep_chance)
    room = Room()
    result.items += _superseded_items(stale, old, room, chance)
    result.kept_chance = sum(1 for r in stale if r.folder in chance)
    if not policy.keep_work:
        result.items += _work_items(fresh, old, room)
    result.items += [
        Item(f, UNFINISHED, room.freed(f), "no report.json: the render stopped before it finished")
        for f in unfinished
        if old(f)
    ]
    if only is None:
        used = frozenset().union(*(r.kit for r in fresh))
        result.items += _cache_items(data_dir, used, old, room)
        kept, rest = split_released(data_dir, keep)
        result.items += _release_items(rest, old, room)
        result.items += _job_items(data_dir, old, room)
        result.items += _scratch_items(data_dir, old, room)
        result.releases_size = size_of(data_dir / RENDERS, *kept, *rest) - renders_size
        result.kept_private = room.freed(*kept)
    return result


Old = Callable[[Path], bool]  # whether nothing in a file or folder changed for a while


def _superseded_items(
    stale: Iterable[Render], old: Old, room: Room, chance: set[Path]
) -> list[Item]:
    items = []
    for render in stale:
        keep = frozenset({render.delivery}) if render.folder in chance else frozenset()
        parts = list(_audio(render.folder, keep))
        if size_of(*parts) and old(render.folder):
            why = f"{render.benchmark} {render.variant}: a newer render replaces it"
            if render.variant == MAIN:
                why = f"{render.benchmark} main: from before takes were equal"
            if keep:
                why += f"; it played by chance, so {render.delivery} stays"
            items.append(Item(render.folder, SUPERSEDED, room.freed(*parts), why, keep))
    return items


def _work_items(fresh: Iterable[Render], old: Old, room: Room) -> list[Item]:
    items = []
    for render in fresh:
        work = render.folder / WORK
        if work.is_dir() and not work.is_symlink() and old(work):
            why = f"{render.benchmark} {render.variant}: only needed while rendering"
            items.append(Item(work, WORK_FILES, room.freed(work), why))
    return items


def _cache_items(data_dir: Path, used: frozenset[str], old: Old, room: Room) -> list[Item]:
    """Derivatives can be rebuilt from their recipe (REQ-CAT-06); stashes live elsewhere."""
    items = []
    for path in sorted((data_dir / CACHE).glob("*/*.wav")):
        if path.is_symlink() or not path.is_file() or path.stem in used or not old(path):
            continue
        why = "no fresh render uses it; `mph catalogue refresh` rebuilds it"
        items.append(Item(path, CACHED, room.freed(path), why))
    return items


def split_released(data_dir: Path, keep: int) -> tuple[list[Path], list[Path]]:
    """REQ-RET-09: the folders with the private files of the newest ``keep`` releases of
    each take, and those of the rest."""
    kept: list[Path] = []
    rest: list[Path] = []
    for take in sorted((data_dir / RELEASES).glob(f"*/{PRIVATE}/*")):
        own = [p for p in take.glob("*") if p.is_dir() and not p.is_symlink()]
        own.sort(key=lambda p: (p.stat().st_mtime_ns, p.name), reverse=True)
        kept += own[:keep]
        rest += own[keep:]
    return kept, rest


def _release_items(folders: Iterable[Path], old: Old, room: Room) -> list[Item]:
    items = []
    for folder in folders:
        if size_of(folder) and old(folder):
            why = (
                f"{folder.parents[2].name} {folder.parent.name}: private files that an "
                "earlier release left out"
            )
            items.append(Item(folder, RELEASE_FILES, room.freed(folder), why))
    return items


def _job_items(data_dir: Path, old: Old, room: Room) -> list[Item]:
    items = []
    for path in sorted((data_dir / JOBS).glob("*")):
        if path.is_file() and not path.is_symlink() and old(path):
            items.append(Item(path, JOB_FILES, room.freed(path), "the job it belonged to is over"))
    return items


def _scratch_items(data_dir: Path, old: Old, room: Room) -> list[Item]:
    """REQ-REN-08: saved only so Renoise could close them without asking."""
    items = []
    for path in sorted((data_dir / SCRATCH).glob("*")):
        if path.is_file() and not path.is_symlink() and old(path):
            why = "saved only so Renoise could close it without asking; renders keep their own song"
            items.append(Item(path, SCRATCH_SONGS, room.freed(path), why))
    return items


# --- deleting -----------------------------------------------------------------------


class PruneError(RuntimeError):
    pass


def _owned(data_dir: Path, path: Path) -> bool:
    """Only paths inside the folders this module owns, reached without links."""
    roots = [data_dir / RENDERS, data_dir / CACHE, data_dir / JOBS, data_dir / SCRATCH]
    if path.is_symlink():
        return path.parent.resolve().is_relative_to(data_dir.resolve())
    real, released = path.resolve(), (data_dir / RELEASES).resolve()
    if real.is_relative_to(released):  # only what a release keeps of what it left out
        return RELEASED.fullmatch(real.relative_to(released).as_posix()) is not None
    return any(real.is_relative_to(root.resolve()) and real != root.resolve() for root in roots)


def _remove(path: Path) -> None:
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    elif path.exists() or path.is_symlink():
        path.unlink()


def apply(data_dir: Path, chosen: Plan) -> int:
    """Delete what the plan lists; returns the bytes freed."""
    freed = 0
    for item in chosen.items:
        if not _owned(data_dir, item.path):
            raise PruneError(f"refusing to delete {item.path}: it isn't mph's to delete")
        if item.kind == SUPERSEDED:
            for part in _audio(item.path, item.keep):
                _remove(part)
        else:
            _remove(item.path)
        freed += item.size
    return freed


def before_render(data_dir: Path, benchmark_id: str, variant: str) -> None:
    """A take that renders again may write into the folder it has. A stem that a release keeps
    under a second name loses its first one here, so that the render makes a new file, and the
    release's stays as it was (REQ-RET-09)."""
    for folder in (data_dir / RENDERS / benchmark_id).glob(f"*/{STEMS}"):
        report = _read_report(folder.parent) or {}
        if folder.is_symlink() or report.get("variant") != variant:
            continue
        for stem in folder.glob("*.wav"):
            if stem.lstat().st_nlink > 1:
                stem.unlink()


def after_render(data_dir: Path, folder: Path, policy: Retention) -> int:
    """REQ-RET-03 and the automatic part of REQ-RET-01, run as a render finishes.
    Its own folder is always kept, whatever ``keep_renders`` says."""
    freed = 0
    work = folder / WORK
    if not policy.keep_work and work.is_dir() and not work.is_symlink():
        freed += size_of(work)
        shutil.rmtree(work)
    if policy.prune_after_render:
        report = _read_report(folder) or {}
        only = (folder.parent.name, str(report.get("variant") or MAIN))
        keep = max(policy.keep_renders, 1)
        chosen = plan(data_dir, policy, keep=keep, only=only, now=lambda: float("inf"))
        chosen.items = [i for i in chosen.items if i.path != folder and i.kind == SUPERSEDED]
        freed += apply(data_dir, chosen)
    return freed
