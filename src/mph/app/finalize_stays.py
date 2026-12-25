"""What the Finalize view says of what a release holds and what it leaves out
(spec/components/companion-app.md, REQ-UX-18, steps 6 and 7).

Only what may be passed on goes into a release (spec/components/release.md, REQ-REL-11).
The form counts the stems that do, and lists the recordings that don't, before anything is
made. It goes by the take's newest render, whose report says what each voice played. A sound
that was edited in mph can be marked there as the user's to share
(spec/components/catalogue.md, REQ-CAT-13).
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from mph.app import views
from mph.app.desk import Desk
from mph.bench import credits, feedback, played, private, sharing
from mph.bench.private import Sound
from mph.catalogue import shares

GIGA, MEGA = 1e9, 1e6


@dataclass(frozen=True, slots=True)
class Recording:
    """A sound file that the take plays, or that mph made one of those from."""

    title: str
    by: str  # "by its maker", "from its pack"
    link: str  # its page
    does: str  # what it plays, or what was made from it
    made: str  # what mph made of it
    licence: str


@dataclass(frozen=True, slots=True)
class Edited:
    """A sound that the take plays and that was edited in mph, so that its user can say that
    it is theirs to share."""

    digest: str
    sound: Recording
    since: str = ""  # when they did, if they have


@dataclass(frozen=True, slots=True)
class Staying:
    """What stays on this computer, and what the user can say of it."""

    said: str  # "24 recordings"
    recordings: tuple[Recording, ...]
    edited: tuple[Edited, ...] = ()
    terms: str = shares.TERMS


def staying(desk: Desk, report: Mapping[str, Any]) -> Staying | None:
    """The recordings of a take that stay, or None when all it plays may be passed on."""
    kit = {str(entry["voice"]): entry for entry in report.get("kit", ())}
    with desk.lib.connect() as conn:
        marks = shares.standing(conn)
        files = played.files(report, conn, desk.cfg.data_dir)
        found = private.sounds(private.held_back(files, sharing.kinds(report, marks)), conn)
        plays = private.sounds((file for file in files if not file.origin), conn)
    if not found:
        return None
    since = {digest: views.when(mark.agreed_at, desk.lib.tz) for digest, mark in marks.items()}
    return Staying(
        f"{len(found)} recording{'s' if len(found) > 1 else ''}",
        tuple(_recording(one, kit) for one in found),
        tuple(
            Edited(one.digest, _recording(one, kit), since.get(one.digest, ""))
            for one in plays
            if one.steps
        ),
    )


def _recording(one: Sound, kit: Mapping[str, Mapping[str, Any]]) -> Recording:
    credit = one.credit
    by = f"by {credit.by}" if credit.by else f"from {credit.pack}" if credit.pack else ""
    if one.voices:
        does = _words(one.voices, kit)
    else:
        does = f"what mph made the sound of {_words(one.made_into, kit, first=False)} from"
    made = " of ".join(one.steps)
    return Recording(credit.title, by, credit.link, does, made, credit.licence_name)


def _words(
    voices: Iterable[str], kit: Mapping[str, Mapping[str, Any]], *, first: bool = True
) -> str:
    """ "Kick and congas": what some voices play."""
    names = dict.fromkeys(credits.plays(kit[voice]) for voice in voices)
    return credits.in_words(list(names), first=first)


def stems(renders: Path, report: Mapping[str, Any], marked: Collection[str], *, first: bool) -> str:
    """How many of a take's stems go into a release, how big they are or that they have to be
    rendered ``first``, and what of the rest. Zipped they are a good deal smaller: a part is
    silent for much of a track."""
    if not report:
        return "one for each part, but for those that play a recording"
    kinds = sharing.kinds(report, marked)
    going = [voice for voice in kinds.voices if kinds.fine(voice)]
    if not going:
        return "none can be: every part plays a recording"
    there = [path for path in feedback.stems(renders, dict(report)) if path.stem in going]
    much = ", rendered first" if first else f", {_size(there)} unpacked"
    if len(going) == len(kinds.voices):
        return f"one for each of its {len(going)} parts{much}"
    return f"{len(going)} of its {len(kinds.voices)} parts{much}; the rest play a recording"


def _size(files: Sequence[Path]) -> str:
    size = sum(path.stat().st_size for path in files)
    return f"{size / GIGA:.1f} GB" if size >= GIGA else f"{max(1, size / MEGA):.0f} MB"
