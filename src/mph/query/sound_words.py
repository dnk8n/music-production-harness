"""One sound in words, for people (spec/components/catalogue.md, REQ-CAT-09):
the lines ``mph catalogue sound`` prints and Booth's Sound page shows
(spec/components/companion-app.md, REQ-UX-13), so that both say the same of the
``sound`` answer (REQ-QRY-03).
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any

from mph.catalogue.names import SHARP_NAMES

CHUNK_NAMES = ("acid", "smpl", "inst", "basc", "picture", "skipped")


def described(answer: Mapping[str, Any]) -> str:
    """Where a sound is from and its format: "source, wav, 44100 Hz, 24-bit, 2 ch, 1.5 s"."""
    parts = [
        answer["origin"],
        answer["container"] or "?",
        f"{answer['sample_rate']} Hz" if answer["sample_rate"] else "",
        f"{answer['bit_depth']}-bit" if answer["bit_depth"] else "",
        f"{answer['channels']} ch" if answer["channels"] else "",
        f"{answer['duration_s']:.1f} s" if answer["duration_s"] is not None else "",
    ]
    return ", ".join(p for p in parts if p)


def value(found: object) -> str:
    """A measurement as it is said: 0.4567 is "0.46", a word stays a word."""
    if isinstance(found, float):
        return f"{found:.2f}".rstrip("0").rstrip(".")
    return found if isinstance(found, str) else json.dumps(found)


def chunk_lines(found: Mapping[str, Any]) -> list[str]:
    """What a file's loop and sampler chunks and its picture say (REQ-CAT-12), a line each."""
    lines = [
        say(found[name])
        for name, say in (
            ("acid", _acid),
            ("basc", _apple_loop),
            ("smpl", _sampler),
            ("inst", _instrument),
            ("picture", _picture),
        )
        if found.get(name)
    ]
    return lines + [f"skipped {item}" for item in found.get("skipped", [])]


def note(number: int) -> str:
    """MIDI 60 -> 'C4 (60)'."""
    return f"{SHARP_NAMES[number % 12]}{number // 12 - 1} ({number})"


def _acid(acid: Mapping[str, Any]) -> str:
    kind = "one-shot" if acid["one_shot"] else "loop"
    meter = "/".join(str(n) for n in acid["meter"])
    root = f", root {note(acid['root_note'])}" if acid["root_note"] is not None else ""
    return f"ACID: {kind}, {acid['beats']} beats in {meter} at {acid['tempo']:g} BPM{root}"


def _apple_loop(basc: Mapping[str, Any]) -> str:
    kind = "one-shot" if basc["one_shot"] else "loop"
    meter = "/".join(str(n) for n in basc["meter"])
    return (
        f"Apple Loop: {kind}, {basc['beats']} beats in {meter}, "
        f"root {note(basc['root_note'])}, scale {basc['scale']}"
    )


def _sampler(smpl: Mapping[str, Any]) -> str:
    loops = "".join(f", {_loop(loop)}" for loop in smpl["loops"])
    return f"sampler: unity note {note(smpl['unity_note'])} {smpl['cents']:+g} cents{loops}"


def _instrument(inst: Mapping[str, Any]) -> str:
    low, high = inst["notes"]
    loops = "".join(f", {_loop(inst[k])}" for k in ("sustain", "release") if inst[k])
    return (
        f"instrument: base note {note(inst['base_note'])} {inst['detune']:+d} cents, "
        f"notes {note(low)} to {note(high)}{loops}"
    )


def _picture(picture: Mapping[str, Any]) -> str:
    size = f" {picture['width']}x{picture['height']}" if picture["width"] else ""
    return f"cover art: {picture['codec'] or 'a picture'}{size} (not kept)"


def _loop(loop: Mapping[str, Any]) -> str:
    return f"loop {loop['start']}-{loop['end']} {loop['mode']}"
