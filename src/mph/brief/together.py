"""Whether the parts of a track go together (spec/components/briefs.md:
REQ-ASM-14, REQ-ASM-17, REQ-ASM-18).

``choose.py`` scores a part by its styles, its stars and its tags, and a form by
how much of its cast the parts can play. This says how a part goes with the rest
of the track, from 0 to 1: a mix counts by the voices it has a place for
(``mixes``), a line by how little it clashes with the lines chosen before it and
those that are bound to come (``line``, ``standing``), and a closed hat that is alone
on top by how it keeps a bar moving (``hat``).

Two notes clash when one is a semitone above a lower one, whatever the octave
between them. A minor chord's ninth and third are the exception, with their
root below them.
"""

from __future__ import annotations

import math
import re
from collections.abc import Collection, Iterable, Iterator, Sequence

from mph.bench.score import HOLD, VELOCITY, bars_of
from mph.brief import choose, doubles, forms, fullness, harmony
from mph.brief.assembly import Work
from mph.brief.harmony import OCTAVE, Played
from mph.parts.registry import PATTERN, Part

HALF = re.compile(r"_[a-d]$")  # strings_a and strings_b are halves of one part, piano_a to
# piano_d a pianist's hands
HAT = "chh"
SPARSE = frozenset({HAT, "ohh", "ride"})  # those that mostly play four times a bar
RUB, NINTH = 1, 2  # semitones: above a lower note, and of a chord's ninth above its root

Heard = Sequence[frozenset[int]]  # the notes that sound in each sixteenth


# --- a mix -------------------------------------------------------------------------------


def mixes(mix: Part, roles: Collection[str]) -> float:
    """The share of a track's roles that a mix has a strip for."""
    return len(set(roles) & set(mix.body.get("voices", {}))) / len(roles)


# --- lines -------------------------------------------------------------------------------


def standing(work: Work) -> Iterator[Part]:
    """The lines that can't give way to others: those the brief pins, and a role's only
    one."""
    for role in dict.fromkeys(role for section in work.sections for role in section.roles):
        ids = [i for key, pins in work.brief.parts.items() if _role(key) == role for i in pins]
        pinned = [p for i in ids if (p := work.registry.get(i)) is not None and p.kind == PATTERN]
        fitting = [p for p in _written(work, role) if choose.fit(p, work.brief.styles) > 0]
        only = [p for p in fitting if len(fitting) == 1 and not doubles.follows(work, p)]
        yield from (p for p in pinned or only if harmony.pitched(p.body))


def _role(key: str) -> str:
    return key.rpartition(".")[2]


def _written(work: Work, role: str) -> list[Part]:
    return choose.on_grid(choose.patterns(work.registry, role), triplets=work.triplets)


def line(work: Work, part: Part) -> float:
    """How well a pattern goes with the lines of other roles the track has already. One
    half of a part goes no better than the best of its other halves does, since one of
    them plays with it. One that follows another role's line goes as that one does."""
    if doubles.follows(work, part):
        return 1.0
    halves = [p for p in work.registry.of(PATTERN) if _halves(p.role, part.role) and _one(p, part)]
    return min(_beside(work, part), max((_beside(work, half) for half in halves), default=1.0))


def _beside(work: Work, part: Part) -> float:
    others = [p for p in work.lines if p.role != part.role and not p.takes & part.takes]
    if not others or not harmony.pitched(part.body):
        return 1.0
    return max(0.0, 1 - 2 * clash(part, others, work.brief.key, work.played))


def hat(work: Work, part: Part) -> float:
    """How well a closed hat keeps a bar moving by itself, in a track whose fullest
    section has no shaker or the like to do it (REQ-ASM-14)."""
    if part.role != HAT or not work.sections:
        return 1.0
    beside = set(work.sections[forms.fullest(work.sections)].roles) & fullness.TOPS
    return 1.0 if beside - SPARSE else fullness.moving([part.body]) ** 2


def with_its_half(work: Work, role: str, candidates: Sequence[Part]) -> list[Part]:
    """The patterns of one half of a part that go with the half the track has already,
    or every one when none does."""
    other = next((p for p in work.lines if _halves(p.role, role)), None)
    if other is None:
        return list(candidates)
    return [p for p in candidates if _one(p, other)] or list(candidates)


def _halves(one: str, other: str) -> bool:
    """Whether two roles are the halves of one, such as strings_a and strings_b."""
    return one != other and HALF.sub("", one) == HALF.sub("", other) and bool(HALF.search(one))


def _one(part: Part, other: Part) -> bool:
    """Whether two halves are one part's: one take played both, or both have one name."""
    return bool(part.takes & other.takes) or part.name == other.name


def clash(
    part: Part, others: Sequence[Part], key: str | None, played: Played | None = None
) -> float:
    """The share of the time a line sounds together with others, all in one key, in
    which it clashes with one of them. It is the most that any of them has it, too: a
    pad that rubs against every stab does so for little of its own time."""
    moves = harmony.of(key, [*others, part], played).moves
    mine, *theirs = (_heard(p, moves.get(p.id, 0)) for p in (part, *others))
    return max(_rubbing(mine, found) for found in (theirs, *([one] for one in theirs)))


def _rubbing(mine: Heard, theirs: Sequence[Heard]) -> float:
    together = rubbed = 0
    for step in range(math.lcm(len(mine), *map(len, theirs))):
        notes = mine[step % len(mine)]
        beside = [found for other in theirs if (found := other[step % len(other)])]
        if notes and beside:
            together += 1
            rubbed += any(_rub(notes, found) for found in beside)
    return rubbed / together if together else 0.0


def _heard(part: Part, semitones: int) -> Heard:
    """The notes a line has sounding in each sixteenth, its chord's included."""
    chord = harmony.chord_of(part)
    heard = []
    for written in harmony.lines(part.body):
        if "notes" not in written:
            continue
        gate = [symbol for bar in bars_of(str(written.get("gate", ""))) for symbol in bar]
        held: int | None = None
        for note, symbol in zip(harmony.notes_of(written), gate, strict=False):
            if symbol in VELOCITY:
                held = note
            elif symbol != HOLD:
                held = None
            sounds: Iterable[int] = () if held is None else (held + semitones + c for c in chord)
            heard.append(frozenset(sounds))
    return heard


def _rub(ours: frozenset[int], theirs: frozenset[int]) -> bool:
    """Whether a note of one clashes with a note of the other."""
    every = ours | theirs
    return any(
        high > low
        and (high - low) % OCTAVE == RUB
        and not any(root < low and (low - root) % OCTAVE == NINTH for root in every)
        for lows, highs in ((ours, theirs), (theirs, ours))
        for low in lows
        for high in highs
    )
