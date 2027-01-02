"""A track's key, and how its pitched parts move to it
(spec/components/briefs.md, REQ-ASM-09).

Parts of one take were played together, so they stay in tune with each other:
``families`` groups the patterns that share a take, and each family moves as
one. The track's key is the brief's. Without one, the family that has the
bass sets it and stays where it is, its key estimated from how long each of
its pitches sounds (``mph.catalogue.keys``); a track with a single family
needs none, and plays as it was written. A family moves by the semitones that
fit it to the key best, weighed against how far it moves (``MOVE_COST``), so
one that already fits stays too, and against the notes it would have outside
the key's scale (``OUTSIDE``). It is heard with all that its takes played, the
patterns the track leaves out too (``by_take``), since one line says less of
its key than the whole take does. A pattern that says the key it was written in
moves from that one to the track's (``between``).
"""

from __future__ import annotations

import math
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from mph.bench.score import BAR, HOLD, VELOCITY, bars_of
from mph.catalogue import keys
from mph.catalogue.names import SHARP_NAMES
from mph.parts.registry import Part

HOME = "bass"  # the role whose family sets the key when the brief names none
NOTE = re.compile(r"([A-G])([#b]?)(-?\d)")
OCTAVE = 12  # semitones, and pitch classes
FARTHEST = 6  # semitones: a tritone either way reaches every key
CONCERT_A, CONCERT_A_HZ = 69, 440.0  # its place in semitones from C-1, and its pitch
MINOR_THIRD = 3  # semitones from a minor key's tonic to that of the major with its notes
PAD, TRIAD = "pad", (0, 3, 7)  # the chord mph_pad plays on every note
MOVE_COST = 0.02  # correlation a semitone's move must earn, so a line moves only for a clear fit
SCALES = {"major": (0, 2, 4, 5, 7, 9, 11), "minor": (0, 2, 3, 5, 7, 8, 10)}  # from the tonic
OUTSIDE = 2.0  # correlation a line loses when all of it is outside the key's scale

Take = tuple[str, str]  # a benchmark and its render's score hash
Played = Mapping[Take, Sequence[Part]]  # the patterns with notes that each take played


@dataclass(frozen=True, slots=True)
class Harmony:
    """The key a track's pitched patterns agree on, and how each gets there."""

    key: str | None = None  # None: they play as they were written
    moves: Mapping[str, int] = field(default_factory=dict)  # a pattern part's id -> semitones


def of(key: str | None, patterns: Sequence[Part], played: Played | None = None) -> Harmony:
    """The key of a track and its patterns' moves, from the brief's key, if it
    names one, and the patterns in the order they first play."""
    found = families([p for p in patterns if pitched(p.body)])
    if key is None:
        if len(found) < 2:  # noqa: PLR2004 - one family has nothing to agree with
            return Harmony()
        home = next((f for f in found if any(p.role == HOME for p in f)), found[0])
        whole = _whole(home, played or {})
        key = _written(whole) or key_of(_sounding(whole))
    if key is None:
        return Harmony()
    return Harmony(key, {p.id: _move(_whole(f, played or {}), key) for f in found for p in f})


def by_take(patterns: Iterable[Part]) -> Played:
    found: dict[Take, list[Part]] = {}
    for part in patterns:
        if pitched(part.body):
            for take in part.takes:
                found.setdefault(take, []).append(part)
    return found


def _whole(family: Sequence[Part], played: Played) -> list[Part]:
    """A family with the rest of what its takes played."""
    rest = (other for part in family for take in part.takes for other in played.get(take, ()))
    return list({part.id: part for part in (*family, *rest)}.values())


def _written(family: Sequence[Part]) -> str:
    """The key a family says it was written in, or "" when none of it says."""
    return next((p.key for p in family if p.key), "")


def _move(family: Sequence[Part], key: str) -> int:
    written = _written(family)
    return between(written, key) if written else move_to(_sounding(family), key)


def families(patterns: Sequence[Part]) -> list[list[Part]]:
    """The patterns in groups that were played together: those that share a take,
    directly or through another pattern."""
    found: list[tuple[set[Take], list[Part]]] = []
    for part in {p.id: p for p in patterns}.values():
        joined = [f for f in found if f[0] & part.takes]
        apart = [f for f in found if not f[0] & part.takes]
        takes = set(part.takes).union(*(f[0] for f in joined))
        found = [*apart, (takes, [*(p for f in joined for p in f[1]), part])]
    return [parts for _, parts in found]


# --- pitches ----------------------------------------------------------------------------


def _semitone(note: str) -> int | None:
    match = NOTE.fullmatch(note)
    if match is None:
        return None
    letter, sign, octave = match.groups()
    pitch = SHARP_NAMES.index(letter) + {"#": 1, "b": -1}.get(sign, 0)
    return pitch + OCTAVE * (int(octave) + 1)


def _note(semitone: int) -> str:
    return f"{SHARP_NAMES[semitone % OCTAVE]}{semitone // OCTAVE - 1}"


def lines(body: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    """The tables that hold a voice's rows: its own, or each of its phrases."""
    phrases = body.get("phrases")
    return list(phrases.values()) if phrases else [body]


def pitched(body: Mapping[str, Any]) -> bool:
    return any("notes" in line for line in lines(body))


def notes_of(line: Mapping[str, Any]) -> list[int | None]:
    """A line's note at each step, in semitones from C-1; None where it names none."""
    return [_semitone(note) for note in str(line["notes"]).replace(BAR, " ").split()]


def over(body: Mapping[str, Any], line: Mapping[str, Any]) -> int | None:
    """How many whole octaves a voice plays over another's line, note for note, or None
    where it strikes another time, or another note."""
    ours, theirs = _strokes(body), _strokes(line)
    apart = {up - low for (_, up), (_, low) in zip(ours, theirs, strict=False)}
    if [at for at, _ in ours] != [at for at, _ in theirs] or len(apart) != 1:
        return None
    if len(cells(str(body["gate"]))) != len(cells(str(line["gate"]))):
        return None  # as often, but not in as many bars
    octaves, rest = divmod(apart.pop(), OCTAVE)
    return None if rest else octaves


def strokes_a_bar(body: Mapping[str, Any]) -> float:
    """How many notes a line strikes in a bar, on average."""
    return len(_strokes(body)) / len(bars_of(str(body["gate"])))


def _strokes(body: Mapping[str, Any]) -> list[tuple[int, int]]:
    """Where a line strikes its notes, in steps from its start, and which, in semitones."""
    if "notes" not in body:
        return []
    struck = zip(cells(str(body["gate"])), notes_of(body), strict=True)
    return [(at, note) for at, (cell, note) in enumerate(struck) if cell in VELOCITY and note]


def cells(gate: str) -> list[str]:
    return [symbol for bar in bars_of(gate) for symbol in bar]


def chord_of(part: Part) -> tuple[int, ...]:
    """The chord a pattern plays on each of its notes. A pad's that has none written
    was played by a synth that adds it."""
    written = tuple(int(c) for c in part.body.get("chord", ()))
    return written or (TRIAD if part.role == PAD else (0,))


def agree(pattern: Part, sound: Part) -> bool:
    """Whether a sound can play a pattern's chord: a recording of a minor one plays no
    major chord, nor the other way round."""
    held = {int(c) % OCTAVE for c in sound.body.get("sound", {}).get("chord", ())}
    written = {int(c) % OCTAVE for c in pattern.body.get("chord", ())}
    minor, major = MINOR_THIRD, MINOR_THIRD + 1
    return not ((minor in held and major in written) or (major in held and minor in written))


def reach(body: Mapping[str, Any]) -> tuple[int, int]:
    """The lowest and the highest note a voice plays, its chord included, in
    semitones from C-1 (60 is C4)."""
    chord = [int(c) for c in body.get("chord", ())] or [0]
    rows = " ".join(str(line.get("notes", "")) for line in lines(body))
    played = [at for token in rows.split() if (at := _semitone(token)) is not None]
    return min(played) + min(chord), max(played) + max(chord)


def pitches(body: Mapping[str, Any]) -> list[float]:
    """How many sixteenths of a bar each pitch class sounds for, on average, in a
    voice's line, its chord shape included, from C."""
    sounding = [0] * OCTAVE
    chord = [int(c) for c in body.get("chord", ())] or [0]
    bars = 0
    for line in lines(body):
        if "notes" not in line:
            continue
        rows = bars_of(str(line.get("gate", "")))
        bars += len(rows)
        notes = str(line["notes"]).replace(BAR, " ").split()
        held: int | None = None
        for note, symbol in zip(notes, (s for row in rows for s in row), strict=False):
            if symbol in VELOCITY:
                held = _semitone(note)
            elif symbol != HOLD:
                held = None
            if held is not None:
                for interval in chord:
                    sounding[(held + interval) % OCTAVE] += 1
    return [sixteenths / max(bars, 1) for sixteenths in sounding]


def _sounding(family: Sequence[Part]) -> list[float]:
    return [sum(each) for each in zip(*(pitches(p.body) for p in family), strict=True)]


# --- keys -------------------------------------------------------------------------------


def key_of(sounding: Sequence[float]) -> str | None:
    """The key the pitches are most likely in, or None when nothing sounds."""
    found, _ = keys.estimate_key(sounding)
    return None if found is None else found.replace(":", " ")


def move_to(sounding: Sequence[float], key: str) -> int:
    """The semitones, down or up, that fit pitches to a key best for how far they move."""
    if min(sounding) == max(sounding):  # silent, or every pitch alike: no key fits it better
        return 0

    tonic, quality = keys.parts_of(key)
    scale = {(tonic + step) % OCTAVE for step in SCALES[quality]}

    def worth(move: int) -> float:
        moved = [sounding[(pitch - move) % OCTAVE] for pitch in range(OCTAVE)]
        outside = sum(time for pitch, time in enumerate(moved) if pitch not in scale)
        return keys.fit(moved, key) - MOVE_COST * abs(move) - OUTSIDE * outside / sum(moved)

    # an even contest goes to the smaller move, and between up and down, to down
    return max(range(-FARTHEST, FARTHEST + 1), key=lambda m: (round(worth(m), 6), -abs(m), -m))


def between(written: str, key: str) -> int:
    """The semitones from one key to another by the shorter way, which is down
    when both are as far; where one is major and the other minor, to the key
    with the same notes as it."""
    up = (_as_major(key) - _as_major(written)) % OCTAVE
    return up if up < FARTHEST else up - OCTAVE


def _as_major(key: str) -> int:
    """The tonic of the major key with the same notes, from C."""
    tonic, quality = keys.parts_of(key)
    return (tonic + (MINOR_THIRD if quality == "minor" else 0)) % OCTAVE


def to_chord(hz: float, key: str) -> tuple[float, str]:
    """The semitones from a pitch to the nearest note of its key's own chord (the
    tonic, the third and the fifth), and that note's name."""
    tonic, quality = keys.parts_of(key)
    chord = (tonic, tonic + (MINOR_THIRD if quality == "minor" else MINOR_THIRD + 1), tonic + 7)
    at = CONCERT_A + OCTAVE * math.log2(hz / CONCERT_A_HZ)
    moves = {((n - at + FARTHEST) % OCTAVE) - FARTHEST: n % OCTAVE for n in chord}
    move = min(moves, key=abs)
    return round(move, 2), SHARP_NAMES[moves[move]]


def transposed(body: Mapping[str, Any], semitones: int) -> dict[str, Any]:
    """The body with every note moved."""
    if semitones == 0:
        return dict(body)

    def shift(row: str) -> str:
        return " ".join(
            token if (at := _semitone(token)) is None else _note(at + semitones)
            for token in row.split()
        )

    found = dict(body)
    if "notes" in found:
        found["notes"] = shift(str(found["notes"]))
    if found.get("phrases"):
        found["phrases"] = {
            name: {**line, "notes": shift(str(line["notes"]))} if "notes" in line else dict(line)
            for name, line in found["phrases"].items()
        }
    return found
