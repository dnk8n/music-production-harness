"""The figures drums play, for a bass line to play its notes in
(spec/components/briefs.md, REQ-ASM-12), and when a drum plays at all.

A figure is the steps a drum of the clave family plays, a bar at a time. It is
turned by whole eighth notes, so the notes it plays between the eighths stay
between them.
"""

from __future__ import annotations

import math
from collections.abc import Collection, Mapping
from fractions import Fraction
from typing import Any

from mph.bench.score import GHOST, MAYBE, STEPS, VELOCITY, bars_of
from mph.brief import choose, harmony
from mph.brief.fit import REST
from mph.parts.registry import PATTERN, Part, Registry

LINES = frozenset({"bass", "acid"})  # the roles that play a line of their own
DRUMS = ("bell", "clave", "conga", "cowbell", "dunun", "rim", "slap", "tom", "tone")
SURE = frozenset(VELOCITY) - {GHOST, MAYBE}  # the notes that are always there to be heard
HITS = range(3, 10)  # in a bar: with fewer it is no line, and with more no figure
EIGHTH = 2  # steps
TURNS = STEPS // EIGHTH
JUST_AFTER = 0.5  # what a note a sixteenth after a kick is worth: the kick still covers it

Figure = tuple[frozenset[int], ...]  # the steps played in each of a pattern's bars


def of(body: Mapping[str, Any]) -> Figure:
    """The steps a drum's grid of sixteenths plays, bar by bar; empty for a
    pattern that isn't one."""
    rows = bars_of(str(body.get("grid", "")))
    if any(len(row) != STEPS for row in rows):
        return ()
    return tuple(frozenset(n for n, symbol in enumerate(row) if symbol in SURE) for row in rows)


def known(registry: Registry) -> list[Part]:
    """The patterns whose figures a line could play in."""
    drums = [part for role in DRUMS for part in choose.patterns(registry, role)]
    return [p for p in drums if (found := of(p.body)) and all(len(bar) in HITS for bar in found)]


def for_line(part: Part, role: str) -> bool:
    """Whether a part pinned to a role is a drum's, for a line to play in its rhythm."""
    return role in LINES and part.kind == PATTERN and any(of(part.body))


def struck(table: Mapping[str, Any]) -> tuple[int, set[Fraction]]:
    """The bars a drum's row lasts, and where in them it plays, its ghost and maybe
    notes too."""
    if pulse := int(table.get("pulse", 0)):
        steps = math.lcm(pulse, STEPS)
        return steps // STEPS, {Fraction(at, STEPS) for at in range(0, steps, pulse)}
    bars = bars_of(str(table.get("grid", ""))) or [[]]
    return len(bars), {
        number + Fraction(step, len(bar))
        for number, bar in enumerate(bars)
        for step, symbol in enumerate(bar)
        if symbol != REST
    }


def sounds_after(line: Mapping[str, Any], drum: Mapping[str, Any]) -> bool:
    """Whether a line sounds in the sixteenth after any of a drum's hits, its ghost notes
    aside; it may, when its notes aren't in one row."""
    rows = [str(written.get("gate", "")) for written in harmony.lines(line)]
    cells = [symbol != REST for row in rows for bar in bars_of(row) for symbol in bar]
    if len(rows) != 1 or not cells:
        return True
    bars, hits = struck({**drum, "grid": str(drum.get("grid", "")).replace(GHOST, REST)})
    every = math.lcm(bars * STEPS, len(cells)) // STEPS
    return any(
        cells[int((start + hit) * STEPS + 1) % len(cells)]
        for start in range(0, every, bars)
        for hit in hits
    )


def turned(figure: Figure, eighths: int) -> Figure:
    """A figure some eighths later, wrapped round its bar."""
    return tuple(frozenset((step + eighths * EIGHTH) % STEPS for step in bar) for bar in figure)


def answers(figure: Figure, kicks: Collection[Figure]) -> float:
    """How well a figure answers the kicks, from 0 to 1: a note on a kick counts
    for nothing, one a sixteenth after it for half, and any later one in full."""
    bars = math.lcm(len(figure), *(len(kick) for kick in kicks))
    kicked = {bar * STEPS + step for k in kicks for bar in range(bars) for step in k[bar % len(k)]}
    hits = [bar * STEPS + step for bar in range(bars) for step in figure[bar % len(figure)]]
    worth = [
        0.0 if hit in kicked else JUST_AFTER if (hit - 1) % (bars * STEPS) in kicked else 1.0
        for hit in hits
    ]
    return sum(worth) / len(worth)
