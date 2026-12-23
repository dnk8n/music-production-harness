"""A bass line of a track's own (spec/components/briefs.md, REQ-ASM-12).

A track is known by its bass line, and mph's parts hold few of them. So an
assembled track keeps a line's notes, in their order, and plays them in the
rhythm of a drum: a figure (``figures.py``) from a take that passed, turned to
where it answers the kick best and no drum of the track plays it already. Each
phrase's last bar turns it again, so a phrase comes round.

A line of several bars, with a chord to each, keeps each bar's notes in that
bar. Every note plays, takes its accent with it and rings until a step before
the next. One that slides, as a 303's do, leads into the next from the step
before it.
"""

from __future__ import annotations

import itertools
import math
import random
from collections.abc import Collection, Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from mph.bench.score import BAR, HOLD, STEPS, VELOCITY, bars_of
from mph.brief import choose, figures
from mph.brief.assembly import Work
from mph.brief.choose import Choice, seeded
from mph.brief.figures import Figure
from mph.parts.registry import Part

KICK = "kick"
PHRASE = 4  # bars
REST, SLIDE = ".", "S"


@dataclass(frozen=True, slots=True)
class Rhythm:
    """A drum's figure as a line plays it: turned by some eighths, and by others in
    each phrase's last bar."""

    figure: Choice
    eighths: int
    last: int

    @property
    def bars(self) -> int:
        """How many it lasts before it comes round: whole phrases."""
        return math.lcm(len(figures.of(self.figure.part.body)), PHRASE)

    def hits(self, bars: int) -> list[int]:
        """The steps it plays over some bars, counted from the first."""
        written = figures.of(self.figure.part.body)
        found = []
        for bar in range(bars):
            by = self.last if bar % PHRASE == PHRASE - 1 else self.eighths
            steps = figures.turned(written, by)[bar % len(written)]
            found += [bar * STEPS + step for step in sorted(steps)]
        return found

    @property
    def said(self) -> str:
        by = f", {_later(self.eighths)}" if self.eighths else ""
        again = _later(self.last) if self.last else "as written"
        return f"its notes in the rhythm of {self.figure.part.id}{by} ({again} every fourth bar)"


def _later(eighths: int) -> str:
    return "an eighth later" if eighths == 1 else f"{eighths} eighths later"


def rhythm(work: Work, role: str, others: Sequence[Part], pin: Part | None = None) -> Rhythm | None:
    """The rhythm of a line that plays with these other patterns: a figure drawn as
    every part is, but weighed by how well it answers the kick; or the one pinned.
    None when mph knows no figure."""
    kicks = [found for p in others if p.role == KICK and (found := figures.of(p.body))]
    taken = {figures.of(p.body) for p in others}
    draw = seeded(work.brief.seed, "rhythm", role)
    if pin is not None:
        return Rhythm(choose.pinned(pin, work.stars_of), *_turns(pin, kicks, taken, draw))
    known = figures.known(work.registry)
    turns = {p.id: _turns(p, kicks, taken, draw) for p in known}
    chosen = choose.choose(
        known,
        styles=work.brief.styles,
        draw=draw,
        stars_of=work.stars_of,
        worth=lambda p: figures.answers(figures.turned(figures.of(p.body), turns[p.id][0]), kicks),
    )
    if chosen is None:
        return None
    if chosen.stand_in:
        work.gap(f"no drum's figure fits {work.blend()}", f"the {role} plays {chosen.part.id}'s")
    return Rhythm(chosen, *turns[chosen.part.id])


def _turns(
    part: Part, kicks: Collection[Figure], taken: Collection[Figure], draw: random.Random
) -> tuple[int, int]:
    """The eighths a figure is turned by to answer the kicks best, and next best,
    leaving out where a drum already plays it; the draw settles a tie."""

    def rank(eighths: int) -> tuple[bool, float]:
        found = figures.turned(figures.of(part.body), eighths)
        return found in taken, -figures.answers(found, kicks)

    best, next_best, *_ = sorted(draw.sample(range(figures.TURNS), figures.TURNS), key=rank)
    return best, next_best


# --- the line's notes in it ---------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class _Note:
    pitch: str
    accent: str
    slides: bool


def _notes(line: Mapping[str, Any]) -> list[list[_Note]]:
    """The notes a line plays in each of its bars, in order."""
    gate = str(line["gate"])
    plain = _row([REST] * STEPS * len(bars_of(gate)))
    rows = (gate, line["notes"], line.get("accent") or plain, line.get("slide") or plain)
    return [
        [
            _Note(pitch, accented, slid == SLIDE)
            for symbol, pitch, accented, slid in zip(*bar, strict=True)
            if symbol in VELOCITY
        ]
        for bar in zip(*(bars_of(str(row)) for row in rows), strict=True)
    ]


def played(line: Mapping[str, Any], rhythm: Rhythm) -> dict[str, Any]:
    """A line's body with its notes in a rhythm, over a whole number of phrases."""
    written = _notes(line)
    bars = math.lcm(len(written), rhythm.bars)
    length = bars * STEPS
    placed = dict(_placed(written, rhythm.hits(bars), length))
    rows = {row: [REST] * length for row in ("gate", "accent", "slide")}
    rows["notes"] = [HOLD] * length
    starts = sorted(placed)
    for start, following in zip(starts, [*starts[1:], starts[0] + length], strict=True):
        note, slides = placed[start]
        rows["notes"][start], rows["gate"][start] = note.pitch, "x"
        rows["accent"][start] = note.accent
        rows["slide"][start] = SLIDE if slides else REST
        for held in range(start + 1, following - 1):
            rows["gate"][held % length] = HOLD
    return {**line, **{name: _row(cells) for name, cells in rows.items() if name in line}}


def _placed(
    written: Sequence[Sequence[_Note]], hits: Sequence[int], length: int
) -> Iterator[tuple[int, tuple[_Note, bool]]]:
    """Each step a note falls on, the note, and whether it slides into the next: the
    notes of each of the line's bars in turn, over the bars that play them."""
    turns = [itertools.cycle(notes) for notes in written]
    slides = any(note.slides for notes in written for note in notes)
    taken = set(hits)
    for hit in hits:
        notes, before = turns[hit // STEPS % len(written)], (hit - 1) % length
        note = next(notes)
        if note.slides and before not in taken:
            yield before, (note, True)
            note = next(notes)
        yield hit, (note, slides and (hit + 1) % length in taken)


def _row(cells: Sequence[str]) -> str:
    bars = (" ".join(cells[at : at + STEPS]) for at in range(0, len(cells), STEPS))
    return f" {BAR} ".join(bars)
