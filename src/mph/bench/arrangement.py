"""Who plays in a score, when and what, as a cover sees it (spec/components/release.md,
REQ-REL-07).

``described`` writes a score as the JSON that Setart's ``new --track`` reads
(https://github.com/dnk8n/setart, docs/TRACKS.md): each voice's family, each different bar
of it once as a text of steps, and the order they play in. It holds facts and no picture.
``part`` says what a voice is in plain words, which a release's text uses too.
"""

from __future__ import annotations

import itertools
import re
import string
from collections import defaultdict
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from mph.bench import score as scores
from mph.bench.score import Event, Score, Voice


@dataclass(frozen=True, slots=True)
class Part:
    """What a voice is: its name for people, and its family on a cover."""

    label: str
    family: str
    rings_bars: int = 0  # a recorded phrase sounds on this long after its hit


ON = 999  # a place sounds until its section ends
OTHER = Part("Other", "keys")
PARTS: Mapping[str, Part] = {
    "kick": Part("Kick", "kick"),
    "sub": Part("Sub bass", "bass"),
    "bass": Part("Bass", "bass"),
    "reese": Part("Reese bass", "bass"),
    "snare": Part("Snare", "drums"),
    "clap": Part("Clap", "drums"),
    "tom": Part("Toms", "drums"),
    "break": Part("Live drums", "drums", 1),
    "conga": Part("Congas", "hands", 1),
    "djembe": Part("Djembe", "hands"),
    "dunun": Part("Dunun", "hands"),
    "clave": Part("Clave", "hands"),
    "rim": Part("Rimshot", "hands"),
    "hat": Part("Hats", "hats"),
    "hat_open": Part("Open hats", "hats"),
    "ride": Part("Ride", "hats"),
    "crash": Part("Crash", "hats"),
    "cymbal": Part("Cymbals", "hats"),
    "shaker": Part("Shaker", "hats"),
    "tambourine": Part("Tambourine", "hats", 4),
    "acid": Part("Acid line", "lead"),
    "lead": Part("Lead", "lead"),
    "hoover": Part("Hoover", "lead"),
    "siren": Part("Siren", "lead"),
    "kalimba": Part("Kalimba", "mallets"),
    "bell": Part("Bell", "mallets"),
    "keys": Part("Keys", "keys"),
    "stab": Part("Stabs", "keys"),
    "organ": Part("Organ", "keys"),
    "strings": Part("Strings", "strings", 4),
    "pad": Part("Pad", "strings"),
    "sax": Part("Saxophone", "winds", 2),
    "horn": Part("Horns", "winds"),
    "vocal": Part("Voice", "voices", 2),
    "place": Part("Atmosphere", "places", ON),
}
# A synth is named for what it plays (mph_kick909), but for these.
PLAYS = {
    "beads": "shaker",
    "reed": "sax",
    "weather": "place",
    "singer": "vocal",
    "shout": "vocal",
    "vocoder": "vocal",
    "talkbox": "vocal",
    "track": "vocal",  # what a remix sings of its source
}
SYNTH = re.compile(r"mph_([a-z]+)\d*")
HARD, HIT = 0.9, 0.5  # velocities: X from the first, x from the second, o under it
SIXTEENTHS = 16


def part(role: str = "", synth: str = "", voice: str = "") -> Part:
    """What a voice is, from the role it asks for, its synth, or its own name."""
    made = SYNTH.fullmatch(synth)
    for name in (role, made[1] if made else "", voice.split("_", maxsplit=1)[0]):
        if found := PARTS.get(PLAYS.get(name, name)):
            return found
    return OTHER


def described(
    found: Score, *, title: str, key: str = "", about: str = "", link: str = ""
) -> dict[str, Any]:
    """The score as Setart reads a track. What chance rolls is left out: a cover shows
    the track as it is written (REQ-BEN-20)."""
    voices = _voices(found)
    track = {
        "title": title,
        "bpm": found.bpm,
        "bars": found.bars,
        "key": key,
        "sections": _sections(found),
        "voices": [_voice(name, family, bars) for name, (family, bars) in voices.items()],
        "about": about,
        "link": link,
    }
    return {name: value for name, value in track.items() if value}


def _sections(found: Score) -> list[dict[str, Any]]:
    """Its sections, when they fill the track from its first bar to its last."""
    named = [(s.name, s.last - s.first + 1) for s in found.sections]
    if sum(bars for _, bars in named) != found.bars:
        return []
    return [{"name": name, "bars": bars} for name, bars in named]


Bars = list[list[str]]  # each a list of its steps


def _voices(found: Score) -> dict[str, tuple[str, Bars]]:
    """Each voice's family and bars. A voice that changes its sound from section to section
    (``bass`` and ``bass_bloom``), or plays its chord in halves, is one voice here."""
    own: dict[str, list[Event]] = defaultdict(list)
    for event in scores.events(found, chance=False):
        own[event.voice].append(event)
    out: dict[str, tuple[str, Bars]] = {}
    for voice in found.voices:
        bars = _bars(found, voice, sorted(own[voice.name], key=lambda e: e.step))
        name = voice.name.split("_")[0]
        family, before = out.get(name, (part_of(voice).family, None))
        out[name] = (family, bars if before is None else _together(before, bars))
    return {name: heard for name, heard in out.items() if any(map(_plays, heard[1]))}


def part_of(voice: Voice) -> Part:
    return part(voice.sound.role, voice.sound.synth, voice.name)


def _plays(bar: Sequence[str]) -> bool:
    return any(step != "." for step in bar)


def _bars(found: Score, voice: Voice, own: Sequence[Event]) -> Bars:
    """A voice's bars, a symbol for each step: X, x and o for its hits, - for what it holds."""
    steps = SIXTEENTHS if voice.phrases or voice.clips else voice.steps
    line = ["."] * (found.bars * steps)
    for event, end in zip(own, _ends(found, voice, own, steps), strict=True):
        if event.step >= len(line):
            continue
        for held in range(event.step + 1, min(end, len(line))):
            line[held] = "-" if line[held] == "." else line[held]
        hard = event.accent or event.velocity > HARD
        line[event.step] = "X" if hard else "x" if event.velocity > HIT else "o"
    return [line[at : at + steps] for at in range(0, len(line), steps)]


def _ends(found: Score, voice: Voice, own: Sequence[Event], steps: int) -> Iterator[int]:
    """The step each of a voice's events has ended by: a note by its length, and a phrase
    recorded in one go by the voice's next one, its section's end, or as long as such a
    phrase is."""
    rings = part_of(voice).rings_bars * steps
    closes = sorted({s.last * steps for s in found.sections} | {found.bars * steps})
    starts = [e.step for e in own]
    for event, following in zip(own, [*starts[1:], found.bars * steps], strict=False):
        if event.length_s:
            yield event.step + round(event.length_s / found.bar_s * steps)
        else:
            section = next((c for c in closes if c > event.step), closes[-1])
            yield min(following, section, event.step + rings)


def _together(one: Bars, other: Bars) -> Bars:
    """Two voices as one: a bar that only one plays is its own, and in a bar they share
    each step is whichever plays there."""
    return [_shared(a, b) for a, b in zip(one, other, strict=True)]


def _shared(a: list[str], b: list[str]) -> list[str]:
    if not _plays(a) or not _plays(b) or len(a) != len(b):
        return b if not _plays(a) else a
    return [min(pair, key="Xxo-.".index) for pair in zip(a, b, strict=True)]


# --- a voice's bars, each once, and their order ------------------------------------------


def _voice(name: str, family: str, bars: Bars) -> dict[str, Any]:
    names: dict[str, str] = {}
    letters = _letters()
    order = []
    for bar, run in itertools.groupby("".join(b) if _plays(b) else "" for b in bars):
        if bar and bar not in names:
            names[bar] = next(letters)
        times = len(list(run))
        order.append(names.get(bar, ".") + (f"*{times}" if times > 1 else ""))
    own = {letter: bar for bar, letter in names.items()}
    return {"name": name, "family": family, "bars": own, "order": " ".join(order)}


def _letters() -> Iterator[str]:
    """a, b ... z, aa, ab ..."""
    for length in itertools.count(1):
        for letters in itertools.product(string.ascii_lowercase, repeat=length):
            yield "".join(letters)
