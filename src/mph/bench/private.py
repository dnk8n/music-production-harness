"""What of a release stays on its user's computer, and the playlist that says where
(spec/components/release.md, REQ-REL-12; spec/components/retention.md, REQ-RET-09).

``stays`` takes what a bundle left out (``mph.bench.sharing``) and says of each file what a
player shows and what its user wants to know. A file that mph may delete one day, a render's
or a cached one, is ``kept`` under a second name in the release's own folder, so that the
playlist goes on being true.
"""

from __future__ import annotations

import os
import shutil
import sqlite3
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path, PurePosixPath
from typing import Any

from mph import m3u, retention
from mph.bench import audio, bundle, credits, played
from mph.bench.bundle import Bundle
from mph.bench.credits import Recording
from mph.bench.played import File
from mph.bench.sharing import Kinds
from mph.m3u import Playlist, Track

SUFFIX = f", private sounds{m3u.SUFFIX}"  # after the release's own name
RECORDINGS, STEMS = "Recordings", "Stems"  # the playlist's groups, and their folders
SONG = ".xrns"  # a Renoise song, by its kind
DELETABLE = (retention.RENDERS, retention.CACHE)  # folders that mph may take files from


@dataclass(frozen=True, slots=True)
class Sound:
    """A sound file that a take played, or that mph made one of those from: once for all of
    its voices."""

    digest: str
    path: Path | None  # None when it isn't on this computer
    credit: Recording  # its own, or that of the file it began as,
    steps: tuple[str, ...]  # and what mph made of that
    voices: tuple[str, ...]  # those that play it,
    made_into: tuple[str, ...]  # and those whose sound mph made from it


@dataclass(frozen=True, slots=True)
class Stays:
    """What a release leaves on this computer."""

    tracks: tuple[Track, ...] = ()  # what a player can play: the recordings, then the stems
    others: tuple[tuple[Path, str], ...] = ()  # and what it can't, with what each is
    gone: tuple[str, ...] = ()  # recordings that aren't on this computer, in words

    def __bool__(self) -> bool:
        return bool(self.tracks or self.others or self.gone)

    @property
    def said(self) -> str:
        """ "24 recordings, 24 stems and 1 song"."""
        groups = Counter(track.group for track in self.tracks)
        songs = sum(1 for path, _ in self.others if path.suffix == SONG)
        *most, last = [
            f"{count} {what}{'s' if count > 1 else ''}"
            for count, what in (
                (groups[RECORDINGS] + len(self.gone), "recording"),
                (groups[STEMS], "stem"),
                (songs, "song"),
                (len(self.others) - songs, "other file"),
            )
            if count
        ] or [""]
        return " and ".join(filter(None, (", ".join(most), last)))


def sounds(files: Iterable[File], conn: sqlite3.Connection | None) -> list[Sound]:
    """Each of a take's sound files once, in the order that its voices play them."""
    found: dict[str, list[File]] = {}
    for file in files:
        found.setdefault(file.digest, []).append(file)
    return [
        Sound(
            digest,
            same[0].path,
            *credits.of(conn, same[0]),
            tuple(file.voice for file in same if not file.origin),
            tuple(file.voice for file in same if file.origin),
        )
        for digest, same in found.items()
    ]


def held_back(files: Iterable[File], sorted_: Kinds) -> list[File]:
    """The sound files that a release leaves out, with all that mph made the others from."""
    return [file for file in files if file.origin or not sorted_.fine(file.voice)]


def stays(
    whole: Bundle,
    report: Mapping[str, Any],
    files: Sequence[File],
    sorted_: Kinds,
    conn: sqlite3.Connection | None,
) -> Stays:
    """What a bundle left out, by what it is."""
    kit = {str(entry["voice"]): entry for entry in report.get("kit", ())}
    found = sounds(held_back(files, sorted_), conn)
    stems: dict[str, Track] = {}
    others = []
    for entry in whole.stays:
        top, *inside = PurePosixPath(entry.name).parts
        if entry.path is None or top in (played.FOLDER, bundle.SOUNDS):
            continue  # a sound alone is a cut of a recording that is listed
        if top == bundle.STEMS:
            voice = inside[0].removesuffix(".wav")
            stems[voice] = _stem(entry.path, voice, kit, found)
        else:
            others.append((entry.path, says(entry.path)))
    in_order = [stems[voice] for voice in sorted(stems, key=[*kit, *stems].index)]
    here = [_recording(one, one.path, kit) for one in found if one.path is not None]
    gone = (credits.in_full(one.credit, one.steps) for one in found if one.path is None)
    return Stays((*here, *in_order), tuple(others), tuple(gone))


def says(file: Path) -> str:
    """What a file is that no player can play."""
    if file.suffix == SONG:
        return "its Renoise song, which has the sounds inside"
    return "a file of its project"


def _recording(one: Sound, path: Path, kit: Mapping[str, Mapping[str, Any]]) -> Track:
    credit, notes = one.credit, []
    if one.voices:
        notes.append(f"plays: {_voices(one.voices, kit)}")
    if one.made_into:
        notes.append(f"what mph made the sound of {_voices(one.made_into, kit)} from")
    if one.steps:
        notes.append(f"made in mph: {' of '.join([*one.steps, credit.called])}")
    notes.append(f"licence: {credit.licence_name}")
    if credit.link:
        notes.append(f"page: {credit.link}")
    name = ", ".join([credit.title, *one.steps])
    return Track(path, name, credit.by or credit.pack, _seconds(path), RECORDINGS, tuple(notes))


def _stem(
    path: Path, voice: str, kit: Mapping[str, Mapping[str, Any]], found: Iterable[Sound]
) -> Track:
    inside = [
        f"has inside: {credits.in_full(one.credit, one.steps)}"
        for one in found
        if voice in one.voices
    ]
    return Track(path, _voices((voice,), kit), "", _seconds(path), STEMS, tuple(inside))


def _voices(names: Iterable[str], kit: Mapping[str, Mapping[str, Any]]) -> str:
    """ "Congas (conga), Atmosphere (rain)": what each plays, and what its stem is called."""
    return ", ".join(
        f"{credits.plays(kit[name])} ({name})" if name in kit else name for name in names
    )


def _seconds(path: Path) -> float:
    try:
        rate, frames = audio.info(path)
    except (OSError, RuntimeError):  # a kind of file that only players read
        return m3u.UNKNOWN
    return frames / rate


# --- keeping them, and saying where they are ---------------------------------------------


def kept(found: Stays, data_dir: Path, room: Path) -> Stays:
    """The same, with each file that mph may delete kept in ``room``, the release's own
    folder. The folder is there without any too: the newest one of a take says which of its
    releases is the newest (REQ-RET-09)."""
    room.mkdir(parents=True, exist_ok=True)
    taken: dict[Path, Path] = {}  # each name there, and the file that it is for

    def stays(path: Path, folder: Path, keep: Callable[[Path, Path], object]) -> Path:
        if not any(path.is_relative_to(data_dir / own) for own in DELETABLE):
            return path  # mph never deletes it
        names = bundle.names(folder / path.name)
        name = next(name for name in names if taken.setdefault(name, path) == path)
        name.parent.mkdir(parents=True, exist_ok=True)
        name.unlink(missing_ok=True)
        keep(path, name)
        return name

    tracks = tuple(
        replace(track, path=stays(track.path, room / track.group.lower(), _linked))
        for track in found.tracks
    )
    # A song is a document that its user may go on changing where it is.
    others = tuple((stays(path, room, shutil.copyfile), what) for path, what in found.others)
    room.touch()
    return replace(found, tracks=tracks, others=others)


def _linked(path: Path, name: Path) -> None:
    """A hard link: a second name for the same bytes, which takes no room of its own. On a
    disk that has none, a copy."""
    try:
        os.link(path, name)
    except OSError:
        shutil.copyfile(path, name)


def playlist(found: Stays, title: str, *, artist: str = "", picture: Path | None = None) -> str:
    """The playlist's text."""
    return m3u.written(
        Playlist(
            f"{title}, private sounds",
            found.tracks,
            album=title,
            artist=artist,
            picture=picture,
            first=(
                f"What {title} plays that isn't to be passed on, and where it is on this computer.",
                "This list is for you alone, too.",
            ),
            last=(
                *(f"{what}: {path}" for path, what in found.others),
                *(f"not on this computer: {each}" for each in found.gone),
            ),
        )
    )
