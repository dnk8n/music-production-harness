"""What a brief's knobs do over a track's sections (spec/components/briefs.md:
REQ-ASM-13).

A brief writes a knob as a number, which holds; as a list of values, which
turns it evenly from the section's first bar to its end; or as [bar, value]
points, their bars counted from the section's first (``placed``). Here each
becomes a value or points in the track's own bars, and ``Turns`` joins a
voice's knobs over the sections it plays in: where a section doesn't set one,
it goes on as the mix moves it (REQ-ASM-15) or rests where its part left it.
``knobs.py`` puts them where they go.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from mph.bench.mix import Lane
from mph.brief.brief import Raw

Points = tuple[tuple[float, float], ...]  # (bar of the track, value), as a lane has them
Knob = float | Points  # held at a value, or turned
DIGITS = 4  # of a bar or a value worked out here


def placed(name: str, raw: Raw, first: int, last: int) -> Knob:
    """A knob as a brief writes it, over the bars ``first`` to ``last``."""
    if isinstance(raw, float):
        return raw
    points = [(first + v[0] - 1, v[1]) for v in raw if isinstance(v, tuple)]
    if points:
        ends = max(last + 1, points[-1][0])
        points = [(first, points[0][1]), *points, (ends, points[-1][1])]
        return between(joined([(first, last, tuple(points))]), name, first, last)
    values = [v for v in raw if isinstance(v, float)]
    if len(values) == 1:
        return values[0]
    gap = (last + 1 - first) / (len(values) - 1)
    return tuple((round(first + n * gap, DIGITS), v) for n, v in enumerate(values))


def between(knob: Knob, name: str, first: int, last: int) -> Knob:
    """What a knob does in the bars ``first`` to ``last``."""
    if isinstance(knob, float):
        return knob
    end = last + 1
    lane = Lane(name, knob)
    leaves = next((v for bar, v in knob if bar == end), lane.at(end))  # before a jump there
    inside = [(bar, v) for bar, v in knob if first < bar < end]
    return ((first, lane.at(first)), *inside, (end, leaves))


def joined(spans: Sequence[tuple[int, int, Knob]]) -> Knob:
    """A knob over the sections it is set in, as one lane: each is a first bar, a
    last bar and what it does there. Between two it stays where the first left it,
    and one that never moves is a number."""
    points: list[tuple[float, float]] = []
    for first, last, knob in spans:
        own = ((first, knob), (last + 1, knob)) if isinstance(knob, float) else knob
        if points and points[-1][0] < first:
            points.append((first, points[-1][1]))
        for bar, value in own:
            if len(points) > 1 and points[-2][0] == bar:  # a bar holds two points, for a jump
                points[-1] = (bar, value)
            elif not points or points[-1] != (bar, value):
                points.append((bar, value))
    values = {value for _, value in points}
    if len(values) == 1:
        return values.pop()
    last_one = len(points) - 1
    return tuple(
        p
        for n, p in enumerate(points)
        if n in (0, last_one) or not points[n - 1][1] == p[1] == points[n + 1][1]
    )


@dataclass(frozen=True, slots=True)
class Turns:
    """What a brief sets a voice's, a send's or the master's knobs to, over the
    sections it plays in."""

    spans: tuple[tuple[int, int, Mapping[str, Knob]], ...] = ()  # first bar, last bar, knobs

    @property
    def names(self) -> tuple[str, ...]:
        return tuple(dict.fromkeys(name for _, _, own in self.spans for name in own))

    @property
    def bars(self) -> tuple[int, int]:
        """The first bar it plays and the last."""
        return self.spans[0][0], self.spans[-1][1]

    def over(self, name: str, rest: Knob) -> Knob:
        """One knob over them all, at ``rest`` where a section doesn't set it, which may
        be a lane of the track's own."""
        return joined(
            [
                (first, last, own.get(name, between(rest, name, first, last)))
                for first, last, own in self.spans
            ]
        )


def plain(value: float) -> float:
    """A number as a score writes it: a whole one without a decimal point."""
    value = round(value, DIGITS)
    return int(value) if value.is_integer() else value


def written(knob: Points) -> list[list[float]]:
    """A lane as a score writes it."""
    return [[plain(float(bar)), plain(value)] for bar, value in knob]


def read(raw: Sequence[Sequence[float]]) -> Points:
    """A lane as a score writes it, as points."""
    return tuple((float(bar), float(value)) for bar, value in raw)


def said(name: str, knob: Knob) -> str:
    """'cutoff at 900', or 'cutoff turning from 300 to 2400'."""
    if isinstance(knob, float):
        return f"{name} at {knob:g}"
    values = [value for _, value in knob]
    low, high = min(values), max(values)
    return (
        f"{name} turning from {values[0]:g} to {values[-1]:g}"
        if ({values[0], values[-1]} == {low, high})
        else f"{name} turning between {low:g} and {high:g}"
    )
