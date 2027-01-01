"""Parts and briefs made in the tests, for choosing, fitting and assembling."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path
from typing import Any

from mph.brief import assemble, brief, choose, schema, written
from mph.brief.assembly import Assembly, Drawn, Work
from mph.brief.feel import FEEL
from mph.config import AudioPolicy, MasterTargets
from mph.parts import registry
from mph.parts.registry import Part, Registry, Source

FOUR = "X . . . X . . . X . . . X . . ."
EIGHTHS = "x . x . x . x . x . x . x . x ."
OFFBEATS = ". . o . . . o . . . o . . . o ."
SIXTEENTHS = "x x x x x x x x x x x x x x x x"
BACKBEAT = ". . . . X . . . . . . . X . . ."
TRIPLETS = "x . x x . x x . x x . x"  # twelve steps to the bar
TARGETS = MasterTargets(-8.0, -0.3, -14.0, -1.0)
AUDIO = AudioPolicy(96000, 48000, 24, "aiff")
DETROIT = {"detroit-techno": 1.0}
JERSEY = {"jersey-garage": 1.0}
BOTH = {**DETROIT, **JERSEY}
PLAYED = {"drop": 0.1, "nudge_ms": 3.0}
CODE = "DEMOG"  # ids in an area that starts with DEMO are made up


def benchmark(take: str) -> str:
    """The made-up benchmark a take is of, such as BM-KICKFOUR-00 for kick-four."""
    return f"BM-{''.join(c for c in take.upper() if c.isalpha())}-00"


def part(
    kind: str,
    group: str,
    name: str,
    body: Mapping[str, Any],
    *,
    styles: Mapping[str, float] | None = None,
    stars: int | None = 5,
    take: str = "",
    **fields: Any,
) -> Part:
    """A part from one take: a benchmark's of its own, unless it says which."""
    played = take or f"{group}-{name}"
    source = Source(benchmark(played), played, f"{played:0<16}", "", stars)
    return Part(
        id=f"{kind}/{group.replace('_', '-')}/{name}",
        kind=kind,
        path=Path(),
        body=body,
        role=group if kind in registry.ROLED else "",
        styles=DETROIT if styles is None else styles,
        sources=(source,),
        **fields,
    )


def grid(role: str, name: str, row: str = FOUR, /, **fields: Any) -> Part:
    """A drum's pattern, with what it chokes and any chances it plays by among the fields."""
    own: dict[str, Any] = {k: fields.pop(k) for k in ("chokes", *FEEL) if k in fields}
    return part("pattern", role, name, {"grid": row, **own}, **fields)


def line(role: str, name: str, notes: str, gate: str, /, **fields: Any) -> Part:
    return part("pattern", role, name, {"notes": notes, "gate": gate}, **fields)


def sound(role: str, name: str, synth: str = "", /, **fields: Any) -> Part:
    """A sound part: a synth's, or one from the catalogue when it names none."""
    played = {"synth": synth} if synth else {"role": role, "words": ["909"]}
    body = {"sound": played, **fields.pop("body", {})}
    return part("sound", role, name, body, **fields)


def made(part: Part, *sources: Source) -> Part:
    """The part as an agent makes one, with no take of its own but these."""
    return replace(part, sources=sources, made="for a test")


def registry_of(*parts: Part) -> Registry:
    return Registry({p.id: p for p in parts})


def groove(**fields: Any) -> list[Part]:
    """A drum and bass groove's parts, one pattern and one sound to a role, and a
    mix that leaves them as they are."""
    gate = ". x x x . x x x . x x x . x x x"
    return [
        grid("kick", "four", FOUR, **fields),
        grid("clap", "backbeat", BACKBEAT, **fields),
        grid("chh", "eighths", EIGHTHS, chokes=["ohh"], **fields),
        grid("ohh", "offbeats", OFFBEATS, **fields),
        line("bass", "rolling", " ".join(["A1"] * 16), gate, **fields),
        sound("kick", "909", "mph_kick909", **fields),
        sound("clap", "909", "mph_clap", **fields),
        sound("chh", "909", "mph_hat", **fields),
        sound("ohh", "909", "mph_hat", body={"params": {"decay": 0.45}}, **fields),
        sound("bass", "sub", "mph_bass", pitched=True, **fields),
        part("mix", "house", "plain", {}, tags=(registry.PRODUCTION,), **fields),
    ]


def brief_of(**fields: Any) -> brief.Brief:
    """A brief as its file would give it, of Detroit techno unless it says otherwise."""
    raw = {"level": 1, "styles": dict(DETROIT), "code": CODE, **fields}
    assert schema.problems(raw) == []  # it is one mph would read
    return brief.parse("night-drive", raw)


def work(found: Registry, **fields: Any) -> Work:
    return Work(brief_of(**fields), found, TARGETS, choose.recorded_stars)


def assembled(found: Registry, **fields: Any) -> Assembly:
    """The track a brief makes of these parts, once its files have loaded as scores."""
    return again(found, None, **fields)


def again(found: Registry, had: Drawn | None, /, **fields: Any) -> Assembly:
    """The same for a track that had some of its parts already."""
    track = assemble.assemble(brief_of(**fields), found, TARGETS, AUDIO, had=had)
    written.texts(track)
    return track
