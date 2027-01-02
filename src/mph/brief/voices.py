"""The voices of an assembled track (spec/components/briefs.md: REQ-ASM-01,
REQ-ASM-03, REQ-ASM-05, REQ-ASM-09, REQ-ASM-10, REQ-ASM-12, REQ-ASM-19,
REQ-ASM-22).

``slots`` chooses a pattern and a sound for each role each section names
(``choose.py``), a feel for a pattern that was only programmed (``feel.py``),
a rhythm for a bass line (``lines.py``) and the line of another role for one
that follows it (``doubles.py``). ``voices`` turns them into the voices of a
score, fitted to their sections (``fit.py``) and to the track's key
(``harmony.py``).

A role plays one voice through the track. A section that pins its own part,
asks for its own tags or holds its own knobs has a voice of its own for that
role, and so has a section that starts partway through a repeat of a
pattern of several bars, whose rows turn to start with it, unless it is a background
that plays on through them all (``backgrounds.py``). A role whose knobs
turn anywhere plays one voice, which turns through its sections (``knobs.py``).
"""

from __future__ import annotations

import re
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any

from mph.bench import kit
from mph.brief import (
    backgrounds,
    choose,
    doubles,
    feel,
    figures,
    fit,
    harmony,
    knobs,
    lines,
    together,
    turnaround,
)
from mph.brief.assembly import Voice, Work
from mph.brief.choose import Choice
from mph.brief.forms import Section
from mph.brief.harmony import Harmony
from mph.brief.turns import Knob, Turns
from mph.parts import scores
from mph.parts.registry import PATTERN, SOUND, Part

SLUG = re.compile(r"[^a-z0-9]+")
CHORDED = frozenset({"mph_pad", *kit.CHORDS})  # the synths that play a chord on every note
LEVEL = "level"  # the slot that says which role a synth hat is as loud as
PHRASE = "phrase"  # and the one that says whether a drum's single bar turns
TURNS = "turns"
LEVELS = {"chh": "hat", "ohh": "hat_open"}  # as REQ-BEN-09 names them
HATS = {"hat": "any closed hat", "hat_open": "any open hat"}  # and in words
MISSING_SOUND = {"synth": "synthesised", "free": "synthesised or free", "library": "catalogue"}


@dataclass(frozen=True, slots=True)
class Slot:
    """What one role plays in one section."""

    section: int
    first: int  # the bar its pattern starts on: the section's first, unless it plays on
    role: str
    pattern: Choice
    sound: Choice | None  # None: mph's own synth stands in
    feel: Choice | None  # the played pattern it borrows its feel from, if any
    knobs: tuple[tuple[str, Knob], ...]
    level: str = ""  # the role its sound is as loud as, where its part names none
    turns: bool = False  # a pattern of one bar comes round as a phrase does
    rhythm: lines.Rhythm | None = None  # the drum's figure a line plays its notes in
    turned: bool = False  # its role's knobs turn in some section
    lead: Slot | None = None  # what the role whose line it follows plays, if it plays that
    lasts: float = 0.0  # seconds of its recording, for a background that goes on in it

    @property
    def same(self) -> tuple[Any, ...]:
        """Slots with the same of these play one voice."""
        return (*self.plays, self.turn)

    @property
    def plays(self) -> tuple[Any, ...]:
        """Who plays what, and how, whichever bar of its pattern it starts with."""
        sound, line = self.sound.part.id if self.sound else "", self.line
        rhythm = line.rhythm.said if line.rhythm else ""
        apart = tuple(k for k in self.knobs if not self.turned or k[0] in knobs.FIELDS)
        return (self.role, self.pattern.part.id, sound, apart, line.pattern.part.id, rhythm)

    @property
    def line(self) -> Slot:
        """The slot whose notes it plays: its own, or that of the role it follows."""
        return self if self.lead is None else self.lead.line

    @property
    def body(self) -> Mapping[str, Any]:
        """Its pattern as it plays here, before it is fitted."""
        part = self.pattern.part
        if self.lead is not None:
            return doubles.played(part, self.lead.body)
        if self.rhythm is not None:
            return lines.played(part.body, self.rhythm)
        return turnaround.turned(part.body, self.role)[0] if self.turns else part.body

    @property
    def turn(self) -> int:
        """The bars it turns by, to start on its first bar."""
        return (self.first - 1) % fit.repeats_every(self.body)


# --- a pattern, a sound and a feel for each role of each section --------------------------


def slots(work: Work, sections: Sequence[Section]) -> list[Slot]:
    for bound in together.standing(work):
        together.joins(work, bound, own=True)
    found = [_slot(work, n, s, role) for n, s in enumerate(sections) for role in s.roles]
    kept = [slot for slot in found if slot is not None]
    turned = {s.role for s in kept if any(not isinstance(knob, float) for _, knob in s.knobs)}
    playing = [
        replace(
            slot,
            rhythm=_rhythm(work, slot, sections[slot.section], kept),
            turned=slot.role in turned,
        )
        for slot in kept
    ]
    led = [replace(slot, lead=_lead(slot, playing)) for slot in playing]
    return _played_on(led, backgrounds.throughout(sections))


def _played_on(every: Sequence[Slot], backdrops: Collection[str]) -> list[Slot]:
    """The slots with each background that plays all the way through struck as its
    pattern comes round, and not afresh in every section (REQ-ASM-22)."""
    found: list[Slot] = []
    before: dict[str, Slot] = {}  # what each such role played last
    for slot in every:
        if slot.role not in backdrops:
            found.append(slot)
            continue
        last = before.get(slot.role)
        on = last is not None and last.plays == slot.plays
        first = last.first if last is not None and on else slot.first
        lasts = slot.sound.part.lasts if slot.sound else 0.0
        before[slot.role] = replace(slot, first=first, lasts=lasts)
        found.append(before[slot.role])
    return found


def _slot(work: Work, index: int, section: Section, role: str) -> Slot | None:
    """What a role plays in a section, or None when there is nothing for it."""
    brief = work.brief
    pins = _pinned(work, section, role)
    tags = work.tagged(role, _for_role(brief.tags, section, role) or ())
    pattern = _pick(work, PATTERN, role, tags, pins)
    if pattern is None:
        work.gap(f"no {role} pattern among the parts", f"{role} is left out")
        return None
    together.joins(work, pattern.part)
    sound = _pick(work, SOUND, role, tags, pins, pattern=pattern.part)
    if sound is None:
        kind = MISSING_SOUND[brief.sounds]
        work.gap(f"no {kind} {role} sound among the parts", "mph's own synth stands in")
    return Slot(
        section=index,
        first=section.first,
        role=role,
        pattern=pattern,
        sound=sound,
        feel=feel.borrowed(work, pattern.part),
        knobs=tuple(sorted(knobs.asked(work, section, role).items())),
        level=_level(work, role, sound),
        turns=_turns_round(work, role, pattern),
    )


def _level(work: Work, role: str, sound: Choice | None) -> str:
    """The role whose level a synth hat is matched to (REQ-BEN-09), when its part names
    none, or "" for mph's default: a track that had it before mph did this keeps that."""
    table = sound.part.body.get("sound", {}) if sound else {"synth": True}
    if role not in LEVELS or not table.get("synth") or table.get("role"):
        return ""
    return work.ruled(LEVELS[role], sound, LEVEL, role)


def _turns_round(work: Work, role: str, pattern: Choice) -> bool:
    """Whether a pattern of one bar turns as its phrase does (REQ-ASM-21): not one that the
    brief pins or wants as it was written, nor in a track that had it before mph did this."""
    if role not in turnaround.ROLES or pattern.pinned or not work.brief.played:
        return False
    return bool(work.ruled(TURNS, pattern, PHRASE, role, pattern.part.id))


def _pinned(work: Work, section: Section, role: str) -> list[Part]:
    """The parts a brief pins for a role in one section, or else everywhere."""
    ids = _for_role(work.brief.parts, section, role) or ()
    return [part for i in ids if (part := work.registry.get(i)) is not None]


def _rhythm(work: Work, slot: Slot, section: Section, every: Sequence[Slot]) -> lines.Rhythm | None:
    """The drum's rhythm that a line plays in (REQ-ASM-12), unless the line is the
    track's own or the brief pins it as it was written. It is the same wherever the
    track plays that line, so it is drawn against every drum it plays with."""
    line, pins = slot.pattern.part, _pinned(work, section, slot.role)
    figure = next((p for p in pins if figures.for_line(p, slot.role)), None)
    if slot.role not in figures.LINES or "gate" not in line.body:
        return None
    if figure is None and (slot.pattern.pinned or lines.own(work, line)):
        return None
    alike = {s.section for s in every if s.role == slot.role and s.pattern.part.id == line.id}
    others = {s.pattern.part.id: s.pattern.part for s in every if s.section in alike}
    return lines.rhythm(work, line, list(others.values()), figure)


def _lead(slot: Slot, every: Sequence[Slot]) -> Slot | None:
    """What the role whose line a pattern follows plays here, or else first in the track
    (REQ-ASM-19); None when the pattern plays as it was written."""
    follows, others = slot.pattern.part.follows, [s for s in every if s.role != slot.role]
    theirs = [s for s in others if follows and s.role == follows.role and "notes" in s.body]
    found = next((s for s in theirs if s.section == slot.section), next(iter(theirs), None))
    if found is None or slot.pattern.pinned:
        return None
    found = replace(found, lead=_lead(found, others))  # which may follow another in turn
    return None if doubles.beside(slot.pattern.part, found.body) else found


def _for_role(found: Mapping[str, Any], section: Section, role: str) -> Any:
    """What a brief says of a role in one section, or else everywhere."""
    own = next((k for k in found if k.lower() == f"{section.name}.{role}".lower()), role)
    return found.get(own)


def _pick(
    work: Work,
    kind: str,
    role: str,
    tags: tuple[str, ...],
    pins: Sequence[Part],
    *,
    pattern: Part | None = None,
) -> Choice | None:
    """The part of this kind pinned for a role, or one drawn from those there are: a
    sound that goes with the pattern it is for."""
    if mine := [p for p in pins if (p.kind, p.role) == (kind, role)]:
        return choose.pinned(mine[0], work.stars_of)
    if kind == PATTERN:
        found = choose.on_grid(choose.patterns(work.registry, role), triplets=work.triplets)
        candidates = together.with_its_kin(work, role, found)
        drawn = work.draw(
            candidates,
            kind,
            role,
            tags=tags,
            worth=lambda part: (
                together.line(work, part) * together.hat(work, part) * together.its_own(work, part)
            ),
        )
    else:
        candidates = choose.sounds(work.registry, role, work.brief)
        if pattern is not None:
            candidates = [p for p in candidates if harmony.agree(pattern, p)] or candidates
            candidates = together.as_long(work, pattern, candidates)
        drawn = work.draw(candidates, kind, role, tags=tags)
    if drawn is not None and drawn.stand_in:
        kept = choose.carried(candidates, tags)
        tagged = f" tagged {' or '.join(kept)}" if kept else ""
        work.gap(f"no {role} {kind}{tagged} fits {work.blend()}", f"{drawn.part.id} stands in")
    return drawn


# --- the voices they become ---------------------------------------------------------------


def voices(
    work: Work,
    sections: Sequence[Section],
    found: Sequence[Slot],
    keyed: Harmony,
    *,
    bpm: float,
) -> tuple[Voice, ...]:
    """Each role's voice, and another for each section that plays it its own way."""
    groups: dict[tuple[Any, ...], list[Slot]] = {}
    for slot in found:
        groups.setdefault(slot.same, []).append(slot)
    names = _names(groups, sections)
    by_role: dict[str, list[str]] = {}
    for same, name in names.items():
        by_role.setdefault(same[0], []).append(name)
    made = [
        _voice(names[same], group, _turns(group, sections), keyed, by_role, bpm=bpm)
        for same, group in groups.items()
    ]
    if not work.brief.played:  # each note as it was written
        return tuple(made)
    tables = {v.name: v.table for v in made}
    return tuple(_with_one_pair_of_hands(v, tables) for v in made)


def _with_one_pair_of_hands(voice: Voice, tables: Mapping[str, Mapping[str, Any]]) -> Voice:
    """A played closed hat leaves the steps where the open hat it chokes plays."""
    chokes = voice.table.get("chokes", ())
    if not chokes or not feel.of(voice.table):
        return voice
    table = fit.clear_of(voice.table, [tables[name] for name in chokes])
    if table.get("grid") == voice.table.get("grid"):
        return voice
    said = f"rests where {' and '.join(chokes)} plays, as one pair of hands would"
    return replace(voice, table=table, fitted=(*voice.fitted, said))


def _names(
    groups: Mapping[tuple[Any, ...], Sequence[Slot]], sections: Sequence[Section]
) -> dict[tuple[Any, ...], str]:
    """A role's first voice has its name, and its others their section's too."""
    names: dict[tuple[Any, ...], str] = {}
    taken = {same[0] for same in groups}
    for same, group in groups.items():
        role = same[0]
        if role not in {k[0] for k in names}:
            names[same] = role
            continue
        where = SLUG.sub("_", sections[group[0].section].name.lower()).strip("_") or "part"
        numbered = (f"{role}_{where}{'' if n == 1 else f'_{n}'}" for n in range(1, len(groups) + 2))
        names[same] = next(n for n in numbered if n not in taken)
        taken.add(names[same])
    return names


def _turns(group: Sequence[Slot], sections: Sequence[Section]) -> Turns:
    """The brief's knobs for a voice, over the sections it plays in."""
    played = [(sections[slot.section], dict(slot.knobs)) for slot in group]
    return Turns(tuple((section.first, section.last, own) for section, own in played))


def _voice(
    name: str,
    group: Sequence[Slot],
    turns: Turns,
    keyed: Harmony,
    by_role: Mapping[str, Sequence[str]],
    *,
    bpm: float,
) -> Voice:
    """A voice of the score: its pattern, fitted, and the sound that plays it."""
    slot = group[0]
    body, fitted = _pattern(slot, keyed)
    if "chokes" in body:  # it names roles, whose voices may have names of their own here
        chokes = [n for role in body.pop("chokes") for n in by_role.get(str(role), ())]
        body.update({"chokes": chokes} if chokes else {})
    table = {**body, **_sound(slot)}
    said = (
        _in_its_pieces(table),
        _one_chord(table, slot.role),
        _tune(table, slot.role, keyed.key),
        backgrounds.lasting(table, slot.role, bpm),
        backgrounds.going_on(table, slot.lasts, bpm, turns.bars) if slot.lasts else "",
    )
    fitted += filter(None, said)
    own = knobs.on_voice(table, slot.role, turns)
    if own.said:
        fitted.append(f"the brief's knobs: {', '.join(own.said)}")
    return Voice(
        name,
        slot.role,
        slot.pattern,
        slot.sound,
        slot.feel,
        tuple(s.section for s in group),
        own.table,
        tuple(fitted),
        None if slot.rhythm is None else slot.rhythm.figure,
        turns,
        tuple(own.left),
        line=None if slot.lead is None else slot.line.pattern.part,
    )


def _in_its_pieces(table: dict[str, Any]) -> str:
    """Play a break's pattern on the pieces that the score cuts from its recording, and
    say so in words."""
    pieces = len(table["sound"].get("cuts", ()))
    if not pieces or (found := fit.in_pieces(table, pieces)) == table:
        return ""
    table.update(found)
    return f"on the {pieces} pieces its recording is cut to"


def _one_chord(table: dict[str, Any], role: str) -> str:
    """Let a voice play its pattern's chord or its sound's, and not one on the other,
    and say so in words."""
    if not harmony.pitched(table):
        return ""
    if table["sound"].get("chord"):
        found = table.pop("chord", ())
        return "its recording is of a chord, and plays that one alone" if found else ""
    if not table["sound"].get("synth"):
        return ""
    adds = knobs.player(table, role) in CHORDED
    if adds and table.get("chord"):
        table["params"] = {**table.get("params", {}), "chord": 0}
        return "its synth plays its pattern's chord, and adds none of its own"
    if role == harmony.PAD and not adds and not table.get("chord"):
        table["chord"] = list(harmony.TRIAD)
        return "with the minor triad that mph's pad synth plays on each note"
    return ""


def _tune(table: dict[str, Any], role: str, key: str | None) -> str:
    """Tune a synth drum that rings to the track's key, unless its sound says how
    it is tuned, and say so in words."""
    hz = kit.RINGS.get(knobs.player(table, role))
    params = table.get("params", {})
    if hz is None or key is None or "tune" in params:
        return ""
    move, note = harmony.to_chord(hz, key)
    table["params"] = {**params, "tune": move}
    return f"tuned by {move:+g} of a semitone, to the {note} of {key}"


def _pattern(slot: Slot, keyed: Harmony) -> tuple[dict[str, Any], list[str]]:
    """A pattern turned to its section, moved to the track's key and played with
    the feel it borrows, and each of those in words."""
    part = slot.pattern.part
    body, fitted = dict(slot.body), []
    if slot.level:
        fitted.append(f"as loud as {HATS[slot.level]}")
    if slot.turns and (said := turnaround.turned(part.body, slot.role)[1]):
        fitted.append(said)
    if slot.rhythm is not None:
        fitted.append(slot.rhythm.said)
    if slot.turn:
        body = fit.rotated(body, slot.turn)
        bars = "bar" if slot.turn == 1 else "bars"
        fitted.append(f"turned by {slot.turn} {bars}, to start where its section does")
    if slot.lead is not None:
        fitted.append(doubles.said(part))
    if move := keyed.moves.get(slot.line.pattern.part.id, 0):
        body = harmony.transposed(body, move)
        semitones = "semitone" if abs(move) == 1 else "semitones"
        fitted.append(f"moved by {move:+d} {semitones}, to fit {keyed.key}")
    if slot.feel is not None:
        lent = feel.lent(slot.feel.part, slot.role)
        body.update(lent)
        said = ", ".join(f"{k} {v:g}" for k, v in lent.items())
        fitted.append(f"played with the feel of {slot.feel.part.id} ({said})")
    return body, fitted


def _sound(slot: Slot) -> dict[str, Any]:
    """The tables that play a voice: its sound part's, or mph's own synth."""
    if slot.sound is None:
        plays_notes = harmony.pitched(slot.pattern.part.body)
        stand_in = scores.stand_in_sound(slot.level or slot.role, pitched=plays_notes)
        found: dict[str, Any] = {"sound": stand_in}
    else:
        found = dict(slot.sound.part.body)
    if slot.level:
        found["sound"] = {**found["sound"], "role": slot.level}
    if "renoise" in found:  # it may ask for a duck this track hasn't got (REQ-REN-15)
        found["renoise"] = {k: v for k, v in found["renoise"].items() if k != "ducked"}
    return found
