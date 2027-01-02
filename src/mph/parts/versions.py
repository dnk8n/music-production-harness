"""One part for what two takes share, though they write it differently
(spec/components/briefs.md, REQ-PRT-03).

A part whose body is in the folder already isn't written twice, and ``backfill.py``
finds that one by its body. ``known`` finds the part that a take's is too where the
bodies differ: a sound that the Renoise take plays on a plug-in and the SuperCollider
take on its synth (REQ-REN-15), and the form and the mix that another version of its
track has. ``both`` is what that one part then holds.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from mph.brief.mixdown import MASTERING
from mph.parts.registry import FORM, MIX, SOUND, Part, Source

PLUGGED = "renoise"  # a sound's table for the Renoise take, which no other take reads
SUPERCOLLIDER = "supercollider"


def known(made: Part, have: Iterable[Part], *, plays_plug_ins: bool) -> Part | None:
    """The part of those there are that a take's part is too, if any is.
    ``plays_plug_ins`` says whether the take is Renoise's."""
    source = made.sources[0]
    for part in have:
        if (part.kind, part.role) != (made.kind, made.role):
            continue
        if made.kind == SOUND and _one_sound(part, made, source, plays_plug_ins):
            return part
        if source.track in {s.track for s in part.sources} and _of_one_track(part, made):
            return part
    return None


def both(part: Part, made: Part) -> Mapping[str, Any]:
    """The body of the one part that two takes share: what was there, with the plug-in or
    the strips of the voices that it hadn't got."""
    body = part.body
    if made.kind == MIX:
        ours = body.get("voices", {})
        more = {role: s for role, s in made.body.get("voices", {}).items() if role not in ours}
        return {**body, "voices": {**ours, **more}} if more else body
    if PLUGGED in made.body and PLUGGED not in body:
        return {**body, PLUGGED: made.body[PLUGGED]}
    return body


def _one_sound(part: Part, made: Part, source: Source, plays_plug_ins: bool) -> bool:
    """Whether a sound is another but for the plug-in that only one of them has: a
    SuperCollider take's is any such sound there is, since it plays what that one does
    there. A Renoise take's is the one its own score's SuperCollider take gave."""
    if _bare(part) != _bare(made) or (PLUGGED in part.body) == (PLUGGED in made.body):
        return False
    if PLUGGED in part.body:
        return not plays_plug_ins
    gave = {(s.benchmark, s.variant) for s in part.sources}
    return gave == {(source.benchmark, SUPERCOLLIDER)}


def _bare(part: Part) -> dict[str, Any]:
    return {k: v for k, v in part.body.items() if k != PLUGGED}


def _of_one_track(part: Part, made: Part) -> bool:
    """Whether two versions of a track have one form, or one mix."""
    if made.kind == FORM:
        return _laid_out(part) == _laid_out(made)
    if made.kind != MIX:
        return False
    ours, theirs = part.body.get("voices", {}), made.body.get("voices", {})
    shared = ours.keys() & theirs.keys()
    alike = bool(shared) and all(ours[role] == theirs[role] for role in shared)
    return alike and _around(part) == _around(made)


def _laid_out(form: Part) -> list[tuple[str, list[int]]]:
    """The names and the bars of a form's sections."""
    return [(str(s["name"]), list(s["bars"])) for s in form.body["sections"]]


def _around(mix: Part) -> tuple[Any, Any, dict[str, Any]]:
    """What a mix has besides its voices' strips: its sends, its sidechain, and its master,
    but for how loud that was made."""
    master = mix.body.get("master", {})
    kept = {k: v for k, v in master.items() if k not in MASTERING}
    return mix.body.get("sends"), mix.body.get("sidechain"), kept
