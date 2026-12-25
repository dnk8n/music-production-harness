"""A mix's moves in another track (spec/components/briefs.md, REQ-ASM-15).

A mix's automation counts the bars of its own track. That a filter opens from bar
17 to bar 33 means something only because those bars were the build, so a mix is
read by the form it was written over (``form_of``). ``Moves`` gives each section
of a track what the mix did in the section of its own that is most like it
(``likeness``): by whether the beat plays, the roles they share, how full each is
and where it falls.

A move over in less than a bar is a gesture, such as an echo thrown on a word or
a breath before the drop: it keeps its length and its place in the bar. A longer
one is a turn, which stretches or shrinks with its section (``moved``). When a
part comes in is the form's to say, so a level's long silences stay behind
(``sounding``).

With no form to read it by, a control is held at the middle of the values it had
(``Moves.over``).
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from mph.bench.mix import SILENT_DB, Lane
from mph.brief import forms
from mph.brief.forms import Section
from mph.brief.turns import Knob, between, joined, read
from mph.parts.registry import FORM, Part, Registry

BEATS = frozenset({"kick", "break"})  # what carries the beat: a section has one, or is a break
SHARED = 0.5  # what the roles two sections share count for, beside each of the other three:
# one track has keys where another has stabs
LEVEL = "level"
GESTURE = 1.0  # bars: a move's points closer than this belong together
LINES = (4, 2, 1)  # a turn's points fall on lines of so many bars, the longest that fits


@dataclass(frozen=True, slots=True)
class Place:
    """What a section is in its track: who plays, how full it is beside the fullest,
    and where its middle falls, from 0 to 1."""

    roles: frozenset[str]
    full: float
    where: float


def places(sections: Sequence[Section]) -> tuple[Place, ...]:
    most = max(len(s.roles) for s in sections) or 1
    bars = sections[-1].last
    return tuple(
        Place(frozenset(s.roles), len(s.roles) / most, (s.first - 1 + s.bars / 2) / bars)
        for s in sections
    )


def likeness(a: Place, b: Place) -> float:
    """How much alike two sections of two tracks are: the higher, the more."""
    beat = bool(BEATS & a.roles) == bool(BEATS & b.roles)
    every = a.roles | b.roles
    shared = len(a.roles & b.roles) / len(every) if every else 1.0
    return beat - abs(a.full - b.full) - abs(a.where - b.where) + SHARED * shared


def form_of(mix: Part, registry: Registry) -> Part | None:
    """The form a mix's automation was written over: the one it names, or the one
    that shares a take with it."""
    if mix.form:
        return registry.get(mix.form)
    return next((form for form in registry.of(FORM) if form.takes & mix.takes), None)


# --- one section's moves in another ------------------------------------------------------


def moved(knob: Knob, old: Section, new: Section) -> Knob:
    """What a control did over one section, over another that may be longer or shorter."""
    if isinstance(knob, float):
        return knob
    gestures = _gestures([(bar - old.first, value) for bar, value in knob])
    shifts = _shifts([math.floor(gesture[0][0]) for gesture in gestures], old.bars, new.bars)
    placed: list[tuple[float, float]] = []
    for gesture, by in zip(gestures, shifts, strict=True):
        for bar, value in gesture:
            at = min(bar + by, new.bars)
            if not placed or at >= placed[-1][0]:  # no room for it before the one that follows
                placed.append((at, value))
    return tuple((new.first + bar, value) for bar, value in placed)


def _gestures(points: Sequence[tuple[float, float]]) -> list[list[tuple[float, float]]]:
    """The points in groups, those less than a bar apart together."""
    found = [[points[0]]]
    for before, point in itertools.pairwise(points):
        if point[0] - before[0] < GESTURE:
            found[-1].append(point)
        else:
            found.append([point])
    return found


def _shifts(starts: Sequence[int], old: int, new: int) -> list[int]:
    """How many bars later each gesture plays in a section of ``new`` bars than in one
    of ``old``: the first stays at the start, the last goes with the end, and any
    between them goes to the nearest line that keeps them apart."""
    if len(starts) == 1:
        return [0]
    apart = min(later - earlier for earlier, later in itertools.pairwise(starts)) * new / old
    line = next((bars for bars in LINES if bars <= apart), LINES[-1])
    between_them = [
        line * math.floor(start * new / old / line + 0.5) - start for start in starts[1:-1]
    ]
    return [0, *between_them, new - old]


def sounding(knob: Knob) -> Knob | None:
    """A level without its silences of a bar or longer: it takes the one beside each.
    None when it is never heard."""
    points = ((0.0, knob), (GESTURE, knob)) if isinstance(knob, float) else knob
    groups = [
        (silent, list(found))
        for silent, found in itertools.groupby(points, key=lambda p: p[1] <= SILENT_DB)
    ]
    if all(silent for silent, _ in groups):
        return None
    heard: list[tuple[float, float]] = []
    for n, (silent, found) in enumerate(groups):
        rests = silent and found[-1][0] - found[0][0] >= GESTURE
        beside = groups[n - 1][1][-1] if n else groups[min(1, len(groups) - 1)][1][0]
        heard += [(bar, beside[1]) for bar, _ in found] if rests else found
    return knob if isinstance(knob, float) else tuple(heard)


# --- the moves of a whole track ----------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Moves:
    """How a mix's automation plays over a track's sections."""

    bars: int  # the mix's own track's
    own: tuple[Section, ...]  # and its sections; none when no form says them
    here: tuple[Section, ...]
    form: str = ""  # the id of the form that says them
    itself: bool = False  # this track has that form too, so each section moves as itself

    @classmethod
    def of(cls, mix: Part, form: Part | None, here: tuple[Section, ...], known: Registry) -> Moves:
        """A mix's moves in a track with these sections, from a form part or not."""
        own = form_of(mix, known)
        if own is None:
            return cls(mix.bars, (), here)
        sections = forms.of_part(own)
        itself = form is not None and form.id == own.id
        return cls(sections[-1].last, sections, here, own.id, itself)

    @property
    def as_written(self) -> bool:
        """Whether every bar of this track is the same bar of the mix's own."""
        return self.itself and self.here[-1].last <= self.bars

    def heard_in(self, role: str, automate: Mapping[str, Any]) -> tuple[int, ...]:
        """The sections of the mix's track where a role was heard, by its strip's own
        automation, or every one when it wasn't in that track at all."""
        plays = [n for n, section in enumerate(self.own) if role in section.roles]
        if LEVEL in automate:
            level = read(automate[LEVEL])
            spans = {n: (self.own[n].first, self.own[n].last) for n in plays}
            heard = [n for n in plays if sounding(between(level, LEVEL, *spans[n])) is not None]
            plays = heard or plays
        return tuple(plays or range(len(self.own)))

    def model(self, index: int, among: Iterable[int] | None = None) -> int:
        """Which of the mix's own sections one of this track's moves as."""
        if self.itself:
            return index
        mine, theirs = places(self.here)[index], places(self.own)
        candidates = range(len(theirs)) if among is None else among
        return max(candidates, key=lambda n: (likeness(mine, theirs[n]), -n))

    def over(self, lane: Lane, sections: Iterable[int], among: Iterable[int] | None = None) -> Knob:
        """What a control of the mix does over some of this track's sections: ``among``
        are those of its own it may move as (``heard_in``), for a voice's."""
        if not self.own:
            return lane.middle(self.bars)
        written = lane.points
        if not lane.in_octaves:  # silence is silence, however it is written
            written = tuple((bar, max(value, SILENT_DB)) for bar, value in written)
        spans = []
        for index in sections:
            section, model = self.here[index], self.own[self.model(index, among)]
            knob = between(written, lane.target, model.first, model.last)
            if among is not None and lane.target == LEVEL:  # a voice's: the form says when it plays
                knob = sounding(knob) or 0.0
            spans.append((section.first, section.last, moved(knob, model, section)))
        return joined(spans)

    def said(self, moving: Sequence[str]) -> str:
        """Which section each of the track's moves as, in words, or what is held."""
        if not self.own:
            listed = ", ".join(moving)
            return f"held where its own track moves them, at the middle of their values: {listed}"
        pairs = [(s, self.own[self.model(n)]) for n, s in enumerate(self.here)]
        listed = ", ".join(f"{s.name} as {m.name} ({m.first}-{m.last})" for s, m in pairs)
        return f"each section moves as the one most like it in {self.form}: {listed}"
