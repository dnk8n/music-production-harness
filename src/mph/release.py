"""What a finished track says about itself (spec/components/mastering.md, REQ-MST-12).

A ``[release]`` table holds what only a person can say: the artist, the label, the
cover. It is in the user's config for all their music, in a project (or its brief) for
that project, in ``[release.<benchmark id>]`` there for one track, and in what was typed
for that track in Booth (REQ-REL-05); the nearest one wins. What mph knows it fills in
itself: the tempo, the year, which take it is. An empty value says that a field doesn't
apply. ``said`` puts them together, each value with where it came from, and ``texts``
writes them as a tag's frames.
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
ABOUT, TAGS, CREDITS = "about", "tags", "credits"
PAGE = (ABOUT, TAGS, CREDITS)  # for the track's page (REQ-REL-02), not in its file
FIELDS = (*FRAMES, MIX, ARTWORK, *PAGE)
NUMBERS = {"year": (1000, 9999), "bpm": (20, 400), "track": (1, 999)}
KEY = re.compile(r"([A-G][#b]?) (major|minor)")  # as a brief writes it
WANTED = ("artist", "genre", "key", ARTWORK)  # what every track has, and mph may not know


@dataclass(frozen=True, slots=True)
class Said:
    value: str  # "" when it doesn't apply
    where: str  # which table it is from, or how mph knows it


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
        elif problem := wrong(name, value):
            found.append(f"{where}: {name} {problem}")
    return found


def wrong(name: str, value: object) -> str:
    """What is wrong with a field's value; an empty one only says that it doesn't apply."""
    if value == "":
        return ""
    if name in NUMBERS:
        return _wrong_number(value, *NUMBERS[name])
    if not isinstance(value, str):
        return "is a text"
    if "\n" in value and name not in PAGE:
        return "is one line"
    known = name != "key" or KEY.fullmatch(value)
    return "" if known else 'is one such as "A minor" or "F# major"'


def _wrong_number(value: object, low: int, high: int) -> str:
    number = isinstance(value, int | float) and not isinstance(value, bool)
    right = number and low <= float(value) <= high  # type: ignore[arg-type]
    return "" if right else f"is a number from {low} to {high}"


def read(name: str, text: str) -> str | float:
    """A field as a table holds it, from what a person typed. A number that can't be read
    stays as it was typed, for ``wrong`` to say so."""
    if name not in NUMBERS:
        return text
    try:
        number = float(text.replace(",", "."))
    except ValueError:
        return text
    return int(number) if number.is_integer() else number


def said(
    tables: Sequence[tuple[str, Mapping[str, Any]]], known: Mapping[str, Said]
) -> dict[str, Said]:
    """Each field's value, from the first of ``tables`` that has it (the nearest to the
    track first, each with its name), or else as mph knows it. Only a title always
    applies, so an empty one is one that nobody gave."""
    found = dict(known)
    for name in FIELDS:
        for where, table in tables:
            if name in table and (table[name] != "" or name != "title"):
                found[name] = Said(written(table[name]), where)
                break
    return {name: found[name] for name in FIELDS if name in found}


def written(value: object) -> str:
    """A field's value as people read it."""
    return f"{value:g}" if isinstance(value, float) else str(value)


def title(found: Mapping[str, Said]) -> str:
    """The title as a player shows it, its mix in parentheses."""
    own, mix = found["title"].value, found.get(MIX)
    return f"{own} ({mix.value})" if mix is not None and mix.value else own


def texts(found: Mapping[str, Said]) -> dict[str, str]:
    """The tag's frames, in the order of ``FRAMES``."""
    values = {name: said.value for name, said in found.items() if name in FRAMES and said.value}
    values["title"] = title(found)
    if "key" in values:
        values["key"] = short_key(values["key"])
    return {frame: values[name] for name, frame in FRAMES.items() if name in values}


def short_key(key: str) -> str:
    """ "C# minor" as a tag has it: C#m."""
    tonic, _, quality = key.partition(" ")
    return f"{tonic}{'m' if quality == 'minor' else ''}"


def missing(found: Mapping[str, Said]) -> list[str]:
    """What nobody has said of what every track has."""
    return [name for name in WANTED if name not in found]
