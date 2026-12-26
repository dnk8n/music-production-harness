"""Whether a track's fullest section is full (spec/components/briefs.md, REQ-ASM-14).

A beat by itself leaves the room empty between its hits, however good it is. What
fills it is a floor under it, something held in the middle and something fine on
top, which several voices may share. ``thin`` looks for the three in the section
where the most voices play, and says which of them nobody there plays.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from fractions import Fraction
from typing import Any

from mph.bench.score import HOLD, STEPS, VELOCITY, bars_of
from mph.brief import harmony
from mph.brief.assembly import Voice
from mph.brief.forms import Section

LOW = 48  # C3: a line that goes under it is a floor, and one that goes over it a middle
HELD = STEPS // 2  # sixteenths: longer than a beat leaves empty
FINE = STEPS // 2  # steps a bar: eighths, at least
TOPS = frozenset({"chh", "ohh", "hat", "shaker", "ride", "tamb", "cymbal"})
LOOP = "loop"  # the tag of a pattern that strikes a played loop
MISSING = {
    "floor": "there's no bass under the beat: a bass, a sub or an 808's line would carry it",
    "middle": "nothing is held between the hits: a pad, strings or a long recording would "
    "fill the room there",
    "top": "nothing fine plays on top: a hat, a shaker or a ride in eighths or sixteenths would "
    "keep it moving",
}


def thin(voices: Sequence[Voice], sections: Sequence[Section], bpm: float) -> tuple[str, ...]:
    """What nobody plays in the track's fullest section, in words."""
    counts = [sum(n in voice.sections for voice in voices) for n in range(len(sections))]
    fullest = counts.index(max(counts))
    here = sections[fullest]
    playing = [v for v in voices if fullest in v.sections]
    has = {part for v in playing for part in _gives(v, bpm)}
    has |= {"top"} if _fine(playing) else set()
    where = f"{here.name} (bars {here.first} to {here.last}), its fullest section"
    return tuple(f"in {where}, {words}" for part, words in MISSING.items() if part not in has)


def _gives(voice: Voice, bpm: float) -> set[str]:
    """Which of a floor, a middle and a top a voice is by itself."""
    table, found = voice.table, set[str]()
    lines = [line for line in harmony.lines(table) if "notes" in line]
    if lines:
        low, high = harmony.reach(table)
        if voice.role == harmony.PAD and not table.get("chord"):
            high += max(harmony.TRIAD)  # its synth adds it
        found |= {"floor"} if low < LOW else set()
        found |= {"middle"} if high >= LOW and max(map(_held, lines)) >= HELD else set()
    elif float(table.get("seconds", 0.0)) >= HELD * 60 / bpm / 4:  # a long recording
        found.add("middle")
    if voice.role in TOPS and LOOP in voice.pattern.part.tags:
        found.add("top")
    return found


def _held(line: Mapping[str, Any]) -> int:
    """The longest a line holds a note, in sixteenths."""
    longest = run = 0
    for symbol in (s for bar in bars_of(str(line.get("gate", ""))) for s in bar):
        run = run + 1 if symbol == HOLD and run else int(symbol in VELOCITY)
        longest = max(longest, run)
    return longest


def _fine(playing: Sequence[Voice]) -> bool:
    """Whether the hats, the shaker and the like keep a bar moving between them."""
    struck = [_struck(voice.table) for voice in playing if voice.role in TOPS]
    bars = math.lcm(*(length for length, _ in struck))
    every = {
        start + at for length, hits in struck for start in range(0, bars, length) for at in hits
    }
    return len(every) / bars >= FINE


def _struck(table: Mapping[str, Any]) -> tuple[int, set[Fraction]]:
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
        if symbol != "."
    }
