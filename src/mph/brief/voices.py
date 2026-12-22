"""The voices of an assembled track (spec/components/briefs.md: REQ-ASM-01,
REQ-ASM-03, REQ-ASM-05, REQ-ASM-09, REQ-ASM-10, REQ-ASM-12).

``slots`` chooses a pattern and a sound for each role each section names
(``choose.py``), a feel for a pattern that was only programmed (``feel.py``)
and a rhythm for a bass line (``lines.py``). ``voices`` turns them into the
voices of a score, fitted to their sections (``fit.py``) and to the track's
key (``harmony.py``).

A role plays one voice through the track. A section that pins its own part,
asks for its own tags or sets its own knobs has a voice of its own for that
role, and so has a section that starts partway through a repeat of a
pattern of several bars, whose rows turn to start with it.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any

from mph.brief import choose, feel, figures, fit, harmony, lines
from mph.brief.assembly import Voice, Work
from mph.brief.choose import Choice, seeded
from mph.brief.forms import Section
from mph.brief.harmony import Harmony
from mph.parts import scores
from mph.parts.registry import PATTERN, SOUND, Part

SLUG = re.compile(r"[^a-z0-9]+")
MISSING_SOUND = {"synth": "synthesised", "free": "synthesised", "library": "catalogue"}


@dataclass(frozen=True, slots=True)
class Slot:
    """What one role plays in one section."""

    section: int
    first: int  # the section's first bar
    role: str
    pattern: Choice
    sound: Choice | None  # None: mph's own synth stands in
    feel: Choice | None  # the played pattern it borrows its feel from, if any
    knobs: tuple[tuple[str, float], ...]
    rhythm: lines.Rhythm | None = None  # the drum's figure a line plays its notes in

    @property
    def same(self) -> tuple[Any, ...]:
        """Slots with the same of these play one voice."""
        sound = self.sound.part.id if self.sound else ""
        rhythm = self.rhythm.said if self.rhythm else ""
        return (self.role, self.pattern.part.id, sound, self.knobs, rhythm, self.turn)

    @property
    def body(self) -> Mapping[str, Any]:
        """Its pattern as it plays here, before it is fitted."""
        body = self.pattern.part.body
        return body if self.rhythm is None else lines.played(body, self.rhythm)

    @property
    def turn(self) -> int:
        """The bars it turns by, to start on the section's first bar."""
        return (self.first - 1) % fit.repeats_every(self.body)


# --- a pattern, a sound and a feel for each role of each section --------------------------


def slots(work: Work, sections: Sequence[Section]) -> list[Slot]:
    found = [_slot(work, n, s, role) for n, s in enumerate(sections) for role in s.roles]
    kept = [slot for slot in found if slot is not None]
    return [
        replace(slot, rhythm=_rhythm(work, slot, sections[slot.section], kept)) for slot in kept
    ]


def _slot(work: Work, index: int, section: Section, role: str) -> Slot | None:
    """What a role plays in a section, or None when there is nothing for it."""
    brief = work.brief
    pin = _for_role(brief.parts, section, role)
    tags = work.tagged(role, _for_role(brief.tags, section, role) or ())
    figure = _pinned_figure(work, section, role)
    pattern = _pick(work, PATTERN, role, tags, None if figure else pin)
    if pattern is None:
        work.gap(f"no {role} pattern among the parts", f"{role} is left out")
        return None
    sound = _pick(work, SOUND, role, tags, pin)
    if sound is None:
        kind = MISSING_SOUND[brief.sounds]
        work.gap(f"no {kind} {role} sound among the parts", "mph's own synth stands in")
    knobs = {**brief.knobs.get(role, {}), **(_for_role(brief.knobs, section, role) or {})}
    return Slot(
        section=index,
        first=section.first,
        role=role,
        pattern=pattern,
        sound=sound,
        feel=feel.borrowed(work, pattern.part),
        knobs=tuple(sorted(knobs.items())),
    )


def _pinned_figure(work: Work, section: Section, role: str) -> Part | None:
    """The drum's pattern a brief pins to a line, for it to play its notes in."""
    pin = _for_role(work.brief.parts, section, role)
    part = work.registry.get(pin) if pin else None
    return part if part is not None and figures.for_line(part, role) else None


def _rhythm(work: Work, slot: Slot, section: Section, every: Sequence[Slot]) -> lines.Rhythm | None:
    """The rhythm of its own that a line plays in (REQ-ASM-12), unless the brief pins
    the line as it was written. It is the same wherever the track plays that line,
    so it is drawn against every drum it plays with."""
    line = slot.pattern.part
    if slot.role not in figures.LINES or slot.pattern.pinned or "gate" not in line.body:
        return None
    alike = {s.section for s in every if s.role == slot.role and s.pattern.part.id == line.id}
    others = {s.pattern.part.id: s.pattern.part for s in every if s.section in alike}
    pin = _pinned_figure(work, section, slot.role)
    return lines.rhythm(work, slot.role, list(others.values()), pin)


def _for_role(found: Mapping[str, Any], section: Section, role: str) -> Any:
    """What a brief says of a role in one section, or else everywhere."""
    own = next((k for k in found if k.lower() == f"{section.name}.{role}".lower()), role)
    return found.get(own)


def _pick(
    work: Work, kind: str, role: str, tags: tuple[str, ...], pin: str | None
) -> Choice | None:
    """The part pinned for a role, if it is of this kind, or one drawn from those there are."""
    part = work.registry.get(pin) if pin else None
    if part is not None and part.kind == kind:
        return choose.pinned(part, work.stars_of)
    if kind == PATTERN:
        candidates = choose.on_grid(choose.patterns(work.registry, role), triplets=work.triplets)
    else:
        candidates = choose.sounds(work.registry, role, work.brief)
    found = choose.choose(
        candidates,
        styles=work.brief.styles,
        tags=tags,
        draw=seeded(work.brief.seed, kind, role, *tags),
        stars_of=work.stars_of,
    )
    if found is not None and found.stand_in:
        kept = choose.carried(candidates, tags)
        tagged = f" tagged {' or '.join(kept)}" if kept else ""
        work.gap(f"no {role} {kind}{tagged} fits {work.blend()}", f"{found.part.id} stands in")
    return found


# --- the voices they become ---------------------------------------------------------------


def voices(
    work: Work, sections: Sequence[Section], found: Sequence[Slot], keyed: Harmony
) -> tuple[Voice, ...]:
    """Each role's voice, and another for each section that plays it its own way."""
    groups: dict[tuple[Any, ...], list[Slot]] = {}
    for slot in found:
        groups.setdefault(slot.same, []).append(slot)
    names = _names(groups, sections)
    by_role: dict[str, list[str]] = {}
    for same, name in names.items():
        by_role.setdefault(same[0], []).append(name)
    made = [_voice(work, names[same], group, keyed, by_role) for same, group in groups.items()]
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


def _voice(
    work: Work,
    name: str,
    group: Sequence[Slot],
    keyed: Harmony,
    by_role: Mapping[str, Sequence[str]],
) -> Voice:
    """A voice of the score: its pattern, fitted, and the sound that plays it."""
    slot = group[0]
    body, fitted = _pattern(slot, keyed)
    if "chokes" in body:  # it names roles, whose voices may have names of their own here
        chokes = [n for role in body.pop("chokes") for n in by_role.get(str(role), ())]
        body.update({"chokes": chokes} if chokes else {})
    table = {**body, **_sound(slot)}
    if slot.knobs:
        table, lost = fit.with_knobs(table, dict(slot.knobs))
        for knob in lost:
            work.gap(f"{slot.role} has no knob {knob}", "unused")
        if turned := [f"{k} at {v:g}" for k, v in slot.knobs if k not in lost]:
            fitted.append(f"the brief's knobs: {', '.join(turned)}")
    sections = tuple(s.section for s in group)
    return Voice(
        name,
        slot.role,
        slot.pattern,
        slot.sound,
        slot.feel,
        sections,
        table,
        tuple(fitted),
        None if slot.rhythm is None else slot.rhythm.figure,
    )


def _pattern(slot: Slot, keyed: Harmony) -> tuple[dict[str, Any], list[str]]:
    """A pattern turned to its section, moved to the track's key and played with
    the feel it borrows, and each of those in words."""
    part = slot.pattern.part
    body, fitted = dict(slot.body), []
    if slot.rhythm is not None:
        fitted.append(slot.rhythm.said)
    if slot.turn:
        body = fit.rotated(body, slot.turn)
        bars = "bar" if slot.turn == 1 else "bars"
        fitted.append(f"turned by {slot.turn} {bars}, to start where its section does")
    if move := keyed.moves.get(part.id, 0):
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
        return {"sound": scores.stand_in_sound(slot.role, pitched=plays_notes)}
    found = dict(slot.sound.part.body)
    if "renoise" in found:  # it may ask for a duck this track hasn't got (REQ-REN-15)
        found["renoise"] = {k: v for k, v in found["renoise"].items() if k != "ducked"}
    return found
