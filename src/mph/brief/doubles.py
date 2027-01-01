"""A line that another role plays too (spec/components/briefs.md, REQ-ASM-19).

A bleep that copies the bassline and a reese an octave over the sub play the other
role's line, not one of their own. A pattern that ``follows`` a role plays the line
that the role has in this track, some octaves over it, and holds no note longer than
its own longest. It plays as it was written beside the line it was written with, in a
track without that role, and when the brief pins it.
"""

from __future__ import annotations

from collections.abc import Mapping
from itertools import takewhile
from typing import Any

from mph.bench.score import BAR, HOLD, STEPS, VELOCITY
from mph.brief import harmony
from mph.brief.assembly import Work
from mph.parts.registry import Part

REST = "."
LINE = ("notes", "gate", "accent", "slide", "throws")  # the rows of one line, that go with its bars


def follows(work: Work, part: Part) -> bool:
    """Whether a part's line is that of another role which this track has: it goes with
    the others as well as that one does."""
    lead = part.follows
    return lead is not None and any(lead.role in section.roles for section in work.sections)


def beside(part: Part, line: Mapping[str, Any]) -> bool:
    """Whether a line is the very one that a pattern was written with."""
    return part.follows is not None and harmony.over(part.body, line) == part.follows.octaves


def played(part: Part, line: Mapping[str, Any]) -> dict[str, Any]:
    """The body of a pattern that follows another's line, as it plays that one."""
    lead = part.follows
    if lead is None:
        return dict(part.body)
    own = {name: row for name, row in part.body.items() if name not in LINE}
    rows = {name: str(line[name]) for name in LINE[:3] if name in line}
    rows["gate"] = _held(rows["gate"], longest(str(part.body["gate"])))
    return {**own, **harmony.transposed(rows, harmony.OCTAVE * lead.octaves)}


def said(part: Part) -> str:
    """How it plays another's line, in words."""
    lead = part.follows
    if lead is None:
        return ""
    octaves = "an octave" if lead.octaves == 1 else f"{lead.octaves} octaves"
    return f"plays the line of the {lead.role}, {octaves} over it"


def longest(gate: str) -> int:
    """The longest a gate holds a note, in steps; one that it holds over its end goes on
    from its start."""
    cells, found = harmony.cells(gate), 0
    for start, symbol in enumerate(cells):
        if symbol in VELOCITY:
            after = (cells[(start + n) % len(cells)] for n in range(1, len(cells)))
            found = max(found, 1 + len([*takewhile(HOLD.__eq__, after)]))
    return found


def _held(gate: str, longest: int) -> str:
    """A gate that lets go of each note after so many steps."""
    cells = harmony.cells(gate)
    sounding, kept = 0, list(cells)
    for at in range(2 * len(cells)):  # twice round, for a note held over the end
        place = at % len(cells)
        sounding = 1 if cells[place] in VELOCITY else sounding + 1 if cells[place] == HOLD else 0
        if sounding > longest:
            kept[place] = REST
    return f" {BAR} ".join(" ".join(kept[at : at + STEPS]) for at in range(0, len(kept), STEPS))
