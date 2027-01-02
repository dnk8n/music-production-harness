"""Playing an assembled part like a person (spec/components/briefs.md,
REQ-ASM-10; REQ-BEN-20, REQ-BEN-22).

A brief's track is played, not programmed, unless it says otherwise. A hat, a
shaker or a piece of percussion whose pattern was written as programmed
borrows its feel, the chance of a note being missed, doubled, fumbled or
nudged, from a pattern of its class that was played: a passed part, drawn by
seed as every part is, its own role's first. A drum that rings borrows no
double taps. The other parts borrow nothing, since a kick, a backbeat and a
bass hold the time for the rest to pull against, and a pattern that has a
feel keeps it. A track keeps the feels it had (REQ-ASM-16), those lent by another
style's too, since a feel stands in for nothing.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from mph.brief.assembly import Work
from mph.brief.choose import Choice
from mph.parts.registry import METER, PATTERN, Part

FEEL = ("drop", "double", "fumble", "nudge_ms")  # what a played pattern lends (REQ-BEN-20)
LOOSE = (  # the classes that play by chance first (REQ-BEN-22), by their roles
    frozenset({"chh", "hat", "shaker"}),
    frozenset({"rim", "tom", "conga", "cowbell", "slap", "tone"}),  # not a clave or a bell: they
)  # keep the time for the others
RINGING = frozenset({"tom", "conga", "cowbell", "tone"})  # still sounding when a double tap lands


def lent(lender: Part, role: str) -> dict[str, float]:
    """The feel a played pattern lends a role: no double taps for a drum that rings."""
    found = of(lender.body)
    return {k: v for k, v in found.items() if k != "double" or role not in RINGING}


def of(body: Mapping[str, Any]) -> dict[str, float]:
    """The feel a pattern was written with, if any."""
    return {name: float(body[name]) for name in FEEL if body.get(name)}


def borrowed(work: Work, pattern: Part) -> Choice | None:
    """The played pattern whose feel this one borrows, or None when it needs
    none, or when nothing of its class was played. One that only an agent has given a
    feel lends it to nobody until a take of it has passed."""
    alike = next((roles for roles in LOOSE if pattern.role in roles), None)
    if alike is None or not work.brief.played or of(pattern.body):
        return None
    played = [
        p
        for p in work.registry.of(PATTERN)
        if p.role in alike and p.meter == METER and of(p.body) and p.sources
    ]
    slot = ("feel", pattern.role)
    if (had := work.before(*slot)) == "":  # nothing of its class had been played yet
        return None
    before = [p for p in played if p.id == had]
    own = [p for p in played if p.role == pattern.role]
    return work.draw(before or own or played, *slot)
