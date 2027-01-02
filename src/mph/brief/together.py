"""Whether the parts of a track go together (spec/components/briefs.md:
REQ-ASM-12, REQ-ASM-14, REQ-ASM-17, REQ-ASM-18).

``choose.py`` scores a part by its styles, its stars and its tags, and a form by
how much of its cast the parts can play. This says how a part goes with the rest
of the track, from 0 to 1: a mix counts by the voices it has a place for
(``mixes``), a line by how little it clashes with the lines chosen before it and
those that are bound to come (``line``, ``standing``), a closed hat that is alone
on top by how it keeps a bar moving (``hat``), and a pattern for less once the take
it is from would give the track most of what it plays (``its_own``). Those of one
player, and the chords with the bass under them, come from one place (``with_its_kin``),
and a bass made for long notes plays those (``as_long``).

Two notes clash when one is a semitone above a lower one, whatever the octave
between them. A minor chord's ninth and third are the exception, with their
root below them.
"""

from __future__ import annotations

import math
from collections.abc import Collection, Iterable, Iterator, Sequence
from functools import lru_cache

from mph.bench.score import HOLD, VELOCITY
from mph.brief import choose, doubles, figures, forms, fullness, harmony
from mph.brief.assembly import Work, elsewhere, too_close
from mph.brief.forms import Section
from mph.brief.harmony import OCTAVE, Played
from mph.parts.registry import PATTERN, Part

ROOTS = "roots"  # the bass under a track's chords: a track that has it has chords that move
CHORDS = frozenset({ROOTS, "piano", "keys", "strings", "cello", "pad"})  # who plays them
GIVES_WAY = 0.2  # what a pattern of a take that has given its share counts for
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
    """The patterns that can't give way to others: those the brief pins, and a role's
    only one."""
    for role in dict.fromkeys(role for section in work.sections for role in section.roles):
        ids = [i for key, pins in work.brief.parts.items() if _role(key) == role for i in pins]
        found = [p for i in ids if (p := work.registry.get(i)) is not None]
        pinned = [p for p in found if (p.kind, p.role) == (PATTERN, role)]
        fitting = [p for p in _written(work, role) if choose.fit(p, work.brief.styles) > 0]
        only = [p for p in fitting if len(fitting) == 1 and not doubles.follows(work, p)]
        yield from pinned or only


def joins(work: Work, part: Part, *, own: bool = False) -> None:
    """Note a pattern that a track has, and its line where it plays one of its own: what
    the brief pins does so even where it would follow another's."""
    if part not in work.patterns:
        work.patterns.append(part)
    plays = harmony.pitched(part.body) and (own or not doubles.follows(work, part))
    if plays and part not in work.lines:
        work.lines.append(part)


def _role(key: str) -> str:
    return key.rpartition(".")[2]


def _written(work: Work, role: str) -> list[Part]:
    return choose.on_grid(choose.patterns(work.registry, role), triplets=work.triplets)


def line(work: Work, part: Part) -> float:
    """How well a pattern goes with the lines of other roles the track has already. One
    of several that go together goes no better than the best of the others does, since
    one of them plays with it, and a chord counts for less where nobody else who plays
    the track's chords has a part of it. A line that follows another role's goes as
    that one does."""
    if doubles.follows(work, part):
        return 1.0
    with_it = _its_kin(work, part)
    best = max((_beside(work, p) for p in with_it), default=1.0)
    return min(_beside(work, part), best) * _whole(work, part, {p.role for p in with_it})


def _whole(work: Work, part: Part, have: Collection[str]) -> float:
    """How much of a track's chords there is beside one of them, in a track that has a
    bass under them. The more is missing, the faster it counts for less."""
    roles = work.roles
    others = {role for role in roles if kin(role, part.role, roles)}
    if ROOTS not in others | {part.role}:
        return 1.0
    return (len(others & set(have)) / len(others)) ** 3 if others else 1.0


def _beside(work: Work, part: Part) -> float:
    others = beside(part, work.lines, work.sections)
    if not others or not harmony.pitched(part.body):
        return 1.0
    return max(0.0, 1 - 2 * clash(part, others, work.brief.key, work.played, work.roles))


def beside(part: Part, lines: Iterable[Part], sections: Sequence[Section]) -> list[Part]:
    """The lines that one is weighed against: those of other roles that ever play when it
    does, but for what one take played with it, unless that is the same chord."""
    roles = {role for section in sections for role in section.roles}
    meets = {role for s in sections if part.role in s.roles for role in s.roles} - {part.role}
    return [
        p
        for p in lines
        if p.role in meets and (not p.takes & part.takes or kin(p.role, part.role, roles))
    ]


def hat(work: Work, part: Part) -> float:
    """How well a closed hat keeps a bar moving by itself, in a track whose fullest
    section has no shaker or the like to do it (REQ-ASM-14)."""
    if part.role != HAT or not work.sections:
        return 1.0
    beside = set(work.sections[forms.fullest(work.sections)].roles) & fullness.TOPS
    return 1.0 if beside - SPARSE else fullness.moving([part.body]) ** 2


# --- those that come together ------------------------------------------------------------


def with_its_kin(work: Work, role: str, candidates: Sequence[Part]) -> list[Part]:
    """The patterns of a role that go with what its kin have in the track already, or
    every one when none does."""
    roles = work.roles
    other = next((p for p in work.patterns if kin(p.role, role, roles)), None)
    if other is None:
        return list(candidates)
    return [p for p in candidates if _one(p, other)] or list(candidates)


def kin(one: str, other: str, roles: Collection[str]) -> bool:
    """Whether two roles go together in a track of these: one player's, such as piano_a
    and piano_b or conga_open and conga_slap, or the chords of a track that has a bass
    under them."""
    mine, _, more = one.partition("_")
    theirs, _, others = other.partition("_")
    if one == other:
        return False
    if more and others and mine == theirs:
        return True
    return {mine, theirs} <= CHORDS and {ROOTS, one, other} <= set(roles)


def _its_kin(work: Work, part: Part) -> list[Part]:
    """The patterns of other roles that come with one."""
    roles, every = work.roles, work.registry.of(PATTERN)
    return [p for p in every if kin(p.role, part.role, roles) and _one(p, part)]


def _one(part: Part, other: Part) -> bool:
    """Whether two patterns are one's: one take played both, or both have one name."""
    return bool(part.takes & other.takes) or part.name == other.name


def as_long(work: Work, line: Part, sounds: Sequence[Part]) -> list[Part]:
    """The sounds for a line: of those that one take has for its role, such as a bass
    for long notes and one for short, the one whose own notes last most like its."""
    off = {sound.id: _apart(work, sound, line) for sound in sounds}
    return [
        sound
        for sound in sounds
        if not any(s.takes & sound.takes and off[s.id] < off[sound.id] for s in sounds)
    ]


def _apart(work: Work, sound: Part, line: Part) -> float:
    """How many doublings lie between the longest note of a line and the longest that a
    sound played in its take; where either has none, a NaN: not nearer, and not further."""
    mine, theirs = _lasts(line), [_lasts(p) for p in _own(work, sound)]
    return min((abs(math.log2(n / mine)) for n in theirs if n and mine), default=math.nan)


def _lasts(part: Part) -> int:
    """The longest a line holds a note, in steps; 0 for a pattern that holds none."""
    return doubles.longest(str(part.body.get("gate", "")))


def _own(work: Work, sound: Part) -> Iterator[Part]:
    """The patterns that a sound played in the takes it is from."""
    voices = {(s.benchmark, s.variant, s.voice) for s in sound.sources}
    for part in work.registry.of(PATTERN, sound.role):
        if voices & {(s.benchmark, s.variant, s.voice) for s in part.sources}:
            yield part


def its_own(work: Work, part: Part) -> float:
    """What a pattern counts for by how much of the track its take would give it: less
    when that take, with this one and those that come with it, would play so much of it
    that the track sounds like that one (REQ-ASM-12), in any version of it."""
    if not _counted(work, part):
        return 1.0
    have, comes = {p.role for p in work.patterns}, [part, *_its_kin(work, part)]
    roles = work.roles
    for track in {source.track for source in elsewhere(work.brief, part)}:
        gives = {p.role for p in work.patterns if _counted(work, p) and _played(work, p, track)}
        gives |= {p.role for p in comes if p.role in roles - have and _played(work, p, track)}
        if too_close(len(gives), len(roles)):
            return GIVES_WAY
    return 1.0


def _counted(work: Work, part: Part) -> bool:
    """Whether a pattern says which take a track sounds like: a bass line that gets a
    rhythm of its own doesn't, nor does one that plays another role's line."""
    return part.role not in figures.LINES and not doubles.follows(work, part)


def _played(work: Work, part: Part, track: str) -> bool:
    return any(source.track == track for source in elsewhere(work.brief, part))


def clash(
    part: Part,
    others: Sequence[Part],
    key: str | None,
    played: Played | None = None,
    roles: Collection[str] = (),
) -> float:
    """The share of the time a line sounds together with others, all in one key, in
    which it clashes with one of them. It is the most that any of them has it, too: a
    pad that rubs against every stab does so for little of its own time. One chord that
    several play, in a track of these roles, is one line: an ear hears the cello's root
    under the strings' third."""
    moves = harmony.of(key, [*others, part], played).moves
    chords: list[tuple[Part, list[Heard]]] = []
    for line in (part, *others):
        heard = _heard(line, moves.get(line.id, 0))
        own = (h for one, h in chords if kin(one.role, line.role, roles) and _one(one, line))
        if (chord := next(own, None)) is None:
            chords.append((line, [heard]))
        else:
            chord.append(heard)
    mine, *theirs = (_as_one(found) for _, found in chords)
    return max(
        (_rubbing(mine, found) for found in (theirs, *([one] for one in theirs))), default=0.0
    )


def _as_one(lines: Sequence[Heard]) -> Heard:
    """The notes that several lines sound together, over as long as they take to come
    round."""
    if len(lines) == 1:
        return lines[0]
    steps = range(math.lcm(*map(len, lines)))
    return [frozenset().union(*(line[n % len(line)] for line in lines)) for n in steps]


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
    rows = [
        (str(line["notes"]), str(line.get("gate", "")))
        for line in harmony.lines(part.body)
        if "notes" in line
    ]
    return [sounding for row in rows for sounding in _sounding(*row, chord, semitones)]


@lru_cache(maxsize=4096)  # every line there is, in the keys it is weighed in
def _sounding(notes: str, gate: str, chord: tuple[int, ...], semitones: int) -> Heard:
    """The notes that one row of a line sounds in each sixteenth."""
    found = []
    held: int | None = None
    for note, symbol in zip(harmony.notes_of({"notes": notes}), harmony.cells(gate), strict=False):
        if symbol in VELOCITY:
            held = note
        elif symbol != HOLD:
            held = None
        sounds: Iterable[int] = () if held is None else (held + semitones + c for c in chord)
        found.append(frozenset(sounds))
    return found


@lru_cache(maxsize=65536)  # a line meets the same few notes again in every bar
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
