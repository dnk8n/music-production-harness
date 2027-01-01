"""A sub drop falls alone (spec/components/briefs.md, REQ-ASM-20).

A ``boom`` is one long note that falls onto the key's lowest, where a section starts.
A bassline that starts there with it is the same pitch twice, and the two beat against
each other. So in the bar where one falls the basslines are silent, by their strips,
and come in with the next bar (``alone``).
"""

from __future__ import annotations

import itertools
from collections.abc import Collection, Iterator, Mapping, Sequence
from typing import Any

from mph.bench.mix import SILENT_DB
from mph.bench.score import VELOCITY, bars_of
from mph.brief.assembly import Voice
from mph.brief.follow import LEVEL
from mph.brief.forms import Section
from mph.brief.turns import between, joined, read, written

BOOM = "boom"
BASSLINES = frozenset({"sub", "roots", "bass"})


def alone(
    tables: dict[str, dict[str, Any]], voices: Sequence[Voice], sections: Sequence[Section]
) -> dict[str, str]:
    """Silence each bassline in the bars where a boom falls; how, in words, for each voice
    that waits for one."""
    falls = {
        bar for v in voices if v.role == BOOM for bar in _struck(tables[v.name], _bars(v, sections))
    }
    said = {}
    for voice in voices:
        bars = _bars(voice, sections)
        if voice.role in BASSLINES and (waits := sorted(falls.intersection(bars))):
            tables[voice.name] = _silent(tables[voice.name], bars, falls)
            listed = ", ".join(map(str, waits))
            said[voice.name] = f"silent in bar {listed}, where a boom falls"
    return said


def _bars(voice: Voice, sections: Sequence[Section]) -> list[int]:
    """The bars of the track that a voice plays in."""
    return [b for n in voice.sections for b in range(sections[n].first, sections[n].last + 1)]


def _struck(table: Mapping[str, Any], bars: Sequence[int]) -> Iterator[int]:
    """Those of its bars where a voice strikes a note: its rows go round from bar 1."""
    rows = bars_of(str(table.get("gate", "")))
    for bar in bars:
        if not VELOCITY.keys().isdisjoint(rows[(bar - 1) % len(rows)]):
            yield bar


def _silent(table: dict[str, Any], bars: Sequence[int], falls: Collection[int]) -> dict[str, Any]:
    """A voice whose strip is silent in some of its bars, and as it was in the others."""
    strip, automate = dict(table.get("mix", {})), table.get("automate", {})
    rest = float(strip.pop(LEVEL, 0.0))
    level = read(automate[LEVEL]) if LEVEL in automate else rest
    spans = []
    # bars in a row that are all silent, or all heard
    for (silent, _), run in itertools.groupby(
        enumerate(bars), key=lambda found: (found[1] in falls, found[1] - found[0])
    ):
        first, *more = [bar for _, bar in run]
        last = more[-1] if more else first
        spans.append((first, last, SILENT_DB if silent else between(level, LEVEL, first, last)))
    knob = joined(spans)
    lane = {"level": written(((bars[0], knob),) if isinstance(knob, float) else knob)}
    return {**table, **({"mix": strip} if strip else {}), "automate": {**automate, **lane}}
