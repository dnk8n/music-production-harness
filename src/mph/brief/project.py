"""Write an assembled project beside its brief, and keep what someone changed
(spec/components/briefs.md: REQ-ASM-02, REQ-ASM-07).

``assembled.toml`` records what a project was made from: the brief's hash,
its seed, each part by its hash with its stars, and the hash of each file as
it was written. The next assembly overwrites only files that still have the
hash it wrote, and the project.toml ``mph brief new`` started the project
with; a file someone edited since is kept as it is, unless ``force`` is set.
Comparing the two records says what changed in between: the brief, a part or
its stars, or else mph itself or its config.

It also records what the seed drew for each slot, which the next assembly
``had`` already and keeps, while the brief asks for the same styles, seed and
kind of sounds (REQ-ASM-16).
"""

from __future__ import annotations

import hashlib
import json
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from mph.bench import projects
from mph.brief import brief as briefs
from mph.brief import written
from mph.brief.assembly import Assembly, Drawn, Used
from mph.brief.brief import Brief
from mph.brief.knobs import turn_the_mix
from mph.parts.write import value

WRITTEN, SAME, KEPT = "written", "unchanged", "kept"


def digest(data: bytes) -> str:
    return hashlib.blake2b(data, digest_size=8).hexdigest()


@dataclass(frozen=True, slots=True)
class Outcome:
    """What became of the project's files."""

    files: Mapping[str, str]  # name -> WRITTEN, SAME or KEPT
    changes: tuple[str, ...]  # what is different from the last assembly, in words

    @property
    def kept(self) -> tuple[str, ...]:
        return tuple(name for name, state in self.files.items() if state == KEPT)


def write(folder: Path, found: Assembly, *, force: bool = False) -> Outcome:
    """Write the project's files, all but those someone changed since the last time."""
    texts = written.texts(found)
    before = record(folder)
    hashes: dict[str, str] = dict(before.get("files", {}))
    states: dict[str, str] = {}
    for name, text in texts.items():
        path, data = folder / name, text.encode()
        have = path.read_bytes() if path.is_file() else None
        if have == data:
            states[name] = SAME
        elif have is None or force or _ours(name, have, hashes, found.brief):
            path.write_bytes(data)
            states[name] = WRITTEN
        else:
            states[name] = KEPT
            hashes.pop(name, None)
            continue
        hashes[name] = digest(data)
    record_text = assembled_text(folder, found, hashes)
    after = tomllib.loads(record_text)
    path = folder / projects.ASSEMBLED_FILE
    if not path.is_file() or path.read_text("utf-8") != record_text:
        path.write_text(record_text, "utf-8")
    return Outcome(states, changes(before, after))


def _ours(name: str, have: bytes, hashes: Mapping[str, str], brief: Brief) -> bool:
    """Whether a file is as assembling wrote it, or as `mph brief new` did."""
    if hashes.get(name) == digest(have):
        return True
    return name == projects.PROJECT_FILE and have == briefs.stub(brief.project).encode()


def record(folder: Path) -> dict[str, Any]:
    """What the last assembly recorded, or nothing."""
    try:
        return tomllib.loads((folder / projects.ASSEMBLED_FILE).read_text("utf-8"))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError):
        return {}


def _asked(brief: Brief) -> str:
    """What a brief's draws are made from, as a hash."""
    asked = {"styles": dict(brief.styles), "seed": brief.seed, "sounds": brief.sounds}
    return digest(json.dumps(asked, sort_keys=True).encode())


def had(folder: Path, brief: Brief) -> Drawn:
    """What the last assembly drew, or nothing when the brief asks for something else."""
    last = record(folder)
    drawn = last.get("drawn", {})
    if drawn.get("asked") != _asked(brief):
        return Drawn()
    played = frozenset(str(part["id"]) for part in last.get("part", ()))
    swing = drawn.get("swing", last.get("swing"))  # a track from before it was the styles'
    return Drawn(drawn.get("parts", {}), drawn.get("bpm"), drawn.get("triplets"), played, swing)


def _drawn_lines(found: Assembly) -> list[str]:
    said = (
        "What the seed drew for each slot, with the styles' tempo, swing and grid: the track keeps "
        "them while its brief has the same styles, seed and sounds, and `mph assemble "
        '--fresh` draws them again (REQ-ASM-16). "" is none: that hat borrows no feel, or '
        "has the level it had, or that line or drum plays as it was written."
    )
    drawn = found.drawn
    return [
        "",
        *written.comment(said),
        "[drawn]",
        f"asked = {value(_asked(found.brief))}",
        f"bpm = {value(drawn.bpm)}",
        f"swing = {value(drawn.swing)}",
        f"triplets = {value(drawn.triplets)}",
        "",
        "[drawn.parts]",
        *(f"{value(slot)} = {value(part)}" for slot, part in sorted(drawn.parts.items())),
    ]


def assembled_text(folder: Path, found: Assembly, hashes: Mapping[str, str]) -> str:
    brief = briefs.path_of(folder)
    lines = written.comment(
        "What `mph assemble` made this project from (REQ-ASM-02): the brief and each part "
        "by its hash, with the part's stars, and each file as it wrote it. It overwrites "
        "a file only while it still has the hash here (REQ-ASM-07)."
    )
    lines += [
        f"brief = {value(digest(brief.read_bytes()))}",
        f"level = {found.brief.level}",
        f"seed = {found.brief.seed}",
        f"bpm = {value(found.track['bpm'])}",
        f"swing = {value(found.swing)}",
        *([f"key = {value(found.key)}"] if found.key else []),
        f"block = {value(list(found.block))}",
        *(["turned = true  # its mix, by the brief's knobs"] if turn_the_mix(found.brief) else []),
    ]
    for used in found.used():
        lines += ["", "[[part]]", *_part_lines(used)]
    lines += _drawn_lines(found)
    lines += ["", "[files]", *(f"{value(name)} = {value(h)}" for name, h in sorted(hashes.items()))]
    return "\n".join(lines) + "\n"


def _part_lines(used: Used) -> list[str]:
    fields: dict[str, Any] = {"id": used.part.id, "hash": used.part.digest}
    if used.stars is not None:
        fields["stars"] = used.stars
    fields["plays"] = list(used.plays)
    if used.stand_in:
        fields["stand_in"] = True
    if used.moved:
        fields["moved"] = True
    return [f"{k} = {value(v)}" for k, v in fields.items()]


def changes(before: Mapping[str, Any], after: Mapping[str, Any]) -> tuple[str, ...]:
    """What is different between two records of a project."""
    if not before:
        return ()
    found = [
        f"{said} changed"
        for field, said in (("brief", "the brief"), ("seed", "the seed"))
        if before.get(field) != after.get(field)
    ]
    old = {p["id"]: p for p in before.get("part", [])}
    new = {p["id"]: p for p in after.get("part", [])}
    for part_id in sorted(old.keys() | new.keys()):
        if part_id not in new:
            found.append(f"{part_id} is no longer used")
        elif part_id not in old:
            found.append(f"{part_id} is used now")
        elif said := _changed(old[part_id], new[part_id]):
            found.append(f"{part_id} {said}")
    was, now = before.get("files", {}), after.get("files", {})
    if not found and any(was[name] != now[name] for name in was.keys() & now.keys()):
        found.append("mph itself or its config changed")
    return tuple(found)


def _changed(was: Mapping[str, Any], now: Mapping[str, Any]) -> str:
    """What changed about a part both records used, or ""."""
    if was.get("hash") != now.get("hash"):
        return "itself changed"
    if was.get("stars") != now.get("stars"):
        return f"went from {was.get('stars', 'no')} to {now.get('stars', 'no')} stars"
    return ""
