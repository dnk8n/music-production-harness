"""A finished track, delivered (spec/components/mastering.md, REQ-MST-12 and REQ-MST-13;
spec/components/release.md, REQ-REL-01 and REQ-REL-10 to REQ-REL-12).

What ``mph deliver`` is asked for, and what it does once there is a finished sound: it
puts the tag in, reads the file back, saves it with what goes with it, and keeps what came
of it for Booth's page. Making that sound first is ``mph.bench.handover``'s.
"""

from __future__ import annotations

import json
import shutil
import zipfile
from collections.abc import Mapping
from dataclasses import asdict, dataclass, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from mph import aiff, id3, jpeg, release
from mph.bench import bandcamp, covers, feedback, own, packing, releases
from mph.bench.packing import Packed, Saved
from mph.bench.score import Score
from mph.config import Config
from mph.proc import Runner
from mph.release import Said

DOCUMENTS = Path("~/Documents")
UNSAFE = 3  # the exit code for a file that was saved, though a club player would refuse it
RECORD = "delivered.json"  # what came of it, for Booth's page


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
    stems: bool = False  # each voice alone, for those that may be passed on (REQ-REL-11)
    own: Path | None = None  # the version the user finished (REQ-REL-10),
    project_file: Path | None = None  # and the song or code it came from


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
    stays: str = ""  # what isn't in it and stays on this computer, "24 recordings"
    playlist: str = ""  # and where the playlist of that is


def words(asked: Asked) -> tuple[str, ...]:
    """The words after ``mph`` that ask for the same."""
    flags = {"--zip": asked.zipped, "--audio-only": asked.audio_only, "--stems": asked.stems}
    files = {"--own": asked.own, "--project-file": asked.project_file}
    return (
        *("deliver", asked.benchmark_id, f"--variant={asked.variant}", f"--to={asked.to}"),
        *(flag for flag, on in flags.items() if on),
        *(f"{name}={file}" for name, file in files.items() if file),
    )


def hand_over(
    cfg: Config, runner: Runner, asked: Asked, take: Take, *, work: Path, say: covers.Say
) -> tuple[Delivered, Mapping[str, Said]]:
    """Saves a finished take with what goes with it, and keeps what came of it. Returns
    that, and what the file says about itself."""
    undrawn = covers.brought_up_to_date(cfg, runner, take.score, say)
    packed, unsafe = _packed(cfg, runner, take, work)
    done = _delivered(take, packed, _save(cfg, runner, packed, asked, say), unsafe)
    done = replace(done, notes=[*filter(None, (undrawn,)), *done.notes])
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
            made = packing.by_hand(cfg, runner, packed, asked.project_file)
        else:
            made = packing.with_its_take(cfg, runner, packed, stems=asked.stems)
        if asked.zipped:
            return packing.as_zip(cfg, made, packed, into, say)
        return packing.as_folder(cfg, made, packed, into)
    except OSError as exc:  # no room, not allowed, or a drive that was taken out
        raise NotDeliveredError(f"couldn't save it in {asked.to}: {exc.strerror or exc}") from exc
    except zipfile.BadZipFile as exc:
        broken = "its Renoise song can't be read, so mph can't take out of it where things are here"
        raise NotDeliveredError(broken) from exc


def _delivered(take: Take, packed: Packed, saved: Saved, unsafe: list[str]) -> Delivered:
    who = packed.found.get(release.CREDITS)
    return Delivered(
        path=str(saved.path),
        title=packed.title,
        text=packed.page.text.strip(),
        tags=bandcamp.tags(packed.found),
        credits=who.value if who else "",
        sound=f"{sound(packed.file)}, {_made_of(take)}",
        notes=[*packed.page.notes, *(take.mine.warnings if take.mine else ())],
        tagged=packed.file.suffix == ".aiff",
        unsafe=unsafe,
        missing=release.missing(packed.found),
        at=datetime.now(UTC).isoformat(timespec="seconds"),
        stays=saved.stays.said,
        playlist=str(saved.playlist or ""),
    )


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
    return Delivered(**json.loads(path.read_text("utf-8"))) if path.is_file() else None


def sound(file: Path) -> str:
    size = f"{file.stat().st_size / 1e6:.0f} MB"
    if file.suffix != ".aiff":
        return f"{file.suffix[1:].upper()}, {bandcamp.length(_seconds(file))}, {size}"
    found = aiff.sound(file)
    length = bandcamp.length(found.seconds)
    return f"{found.rate / 1000:g} kHz, {found.bits}-bit AIFF, {length}, {size}"
