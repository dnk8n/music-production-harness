"""What a finished track says about itself (spec/components/mastering.md, REQ-MST-12).

A ``[release]`` table holds what only a person can say: the artist, the label, the
cover. It is in the user's config for all their music, in a project (or its brief) for
that project, and in ``[release.<benchmark id>]`` there for one track; the nearest one
wins. What mph knows it fills in itself: the tempo, the year, which take it is.
``said`` puts them together, each value with where it came from, and ``texts`` writes
them as a tag's frames.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

FRAMES: Mapping[str, str] = {  # a field, and the ID3 frame a player reads it from
    "title": "TIT2",
    "artist": "TPE1",
    "album": "TALB",
    "album_artist": "TPE2",
    "track": "TRCK",
    "genre": "TCON",
    "label": "TPUB",
    "year": "TYER",
    "bpm": "TBPM",
    "key": "TKEY",
    "remixer": "TPE4",
    "original_artist": "TOPE",
    "original_title": "TOAL",
    "comment": "COMM",
}
MIX, ARTWORK = "mix", "artwork"  # the mix goes in the title, the artwork is a file
FIELDS = (*FRAMES, MIX, ARTWORK)
NUMBERS = {"year": (1000, 9999), "bpm": (20, 400), "track": (1, 999)}
KEY = re.compile(r"([A-G][#b]?) (major|minor)")  # as a brief writes it
NOBODY = "Unknown Artist"  # it looks unfinished, so that nobody ships it by accident
WANTED = ("artist", "album", "label", "genre", "key", ARTWORK)  # what only a person can say
DERIVED, UNSET = "mph", ""


@dataclass(frozen=True, slots=True)
class Said:
    value: str
    where: str  # which table it is from, or how mph knows it; "" when nobody has said


def problems(raw: object, where: str = "[release]", tracks: Sequence[str] = ()) -> list[str]:
    """What is wrong with a [release] table, whose sub-tables may name ``tracks``."""
    if not isinstance(raw, Mapping):
        return [f'{where} is a table such as artist = "..."']
    found = []
    for name, value in raw.items():
        if name in tracks and isinstance(value, Mapping):
            found += problems(value, f"{where[:-1]}.{name}]")
        elif name not in FIELDS:
            also = f", and a table for each of {', '.join(tracks)}" if tracks else ""
            found.append(f"{where}: unknown field {name!r} (it takes {', '.join(FIELDS)}{also})")
        elif wrong := _wrong(name, value):
            found.append(f"{where}: {name} {wrong}")
    return found


def _wrong(name: str, value: object) -> str:
    if name in NUMBERS:
        low, high = NUMBERS[name]
        number = isinstance(value, int | float) and not isinstance(value, bool)
        if not number or not low <= float(value) <= high:  # type: ignore[arg-type]
            return f"is a number from {low} to {high}"
        return ""
    if not isinstance(value, str):
        return "is a text"
    if name == "key" and not KEY.fullmatch(value):
        return 'is one such as "A minor" or "F# major"'
    return ""


def said(
    tables: Sequence[tuple[str, Mapping[str, Any]]], known: Mapping[str, Said]
) -> dict[str, Said]:
    """Each field's value, from the first of ``tables`` that has it (the nearest to the
    track first, each with its name), or else as mph knows it."""
    found = dict(known)
    for name in FIELDS:
        for where, table in tables:
            if name in table:
                found[name] = Said(_written(table[name]), where)
                break
    if not found.get("artist", Said("", "")).value:
        found["artist"] = Said(NOBODY, UNSET)
    return {name: found[name] for name in FIELDS if name in found and found[name].value}


def _written(value: object) -> str:
    return f"{value:g}" if isinstance(value, float) else str(value)


def title(found: Mapping[str, Said]) -> str:
    """The title as a player shows it, its mix in parentheses."""
    own, mix = found["title"].value, found.get(MIX)
    return f"{own} ({mix.value})" if mix is not None else own


def texts(found: Mapping[str, Said]) -> dict[str, str]:
    """The tag's frames, in the order of ``FRAMES``."""
    values = {name: said.value for name, said in found.items() if name in FRAMES}
    values["title"] = title(found)
    if "key" in values:
        values["key"] = short_key(values["key"])
    return {frame: values[name] for name, frame in FRAMES.items() if name in values}


def short_key(key: str) -> str:
    """ "C# minor" as a tag has it: C#m."""
    tonic, _, quality = key.partition(" ")
    return f"{tonic}{'m' if quality == 'minor' else ''}"


def missing(found: Mapping[str, Said]) -> list[str]:
    """What nobody has said, that only a person can."""
    return [name for name in WANTED if name not in found or found[name].where == UNSET]
