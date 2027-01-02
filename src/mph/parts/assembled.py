"""A track that `mph assemble` made, read back as the parts it was made of
(spec/components/briefs.md, REQ-PRT-05).

A score names voices where a part names roles, and in an assembled one a role
may have several: a voice of its own in the drop, and another at the end.
``read`` takes from the record beside the scores (``assembled.toml``,
REQ-ASM-02) which part and which role each voice played, and whether anyone has
changed the scores since. ``mix_body`` and ``form_body`` write a track's mix and
its form in roles again. In a score written by hand each voice is a role of its
own, unless the score says which role it plays (REQ-PRT-03).

``backfill.py`` makes parts of what this gives it.
"""

from __future__ import annotations

import itertools
from collections.abc import Container, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from mph.bench import mix, sc, score
from mph.bench.mix import SILENT_DB
from mph.brief import knobs, project, turns
from mph.brief.follow import LEVEL
from mph.brief.turns import Knob
from mph.parts.registry import PATTERN, ROLED, STRIP_KEYS

BLOCK = 4  # bars: a form counts in these where a voice comes in or stops inside a section
LOOKS = 4  # how many times a bar is looked at, to say whether a voice is heard in it
FEEL, RHYTHM, STRIP = "'s feel", "'s rhythm", "'s strip"  # how a part that only lent
# something is listed
AT_REST = {**knobs.OPEN, "width": mix.AS_IT_IS}  # what a strip that doesn't say has; else 0

Roles = Mapping[str, str]  # a voice's name -> the role it plays
Voices = Mapping[str, Mapping[str, Any]]  # a score's
Span = tuple[int, int, str]  # a section's first and last bar, and the voice that plays there


@dataclass(frozen=True, slots=True)
class Played:
    """A part of an assembled track, and the voices that play it."""

    part: str  # its id
    digest: str
    voices: tuple[str, ...]  # none for a form, a mix, or a pattern that only lent its feel
    moved: bool  # it plays in another key, or over other sections, than the part has

    @property
    def kind(self) -> str:
        return self.part.partition("/")[0]


@dataclass(frozen=True, slots=True)
class Made:
    """What an assembled track was made from."""

    parts: tuple[Played, ...]
    roles: Roles
    in_rhythm: frozenset[str]  # the voices that play a line in a drum's rhythm
    key: str
    turned: bool  # its brief's knobs turned its mix
    edited: bool  # someone changed its scores since


def read(folder: Path, files: Iterable[str]) -> Made | None:
    """What a project's record says these score files of its were made from, or None
    when nothing was assembled there."""
    record = project.record(folder)
    if not (hashes := record.get("files")):
        return None
    parts, roles, in_rhythm = [], dict[str, str](), set[str]()
    for entry in record.get("part", []):
        part_id, plays = str(entry["id"]), [str(name) for name in entry["plays"]]
        if all(name.endswith(STRIP) for name in plays):  # a mix that isn't the track's
            continue
        kind, group, _ = part_id.split("/", 2)
        voices = [n for n in plays if kind in ROLED and not n.endswith((FEEL, RHYTHM))]
        if kind == PATTERN:  # a role's voices are named after it: bass, bass_drop
            roles.update({name: name[: len(group)] for name in voices})
        in_rhythm |= {name.removesuffix(RHYTHM) for name in plays if name.endswith(RHYTHM)}
        parts.append(Played(part_id, str(entry["hash"]), tuple(voices), bool(entry.get("moved"))))
    return Made(
        tuple(parts),
        roles,
        frozenset(in_rhythm),
        str(record.get("key", "")),
        bool(record.get("turned")),
        any(hashes.get(name) != project.digest((folder / name).read_bytes()) for name in files),
    )


# --- its mix ------------------------------------------------------------------------------


def mix_body(raw: Mapping[str, Any], roles: Roles) -> dict[str, Any]:
    """A track's mix as a part holds one: a strip for each role, the sends, the
    master and the sidechain."""
    voices: Voices = raw["voices"]
    by_role: dict[str, list[str]] = {}
    for name in voices:
        by_role.setdefault(roles.get(name, name), []).append(name)
    strips = {role: _strip(raw, role, names) for role, names in by_role.items()}
    kept = {role: strip for role, strip in strips.items() if strip}
    body: dict[str, Any] = {"voices": kept} if kept else {}
    body.update({k: raw[k] for k in ("sends", "master", "sidechain") if k in raw})
    if chain := body.get("sidechain"):
        ducked = dict.fromkeys(roles.get(name, name) for name in chain.get("targets", ()))
        trigger = str(chain.get("trigger", ""))
        body["sidechain"] = {**chain, "trigger": roles.get(trigger, trigger), "targets": [*ducked]}
    return body


def _strip(raw: Mapping[str, Any], role: str, names: Sequence[str]) -> dict[str, Any]:
    """A role's strip, with the knobs of its synth that its track turned. One with
    several voices does in each section what the voice that plays there did, or the
    first of them in the score where several do."""
    voices: Voices = raw["voices"]
    spans = [
        (first, last, heard[0])
        for first, last, playing in sections(raw)
        if (heard := [name for name in names if name in playing])
    ]
    if len(only := {name for _, _, name in spans} or {names[0]}) == 1:
        voice = voices[only.pop()]
        found = {k: v for k, v in voice.items() if k in STRIP_KEYS}
        turning = voice.get("knobs") if (synth := _synth(voice, role)) else None
        return {**found, **({"knobs": turning, "synth": synth} if turning else {})}
    return {**_joined_strip(voices, spans), **_joined_knobs(voices, role, spans)}


def sections(raw: Mapping[str, Any]) -> list[tuple[int, int, list[str]]]:
    """Each section's first and last bar and the voices that play in it. A score with no
    sections is one, of them all."""
    whole = [{"bars": [1, raw["bars"]], "play": list(raw["voices"])}]
    return [
        (int(s["bars"][0]), int(s["bars"][1]), [_name(entry) for entry in s.get("play", ())])
        for s in raw.get("sections") or whole
    ]


def _name(entry: object) -> str:
    """A voice's name in a section's list, without the phrase it is cued to."""
    return str(entry).partition(score.CUE)[0]


def _synth(voice: Mapping[str, Any], role: str) -> str:
    """The synth that plays a voice, or "" for a recording."""
    sound = voice.get("sound", {})
    return knobs.player(voice, role) if sound.get("synth") and not sound.get("hash") else ""


def _over(spans: Sequence[Span], control: str, own: Mapping[str, Knob]) -> Knob:
    """One control over the sections of a role's voices, as each has it in its own."""
    return turns.joined(
        [
            (first, last, turns.between(own[name], control, first, last))
            for first, last, name in spans
        ]
    )


def _joined_strip(voices: Voices, spans: Sequence[Span]) -> dict[str, Any]:
    names = dict.fromkeys(name for _, _, name in spans)
    strips = [voices[name].get("mix", {}) for name in names]
    sends = dict.fromkeys(send for strip in strips for send in strip.get("send", {}))
    moving = [control for name in names for control in voices[name].get("automate", {})]
    own = dict.fromkeys(
        c for c in (*itertools.chain(*strips), *moving) if c not in {*sends, "send"}
    )
    settings, lanes = dict[str, Any](), dict[str, Any]()
    for control in (*own, *sends):
        knob = _over(spans, control, {n: _control(voices[n], control, sends) for n in names})
        most = knob if isinstance(knob, float) else max(value for _, value in knob)
        if not isinstance(knob, float):
            lanes[control] = turns.written(knob)
        if control in sends:  # one that moves is named too, at its loudest
            settings.setdefault("send", {})[control] = turns.plain(most)
        elif isinstance(knob, float) and knob != AT_REST.get(control, 0.0):
            settings[control] = turns.plain(knob)
    return {
        **({"mix": settings} if settings else {}),
        **({"automate": lanes} if lanes else {}),
    }


def _control(voice: Mapping[str, Any], control: str, sends: Container[str]) -> Knob:
    """What a voice's strip does with one of its controls, or feeds one of the sends."""
    if lane := voice.get("automate", {}).get(control):
        return turns.read(lane)
    strip = voice.get("mix", {})
    if control in sends:
        return float(strip.get("send", {}).get(control, SILENT_DB))
    return float(strip.get(control, AT_REST.get(control, 0.0)))


def _joined_knobs(voices: Voices, role: str, spans: Sequence[Span]) -> dict[str, Any]:
    """The knobs of the first synth that a role's voices turned, over the sections it
    plays in; none when they turned none."""
    synths = {name: _synth(voices[name], role) for _, _, name in spans}
    synth = next(
        (found for name, found in synths.items() if found and voices[name].get("knobs")), ""
    )
    if not synth:
        return {}
    rest, own = sc.controls_of(synth), [span for span in spans if synths[span[2]] == synth]
    names = [name for name, found in synths.items() if found == synth]
    controls = dict.fromkeys(c for name in names for c in voices[name].get("knobs", {}))
    lanes = {}
    for control in controls:
        knob = _over(own, control, {n: _turned(voices[n], control, rest[control]) for n in names})
        lanes[control] = turns.written(((1.0, knob),) if isinstance(knob, float) else knob)
    return {"knobs": lanes, "synth": synth}


def _turned(voice: Mapping[str, Any], control: str, rest: float) -> Knob:
    """What a voice does with one of its synth's knobs."""
    if lane := voice.get("knobs", {}).get(control):
        return turns.read(lane)
    return float(voice.get("params", {}).get(control, rest))


# --- its form -----------------------------------------------------------------------------


def form_body(raw: Mapping[str, Any], roles: Roles) -> dict[str, Any]:
    """A track's sections as a part holds a form: with the roles that play in each,
    and two sections where a voice's strip is silent for the first bars of one, or
    its last, in blocks of four (REQ-PRT-03)."""
    return {
        "sections": [piece for section in raw["sections"] for piece in _pieces(raw, section, roles)]
    }


def _pieces(
    raw: Mapping[str, Any], section: Mapping[str, Any], roles: Roles
) -> Iterator[dict[str, Any]]:
    first, last = section["bars"]
    names = [_name(entry) for entry in section.get("play", ())]
    blocks = [(at, min(at + BLOCK - 1, last)) for at in range(first, last + 1, BLOCK)]
    plays = [
        tuple(dict.fromkeys(roles.get(n, n) for n in names if _heard(raw["voices"][n], *block)))
        for block in blocks
    ]
    for number, (play, found) in enumerate(
        itertools.groupby(zip(plays, blocks, strict=True), key=lambda pair: pair[0]), start=1
    ):
        bars = [block for _, block in found]
        name = section["name"] if number == 1 else f"{section['name']} {number}"
        yield {**section, "name": name, "bars": [bars[0][0], bars[-1][1]], "play": [*play]}


def _heard(voice: Mapping[str, Any], first: int, last: int) -> bool:
    """Whether a voice's strip lets it through for more than half of some bars."""
    lane = voice.get("automate", {}).get(LEVEL)
    if lane is None:
        return float(voice.get("mix", {}).get(LEVEL, 0.0)) > SILENT_DB
    level = mix.Lane(LEVEL, turns.read(lane))
    looks = [first + n / LOOKS for n in range((last + 1 - first) * LOOKS)]
    return sum(level.at(bar) > SILENT_DB for bar in looks) * 2 > len(looks)
