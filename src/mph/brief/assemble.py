"""Assemble a track from a brief and the parts (spec/components/briefs.md:
REQ-ASM-01 to REQ-ASM-05 and REQ-ASM-09 to REQ-ASM-11).

``assemble`` lays out the brief's form (``forms.py``), from a form part when the
brief doesn't write its form out, and puts what each role plays in it
(``voices.py``) and a mix (``mixdown.py``) into one score, the whole track.
It works everything out in memory: ``written.py`` writes the files' text and
``project.py`` the files. It calls no model and makes no network request, at
any level.
"""

from __future__ import annotations

import itertools
import re
from collections.abc import Mapping, Sequence
from typing import Any

from mph.bench import score
from mph.bench.score import CUE
from mph.brief import choose, feel, fit, forms, fullness, harmony, knobs, mixdown, voices
from mph.brief.assembly import TRACK, Assembly, Voice, Work, benchmark_id, closest
from mph.brief.brief import Brief, BriefError
from mph.brief.choose import Choice, StarsOf, seeded
from mph.brief.forms import Section
from mph.config import AudioPolicy, MasterTargets
from mph.parts.registry import DEFAULT_BPM, FORM, MIX, PATTERN, Part, Registry

SPOKEN = {"uk": "UK"}  # style words that aren't written as plain words
A_FEW = 4  # fewer parts than this in common are anybody's beat
ROLES = {"chh": "closed hat", "ohh": "open hat", "tamb": "tambourine"}
HALVES = re.compile(r"_[ab]$")


def assemble(
    brief: Brief,
    registry: Registry,
    targets: MasterTargets,
    audio: AudioPolicy,
    *,
    stars_of: StarsOf = choose.recorded_stars,
) -> Assembly:
    """The track the brief asks for, from the parts there are."""
    if brief.source is not None:
        raise BriefError(
            f"{brief.project} remixes a song, which `mph assemble` can't do yet: the `remix` "
            "skill makes remixes (level 3)"
        )
    work = Work(brief, registry, targets, stars_of)
    bpm = tempo(work)
    form, sections = _form(work, bpm)
    slots = voices.slots(work, sections)
    if not slots:
        raise BriefError(f"{brief.project}: no part plays any of the roles its form asks for")
    patterns = {s.pattern.part.id: s for s in slots}
    keyed = harmony.of(brief.key, [s.pattern.part for s in patterns.values()])
    playing = voices.voices(work, sections, slots, keyed)
    _like_another(work, playing)
    own = fit.swing((s.body, s.pattern.part.swing) for s in patterns.values() if _swings(s))
    swing = own if brief.swing is None else brief.swing
    rate = audio.delivery_sample_rate  # where a mix's levels hold (REQ-ASM-01)
    track = _track(work, sections, playing, bpm=bpm, swing=swing, rate=rate)
    mix = mixdown.chosen(work)
    mixed = mixdown.mix_into(track, work, mix, form, playing, sections=sections)
    _unused_knobs(work, sections, track)
    track["hear"] = _hear(brief, mixed.voices, bpm, track)
    return Assembly(
        brief=brief,
        sections=sections,
        form=form,
        bpm=bpm,
        swing=swing,
        key=keyed.key,
        voices=mixed.voices,
        mix=mix,
        mix_fitted=mixed.fitted,
        block=forms.block(brief, sections),
        gaps=tuple(work.gaps),
        thin=fullness.thin(mixed.voices, sections, bpm),
        track=track,
    )


# --- the brief's choices ------------------------------------------------------------------


def tempo(work: Work) -> float:
    """The brief's tempo, or its styles' by weight: the mean tempo of the patterns
    that fit each, in whole bpm. A pattern counts for a style by the style's share
    of all it fits: four to the floor fits most styles, so it says little about
    the tempo of any one. A range holds the tempo."""
    brief = work.brief
    if isinstance(brief.bpm, int | float):
        return float(brief.bpm)
    blended, weights = 0.0, 0.0
    for style, weight in brief.styles.items():
        fitting = [p for p in work.registry.of(PATTERN) if p.fit(style) > 0]
        if fitting:
            shares = [p.fit(style) / sum(p.styles.values()) for p in fitting]
            mean = sum(s * p.bpm for s, p in zip(shares, fitting, strict=True)) / sum(shares)
            blended += weight * mean
            weights += weight
    found = blended / weights if weights else DEFAULT_BPM
    if isinstance(brief.bpm, tuple):
        low, high = brief.bpm
        found = min(max(found, low), high)
    return float(round(found))


def _form(work: Work, bpm: float) -> tuple[Choice | None, tuple[Section, ...]]:
    """The track's sections: from the form part the brief pins or the seed draws,
    or as the brief writes them out; then fitted to the brief's length."""
    brief = work.brief
    form = None if isinstance(brief.form, tuple) else _form_part(work)
    pins = [key for key in brief.parts if "." not in key and key not in (MIX, FORM)]
    if form is None:
        written = brief.form if isinstance(brief.form, tuple) else forms.FALLBACK
        sections = forms.written(written, pins)
    else:
        sections = forms.of_part(form.part)
    if brief.length is not None:
        sections = forms.fitted(sections, forms.bars_of(brief.length, bpm))
    work.bars = sections[-1].last
    for key in dict.fromkeys((*brief.parts, *brief.tags)):
        if key not in (MIX, FORM):
            _unplayed(work, sections, key)
    return form, sections


def _unplayed(work: Work, sections: Sequence[Section], key: str) -> None:
    """A gap when no section plays the role a brief's key is for."""
    name, _, role = key.rpartition(".")
    where = [s for s in sections if not name or s.name.lower() == name.lower()]
    if not any(role in s.roles for s in where):
        called = f" called {name}" if name else ""
        work.gap(f"the brief sets {key}, but no section{called} plays {role}", "unused")


def _swings(slot: voices.Slot) -> bool:
    """Whether a pattern has a say in the track's swing: one that a take played, or
    that says its own. One that was only written swings with the others."""
    part = slot.pattern.part
    return bool(part.sources) or part.swing is not None


def _unused_knobs(work: Work, sections: Sequence[Section], track: Mapping[str, Any]) -> None:
    """A gap for knobs of a role no section plays, or of a send the mix hasn't got."""
    names = {s.name.lower() for s in sections}
    mixed = {knobs.MASTER, *track.get("sends", {})}
    for key in work.brief.knobs:
        name, _, what = key.rpartition(".")
        if what not in mixed:
            _unplayed(work, sections, key)
        elif name and name.lower() not in names:
            work.gap(f"the brief turns {key}, but no section is called {name}", "unused")


def _form_part(work: Work) -> Choice | None:
    """The form part the brief pins, or one drawn from those that fit its styles."""
    brief = work.brief
    if pinned := brief.form_part:
        part = work.registry.get(pinned)
        if part is None or part.kind != FORM:
            raise BriefError(f"{brief.project}: form {pinned} isn't a form part")
        return choose.pinned(part, work.stars_of)
    found = choose.choose(
        work.registry.of(FORM),
        styles=brief.styles,
        tags=work.tagged(FORM, brief.tags.get(FORM, ())),
        draw=seeded(brief.seed, FORM),
        stars_of=work.stars_of,
    )
    if found is None:
        work.gap("there is no form part at all", f"{forms.FALLBACK[0]!r} stands in")
    elif found.stand_in:
        work.gap(f"no form fits {work.blend()}", f"{found.part.id} stands in")
    return found


def _like_another(work: Work, playing: Sequence[Voice]) -> None:
    """A gap when most of a track is what one take already plays (REQ-ASM-12)."""
    benchmark, shared = closest(playing)
    roles = {voice.role for voice in playing}
    if len(shared) >= A_FEW and len(shared) * 2 > len(roles):
        work.gap(
            f"{len(shared)} of its {len(roles)} parts play together in {benchmark} already",
            "it may sound like that one: another seed, another blend or a pinned pattern "
            "takes it further away",
        )


# --- the track -------------------------------------------------------------------------------


def _track(
    work: Work,
    sections: Sequence[Section],
    playing: Sequence[Voice],
    *,
    bpm: float,
    swing: float,
    rate: int,
) -> dict[str, Any]:
    """The whole track as a score's tables, before its mix."""
    brief = work.brief
    tables = {v.name: dict(v.table) for v in playing}
    named = {(index, v.role): v.name for v in playing for index in v.sections}
    listed = []
    for index, section in enumerate(sections):
        names = [n for r in section.roles if (n := named.get((index, r))) is not None]
        play = [_cued(name, tables[name], section) for name in names]
        listed.append({"name": section.name, "bars": [section.first, section.last], "play": play})
    track: dict[str, Any] = {
        "id": benchmark_id(brief, TRACK),
        "title": f"{brief.name}, the whole track",
        "hear": "",  # once it is mixed
        "project": brief.name,
        "styles": {style: round(weight, 3) for style, weight in brief.styles.items()},
        "bpm": int(bpm) if bpm.is_integer() else bpm,
        "bars": sections[-1].last,
        "rate": rate,
    }
    if swing != score.STRAIGHT:
        track["swing"] = swing
    track["seed"] = brief.seed
    if not brief.played:  # every note as it is written (REQ-BEN-20)
        track["chance"] = False
    return {**track, "sections": listed, "voices": tables}


def _cued(name: str, table: dict[str, Any], section: Section) -> str:
    """A voice's entry in a section. A phrase voice's first line is cued there, and
    the next each time one ends, round and round until the section does
    (REQ-TRK-08)."""
    if not (phrases := table.get("phrases")):
        return name
    lines = [
        (line, len(score.bars_of(str(rows.get("gate", ""))))) for line, rows in phrases.items()
    ]
    first, bars = lines[0]
    cues, bar = [], section.first + bars
    for line, bars in itertools.islice(itertools.cycle(lines), 1, None):
        if bar > section.last:
            break
        cues.append([bar, line])
        bar += bars
    if cues:
        table["cues"] = [*table.get("cues", ()), *cues]
    return f"{name}{CUE}{first}"


def _hear(brief: Brief, playing: Sequence[Voice], bpm: float, track: Mapping[str, Any]) -> str:
    """What to listen for: the blend, where each role's notes came from, which
    are played by chance, and what the kick ducks."""
    first = [v for v in playing if v.name == v.role]
    came, new = [], dict[str, None]()
    for voice in first:
        if not voice.pattern.part.sources:
            new[_said(voice.role)] = None
            continue
        notes = _from(voice.role, voice.pattern.part)
        rhythm = None if voice.rhythm is None else voice.rhythm.part
        came.append(
            notes if rhythm is None else f"{notes} in the rhythm of {_from(rhythm.role, rhythm)}"
        )
    most = sorted(brief.styles.items(), key=lambda style: -style[1])
    blend = _listed([f"{spoken(style)} ({weight:.0%})" for style, weight in most])
    says = f"{blend} at {bpm:g} bpm"
    says += f", from parts mph knows: {_listed(came)}." if came else "."
    if new:
        says += f" New here: the {_listed(list(new))}."
    loose = [f"the {_said(v.role)}" for v in first if brief.played and feel.of(v.table)]
    if loose:
        says += f" Played, not programmed: {_listed(loose)}."
    if chain := track.get("sidechain"):
        roles = {v.name: v.role for v in playing}
        ducked = dict.fromkeys(f"the {_said(roles[name])}" for name in chain["targets"])
        says += f" The {_said(roles[chain['trigger']])} ducks {_listed(list(ducked))}."
    return says


def _from(role: str, part: Part) -> str:
    """'the clave of BM-DRUM-08', or 'a new clave' for a part with no take of its own."""
    if not part.sources:
        return f"a new {_said(role)}"
    return f"the {_said(role)} of {part.sources[0].benchmark}"


def _said(role: str) -> str:
    """A role in words; two halves of one part (keys_a and keys_b) are the same."""
    return ROLES.get(role, HALVES.sub("", role).replace("_", " "))


def _listed(words: Sequence[str]) -> str:
    """'a', 'a and b', 'a, b and c'."""
    return " and ".join(filter(None, (", ".join(words[:-1]), words[-1])))


def spoken(style: str) -> str:
    """'detroit-techno' -> 'Detroit techno', 'uk-garage' -> 'UK garage'."""
    first, *rest = style.split("-")
    return " ".join([SPOKEN.get(first, first.capitalize()), *rest])
