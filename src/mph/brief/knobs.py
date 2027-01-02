"""Turning a brief's knobs (spec/components/briefs.md: REQ-PRT-04, REQ-ASM-13).

A brief sets a knob for a role, for one of its mix's sends or for the master,
through the whole track or in one section (``[knobs.climb.acid]``), and
``turns.py`` says what it does there: hold, or turn.

Each knob goes to the first of these that has it: one of the voice's own
fields, which only holds; its strip's filters, level and pan; a control of its
synth, or of the player of its recording; or its strip's resonance and its
sends, by their names, for how much of the voice goes there. A send's knobs are
its effect's settings and its return's strip, and the master's are its strip. A
knob nothing has is a gap, and so is a turn of one that only holds.

A mix turns some of them too (REQ-ASM-15), and in the sections where the brief
says nothing of one, it goes on as the mix moves it.
"""

from __future__ import annotations

from collections.abc import Container, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from mph.bench import kit, sc
from mph.bench import mix as mixing
from mph.bench.score import CHANCES, STAGES
from mph.brief import harmony
from mph.brief.assembly import Voice, Work
from mph.brief.brief import Brief
from mph.brief.forms import Section
from mph.brief.turns import Knob, Turns, between, placed, plain, read, said, written

MASTER = "master"
FIELDS = frozenset({"gain_db", "seconds", "humanise", *CHANCES})  # knobs a voice has itself
FILTERED = (*mixing.FREQUENCIES, *mixing.LEVELS, "pan")  # a strip's, and no synth's
OPEN = {"highpass": mixing.LOWEST_HZ, "lowpass": mixing.HIGHEST_HZ}  # a filter that is off


def turn_the_mix(brief: Brief) -> bool:
    """Whether a brief's knobs do more than set a voice's own fields."""
    return any(name not in FIELDS for own in brief.knobs.values() for name in own)


def asked(work: Work, section: Section, role: str) -> dict[str, Knob]:
    """What the brief sets a role's knobs to in one section."""
    found: dict[str, Knob] = {}
    for name, raw in work.brief.knobs.get(role, {}).items():
        whole = placed(name, raw, 1, work.bars)
        found[name] = between(whole, name, section.first, section.last)
    key = f"{section.name}.{role}"
    own = next((k for k in work.brief.knobs if k.lower() == key.lower()), "")
    for name, raw in work.brief.knobs.get(own, {}).items():
        found[name] = placed(name, raw, section.first, section.last)
    return found


def turns(work: Work, sections: Sequence[Section], role: str) -> Turns:
    """A role's knobs over some of the track's sections."""
    return Turns(tuple((s.first, s.last, asked(work, s, role)) for s in sections))


# --- where they go -----------------------------------------------------------------------------


@dataclass(slots=True)
class Set:
    """A table with the knobs that belong to it, in words, and those that don't."""

    table: dict[str, Any]
    said: list[str] = field(default_factory=list)
    left: list[str] = field(default_factory=list)


def player(table: Mapping[str, Any], role: str) -> str:
    """The synth that plays a voice, or "" when nothing does until it is chosen."""
    sound = table.get("sound", {})
    if sound.get("hash"):
        return f"{kit.SAMPLER}1" if sound.get("root") else "mph_play1"
    name = str(sound.get("synth") or "")
    if name in ("", kit.AUTO):
        name = kit.SYNTHS.get(str(sound.get("role") or role), ("", {}))[0]
    return name


def controls(table: Mapping[str, Any], role: str) -> Mapping[str, float]:
    """The knobs of what plays a voice, at their defaults; none for a break's
    slices, chopped or in order, or a synth mph doesn't know."""
    name = player(table, role)
    if not name or "slices" in table or "chop" in table:
        return {}
    try:
        return sc.knobs_of(name, notes=harmony.pitched(table))
    except sc.RenderError:
        return {}


def on_voice(table: Mapping[str, Any], role: str, asked_of: Turns) -> Set:
    """A voice with the knobs that are its own fields or its synth's controls. A
    recording that is only struck has no ``params`` of its own (they are for the
    synth that stands in for it), so what holds for it is a lane that stays put."""
    found = Set(dict(table))
    has = controls(table, role)
    struck = bool(table.get("sound", {}).get("hash")) and not table["sound"].get("root")
    params, lanes = dict(found.table.get("params", {})), dict(found.table.get("knobs", {}))
    for name in asked_of.names:
        if name in FIELDS:
            knob = asked_of.over(name, float(found.table.get(name, 0.0)))
            if isinstance(knob, float):
                found.table[name] = knob
                found.said.append(said(name, knob))
                continue
            if name == "seconds" and kit.LENGTH in has:  # a recording cut shorter or longer
                found.table.pop(name, None)
                lanes[kit.LENGTH] = written(knob)
                found.said.append(said(name, knob))
                continue
        elif name in has and name not in FILTERED:
            knob = asked_of.over(name, float(params.get(name, has[name])))
            if not isinstance(knob, float):
                lanes[name] = written(knob)
            elif struck:
                lanes[name] = written(((1.0, knob),))
            else:
                params[name] = knob
            found.said.append(said(name, knob))
            continue
        found.left.append(name)
    found.table.update({"params": params} if params else {})
    found.table.update({"knobs": lanes} if lanes else {})
    return found


def on_synth(table: Mapping[str, Any], moves: Mapping[str, Knob], asked_of: Turns) -> Set:
    """A voice with its synth's knobs as its mix turns them (REQ-ASM-15), and as the
    brief does in the sections where it sets one."""
    found = Set(dict(table))
    params, lanes = dict(table.get("params", {})), dict(table.get("knobs", {}))
    for name, move in moves.items():
        knob = asked_of.over(name, move) if name in asked_of.names else move
        lanes.pop(name, None)
        if isinstance(knob, float):
            params[name] = plain(knob)
        else:
            lanes[name] = written(knob)
        found.said.append(said(name, knob))
    found.table.pop("knobs", None)
    found.table.update({"params": params} if params else {})
    found.table.update({"knobs": lanes} if lanes else {})
    return found


def on_strip(
    settings: Mapping[str, Any],
    moves: Mapping[str, Any],
    asked_of: Turns,
    names: Sequence[str],
    sends: Sequence[str] = (),
) -> tuple[Set, dict[str, Any]]:
    """A strip's settings and its automation with those of ``names`` it has: its
    own controls and, by name, the sends it may feed."""
    found, moving = Set(dict(settings)), dict(moves)
    for name in names:
        sent = name in sends
        if not sent and name not in mixing.MOVABLE:
            found.left.append(name)
            continue
        levels = dict(found.table.get("send", {}))
        rest = levels.get(name, mixing.SILENT_DB) if sent else None
        if rest is None:
            rest = found.table.get(name, OPEN.get(name, 0.0))
        lane = moving.pop(name, None)
        knob = asked_of.over(name, read(lane) if lane else float(rest))
        if not isinstance(knob, float):
            moving[name] = written(knob)
        still = knob if isinstance(knob, float) else max(value for _, value in knob)
        if sent:
            found.table["send"] = {**levels, name: still}
        elif isinstance(knob, float):
            found.table[name] = still
        found.said.append(said(name, knob))
    return found, moving


def on_voices(
    tables: Mapping[str, dict[str, Any]], work: Work, voices: Sequence[Voice], sends: Sequence[str]
) -> dict[str, list[str]]:
    """Each voice's knobs that aren't its own, on its strip and its sends; and what
    was turned for each, in words."""
    turned: dict[str, list[str]] = {}
    for voice in voices:
        if not voice.left:
            continue
        table = tables[voice.name]
        found, moving = on_strip(
            table.get("mix", {}), table.get("automate", {}), voice.turns, voice.left, sends
        )
        table.update({"mix": found.table} if found.table else {})
        table.update({"automate": moving} if moving else {})
        turned[voice.name] = found.said
        for name in found.left:
            work.gap(_unused(voice.role, name, FIELDS), "unused")
    return turned


def _unused(owner: str, name: str, holds: Container[str]) -> str:
    """Why a knob does nothing: there isn't one, or it can't turn."""
    return f"{owner}'s {name} only holds" if name in holds else f"{owner} has no knob {name}"


def on_send(table: Mapping[str, Any], name: str, asked_of: Turns, sends: Sequence[str]) -> Set:
    """A send with its effect's settings and its return's strip turned."""
    kind = str(table["kind"])
    known, can_move = mixing.EFFECTS[kind], mixing.EFFECT_MOVES[kind]
    found = Set({k: v for k, v in table.items() if k != "automate"})
    moving, rest = dict(table.get("automate", {})), []
    for knob_name in asked_of.names:
        if knob_name not in known:
            rest.append(knob_name)
            continue
        at_rest = float(found.table.get(knob_name, known[knob_name]))
        lane = moving.get(knob_name)
        knob = asked_of.over(knob_name, read(lane) if lane else at_rest)
        if isinstance(knob, float):
            found.table[knob_name] = knob
            moving.pop(knob_name, None)
        elif knob_name in can_move:
            moving[knob_name] = written(knob)
        else:  # it only holds, but its return's strip may have one that moves
            rest.append(knob_name)
            continue
        found.said.append(said(f"{name}'s {knob_name}", knob))
    strip, moving = on_strip(found.table, moving, asked_of, rest, sends)
    said_too = [f"{name}'s {words}" for words in strip.said]
    whole = {**strip.table, **({"automate": moving} if moving else {})}
    return Set(whole, [*found.said, *said_too], strip.left)


def _on_stages(master: dict[str, Any], work: Work, asked_of: Turns) -> list[str]:
    """The master's stages as the brief holds them, and each in words. They work
    on the finished mix, so they can't turn."""
    turned = []
    for name in (n for n in asked_of.names if n in STAGES):
        knob = asked_of.over(name, float(master.get(name, 0.0)))
        if isinstance(knob, float):
            master[name] = knob
            turned.append(f"the master's {said(name, knob)}")
        else:
            work.gap(_unused("the master", name, STAGES), "unused")
    return turned


def on_mix(track: dict[str, Any], work: Work, sections: Sequence[Section]) -> list[str]:
    """The knobs of the track's sends and its master, and what was turned, in words."""
    turned: list[str] = []
    names = list(track.get("sends", {}))
    for n, name in enumerate(names):
        asked_of = turns(work, sections, name)
        if asked_of.names:
            found = on_send(track["sends"][name], name, asked_of, names[n + 1 :])
            track["sends"][name] = found.table
            turned += found.said
            holds = mixing.EFFECTS[str(found.table["kind"])]
            for knob in found.left:
                work.gap(_unused(f"the send {name}", knob, holds), "unused")
    asked_of = turns(work, sections, MASTER)
    if asked_of.names:
        master = {k: v for k, v in track["master"].items() if k != "automate"}
        turned += _on_stages(master, work, asked_of)
        own = [k for k in asked_of.names if k != "pan" and k not in STAGES]
        found, moving = on_strip(master, track["master"].get("automate", {}), asked_of, own)
        track["master"] = {**found.table, **({"automate": moving} if moving else {})}
        turned += [f"the master's {words}" for words in found.said]
        for knob in (*found.left, *(k for k in asked_of.names if k == "pan")):
            work.gap(f"the master has no knob {knob}", "unused")
    return turned
