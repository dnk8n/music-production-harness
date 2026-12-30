"""What a finished track is saved with, and how (spec/components/release.md: REQ-REL-01,
REQ-REL-02, REQ-REL-06 and REQ-REL-10 to REQ-REL-13).

Beside the finished file go the text for its Bandcamp page and its cover at full size,
then what made it: what its list says of the take's bundle (``mph.bench.bundle``,
``mph.bench.contents``), or for a version that the user finished by hand its song or code and
the take it started from. What the list excludes stays where it is, and ``mph.bench.excluded``
says where. Something private goes in only on the user's word, which is kept.
"""

from __future__ import annotations

import shutil
import sqlite3
from collections.abc import Callable, Collection, Iterator, Mapping, Sequence
from contextlib import closing, contextmanager
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from mph import aiff, jpeg, release, retention
from mph.bench import (
    bandcamp,
    bundle,
    contents,
    covers,
    credits,
    excluded,
    feedback,
    releases,
    sharing,
)
from mph.bench.bundle import Bundle, Finished, Gathered
from mph.bench.contents import COVER, Choice, Listed, Row
from mph.bench.excluded import Excluded
from mph.bench.storedzip import Member as Entry
from mph.catalogue import db, shares
from mph.catalogue.shares import Thing
from mph.config import Config
from mph.proc import Runner
from mph.release import Said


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

    def finished(self, going: Collection[str], *more: tuple[Entry, str]) -> Finished:
        """The file for its bundle, with what is ``going`` beside it, by its name, and
        ``more``."""
        artist = self.found.get("artist")
        by = f" by {artist.value}" if artist and artist.value else ""
        says = f"{release.title(self.found)}{by}, tagged for a DJ's player"
        beside = [(entry, what) for entry, what in _beside(self) if entry.name in going]
        return Finished(self.file.name, self.file, says, (*beside, *more))


@dataclass(frozen=True, slots=True)
class Packing:
    """What goes out with a finished track, and the list that says so."""

    whole: Bundle
    listed: Listed


@dataclass(frozen=True, slots=True)
class Saved:
    """Where a release is, what it excluded, and what went in on its user's word."""

    path: Path  # of the zip, or of the finished file
    whole: Path  # the zip, the folder, or that file alone
    excluded: Sequence[Excluded] = ()
    allowed: Sequence[Row] = ()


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


# --- its list, and what made it ------------------------------------------------------------


def will_be(cfg: Config, found: Mapping[str, Said], *, by_hand: bool) -> str:
    """The name of the finished file, before there is one."""
    return f"{releases.file_name(found)}.{'aiff' if by_hand else cfg.audio.delivery_format}"


def of_the_track(file: str, found: Mapping[str, Said]) -> list[Row]:
    """The rows of the finished ``file``, by its name, and of what goes beside it."""
    image = found.get(release.ARTWORK)
    cover = [contents.the_cover(Path(image.value))] if image and image.value else []
    return [*contents.of_the_track(file), *cover]


def of_the_take(cfg: Config, runner: Runner, report: Mapping[str, Any]) -> list[Row]:
    """The rows of what goes with it, as its newest render's ``report`` has them."""
    if not report:
        return contents.before_a_render()
    found = _gathered(cfg, runner, report, rendered_in(cfg, report), read=False)
    return _rows(cfg, report, found)


def rendered_in(cfg: Config, report: Mapping[str, Any]) -> Path:
    return cfg.data_dir / retention.RENDERS / str(report["id"]) / str(report["score_hash"])


def _rows(cfg: Config, report: Mapping[str, Any], found: Gathered) -> list[Row]:
    """What a take's release can hold beside the finished file, ``found`` in its bundle."""
    with catalogue(cfg) as conn:
        return contents.of_a_take(report, found, shares.standing(conn), conn)


def _gathered(
    cfg: Config, runner: Runner, report: Mapping[str, Any], folder: Path, *, read: bool = True
) -> Gathered:
    with catalogue(cfg) as conn:
        return bundle.gathered(
            report, folder, runner=runner, conn=conn, data_dir=cfg.data_dir, read=read
        )


def with_its_take(cfg: Config, runner: Runner, packed: Packed, choice: Choice) -> Packing:
    """The finished file with what its list takes of the take."""
    found = _gathered(cfg, runner, packed.report, packed.folder)
    listed = Listed(
        [*of_the_track(packed.file.name, packed.found), *_rows(cfg, packed.report, found)], choice
    )
    finished = packed.finished([row.name for row in listed.going])
    return Packing(_released(cfg, packed, found, listed, finished), listed)


def by_hand(
    cfg: Config, runner: Runner, packed: Packed, song: Path | None, choice: Choice
) -> Packing:
    """The version that the user finished, with the song or code it came from, and the take
    it was started from without the audio that mph rendered (REQ-REL-10)."""
    found = _gathered(cfg, runner, packed.report, packed.folder)
    own = contents.by_hand(song, _rows(cfg, packed.report, found), packed.folder)
    listed = Listed([*of_the_track(packed.file.name, packed.found), *own], choice)
    going = [row.name for row in listed.going]
    more = []
    if song is not None and song.name in going:
        more = [(sharing.passed_on(Entry(song.name, song)), "what it was rendered from")]
    whole = _released(cfg, packed, found, listed, None)
    take = any(row.files for row in listed.going)
    return Packing(bundle.by_hand(whole, packed.finished(going, *more), take=take), listed)


def _released(
    cfg: Config, packed: Packed, found: Gathered, listed: Listed, finished: Finished | None
) -> Bundle:
    with catalogue(cfg) as conn:
        share = listed.share(found.files, conn)
    return bundle.released(packed.report, found, share, finished)


# --- saving --------------------------------------------------------------------------------


def as_zip(
    cfg: Config, made: Packing, packed: Packed, into: Path, say: Callable[[str], None]
) -> Saved:
    """One compressed file named for the track, beside whatever has its name."""
    entries, title = made.whole.entries, packed.title
    target = next(name for name in bundle.names(into / f"{title}.zip") if not name.exists())
    with _on_record(cfg, made, packed, target) as saved:
        size = sum(entry.size for entry in entries)
        say(f"packing {len(entries)} files, {size / 1e6:.0f} MB, into one zip")
        bundle.write_zip_file(Bundle(title, entries, made.whole.made), target)
    return saved


def as_folder(cfg: Config, made: Packing, packed: Packed, into: Path) -> Saved:
    """The same files as a folder. One that this very take is in already is brought up to
    date, unless it has anything that is excluded now: the new file goes in the old one's
    place, whatever title that had."""
    without = [name for row in made.listed.excluded for name in row.files]
    target = bundle.place_for(into / made.whole.name, packed.folder, without)
    with _on_record(cfg, made, packed, target) as saved:
        if target.exists():
            _bring_up_to_date(target, made.whole, packed.file)
        else:
            bundle.write_folder(made.whole, target)
    return replace(saved, path=target / packed.file.name)


def _bring_up_to_date(target: Path, whole: Bundle, finished: Path) -> None:
    for old in target.glob(f"*{finished.suffix}"):
        if same_sound(old, finished):
            old.unlink()
    new = (finished.name, bundle.README, bandcamp.FILE, COVER)
    for name in new:
        (target / name).unlink(missing_ok=True)
    for entry in whole.entries:
        if entry.name in new or not (target / entry.name).is_file():
            bundle.write_entry(entry, target)


def alone(packed: Packed, into: Path) -> Saved:
    """Just the file, over an earlier delivery of the same sound but over nothing else."""
    names = bundle.names(into / packed.file.name)
    target = next(p for p in names if not p.exists() or same_sound(p, packed.file))
    with bundle.whole_or_not(target) as partial:
        shutil.copyfile(packed.file, partial)
    return Saved(target, target)


@contextmanager
def _on_record(cfg: Config, made: Packing, packed: Packed, target: Path) -> Iterator[Saved]:
    """While a release is saved: what it excludes is kept where its list says (REQ-REL-12), and
    what goes in on its user's word is on record before it does, and with where it went once it
    has (REQ-REL-13)."""
    allowed, report = made.listed.private, packed.report
    listed = excluded.kept(made.listed, cfg.data_dir, releases.room(cfg.data_dir, report))
    saved = Saved(target, target, listed, allowed)
    if not allowed:
        yield saved
        return
    things = [Thing(r.name, f"{r.title}: {r.says}", _hashes(r)) for r in allowed]
    with closing(db.connect(cfg.data_dir / db.FILENAME)) as conn:
        given = shares.give(
            conn, str(report["id"]), feedback.variant_of_report(dict(report)), things
        )
        yield saved
        shares.saved(conn, given, str(target))


def _hashes(row: Row) -> tuple[str, ...]:
    return tuple(one.digest for one in row.inside if one.digest)


def same_sound(file: Path, other: Path) -> bool:
    try:
        return aiff.sound_hash(file) == aiff.sound_hash(other)
    except aiff.AiffError:  # a WAV, or a file that mph didn't write
        return file.read_bytes() == other.read_bytes()
