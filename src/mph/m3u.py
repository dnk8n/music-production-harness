"""Playlists that a music player opens, as extended M3U in UTF-8, ``.m3u8``
(spec/components/release.md, REQ-REL-12).

A line that starts with ``#`` is either one of the format's own, such as ``#EXTINF`` with a
file's length and name, or a comment, which players pass over. Every other line is a file.
The comments on a file come before its ``#EXTINF``, so that the file is the line right after
it, where every player looks.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

SUFFIX, MIME = ".m3u8", "audio/x-mpegurl; charset=utf-8"
UNKNOWN = -1  # the length of a file whose length nobody knows


@dataclass(frozen=True, slots=True)
class Track:
    """A file in a playlist."""

    path: Path  # a whole one, so that the playlist works wherever it is
    name: str
    by: str = ""
    seconds: float = UNKNOWN
    group: str = ""
    notes: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Playlist:
    title: str
    tracks: Sequence[Track]
    album: str = ""
    artist: str = ""
    picture: Path | None = None
    first: tuple[str, ...] = ()  # comments before the files,
    last: tuple[str, ...] = ()  # and after them


def written(made: Playlist) -> str:
    """The playlist's text."""
    lines = ["#EXTM3U", f"#PLAYLIST:{_line(made.title)}", *_comments(made.first)]
    group = ""
    for track in made.tracks:
        if track.group != group:
            group = track.group
            lines += ["", f"#EXTGRP:{_line(group)}"]
        lines += ["", *_comments(track.notes)]
        if made.album:
            lines.append(f"#EXTALB:{_line(made.album)}")
        if made.artist:
            lines.append(f"#EXTART:{_line(made.artist)}")
        if made.picture is not None:
            lines.append(f"#EXTALBUMARTURL:{made.picture.as_uri()}")
        name = " - ".join(_line(part) for part in (track.by, track.name) if part)
        lines += [f"#EXTINF:{_whole(track.seconds)},{name}", _address(track.path)]
    if made.last:
        lines += ["", *_comments(made.last)]
    return "\n".join(lines) + "\n"


def files(text: str) -> list[str]:
    """The files that a playlist names, as a player reads them."""
    return [line for line in text.splitlines() if line and not line.startswith("#")]


def _comments(said: Iterable[str]) -> list[str]:
    return [f"# {_line(one)}" for one in said]


def _whole(seconds: float) -> int:
    """Whole seconds, which every player reads; a short sound is one of them."""
    return UNKNOWN if seconds < 0 else max(1, round(seconds))


def _line(text: str) -> str:
    return " ".join(text.split())


def _address(path: Path) -> str:
    """The path as it is, or as a web address when it wouldn't be one line of its own."""
    text = str(path)
    return text if text.splitlines() == [text] and text == text.strip() else path.as_uri()
