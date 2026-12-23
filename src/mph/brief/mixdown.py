"""An assembled track's mix and master (spec/components/briefs.md: REQ-ASM-11).

A mix part gives the track channel strips, sends and a sidechain, fitted to
the voices it has: a strip goes to every voice of its role, and a sidechain
whose targets aren't in the track ducks the voices that hold notes instead.
A track's mix is one made for production (the tag ``PRODUCTION``), unless
the brief pins one or asks for other tags. One that doesn't fit the styles
stands in before one that was only a trial.

A mix's automation follows the bars of the track it came from. In a track
with the same take's form, at its own length or shorter, it moves as it did
there; in any other, each control it moves is held at the middle of the
values it had (``held``).

The brief's knobs go in last (REQ-ASM-13): on the strips, the sends and the
master, whatever the mix part set or moved there.

The master is the brief's: the club's or streaming's targets from the config
(REQ-MST-06), as loud as the limiter goes without saturating (REQ-MST-08),
with a mono low end and the stages before the limiter (``STAGES``), and the
mix part's own strip, stages and Maximizer where it has them.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from typing import Any

from mph.bench import mix as mixing
from mph.brief import choose, forms, harmony, knobs
from mph.brief.assembly import Voice, Work
from mph.brief.choose import Choice, seeded
from mph.brief.forms import Section
from mph.parts.registry import MIX, PRODUCTION, Part

MAXIMIZER = {"boost": 10.0, "ceiling": -1.0}  # a start for Renoise's: SuperCollider's limiter
# finds its own boost (REQ-MST-08)
MASTERING = frozenset({"maximizer", "loudness", "true_peak", "settle"})
STAGES = {"mono_below": 120.0, "warmth": 1.5, "glue": 2.0, "clipper": 2.0}  # REQ-MST-09, -10


def automated(part: Part) -> bool:
    return any(table.get("automate") for table in _tables(part.body))


def _tables(body: Mapping[str, Any]) -> Iterator[Mapping[str, Any]]:
    yield from body.get("voices", {}).values()
    yield from body.get("sends", {}).values()
    yield body.get("master", {})


def moves_here(mix: Part, form: Choice | None, bars: int) -> bool:
    """Whether a mix's automation follows a track of ``bars``: it came with the
    track's form, which was made no longer (``forms.fitted``)."""
    if not automated(mix):
        return True
    if form is None or not mix.takes & form.part.takes:
        return False
    return bars <= forms.of_part(form.part)[-1].last


def chosen(work: Work) -> Choice | None:
    """The mix the brief pins, or one drawn from those made for production, or with
    the tags it asks for; None when there isn't a mix at all."""
    if pins := work.brief.parts.get(MIX):
        part = work.registry.get(pins[0])
        return None if part is None else choose.pinned(part, work.stars_of)
    tags = work.tagged(MIX, work.brief.tags.get(MIX, ())) or (PRODUCTION,)
    found = choose.choose(
        work.registry.of(MIX),
        styles=work.brief.styles,
        tags=tags,
        draw=seeded(work.brief.seed, MIX, *tags),
        stars_of=work.stars_of,
    )
    if found is None:
        work.gap("there is no mix part at all", "each voice plays at its role's level")
    elif found.stand_in:
        work.gap(f"no mix fits {work.blend()}", f"{found.part.id} stands in")
    return found


@dataclass(slots=True)
class Mixed:
    """The voices as a mix plays them, and how it was fitted, in words."""

    voices: tuple[Voice, ...]
    held: list[str] = field(default_factory=list)  # the controls held still
    turned: list[str] = field(default_factory=list)  # the sends' and master's the brief turns

    @property
    def fitted(self) -> tuple[str, ...]:
        still = (
            f"held where its own track moves them, at the middle of their values: "
            f"{', '.join(self.held)}",
        )
        return (*(still if self.held else ()), *_turned("it is", self.turned))


def mix_into(
    track: dict[str, Any],
    work: Work,
    mix: Choice | None,
    form: Choice | None,
    voices: tuple[Voice, ...],
    *,
    sections: Sequence[Section],
) -> Mixed:
    """Write a mix and the brief's master into the track, and return the voices
    as they play in it."""
    body: Mapping[str, Any] = {} if mix is None else mix.part.body
    follows = mix is None or moves_here(mix.part, form, int(track["bars"]))
    still = 0 if mix is None or follows else mix.part.bars
    found = Mixed(voices)
    tables = track["voices"]
    for voice in voices:
        strip = body.get("voices", {}).get(voice.role, {})
        settings, moves = dict(strip.get("mix", {})), dict(strip.get("automate", {}))
        if still and moves:
            settings, moves = held(settings, moves, still), {}
            found.held.append(f"{voice.name}'s {' and '.join(strip['automate'])}")
        tables[voice.name].update({"mix": settings} if settings else {})
        tables[voice.name].update({"automate": moves} if moves else {})
    turned = knobs.on_voices(tables, work, voices, list(body.get("sends", {})))
    if sends := _sends(body.get("sends", {}), tables, still, found):
        track["sends"] = sends
    fullest = max(range(len(track["sections"])), key=lambda n: len(track["sections"][n]["play"]))
    if chain := _sidechain(body.get("sidechain"), voices, fullest):
        track["sidechain"] = chain
    track["master"] = _master(work, _still("the master", body.get("master", {}), still, found))
    found.turned = knobs.on_mix(track, work, sections)
    found.voices = tuple(
        replace(
            v,
            table=tables[v.name],
            fitted=(*v.fitted, *_turned("its strip", turned.get(v.name, ()))),
        )
        for v in voices
    )
    return found


def _turned(what: str, said: Sequence[str]) -> tuple[str, ...]:
    return (f"{what} as the brief turns it: {', '.join(said)}",) if said else ()


def held(settings: Mapping[str, Any], moves: Mapping[str, Any], bars: int) -> dict[str, Any]:
    """A strip's settings, or a send's with its effect's, with each control its
    automation moves set to the middle of the values it had over its own track's
    ``bars``."""
    found = dict(settings)
    effects = mixing.EFFECT_MOVES.get(str(settings.get("kind")), ())
    strip = mixing.strip(None, moves, "a mix part")
    for lane in strip.lanes if strip is not None else ():
        middle = round(lane.middle(bars), 3 if lane.target in mixing.RANGES else 1)
        if lane.target in (*mixing.MOVABLE, *effects):
            found[lane.target] = middle
        else:
            found["send"] = {**found.get("send", {}), lane.target: middle}
    return found


def _still(name: str, table: Mapping[str, Any], still: int, found: Mixed) -> dict[str, Any]:
    """A send's or the master's table, with its automation held when it can't move here."""
    moves = table.get("automate", {})
    if not still or not moves:
        return dict(table)
    found.held.append(f"{name}'s {' and '.join(moves)}")
    return held({k: v for k, v in table.items() if k != "automate"}, moves, still)


def _sends(
    sends: Mapping[str, Mapping[str, Any]],
    tables: Mapping[str, Mapping[str, Any]],
    still: int,
    found: Mixed,
) -> dict[str, Any]:
    """The sends something here feeds: a voice, or a send that a voice feeds.
    A send only feeds those after it (REQ-MIX-02), so one pass finds them all."""
    fed = {name for table in tables.values() for name in _fed_by(table.get("mix", {}), table)}
    kept: dict[str, Any] = {}
    for name, send in sends.items():
        if name in fed:
            kept[name] = _still(name, send, still, found)
            fed |= set(_fed_by(send, send))
    return kept


def _fed_by(strip: Mapping[str, Any], table: Mapping[str, Any]) -> tuple[str, ...]:
    return (*strip.get("send", {}), *table.get("automate", {}))


def _sidechain(
    chain: Mapping[str, Any] | None, voices: tuple[Voice, ...], fullest: int
) -> dict[str, Any] | None:
    """The mix's sidechain on this track's voices: its trigger is the trigger
    role's voice in the fullest section, and it ducks its targets, or every
    voice that holds notes when none of its targets is here."""
    if chain is None:
        return None
    triggers = [v for v in voices if v.role == str(chain.get("trigger"))]
    if not triggers:
        return None
    trigger = next((v for v in triggers if fullest in v.sections), triggers[0])
    named = set(map(str, chain.get("targets", ())))
    ducked = [v.name for v in voices if v.role in named] or [
        v.name for v in voices if harmony.pitched(v.pattern.part.body)
    ]
    targets = [name for name in ducked if name not in {v.name for v in triggers}]
    if not targets:
        return None
    settings = {k: v for k, v in chain.items() if k not in ("trigger", "targets")}
    return {"trigger": trigger.name, "targets": targets, **settings}


def _master(work: Work, strip: Mapping[str, Any]) -> dict[str, Any]:
    club = work.brief.master == "club"
    targets = work.targets
    return {
        **STAGES,
        **{k: v for k, v in strip.items() if k not in MASTERING},
        "maximizer": dict(strip.get("maximizer", MAXIMIZER)),
        "loudness": targets.target_lufs_integrated if club else targets.streaming_lufs_integrated,
        "true_peak": targets.max_true_peak_dbtp if club else targets.streaming_true_peak_dbtp,
        "settle": True,
    }
