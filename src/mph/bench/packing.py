"""What a finished track is saved with, and how (spec/components/release.md: REQ-REL-01,
REQ-REL-02, REQ-REL-06 and REQ-REL-10).

Beside the finished file go the text for its Bandcamp page and its cover at full size,
then all that made it: the take's bundle (``mph.bench.bundle``), or for a version that the
user finished by hand its song or code and the take it started from.
"""

from __future__ import annotations

import itertools
import shutil
import sqlite3
from collections.abc import Callable, Iterator, Mapping
from contextlib import closing, contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from mph import aiff, jpeg, release
from mph.bench import bandcamp, bundle, covers, credits, releases
from mph.bench.bundle import Finished
from mph.bench.storedzip import Member as Entry
from mph.catalogue import db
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


# --- with all that made it ------------------------------------------------------------------


def with_its_take(cfg: Config, runner: Runner, packed: Packed, *, stems: bool) -> bundle.Bundle:
    """The finished file in the bundle of the take that it is."""
    return _bundle(cfg, runner, packed, packed.finished(), () if stems else (bundle.STEMS,))


def by_hand(cfg: Config, runner: Runner, packed: Packed, song: Path | None) -> bundle.Bundle:
    """The version that the user finished, with the song or code it came from, and the take
    it was started from without the audio that mph rendered (REQ-REL-10)."""
    more = [(Entry(song.name, song), "what it was rendered from")] if song else []
    rendered = (str(packed.report["files"]["delivery"]), *bundle.RENDERED)
    return bundle.by_hand(_bundle(cfg, runner, packed, None, rendered), packed.finished(*more))


def _bundle(
    cfg: Config, runner: Runner, packed: Packed, finished: Finished | None, without: tuple[str, ...]
) -> bundle.Bundle:
    with catalogue(cfg) as conn:
        return bundle.make(
            packed.report, packed.folder, runner=runner, conn=conn, data_dir=cfg.data_dir,
            finished=finished, without=without,
        )  # fmt: skip


# --- saving --------------------------------------------------------------------------------


def as_zip(whole: bundle.Bundle, title: str, into: Path, say: Callable[[str], None]) -> Path:
    """One compressed file named for the track, beside whatever has its name."""
    size = sum(entry.size for entry in whole.entries)
    say(f"packing {len(whole.entries)} files, {size / 1e6:.0f} MB, into one zip")
    target = next(p for p in _names(into / f"{title}.zip") if not p.exists())
    return bundle.write_zip_file(bundle.Bundle(title, whole.entries, whole.made), target)


def as_folder(whole: bundle.Bundle, packed: Packed, into: Path) -> Path:
    """The same files as a folder. One that this very take is in already is brought up to
    date: the new file goes in the old one's place, whatever title that had."""
    target = bundle.place_for(into / whole.name, packed.folder)
    if not target.exists():
        return bundle.write_folder(whole, target) / packed.file.name
    for old in target.glob(f"*{packed.file.suffix}"):
        if same_sound(old, packed.file):
            old.unlink()
    (target / COVER).unlink(missing_ok=True)
    new = (packed.file.name, bundle.README, bandcamp.FILE, COVER)
    for entry in whole.entries:
        if entry.name in new or not (target / entry.name).is_file():
            bundle.write_entry(entry, target)
    return target / packed.file.name


def alone(packed: Packed, into: Path) -> Path:
    """Just the file, over an earlier delivery of the same sound but over nothing else."""
    names = _names(into / packed.file.name)
    target = next(p for p in names if not p.exists() or same_sound(p, packed.file))
    with bundle.whole_or_not(target) as partial:
        shutil.copyfile(packed.file, partial)
    return target


def _names(target: Path) -> Iterator[Path]:
    """The name itself, then "name 2" and so on, for beside what has it already."""
    yield target
    for number in itertools.count(2):
        yield target.with_name(f"{target.stem} {number}{target.suffix}")


def same_sound(file: Path, other: Path) -> bool:
    try:
        return aiff.sound_hash(file) == aiff.sound_hash(other)
    except aiff.AiffError:  # a WAV, or a file that mph didn't write
        return file.read_bytes() == other.read_bytes()
