"""How much the drums change within a phrase (spec/components/benchmarks.md, REQ-BEN-29).

A phrase is eight bars, counted from where its section starts, or its take when that has
none. Two bars are the same when the same drums play on the same steps, a break the same
pieces of itself, however loud they are. ``of`` says how many different bars a phrase has,
on average over a take's whole phrases, as it is written and as chance plays it
(REQ-BEN-20), and how many bars in a row are one and the same as written.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from itertools import groupby
from statistics import fmean

from mph.bench.score import STEPS, TRIPLETS, Event, Score, events

PHRASE = 8  # bars
PLACES = 1  # decimals in the report

Bar = frozenset[tuple[str, int, int]]  # who strikes, on which step, and which piece of a break


def of(score: Score, found: Sequence[Event]) -> dict[str, object]:
    """The report's variety, of a score and the events that its take plays; nothing for a
    take without a whole phrase in which every bar has a drum."""
    played = _phrases(score, found)
    written = _phrases(score, events(score, chance=False))
    if not written:
        return {}
    return {
        "phrases": len(written),
        "different_bars": _mean(len(set(bars)) for bars in written),
        "different_bars_played": _mean(len(set(bars)) for bars in played),
        "same_bar_in_a_row": _mean(max(len(list(g)) for _, g in groupby(b)) for b in written),
    }


def _mean(counts: Iterable[int]) -> float:
    return round(fmean(counts), PLACES)


def _phrases(score: Score, found: Iterable[Event]) -> list[list[Bar]]:
    """The bars of each whole phrase that the drums play through."""
    bars = _struck(score, found)
    spans = [(s.first - 1, s.last) for s in score.sections] or [(0, score.bars)]
    starts = [n for first, last in spans for n in range(first, last - PHRASE + 1, PHRASE)]
    every = [[bars.get(n + k, Bar()) for k in range(PHRASE)] for n in starts]
    return [phrase for phrase in every if all(phrase)]


def _struck(score: Score, found: Iterable[Event]) -> Mapping[int, Bar]:
    """What the drums strike in each bar."""
    steps = {
        v.name: TRIPLETS if v.triplets else STEPS
        for v in score.voices
        if not (v.melodic or v.clips or v.phrases)
    }
    bars: defaultdict[int, set[tuple[str, int, int]]] = defaultdict(set)
    for event in found:
        if event.voice in steps and not event.strike:
            bar, step = divmod(event.step, steps[event.voice])
            bars[bar].add((event.voice, step, event.slice))
    return {bar: frozenset(hits) for bar, hits in bars.items()}
