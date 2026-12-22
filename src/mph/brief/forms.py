"""A brief's form: the sections of its track and the roles that play in each
(spec/components/briefs.md: REQ-BRF-02, REQ-ASM-01).

A form is a form part's sections, or sections written out in the brief, each
``"name bars"`` with the roles that play in it after a colon
(``"groove 32: kick clap chh ohh bass"``). A section that names no roles
plays ``GROOVE``, a drum and bass groove, and any role the brief pins that
no section names.

``fitted`` gives the form the brief's ``length``: a shorter one ends the form
early, a longer one makes its fullest section last longer. ``block`` picks
the first block's bars: the brief's own, or the first section where the most
roles play, 16 to 32 bars of it.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace

from mph.bench.score import CUE
from mph.brief.brief import Brief, BriefError
from mph.parts.registry import Part

GROOVE = ("kick", "clap", "chh", "ohh", "bass")  # what a section that names no roles plays
FALLBACK = ("groove 32",)  # the form when no part has one
BLOCK_BARS = (16, 32)  # a first block's shortest and longest
WRITTEN = re.compile(r"(?P<name>\S.*?) (?P<bars>[1-9][0-9]*)(?::(?P<roles>[^:]*))?")
LENGTH = re.compile(r"(?P<minutes>[0-9]{1,2}):(?P<seconds>[0-5][0-9])")
BEATS = 4


@dataclass(frozen=True, slots=True)
class Section:
    name: str
    first: int
    last: int
    roles: tuple[str, ...]

    @property
    def bars(self) -> int:
        return self.last - self.first + 1


def written(sections: Iterable[str], pinned: Iterable[str] = ()) -> tuple[Section, ...]:
    """Sections written out in a brief, one after another from bar 1."""
    parsed = []
    for text in sections:
        match = WRITTEN.fullmatch(text.strip())
        if match is None:
            raise BriefError(
                f"form: {text!r} isn't a section: write its name, its bars and, after a "
                'colon, the roles that play in it, such as "groove 32: kick clap chh ohh bass"'
            )
        roles = tuple((match["roles"] or "").split())
        parsed.append((match["name"].strip(), int(match["bars"]), roles))
    named = {role for _, _, roles in parsed for role in roles}
    unplaced = [r for r in pinned if r not in named and r not in GROOVE]
    found = []
    bar = 1
    for name, bars, roles in parsed:
        plays = roles or (*GROOVE, *unplaced)
        found.append(Section(name, bar, bar + bars - 1, _once(plays)))
        bar += bars
    return tuple(found)


def of_part(part: Part) -> tuple[Section, ...]:
    """A form part's sections, with roles where its track had voices."""
    found = []
    for raw in part.body["sections"]:
        first, last = raw["bars"]
        roles = (str(entry).partition(CUE)[0] for entry in raw.get("play", ()))
        found.append(Section(str(raw["name"]), int(first), int(last), _once(roles)))
    return tuple(found)


def _once(roles: Iterable[str]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(roles))


def roles(sections: Iterable[Section]) -> tuple[str, ...]:
    """Every role the sections name, in the order they first play."""
    return _once(role for section in sections for role in section.roles)


def fullest(sections: Sequence[Section]) -> int:
    """The index of the first section where the most roles play."""
    return max(range(len(sections)), key=lambda n: (len(sections[n].roles), -n))


def bars_of(length: int | str, bpm: float) -> int:
    """A length in bars: the bars given, or minutes at a tempo to the nearest bar."""
    if isinstance(length, int):
        return length
    match = LENGTH.fullmatch(length)
    if match is None:
        raise BriefError(f"length: {length!r} isn't bars or minutes such as 6:30")
    seconds = int(match["minutes"]) * 60 + int(match["seconds"])
    return max(1, round(seconds * bpm / 60 / BEATS))


def fitted(sections: tuple[Section, ...], bars: int) -> tuple[Section, ...]:
    """The form at ``bars`` long: ended early, or its fullest section made longer."""
    total = sections[-1].last
    if bars == total:
        return sections
    if bars < total:
        kept = [s for s in sections if s.first <= bars]
        return (*kept[:-1], replace(kept[-1], last=min(kept[-1].last, bars)))
    longest = fullest(sections)
    more = bars - total
    return tuple(
        replace(
            s,
            first=s.first + (more if n > longest else 0),
            last=s.last + (more if n >= longest else 0),
        )
        for n, s in enumerate(sections)
    )


def block(brief: Brief, sections: tuple[Section, ...]) -> tuple[int, int]:
    """The first block's bars: the brief's, or the first of the fullest section,
    carried on into the sections after it when that section is short."""
    total = sections[-1].last
    if brief.block is not None:
        first, last = brief.block
        if not first <= last <= total:
            raise BriefError(f"block: bars {first} to {last} aren't in a track of {total} bars")
        return first, last
    section = sections[fullest(sections)]
    shortest, longest = BLOCK_BARS
    last = min(max(section.last, section.first + shortest - 1), section.first + longest - 1)
    return section.first, min(last, total)
