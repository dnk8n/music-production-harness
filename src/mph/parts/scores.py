"""Any part, heard on its own: loaded into a score (spec/components/briefs.md,
REQ-PRT-02).

A part's body is what a score holds, so it is written into a score as it is.
What the part lacks gets a stand-in, each a SuperCollider synth for its role
(``kit.SYNTHS``, or a plain one for a role it hasn't got): a sound for a
pattern, a pattern for a sound (notes if it is pitched, its slices in order if
it is a break with its own tempo, a pulse if not), and both for each role a mix
or a form names. A pattern that throws its hits into an effect gets an effect
of that name, and a role whose synth a mix turns gets that synth. The score
parses like any other, so a part that loads here plays in a score.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from mph.bench import kit, sc, score
from mph.bench.score import Score, ScoreError
from mph.parts.registry import FORM, MIX, PATTERN, SOUND, Part, PartError

HIT_SYNTH = "mph_rim"  # an unpitched stand-in for a role kit.SYNTHS hasn't got
NOTE_SYNTH = "mph_pad"  # a pitched stand-in
PULSE = "X . . . X . . . X . . . X . . ."  # a stand-in pattern for an unpitched sound
SLICES = 8  # and for a break: its first slices in order
THROWN = {"kind": "delay", "beats": 0.75}  # what a pattern throws to, whatever its track has
NOTES = {"notes": "C3 - - - G3 - - - C3 - - - D#3 - - -", "gate": "x - - . x - - . x - - . x - - ."}


def score_of(part: Part) -> Score:
    """The part in a score of its own, with stand-ins for what it lacks."""
    try:
        return score.parse(raw_score(part))
    except (ScoreError, ValueError, TypeError, KeyError) as exc:
        raise PartError(f"{part.id} doesn't load into a score: {exc}") from exc


def raw_score(part: Part) -> dict[str, Any]:
    """The score's tables, as a score file would give them."""
    raw: dict[str, Any] = {"id": f"part {part.id}", "bpm": part.bpm, "bars": part.bars}
    if part.swing is not None:
        raw["swing"] = part.swing
    body = dict(part.body)
    if part.kind == PATTERN:
        raw["voices"] = {part.role: _pattern(part.role, body)}
        raw["sends"] = {send: THROWN for send in body.get("throws", {})}
        if phrases := body.get("phrases"):  # a phrase plays where a section cues it
            first = next(iter(phrases))
            cued = {"name": "Phrase", "bars": [1, part.bars], "play": [f"{part.role}:{first}"]}
            raw["sections"] = [cued]
    elif part.kind == SOUND:
        if "renoise" in body:  # it ducks only where a mix has a sidechain
            body["renoise"] = {k: v for k, v in body["renoise"].items() if k != "ducked"}
        found = body["sound"]
        plays = _slices(found) if found.get("bpm") else _stand_in_notes(part.pitched)
        raw["voices"] = {part.role: {**body, **plays}}
    elif part.kind == MIX:
        strips = body.pop("voices", {})
        raw["voices"] = {r: _through(r, strips.get(r, {})) for r in part.roles()}
        raw.update(body)
    elif part.kind == FORM:
        raw["voices"] = {r: stand_in(r) for r in part.roles()}
        raw["sections"] = body["sections"]
        raw["bars"] = max(int(s["bars"][1]) for s in body["sections"])
    return raw


def _pattern(role: str, body: Mapping[str, Any]) -> dict[str, Any]:
    pitched = "notes" in body or "phrases" in body
    found = {**body, "sound": stand_in_sound(role, pitched=pitched)}
    if throws := body.get("throws"):
        found["mix"] = {"send": dict.fromkeys(throws, 0)}
    found.pop("chokes", None)  # the voices it chokes aren't here
    return found


def _through(role: str, strip: Mapping[str, Any]) -> dict[str, Any]:
    """A role a mix names: a stand-in through its strip, on the synth whose knobs it turns."""
    own = {name: table for name, table in strip.items() if name != "synth"}
    if (synth := strip.get("synth")) is None:
        return {**stand_in(role), **own}
    plays_notes = "acc" in sc.controls_of(synth)  # each note has its accent
    return {"sound": {"synth": synth}, **_stand_in_notes(plays_notes), **own}


def stand_in_sound(role: str, *, pitched: bool) -> dict[str, str]:
    """mph's own synth for a role: one that plays notes, or one for its drum."""
    if pitched:
        return {"synth": NOTE_SYNTH}
    return {"role": role, "synth": kit.AUTO if role in kit.SYNTHS else HIT_SYNTH}


def _slices(sound: Mapping[str, Any]) -> dict[str, Any]:
    """A break's eighths, or as many of the pieces its score cuts (REQ-BEN-27)."""
    return {"slices": list(range(1, min(len(sound.get("cuts", ())) or SLICES, SLICES) + 1))}


def _stand_in_notes(pitched: bool) -> dict[str, str]:
    return dict(NOTES) if pitched else {"grid": PULSE}


def stand_in(role: str, *, pitched: bool = False) -> dict[str, Any]:
    """A voice for a role a part names but doesn't hold."""
    return {"sound": stand_in_sound(role, pitched=pitched), **_stand_in_notes(pitched)}
