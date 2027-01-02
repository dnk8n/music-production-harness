"""A finished track, delivered (spec/components/mastering.md, REQ-MST-12 and REQ-MST-13;
spec/components/release.md, REQ-REL-01 and REQ-REL-10 to REQ-REL-13).

What ``mph deliver`` is asked for, and what it does once there is a finished sound: it
puts the tag in, reads the file back, saves it with what its list says goes with it, and
keeps what came of it for Booth's page. Making that sound first is ``mph.bench.handover``'s.
"""

from __future__ import annotations

import argparse
import json
import shutil
import zipfile
from collections.abc import Mapping
from dataclasses import asdict, dataclass, field, fields, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from mph import aiff, id3, jpeg, release
from mph.bench import (
    bandcamp,
    bundle,
    contents,
    covers,
    excluded,
    feedback,
    own,
    packing,
    releases,
)
from mph.bench.contents import Choice, Listed
from mph.bench.excluded import Excluded
from mph.bench.packing import Packed, Saved
from mph.bench.score import Score
from mph.config import Config
from mph.proc import Runner
from mph.release import Said

DOCUMENTS = Path("~/Documents")
UNSAFE = 3  # the exit code for a file that was saved, though a club player would refuse it
RECORD = "delivered.json"  # what came of it, for Booth's page
CHANGED = (
    "what is private in it isn't what you said that you may pass on: it was rendered again "
    "since. Look at its list, and say so again"
)


class NotDeliveredError(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class Asked:
    """What ``mph deliver`` was asked for."""

    benchmark_id: str
    variant: str = ""  # the first take, unless it is named
    to: Path = DOCUMENTS
    audio_only: bool = False
    zipped: bool = False
    choice: Choice = field(default_factory=Choice)  # what of its list goes in (REQ-REL-11),
    agreed: str = ""  # and the private things that the user may pass on (REQ-REL-13)
    playlist: bool = False  # of the audio that doesn't
    own: Path | None = None  # the version the user finished (REQ-REL-10),
    project_file: Path | None = None  # and the song or code it came from

    @property
    def stems(self) -> bool:
        """Whether any voice alone is asked for, so that they have to be there."""
        return self.choice.stems or any(
            name.startswith(contents.ALL_STEMS) for name in self.choice.put_in
        )


@dataclass(frozen=True, slots=True)
class Take:
    """What is handed over: a take's render with every check passed, or the user's own
    version of one."""

    score: Score
    report: dict[str, Any]
    folder: Path  # its render folder
    file: Path  # the finished sound: what the render delivered, or the user's own
    mine: own.Version | None = None


@dataclass(frozen=True, slots=True)
class Delivered:
    """What came of it."""

    path: str
    title: str
    text: str  # for its Bandcamp page, with its tags and credits
    tags: str
    credits: str
    sound: str  # how it is stored, how long and how big it is, and what was done to it
    notes: list[str]  # what the user should know before releasing it
    tagged: bool  # only an AIFF is, and only then is it checked for a club player,
    unsafe: list[str]  # and what one would refuse
    missing: list[str]  # what nobody has said
    at: str
    excluded: list[Excluded] = field(default_factory=list)  # what it could hold and doesn't
    allowed: list[str] = field(default_factory=list)  # what it holds on the user's word
    artist: str = ""
    cover: str = ""  # where its picture is
    playlist: str = ""  # of what was excluded, when one was asked for


def asked_for(args: argparse.Namespace) -> Asked:
    # A take that was never rendered has one row for all of its stems (REQ-REL-11).
    put_in = tuple(name for name in args.include if name != contents.ALL_STEMS)
    return Asked(
        args.id,
        args.variant,
        args.to,
        audio_only=args.audio_only,
        zipped=args.zip,
        choice=Choice(
            args.stems or contents.ALL_STEMS in args.include, put_in, tuple(args.exclude)
        ),
        agreed=args.agree,
        playlist=args.playlist,
        own=args.own and args.own.expanduser(),
        project_file=args.project_file and args.project_file.expanduser(),
    )


def words(asked: Asked) -> tuple[str, ...]:
    """The words after ``mph`` that ask for the same."""
    choice = asked.choice
    flags = {
        "--zip": asked.zipped,
        "--audio-only": asked.audio_only,
        "--stems": choice.stems,
        "--playlist": asked.playlist,
    }
    values = {"--own": asked.own, "--project-file": asked.project_file, "--agree": asked.agreed}
    return (
        *("deliver", asked.benchmark_id, f"--variant={asked.variant}", f"--to={asked.to}"),
        *(flag for flag, on in flags.items() if on),
        *(f"{name}={value}" for name, value in values.items() if value),
        *(f"--include={name}" for name in choice.put_in),
        *(f"--exclude={name}" for name in choice.left_out),
    )


def hand_over(
    cfg: Config, runner: Runner, asked: Asked, take: Take, *, work: Path, say: covers.Say
) -> tuple[Delivered, Mapping[str, Said]]:
    """Saves a finished take with what goes with it, and keeps what came of it. Returns
    that, and what the file says about itself."""
    undrawn = covers.brought_up_to_date(cfg, runner, take.score, say)
    packed, unsafe = _packed(cfg, runner, take, work)
    saved = _save(cfg, runner, packed, asked, say)
    done = _delivered(take, packed, saved, unsafe)
    done = replace(done, notes=[*filter(None, (undrawn,)), *done.notes])
    if asked.playlist:
        done = _with_playlist(done, saved.whole)
    _keep(cfg, take.score.id, done)
    return done, packed.found


# --- the file, and what it says about itself --------------------------------------------------


def _packed(cfg: Config, runner: Runner, take: Take, work: Path) -> tuple[Packed, list[str]]:
    """The finished file, tagged and read back, with what goes to its page; and what a club
    player would refuse in it."""
    variant = feedback.variant_of_report(take.report)
    found = releases.said(cfg, take.score, variant, take.report, by_hand=take.mine is not None)
    image = found.get(release.ARTWORK)
    artwork = jpeg.cover(runner, Path(image.value)) if image and image.value else b""
    tag = id3.Tag(release.texts(found), artwork)
    made = _tagged(take.file, tag, work / f"{releases.file_name(found)}{take.file.suffix}")
    unsafe = _checked(take.file, tag, made)
    page = packing.page(cfg, runner, take.report, found, _seconds(made))
    return Packed(made, found, page, take.report, take.folder), unsafe


def _tagged(file: Path, tag: id3.Tag, out: Path) -> Path:
    """The finished file: the render's, or the user's own, with its tag. Only an AIFF holds
    one that a club player reads, so a WAV goes out as it is."""
    if file.suffix != ".aiff":
        return Path(shutil.copyfile(file, out))
    return aiff.tagged(file, out, id3.write(tag))


def _checked(file: Path, tag: id3.Tag, made: Path) -> list[str]:
    """Reads the finished file back: its sound must be what it was made from and its tag the
    one asked for. Returns what a club player would refuse (REQ-MST-13)."""
    if not packing.same_sound(made, file):
        raise NotDeliveredError("the sound in the finished file isn't what it was made from")
    if made.suffix != ".aiff":
        return []
    if aiff.tag_of(made) != tag:
        raise NotDeliveredError("the tag in the finished file isn't what was written")
    return aiff.unsafe(made)


def _seconds(file: Path) -> float:
    from mph.bench import audio  # noqa: PLC0415 - heavy audio imports, on demand

    rate, frames = audio.info(file)
    return frames / rate


def _save(cfg: Config, runner: Runner, packed: Packed, asked: Asked, say: covers.Say) -> Saved:
    """Saves the finished file with what goes with it, or alone, and returns where it is."""
    into = asked.to.expanduser()
    try:
        into.mkdir(parents=True, exist_ok=True)
        if asked.audio_only:
            return packing.alone(packed, into)
        if asked.own is not None:
            made = packing.by_hand(cfg, runner, packed, asked.project_file, asked.choice)
        else:
            made = packing.with_its_take(cfg, runner, packed, asked.choice)
        _allowed(made.listed, asked)
        if asked.zipped:
            return packing.as_zip(cfg, made, packed, into, say)
        return packing.as_folder(cfg, made, packed, into)
    except OSError as exc:  # no room, not allowed, or a drive that was taken out
        raise NotDeliveredError(f"couldn't save it in {asked.to}: {exc.strerror or exc}") from exc
    except zipfile.BadZipFile as exc:
        broken = "its Renoise song can't be read, so mph can't take out of it where things are here"
        raise NotDeliveredError(broken) from exc


def _allowed(listed: Listed, asked: Asked) -> None:
    """Raises unless the user said that they may pass on what is private in it, as it is now
    that it is rendered (REQ-REL-13)."""
    names = {row.name for row in listed.rows}
    if gone := [name for name in asked.choice.put_in if name not in names]:
        raise NotDeliveredError(f"it has no {gone[0]} now, so look at its list again")
    if contents.word(listed.private) != (asked.agreed if listed.private else ""):
        raise NotDeliveredError(CHANGED)


def _delivered(take: Take, packed: Packed, saved: Saved, unsafe: list[str]) -> Delivered:
    said = {name: one.value for name, one in packed.found.items()}
    return Delivered(
        path=str(saved.path),
        title=packed.title,
        text=packed.page.text.strip(),
        tags=bandcamp.tags(packed.found),
        credits=said.get(release.CREDITS, ""),
        sound=f"{sound(packed.file)}, {_made_of(take)}",
        notes=[*packed.page.notes, *(take.mine.warnings if take.mine else ())],
        tagged=packed.file.suffix == ".aiff",
        unsafe=unsafe,
        missing=release.missing(packed.found),
        at=datetime.now(UTC).isoformat(timespec="seconds"),
        excluded=list(saved.excluded),
        allowed=[row.called for row in saved.allowed],
        artist=said.get("artist", ""),
        cover=said.get(release.ARTWORK, ""),
    )


def playlist(done: Delivered) -> str:
    """The audio that a release excluded and that is still where it says, for a player, or ""
    when there is none (REQ-REL-12)."""
    there = [one for one in done.excluded if one.plays and Path(one.where).is_file()]
    picture = Path(done.cover) if done.cover else None
    return (
        excluded.playlist(there, done.title, artist=done.artist, picture=picture) if there else ""
    )


def _with_playlist(done: Delivered, whole: Path) -> Delivered:
    """The same with the playlist saved beside the release, under its name."""
    text = playlist(done)
    if not text:
        return done
    named = whole.stem if whole.is_file() else whole.name
    names = bundle.names(whole.with_name(f"{named}{excluded.SUFFIX}"))
    target = next(name for name in names if not name.exists())
    target.write_text(text, "utf-8")
    return replace(done, playlist=str(target))


def _made_of(take: Take) -> str:
    if take.mine is None:
        checked = ", checked from its master alone" if take.report.get("trial") else ""
        return f"the render's own samples{checked}"
    levels = take.mine.levels
    heard = f"{levels['integrated_lufs']:g} LUFS, true peak {levels['true_peak_dbtp']:g} dBTP"
    return f"your own version, {take.mine.did}: {heard}"


def _keep(cfg: Config, benchmark_id: str, done: Delivered) -> None:
    path = releases.folder(cfg.data_dir, benchmark_id) / RECORD
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(asdict(done), indent=1, ensure_ascii=False) + "\n", "utf-8")


def last_delivery(data_dir: Path, benchmark_id: str) -> Delivered | None:
    """What came of a track's last delivery, or None when there was none."""
    path = releases.folder(data_dir, benchmark_id) / RECORD
    if not path.is_file():
        return None
    known = {one.name for one in fields(Delivered)}  # an older mph kept other things too
    raw = {name: v for name, v in json.loads(path.read_text("utf-8")).items() if name in known}
    raw["excluded"] = [Excluded(**one) for one in raw.get("excluded", ())]
    return Delivered(**raw)


def sound(file: Path) -> str:
    size = f"{file.stat().st_size / 1e6:.0f} MB"
    if file.suffix != ".aiff":
        return f"{file.suffix[1:].upper()}, {bandcamp.length(_seconds(file))}, {size}"
    found = aiff.sound(file)
    length = bandcamp.length(found.seconds)
    return f"{found.rate / 1000:g} kHz, {found.bits}-bit AIFF, {length}, {size}"
