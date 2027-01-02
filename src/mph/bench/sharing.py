"""What of a take mph can't say may be passed on (spec/components/release.md, REQ-REL-11).

A voice may be when it plays a synth, a plug-in's patch, or a sound that the user edited in
mph and marked as theirs to share (REQ-CAT-13). One that plays any other sound file is
private, and so is one that mph can't place. So is what has a private one inside, which
``mph.bench.contents`` works out for each thing that a release can hold. A Renoise song that
goes into one loses the folders its samples came from on the way (``passed_on``).
"""

from __future__ import annotations

from collections.abc import Collection, Mapping
from pathlib import Path, PurePosixPath
from typing import Any

from mph import xrns
from mph.bench import arrangement, played
from mph.bench.storedzip import Member as Entry

# What a person reads or looks at, and so holds no sound.
READ = frozenset({".csv", ".json", ".md", ".py", ".scd", ".toml", ".txt"})
SEEN = frozenset({".gif", ".jpeg", ".jpg", ".png", ".svg", ".webp"})


def reads(name: str) -> bool:
    """Whether a file is code, text or a picture, going by its kind."""
    return PurePosixPath(name).suffix.lower() in READ | SEEN


def of_ones_own(file: Path) -> bool:
    """Whether a song or code that the user made has no sound in it: it is text, or a Renoise
    song without samples."""
    return reads(file.name) or xrns.without_samples(file)


def passed_on(entry: Entry) -> Entry:
    """A file as it goes into a release: a Renoise song without the folders on this computer
    that its samples came from, and any other as it is."""
    if entry.path is None or entry.path.suffix.lower() != xrns.SUFFIX:
        return entry
    return Entry(entry.name, data=xrns.without_folders(entry.path))


def private(report: Mapping[str, Any], marked: Collection[str] = ()) -> frozenset[str]:
    """A take's private voices, with ``marked`` the hashes of the sounds that are the user's
    to share."""
    kit = report.get("kit", ())
    return frozenset(str(entry["voice"]) for entry in kit if not _may_go(entry, marked))


def _may_go(entry: Mapping[str, Any], marked: Collection[str]) -> bool:
    if played.plays_a_file(entry):
        return str(entry["hash"]) in marked
    return "turned" in entry or bool(arrangement.SYNTH.fullmatch(str(entry.get("sound", ""))))
