"""What of a take may be passed on, and what is for its user alone
(spec/components/release.md, REQ-REL-11).

A voice may be passed on when it plays a synth, a plug-in's patch, or a sound that the user
edited in mph and marked as theirs to share (REQ-CAT-13). Any other sound file is private,
and so is what has it inside: the voice's stem, its sound alone, a Renoise song. So is a
file that mph can't place. ``kinds`` sorts a take's voices, and ``share`` says what that
means for its files and for the README of its release. A Renoise song that may go loses the
folders its samples came from on the way (``passed_on``).
"""

from __future__ import annotations

import sqlite3
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any

from mph import xrns
from mph.bench import arrangement, bundle, credits, played
from mph.bench.bundle import Share
from mph.bench.storedzip import Member as Entry

# What a person reads or looks at, and so holds no sound.
READ = frozenset({".csv", ".json", ".md", ".py", ".scd", ".toml", ".txt"})
SEEN = frozenset({".gif", ".jpeg", ".jpg", ".png", ".svg", ".webp"})


@dataclass(frozen=True, slots=True)
class Kinds:
    """A take's voices, in its order, in two kinds."""

    voices: tuple[str, ...]
    private: frozenset[str]
    song: str = ""  # its Renoise song, by its name in the bundle,
    mixes: frozenset[str] = frozenset()  # the files with the whole track in them,
    code: bool = False  # and whether it has code, which reads the sound files by their names

    def fine(self, voice: str) -> bool:
        return voice in self.voices and voice not in self.private

    def goes(self, name: str) -> bool:
        """Whether a file of the take's bundle may be passed on, by its name there."""
        path = PurePosixPath(name)
        top, *inside = path.parts
        if top in (bundle.STEMS, bundle.SOUNDS):
            return self.fine(inside[0].removesuffix(".wav"))
        if top == played.FOLDER:
            return played.FROM not in inside[1:2] and self.fine(inside[0])
        if name == self.song:
            return bool(self.voices) and not self.private
        return name in self.mixes or reads(name)


def reads(name: str) -> bool:
    """Whether a file is code, text or a picture, going by its kind."""
    return PurePosixPath(name).suffix.lower() in READ | SEEN


def of_ones_own(file: Path) -> bool:
    """Whether a song or code that the user made may be passed on: it is text, or a Renoise
    song without samples."""
    return reads(file.name) or xrns.without_samples(file)


def passed_on(entry: Entry) -> Entry:
    """A file as it goes into a release: a Renoise song without the folders on this computer
    that its samples came from, and any other as it is."""
    if entry.path is None or entry.path.suffix.lower() != xrns.SUFFIX:
        return entry
    return Entry(entry.name, data=xrns.without_folders(entry.path))


def kinds(report: Mapping[str, Any], marked: Collection[str] = ()) -> Kinds:
    """A take's voices, with ``marked`` the hashes of the sounds that are the user's to
    share."""
    kit = {str(entry["voice"]): entry for entry in report.get("kit", ())}
    files = report.get("files", {})
    return Kinds(
        tuple(kit),
        frozenset(voice for voice, entry in kit.items() if not _may_go(entry, marked)),
        str(files.get("project") or ""),
        frozenset(str(files[name]) for name in ("master", "delivery") if files.get(name)),
        bool(files.get("supercollider")),
    )


def _may_go(entry: Mapping[str, Any], marked: Collection[str]) -> bool:
    if played.plays_a_file(entry):
        return str(entry["hash"]) in marked
    return "turned" in entry or bool(arrangement.SYNTH.fullmatch(str(entry.get("sound", ""))))


def share(
    sorted_: Kinds,
    files: Sequence[played.File],
    conn: sqlite3.Connection | None,
    without: Collection[str] = (),
) -> Share:
    """What of a take goes into its release, and what the README says of the sounds that
    don't."""
    away = [one for one in files if not one.origin and not sorted_.fine(one.voice)]
    mine = [one for one in files if not one.origin and sorted_.fine(one.voice)]
    hold = {
        "the stems of those voices": bundle.STEMS not in without,
        "the take's Renoise song": bool(sorted_.song),
    }
    out = _away(away, sorted_.code, [what for what, there in hold.items() if there], conn)
    return Share(
        sorted_.goes,
        passed_on,
        without,
        "\n\n".join(filter(None, (out, _mine(mine, conn)))),
        f"{bundle.EACH_VOICE}, but for those that play a recording (below)"
        if away
        else bundle.EACH_VOICE,
    )


def _away(
    files: Sequence[played.File], code: bool, hold: Sequence[str], conn: sqlite3.Connection | None
) -> str:
    """The recordings that a release leaves out, and what ``hold``s them, so stays out too."""
    if not files:
        return ""
    says = ["These play in the track and aren't to be passed on by themselves."]
    if code:
        says.append(
            "The code reads each by the name it has here: to run it, get your own copy and put"
            " it there."
        )
    also = f"What has them inside isn't here either: {' and '.join(hold)}." if hold else ""
    parts = ("## The recordings that aren't here", " ".join(says), _lines(files, conn), also)
    return "\n\n".join(filter(None, parts))


def _mine(files: Sequence[played.File], conn: sqlite3.Connection | None) -> str:
    if not files:
        return ""
    said = "The maker of this track changed these, and judges that they may be passed on:"
    return "\n\n".join(("## Sound files", said, _lines(files, conn)))


def _lines(files: Iterable[played.File], conn: sqlite3.Connection | None) -> str:
    return "\n".join(f"- `{one.name}`: {one.voice}, {credits.said(conn, one)}" for one in files)
