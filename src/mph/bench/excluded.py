"""What a release could hold and doesn't, and where each thing is
(spec/components/release.md, REQ-REL-12; spec/components/retention.md, REQ-RET-09).

``kept`` takes the rows that a release's list excludes (``mph.bench.contents``) and says of
each what its user wants to know. A private file that mph may delete one day, a render's or a
cached one, gets a second name in the release's own folder, so that the list goes on being
true. ``playlist`` makes one of the audio among them.
"""

from __future__ import annotations

import os
import shutil
from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from mph import m3u, retention, xrns
from mph.bench import audio, bundle
from mph.bench.contents import RECORDINGS, STEMS, Listed, Row
from mph.catalogue.scanner import AUDIO_SUFFIXES
from mph.m3u import Playlist, Track

SUFFIX = f", excluded{m3u.SUFFIX}"  # after the release's own name
DELETABLE = (retention.RENDERS, retention.CACHE)  # folders that mph may take files from


@dataclass(frozen=True, slots=True)
class Excluded:
    """Something that isn't in a release, as it is kept with what came of that."""

    name: str  # what it would be called in there
    group: str
    title: str
    says: str
    whose: str = ""
    licence: str = ""
    link: str = ""
    where: str = ""  # on this computer, or "" when it isn't
    seconds: float | None = None  # of audio, when it is that

    @property
    def plays(self) -> bool:
        """Whether a player can play it."""
        return self.seconds is not None and bool(self.where)


def kept(listed: Listed, data_dir: Path, room: Path) -> list[Excluded]:
    """What a list excludes, with each private file that mph may delete kept in ``room``, the
    release's own folder. The folder is there without any too: the newest one of a take says
    which of its releases is the newest (REQ-RET-09). What mph makes for each release has no
    place of its own, and neither has a stem that was never rendered, so they aren't named."""
    room.mkdir(parents=True, exist_ok=True)
    taken: dict[Path, Path] = {}  # each name there, and the file that it is for

    def stays(row: Row, path: Path, folder: Path, keep: Callable[[Path, Path], object]) -> Path:
        if not any(path.is_relative_to(data_dir / own) for own in DELETABLE):
            return path  # mph never deletes it
        names = bundle.names(folder / PurePosixPath(row.name).name)  # a cached one is a number
        name = next(name for name in names if taken.setdefault(name, path) == path)
        name.parent.mkdir(parents=True, exist_ok=True)
        name.unlink(missing_ok=True)
        keep(path, name)
        return name

    def place(row: Row) -> Path | None:
        if row.path is None or not row.private or (row.group == STEMS and not listed.has_stems):
            return row.path
        if row.group in (RECORDINGS, STEMS):
            return stays(row, row.path, room / row.group.lower(), _linked)
        # A song is a document that its user may go on changing where it is.
        return stays(row, row.path, room, shutil.copyfile)

    found = [
        _said(row, place(row))
        for row in listed.excluded
        if row.path is not None or row.group == RECORDINGS
    ]
    room.touch()
    return found


def _said(row: Row, path: Path | None) -> Excluded:
    return Excluded(
        row.name,
        row.group,
        row.title,
        row.says,
        row.whose,
        row.licence,
        row.link,
        str(path or ""),
        _seconds(path) if path is not None and path.suffix.lower() in AUDIO_SUFFIXES else None,
    )


def _seconds(path: Path) -> float:
    try:
        rate, frames = audio.info(path)
    except (OSError, RuntimeError):  # a kind of file that only players read
        return m3u.UNKNOWN
    return frames / rate


def _linked(path: Path, name: Path) -> None:
    """A hard link: a second name for the same bytes, which takes no room of its own. On a
    disk that has none, a copy."""
    try:
        os.link(path, name)
    except OSError:
        shutil.copyfile(path, name)


def in_words(found: Iterable[Excluded]) -> str:
    """ "24 recordings, 24 stems and 1 song"."""
    kinds = Counter(_kind(one) for one in found)
    *most, last = [
        f"{kinds[kind]} {kind}{'s' if kinds[kind] > 1 else ''}"
        for kind in ("recording", "stem", "song", "other thing")
        if kinds[kind]
    ] or [""]
    return " and ".join(filter(None, (", ".join(most), last)))


def _kind(one: Excluded) -> str:
    if one.group in (RECORDINGS, STEMS):
        return one.group.lower().removesuffix("s")
    return "song" if one.name.endswith(xrns.SUFFIX) else "other thing"


def playlist(
    found: Iterable[Excluded], title: str, *, artist: str = "", picture: Path | None = None
) -> str:
    """The audio among them, for a player."""
    return m3u.written(
        Playlist(
            f"{title}, excluded",
            [_track(one) for one in found if one.plays],
            album=title,
            artist=artist,
            picture=picture,
            first=(
                f"What isn't in the bundle of {title}, and where it is on this computer.",
                "This list is for you alone.",
            ),
        )
    )


def _track(one: Excluded) -> Track:
    notes: Sequence[str] = (
        one.says,
        f"licence: {one.licence}" if one.licence else "",
        f"page: {one.link}" if one.link else "",
    )
    return Track(
        Path(one.where),
        one.title,
        one.whose.partition(" ")[2],
        m3u.UNKNOWN if one.seconds is None else one.seconds,
        one.group,
        tuple(note for note in notes if note),
    )
