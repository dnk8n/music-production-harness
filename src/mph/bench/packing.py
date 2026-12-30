"""What a finished track is saved with, and how (spec/components/release.md: REQ-REL-01,
REQ-REL-02, REQ-REL-06 and REQ-REL-10 to REQ-REL-12).

Beside the finished file go the text for its Bandcamp page and its cover at full size,
then what made it: as much of the take's bundle (``mph.bench.bundle``) as may be passed on
(``mph.bench.sharing``), or for a version that the user finished by hand its song or code
and the take it started from. What can't be passed on stays where it is, and a playlist
beside the release says where (``mph.bench.private``).
"""

from __future__ import annotations

import shutil
import sqlite3
from collections.abc import Callable, Collection, Iterator, Mapping
from contextlib import closing, contextmanager
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from mph import aiff, jpeg, release
from mph.bench import bandcamp, bundle, covers, credits, played, private, releases, sharing
from mph.bench.bundle import Bundle, Finished
from mph.bench.private import Stays
from mph.bench.storedzip import Member as Entry
from mph.catalogue import db, shares
from mph.config import Config
from mph.proc import Runner
from mph.release import Said

COVER = "Cover.jpg"


@dataclass(frozen=True, slots=True)
class Page:
    """What goes with a track to Bandcamp, and what its user should know first."""

    text: str
    cover: bytes = b""
    notes: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Packed:
    """A finished track, ready to be saved."""

    file: Path  # tagged, and under the name it goes by
    found: Mapping[str, Said]  # what it says about itself
    page: Page
    report: Mapping[str, Any]  # of the take it is, or that it was started from,
    folder: Path  # and where that was rendered

    @property
    def title(self) -> str:
        return self.file.stem

    def finished(self, *more: tuple[Entry, str]) -> Finished:
        """The file for its bundle, with what goes beside it and ``more``."""
        artist = self.found.get("artist")
        by = f" by {artist.value}" if artist and artist.value else ""
        says = f"{release.title(self.found)}{by}, tagged for a DJ's player"
        return Finished(self.file.name, self.file, says, (*_beside(self), *more))


@dataclass(frozen=True, slots=True)
class Packing:
    """What goes out with it, and what stays on this computer."""

    whole: Bundle
    stays: Stays


@dataclass(frozen=True, slots=True)
class Saved:
    """Where a release is, and the playlist of what it left on this computer."""

    path: Path
    stays: Stays = field(default_factory=Stays)
    playlist: Path | None = None


@contextmanager
def catalogue(cfg: Config) -> Iterator[sqlite3.Connection | None]:
    path = cfg.data_dir / db.FILENAME
    if not path.is_file():
        yield None
        return
    with closing(db.connect(path)) as conn:
        yield conn


def page(
    cfg: Config, runner: Runner, report: Mapping[str, Any], found: Mapping[str, Said], length: float
) -> Page:
    """The text for its Bandcamp page, the user's own if they changed it, its cover at
    full size, and what would keep either from being released."""
    typed = releases.load(cfg.data_dir, str(report["id"]))
    text, unsaid = words(cfg, runner, report, found, length)
    cover, notes = b"", [*unsaid]
    if (image := found.get(release.ARTWORK)) and image.value:
        cover = jpeg.large(runner, Path(image.value))
        notes += too_small(cover)
    return Page(typed.text or text, cover, tuple(notes))


def words(
    cfg: Config, runner: Runner, report: Mapping[str, Any], found: Mapping[str, Said], length: float
) -> tuple[str, list[str]]:
    """The text for its page as mph writes it, and the sounds in it that may not be
    released. ``length`` is 0 before the take is rendered."""
    typed = releases.load(cfg.data_dir, str(report["id"]))
    with catalogue(cfg) as conn:
        what = bandcamp.made(report, conn, runner)
    text = bandcamp.text(found, length, what, covers.drawn_by(typed))
    return text, credits.unreleasable(what.recordings)


def too_small(cover: bytes) -> list[str]:
    """What Bandcamp would say of a cover's size, if anything."""
    frame, least = jpeg.frame_of(cover), jpeg.SMALLEST
    if frame is None or min(frame.width, frame.height) >= least:
        return []
    size = f"{frame.width} x {frame.height} pixels"
    return [f"its cover is {size}, and Bandcamp takes {least} x {least} or more"]


def _beside(packed: Packed) -> list[tuple[Entry, str]]:
    """The files that go with the finished one, and what the README says each is."""
    says = ["the text for its Bandcamp page, to paste into its description there"]
    if tags := bandcamp.tags(packed.found):
        says.append(f"its tags: {tags}")
    if (who := packed.found.get(release.CREDITS)) and who.value:
        says.append(f"its credits: {' '.join(who.value.split())}")
    found = [(Entry(bandcamp.FILE, data=packed.page.text.encode()), "; ".join(says))]
    if packed.page.cover:
        found.append((Entry(COVER, data=packed.page.cover), "its cover"))
    return found


# --- with what made it, and without what may not be passed on --------------------------------


def with_its_take(cfg: Config, runner: Runner, packed: Packed, *, stems: bool) -> Packing:
    """The finished file with as much of its take as may be passed on."""
    return _packing(cfg, runner, packed, packed.finished(), () if stems else (bundle.STEMS,))


def by_hand(cfg: Config, runner: Runner, packed: Packed, song: Path | None) -> Packing:
    """The version that the user finished, with the song or code it came from, and the take
    it was started from without the audio that mph rendered (REQ-REL-10)."""
    rendered = (bundle.STEMS, bundle.SOUNDS, bundle.MASTER, str(packed.report["files"]["delivery"]))
    made = _packing(cfg, runner, packed, None, rendered)
    more, stays = [], made.stays
    if song is not None and sharing.of_ones_own(song):
        own = sharing.passed_on(Entry(song.name, song))
        more.append((own, "what it was rendered from"))
    elif song is not None:
        stays = replace(stays, others=((song, private.says(song)), *stays.others))
    return Packing(bundle.by_hand(made.whole, packed.finished(*more)), stays)


def _packing(
    cfg: Config, runner: Runner, packed: Packed, finished: Finished | None, without: Collection[str]
) -> Packing:
    report = packed.report
    with catalogue(cfg) as conn:
        kinds = sharing.kinds(report, shares.standing(conn))
        files = played.files(report, conn, cfg.data_dir)
        whole = bundle.make(
            report, packed.folder, runner=runner, conn=conn, data_dir=cfg.data_dir,
            finished=finished, share=sharing.share(kinds, files, conn, without),
        )  # fmt: skip
        stays = private.stays(whole, report, files, kinds, conn)
    return Packing(whole, stays)


# --- saving --------------------------------------------------------------------------------


def as_zip(
    cfg: Config, made: Packing, packed: Packed, into: Path, say: Callable[[str], None]
) -> Saved:
    """One compressed file named for the track, beside whatever has its name."""
    entries, title = made.whole.entries, packed.title
    target = next(
        zipped
        for zipped in bundle.names(into / f"{title}.zip")
        if not zipped.exists() and not _playlist_of(zipped.with_suffix("")).exists()
    )
    with _listed(cfg, made, packed, _playlist_of(target.with_suffix(""))) as saved:
        size = sum(entry.size for entry in entries)
        say(f"packing {len(entries)} files, {size / 1e6:.0f} MB, into one zip")
        bundle.write_zip_file(Bundle(title, entries, made.whole.made), target)
    return replace(saved, path=target)


def as_folder(cfg: Config, made: Packing, packed: Packed, into: Path) -> Saved:
    """The same files as a folder. One that this very take is in already is brought up to
    date: the new file goes in the old one's place, whatever title that had."""
    private_names = [entry.name for entry in made.whole.stays]
    target = bundle.place_for(into / made.whole.name, packed.folder, private_names)
    with _listed(cfg, made, packed, _playlist_of(target)) as saved:
        if target.exists():
            _bring_up_to_date(target, made.whole, packed.file)
        else:
            bundle.write_folder(made.whole, target)
    return replace(saved, path=target / packed.file.name)


def _bring_up_to_date(target: Path, whole: Bundle, finished: Path) -> None:
    for old in target.glob(f"*{finished.suffix}"):
        if same_sound(old, finished):
            old.unlink()
    (target / COVER).unlink(missing_ok=True)
    new = (finished.name, bundle.README, bandcamp.FILE, COVER)
    for entry in whole.entries:
        if entry.name in new or not (target / entry.name).is_file():
            bundle.write_entry(entry, target)


def alone(packed: Packed, into: Path) -> Saved:
    """Just the file, over an earlier delivery of the same sound but over nothing else."""
    names = bundle.names(into / packed.file.name)
    target = next(p for p in names if not p.exists() or same_sound(p, packed.file))
    with bundle.whole_or_not(target) as partial:
        shutil.copyfile(packed.file, partial)
    return Saved(target)


def _playlist_of(named: Path) -> Path:
    """Where the playlist of a release goes: beside it, and under its name."""
    return named.with_name(f"{named.name}{private.SUFFIX}")


@contextmanager
def _listed(cfg: Config, made: Packing, packed: Packed, playlist: Path) -> Iterator[Saved]:
    """While a release is saved: what stays on this computer is kept there, and its playlist
    is there as soon as the release is, when anything stays (REQ-REL-12)."""
    stays = private.kept(made.stays, cfg.data_dir, releases.room(cfg.data_dir, packed.report))
    if not stays:
        yield Saved(playlist)
        return
    artist, image = packed.found.get("artist"), packed.found.get(release.ARTWORK)
    text = private.playlist(
        stays,
        packed.title,
        artist=artist.value if artist else "",
        picture=Path(image.value) if image and image.value else None,
    )
    with bundle.whole_or_not(playlist) as partial:
        partial.write_text(text, "utf-8")
        yield Saved(playlist, stays, playlist)


def same_sound(file: Path, other: Path) -> bool:
    try:
        return aiff.sound_hash(file) == aiff.sound_hash(other)
    except aiff.AiffError:  # a WAV, or a file that mph didn't write
        return file.read_bytes() == other.read_bytes()
