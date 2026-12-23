"""A brief: what to make, in a few lines (spec/components/briefs.md: REQ-BRF-01,
REQ-BRF-02).

A brief is ``brief.toml`` in a project's folder. It needs only a ``level``,
and ``styles`` or a ``source``; every other field has mph's default, from the
schema (``schema.json``) where the default is a value, or worked out here
where it comes from the project (its ``name`` and ``code``). Defaults that
come from the parts (the tempo, key and form of the brief's styles) are the
assembler's to choose, so they stay ``None`` here.

``new`` writes a brief and its project's folder (REQ-BRF-01).
"""

from __future__ import annotations

import math
import re
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from mph.bench import projects
from mph.bench.mix import HERTZ, HIGHEST_HZ, LOWEST_HZ
from mph.brief import schema

PROJECT_ID = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")  # lower-case words joined by hyphens
MAX_CODE = 6


# A knob as a brief writes it: a number, or a list of values or of [bar, value] points.
Raw = float | tuple[float | tuple[float, ...], ...]


class BriefError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class Source:
    hash: str
    keep: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Brief:
    project: str  # the project's id: its folder's name
    level: int
    name: str
    code: str
    styles: Mapping[str, float] = field(default_factory=dict)  # weights summing to 1
    source: Source | None = None
    seed: int = 1
    about: str = ""
    bpm: float | tuple[float, float] | None = None  # None: the styles' tempos
    key: str | None = None
    swing: float | None = None  # None: its patterns' own
    form: str | tuple[str, ...] | None = None  # a form part's id, or sections written out
    length: int | str | None = None  # bars, or "M:SS"
    sounds: str = "synth"
    engines: tuple[str, ...] = ("supercollider",)
    master: str = "club"
    release: Mapping[str, Any] = field(default_factory=dict)  # what the finished track says
    # about itself (REQ-MST-12)
    played: bool = True
    block: tuple[int, int] | None = None
    parts: Mapping[str, tuple[str, ...]] = field(default_factory=dict)  # "role" or
    # "section.role" -> the ids of the parts it pins, one of each kind at most
    tags: Mapping[str, tuple[str, ...]] = field(default_factory=dict)  # same keys -> words
    knobs: Mapping[str, Mapping[str, Raw]] = field(default_factory=dict)  # same keys, and the
    # mix's sends and "master" where a role would be

    @property
    def form_part(self) -> str:
        """The form part's id it pins, or ""."""
        return self.form if isinstance(self.form, str) else ""


def code_of(project_id: str) -> str:
    """Benchmark letters made from a project's id: the first letter of each
    word, or the first letters of a single word (``love-train-remix`` gives
    LTR, ``drums`` gives DRUMS)."""
    words = [w for w in project_id.split("-") if w]
    letters = "".join(w[0] for w in words) if len(words) > 1 else "".join(words)
    letters = re.sub(r"[^a-z0-9]", "", letters.lower()).upper()[:MAX_CODE]
    if len(letters) < 2 or not letters[0].isalpha():  # noqa: PLR2004 - two letters at least
        letters = f"BR{letters}"[:MAX_CODE]
    return letters


def path_of(folder: Path) -> Path:
    return folder / projects.BRIEF_FILE


def load(folder: Path) -> Brief:
    """The brief in a project's folder, checked against the schema."""
    path = path_of(folder)
    try:
        raw = tomllib.loads(path.read_text("utf-8"))
    except FileNotFoundError as exc:
        raise BriefError(f"{folder.name} has no brief: write {path} (REQ-BRF-01)") from exc
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as exc:
        raise BriefError(f"{path} can't be read: {exc}") from exc
    if found := schema.problems(raw):
        raise BriefError("\n".join(f"{path.name}: {p}" for p in found))
    return parse(folder.name, raw)


def parse(project_id: str, raw: Mapping[str, Any]) -> Brief:
    """A brief from tables that already passed the schema."""
    styles = {str(k): float(v) for k, v in raw.get("styles", {}).items()}
    total = sum(styles.values())
    source = raw.get("source")
    bpm = raw.get("bpm")
    form = raw.get("form")
    block = raw.get("block")
    return Brief(
        project=project_id,
        level=int(raw["level"]),
        name=str(raw.get("name") or project_id),
        code=str(raw.get("code") or code_of(project_id)),
        styles={k: v / total for k, v in sorted(styles.items())},
        source=Source(source["hash"], tuple(source.get("keep", ()))) if source else None,
        seed=int(raw.get("seed", 1)),
        about=str(raw.get("about", "")),
        bpm=(float(bpm[0]), float(bpm[1])) if isinstance(bpm, list) else bpm,
        key=raw.get("key"),
        swing=raw.get("swing"),
        form=tuple(form) if isinstance(form, list) else form,
        length=raw.get("length"),
        sounds=str(raw.get("sounds", "synth")),
        engines=tuple(raw.get("engines", ("supercollider",))),
        master=str(raw.get("master", "club")),
        release=dict(raw.get("release", {})),
        played=bool(raw.get("played", True)),
        block=(int(block[0]), int(block[1])) if block else None,
        parts=_by_role(raw.get("parts", {})),
        tags=_by_role(raw.get("tags", {})),
        knobs=_knobs(raw.get("knobs", {})),
    )


def _by_role(raw: Mapping[str, Any]) -> dict[str, tuple[str, ...]]:
    """Pins or tags by role, or by section and role as ``section.role``."""

    def listed(value: Any) -> tuple[str, ...]:
        return (value,) if isinstance(value, str) else tuple(value)

    found: dict[str, tuple[str, ...]] = {}
    for key, value in raw.items():
        if isinstance(value, dict):
            found.update({f"{key}.{role}": listed(own) for role, own in value.items()})
        else:
            found[key] = listed(value)
    return found


def _knobs(raw: Mapping[str, Any]) -> dict[str, dict[str, Raw]]:
    """Knobs by role, or by section and role as ``section.role``."""
    found: dict[str, dict[str, Raw]] = {}
    for key, table in raw.items():
        for name, value in table.items():
            if isinstance(value, dict):
                own = f"{key}.{name}"
                found[own] = {k: _knob(k, v, f"[knobs.{own}] {k}") for k, v in value.items()}
            else:
                found.setdefault(key, {})[name] = _knob(name, value, f"[knobs.{key}] {name}")
    return found


def _knob(name: str, raw: Any, where: str) -> Raw:
    """A knob as a brief writes it (REQ-ASM-13): a number, or a list of values or of
    [bar, value] points, whose bars count from the section's first."""
    if not isinstance(raw, list | tuple):
        return _value(name, raw, where)
    pairs = [isinstance(v, list | tuple) for v in raw]
    if not any(pairs):
        return tuple(_value(name, v, where) for v in raw)
    if not all(pairs):
        raise BriefError(f"{where} mixes values with [bar, value] points: write one or the other")
    points = [(float(bar), _value(name, value, where)) for bar, value in raw]
    bars = [bar for bar, _ in points]
    if not all(map(math.isfinite, bars)) or bars != sorted(bars) or bars[0] < 1:
        raise BriefError(f"{where}: its points go in order of their bars, from bar 1")
    return tuple(points)


def _value(name: str, raw: Any, where: str) -> float:
    """A value a knob can have: a number, and for a frequency one that can be heard."""
    value = float(raw)
    if name in HERTZ and not LOWEST_HZ <= value <= HIGHEST_HZ:
        raise BriefError(
            f"{where} needs a frequency from {LOWEST_HZ:g} to {HIGHEST_HZ:g} Hz, not {value:g}"
        )
    if math.isnan(value) or value == math.inf:  # -inf is a send that is shut
        raise BriefError(f"{where} needs a number, not {value:g}")
    return value


def stub(project_id: str) -> str:
    """The project.toml a new brief's project starts with, until it is assembled."""
    return f'name = "{project_id}"\n'


def new(
    root: Path,
    project_id: str,
    *,
    level: int,
    styles: Mapping[str, float] | None = None,
    source: str = "",
) -> Path:
    """Write a new project's folder in ``root`` with its brief, and return it."""
    if not PROJECT_ID.fullmatch(project_id):
        raise BriefError(f"{project_id!r}: a project's id is lower-case words joined by hyphens")
    raw: dict[str, Any] = {"level": level}
    if styles:
        raw["styles"] = dict(styles)
    if source:
        raw["source"] = {"hash": source}
    if found := schema.problems(raw):
        raise BriefError("\n".join(found))
    folder = root / project_id
    if folder.exists() and (not folder.is_dir() or any(folder.iterdir())):
        raise BriefError(f"{folder} is already there: pick another id")
    folder.mkdir(parents=True, exist_ok=True)  # an empty one is as good as new
    (folder / projects.PROJECT_FILE).write_text(stub(project_id), "utf-8")
    path_of(folder).write_text(_written(raw), "utf-8")
    return folder


def _written(raw: Mapping[str, Any]) -> str:
    lines = [
        "# What to make (spec/components/briefs.md). Every field but level, and styles",
        "# or a source, has mph's default. `mph brief check` says what mph can't supply yet.",
        f"level = {raw['level']}",
    ]
    if "styles" in raw:
        blend = ", ".join(f"{k} = {v:g}" for k, v in raw["styles"].items())
        lines.append(f"styles = {{ {blend} }}")
    if "source" in raw:
        lines.append(f'source = {{ hash = "{raw["source"]["hash"]}" }}')
    return "\n".join(lines) + "\n"
