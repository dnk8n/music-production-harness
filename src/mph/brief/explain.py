"""An assembly in words (spec/components/briefs.md, REQ-ASM-04): each choice, the
take it came from and its stars, its score and the other parts that scored
best, how it was fitted, and each gap with what stands in. Rendering only:
``assemble.py`` works it all out.
"""

from __future__ import annotations

from collections.abc import Iterator

from mph.brief.assembly import Assembly, Voice, closest
from mph.brief.choose import Choice
from mph.brief.forms import Section

BEATS = 4


def length(bars: int, bpm: float) -> str:
    """Bars at a tempo as minutes and seconds."""
    seconds = round(bars * BEATS * 60 / bpm)
    return f"{seconds // 60}:{seconds % 60:02d}"


def _stars(stars: int | None) -> str:
    return "unrated" if stars is None else f"{stars} stars"


def _choice(kind: str, choice: Choice) -> Iterator[str]:
    part = choice.part
    first = next(iter(part.sources), None)
    others = f" and {len(part.sources) - 1} more" if len(part.sources) > 1 else ""
    came = f"{first.benchmark} {first.variant}{others}" if first else part.made or "made by hand"
    how = "pinned" if choice.pinned else f"{choice.score:.2f}{', kept' * choice.kept}"
    yield f"    {kind:<8} {part.id}  ({how}, {_stars(choice.stars)}, {came})"
    if choice.stand_in:
        yield "             a stand-in: no part for it fits the brief's styles"
    if choice.others:
        listed = ", ".join(f"{o.part.id} {o.score:.2f}" for o in choice.others)
        yield f"             others: {listed}"


def kept(found: Assembly) -> int:
    """How many parts it has only because it had them (REQ-ASM-16)."""
    each = [(v.pattern, v.sound, v.rhythm, v.strip) for v in found.voices]
    choices = [choice for own in (*each, (found.form, found.mix)) for choice in own if choice]
    return len({choice.part.id for choice in choices if choice.kept})


def _voice(voice: Voice, sections: tuple[Section, ...]) -> Iterator[str]:
    where = dict.fromkeys(sections[n].name for n in voice.sections)
    yield f"  {voice.name}: in {', '.join(where)}"
    yield from _choice("pattern", voice.pattern)
    if voice.sound is None:
        yield "    sound    mph's own synth stands in: no part has a sound the brief allows"
    else:
        yield from _choice("sound", voice.sound)
    if voice.rhythm is not None:
        yield from _choice("rhythm", voice.rhythm)
    if voice.strip is not None:
        yield from _choice("strip", voice.strip)
    for fitted in voice.fitted:
        yield f"    fitted   {fitted}"


def lines(found: Assembly) -> Iterator[str]:
    """The whole explanation, a line at a time."""
    brief, track = found.brief, found.track
    blend = ", ".join(f"{s} {w:.0%}" for s, w in brief.styles.items())
    yield f"{brief.project}: level {brief.level}, seed {brief.seed}, {blend}"
    yield "  each part is drawn by the seed from the best few, weighed by score (0 to 1)"
    if kept(found):
        yield "  a kept one is what it had: the seed would draw another now, as --fresh does"
    form = "written out in the brief" if found.form is None else found.form.part.id
    laid = ", ".join(f"{s.name} {s.first}-{s.last}" for s in found.sections)
    yield f"  form     {form}: {laid}"
    if found.form is not None:
        yield from _choice("form", found.form)
    bars = int(track["bars"])
    lasts = length(bars, found.bpm)
    yield f"  tempo    {found.bpm:g} bpm, swing {found.swing:g}: {bars} bars, {lasts}"
    if found.key:
        yield f"  key      {found.key}{'' if brief.key else ', the key its bass plays in'}"
    first, last = found.block
    yield f"  block    {found.block_id}: bars {first} to {last} of {found.track_id}"
    benchmark, shared = closest(brief, found.voices)
    if shared:
        roles = len({voice.role for voice in found.voices})
        of = f"{len(shared)} of its {roles} parts: {', '.join(shared)}"
        yield f"  closest  {benchmark}, which plays {of}"
    for voice in found.voices:
        yield from _voice(voice, found.sections)
    if found.mix is not None:
        yield "  mix"
        yield from _choice("mix", found.mix)
        for fitted in found.mix_fitted:
            yield f"    fitted   {fitted}"
    yield from gaps(found)


def gaps(found: Assembly) -> Iterator[str]:
    """What mph had no part for, and what the track itself leaves empty."""
    for gap in found.gaps:
        yield f"  ! {gap.what}: {gap.fill}"
    for empty in found.thin:
        yield f"  ! {empty}"
