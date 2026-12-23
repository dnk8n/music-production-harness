"""The last step: a finished track handed over (spec/components/mastering.md, REQ-MST-02,
and spec/components/release.md, REQ-REL-01).

``mph deliver`` renders a mastered take in full and needs all of its checks to pass, or
takes the version that the user finished by hand (``mph.bench.own``). It writes what the
track says about itself into its file (``mph.release``, ``mph.id3``), makes sure that the
sound in it is still the same and that a club player can take it (``mph.aiff``), and
saves it with the text for its Bandcamp page, its cover and all that made it, as a folder
or as one zip. What came of it is kept for Booth's page (``Delivered``).
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
from collections.abc import Mapping
from dataclasses import asdict, dataclass, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from mph import aiff, id3, jpeg, release
from mph.bench import bandcamp, commands, covers, feedback, own, packing, projects, releases, score
from mph.bench.packing import Packed
from mph.bench.score import Score
from mph.config import Config
from mph.deliver import DeliveryError
from mph.proc import Runner
from mph.release import Said

DOCUMENTS = Path("~/Documents")
UNSAFE = 3  # the exit code for a file that was saved, though a club player would refuse it
RECORD = "delivered.json"  # what came of it, for Booth's page


class NotDeliveredError(RuntimeError):
    pass


FAILURES = (
    NotDeliveredError, DeliveryError, jpeg.CoverError, aiff.AiffError, releases.ReleaseError,
)  # fmt: skip


@dataclass(frozen=True, slots=True)
class Asked:
    """What ``mph deliver`` was asked for."""

    benchmark_id: str
    variant: str = ""  # the first take, unless it is named
    to: Path = DOCUMENTS
    audio_only: bool = False
    zipped: bool = False
    stems: bool = True
    own: Path | None = None  # the version the user finished (REQ-REL-10),
    project_file: Path | None = None  # and the song or code it came from


@dataclass(frozen=True, slots=True)
class Take:
    """What is handed over: a take rendered in full with every check passed, or the user's
    own version of one."""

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
    unsafe: list[str]  # what a club player would refuse
    missing: list[str]  # what nobody has said
    at: str


def dispatch(args: argparse.Namespace, cfg: Config, runner: Runner, home: Path) -> int:
    if args.check is not None:
        return cmd_check(args.check)
    return cmd_deliver(cfg, runner, asked_for(args), home)


def asked_for(args: argparse.Namespace) -> Asked:
    return Asked(
        args.id,
        args.variant,
        args.to,
        audio_only=args.audio_only,
        zipped=args.zip,
        stems=not args.no_stems,
        own=args.own and args.own.expanduser(),
        project_file=args.project_file and args.project_file.expanduser(),
    )


def words(asked: Asked) -> tuple[str, ...]:
    """The words after ``mph`` that ask for the same."""
    flags = {"--zip": asked.zipped, "--audio-only": asked.audio_only, "--no-stems": not asked.stems}
    files = {"--own": asked.own, "--project-file": asked.project_file}
    return (
        *("deliver", asked.benchmark_id, f"--variant={asked.variant}", f"--to={asked.to}"),
        *(flag for flag, on in flags.items() if on),
        *(f"{name}={file}" for name, file in files.items() if file),
    )


def cmd_deliver(cfg: Config, runner: Runner, asked: Asked, home: Path) -> int:
    try:
        if refused := refusal(cfg, asked, home):
            print(refused, file=sys.stderr)
            return 2
        with tempfile.TemporaryDirectory(prefix="mph-") as work:
            take = _finished(cfg, runner, asked, home, Path(work))
            undrawn = covers.brought_up_to_date(cfg, runner, take.score, print)
            packed, unsafe = _packed(cfg, runner, take, Path(work))
            done = _delivered(take, packed, _save(cfg, runner, packed, asked), unsafe)
            done = replace(done, notes=[*filter(None, (undrawn,)), *done.notes])
    except FAILURES as exc:
        print(f"\nnot delivered: {exc}", file=sys.stderr)
        return 1
    _keep(cfg, take.score.id, done)
    _say(done, packed.found, tagged=take.file.suffix == ".aiff")
    return UNSAFE if unsafe else 0


def refusal(cfg: Config, asked: Asked, home: Path) -> str:
    """Why this can't be delivered at all, or "": said before anything is rendered."""
    if asked.benchmark_id not in score.available():
        return f"no such benchmark: {asked.benchmark_id} (see `mph bench list`)"
    try:
        found, variant = _asked_for(asked, home)
    except score.ScoreError as exc:
        return str(exc)
    if found.excerpt is not None:
        return f"{found.id} is a block of {found.excerpt.of}: deliver the whole track"
    if not releases.mastered(found):
        return f"{found.id} isn't mastered: its [master] has no `loudness` (REQ-MST-05)"
    return _no_file(cfg, asked, releases.said(cfg, found, variant, {}))


def _no_file(cfg: Config, asked: Asked, found: Mapping[str, Said]) -> str:
    """Which of the files it needs isn't there, or can't be written, or ""."""
    if asked.project_file is not None and asked.own is None:
        return "--project-file goes with --own: it is what your own version came from"
    for file in (asked.own, asked.project_file):
        if file is not None and not file.is_file():
            return f"there's no file at {file}"
    image = found.get(release.ARTWORK)
    drawn = covers.is_drawn(releases.load(cfg.data_dir, asked.benchmark_id))
    if image and image.value and not drawn and not Path(image.value).is_file():
        return f"there's no artwork at {image.value}"
    return commands.in_a_source(cfg, asked.to)


# --- the take ------------------------------------------------------------------------------


def _asked_for(asked: Asked, home: Path) -> tuple[Score, str]:
    """The take's score and its name: the first that can render here, unless one is named."""
    from mph.bench import render  # noqa: PLC0415 - heavy audio imports, on demand

    found, variant, _ = render.take(asked.benchmark_id, asked.variant, "auto", home)
    return found, variant.name


def _finished(cfg: Config, runner: Runner, asked: Asked, home: Path, work: Path) -> Take:
    if asked.own is None:
        return _in_full(cfg, runner, asked, home)
    found, variant = _asked_for(asked, home)
    report = _newest(cfg, found.id, variant)
    if report is None:
        raise NotDeliveredError(
            f"{found.id} [{variant}] was never rendered, so nothing says what your version is "
            "made of: render it first"
        )
    print(f"reading {asked.own.name}", flush=True)
    mine = own.finished(asked.own, work / "own.aiff", cfg.audio)
    folder = cfg.data_dir / commands.RENDERS / found.id / str(report["score_hash"])
    return Take(found, report, folder, mine.file, mine)


def _in_full(cfg: Config, runner: Runner, asked: Asked, home: Path) -> Take:
    """The take as it is now, rendered with its stems unless it is already."""
    found, variant = _asked_for(asked, home)
    renders = cfg.data_dir / commands.RENDERS
    before = _newest(cfg, found.id, variant)
    pruned = before is not None and not _whole(renders, before)
    failed, _ = commands.render_jobs(
        cfg, runner, [(found.id, variant, True)], home=home, force=pruned, stems=True
    )
    report = _newest(cfg, found.id, variant)
    if report is None or (failed and report == before):
        raise NotDeliveredError(f"{found.id} [{variant}] didn't render")
    if wrong := [str(c["name"]) for c in report["measurements"] if not c["passed"]]:
        raise NotDeliveredError(f"it fails {len(wrong)} of its checks: {'; '.join(wrong)}")
    file = feedback.delivered(renders, report)
    assert file is not None  # noqa: S101 - it was just rendered, or it was whole
    return Take(found, report, file.parent, file)


def _newest(cfg: Config, benchmark_id: str, variant: str) -> dict[str, Any] | None:
    found = commands.latest_reports(cfg, benchmark_id)
    return next((r for r in found if feedback.variant_of_report(r) == variant), None)


def _whole(renders: Path, report: dict[str, Any]) -> bool:
    """Whether a render still has its file and its stems (REQ-RET-01)."""
    listed = report["files"].get("stems", ())
    there = feedback.delivered(renders, report) is not None
    return there and len(feedback.stems(renders, report)) == len(listed)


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


def _save(cfg: Config, runner: Runner, packed: Packed, asked: Asked) -> Path:
    """Saves the finished file with what goes with it, or alone, and returns where it is."""
    into = asked.to.expanduser()
    into.mkdir(parents=True, exist_ok=True)
    if asked.audio_only:
        return packing.alone(packed, into)
    if asked.own is not None:
        whole = packing.by_hand(cfg, runner, packed, asked.project_file)
    else:
        whole = packing.with_its_take(cfg, runner, packed, stems=asked.stems)
    if asked.zipped:
        return packing.as_zip(whole, packed.title, into)
    return packing.as_folder(whole, packed, into)


# --- what it says to people ---------------------------------------------------------------------


def _delivered(take: Take, packed: Packed, saved: Path, unsafe: list[str]) -> Delivered:
    who = packed.found.get(release.CREDITS)
    return Delivered(
        path=str(saved),
        title=packed.title,
        text=packed.page.text,
        tags=bandcamp.tags(packed.found),
        credits=who.value if who else "",
        sound=f"{_sound(packed.file)}, {_made_of(take)}",
        notes=[*packed.page.notes, *(take.mine.warnings if take.mine else ())],
        unsafe=unsafe,
        missing=release.missing(packed.found),
        at=datetime.now(UTC).isoformat(timespec="seconds"),
    )


def _made_of(take: Take) -> str:
    if take.mine is None:
        return "the render's own samples"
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


def _say(done: Delivered, found: Mapping[str, Said], *, tagged: bool) -> None:
    for note in done.notes:  # what may keep it from being released comes first
        print(f"  ! {note}")
    print(f"\ndelivered {done.path}")
    if not tagged:
        print("  not tagged: only an AIFF is (audio.delivery_format in your config)")
        return
    show(found)
    print(f"  {done.sound}")
    if done.missing:
        table = f"[release] in {projects.PROJECT_FILE}, or in your config for all your music"
        print(f"  nobody has said its {', '.join(done.missing)}: say it in {table}")
    for problem in done.unsafe:
        print(f"  ✗ {problem}")
    if not done.unsafe:
        print("  ✓ every CDJ since the first CDJ-2000 can play it")


def show(found: Mapping[str, Said]) -> None:
    """What the file says, a field a line; the page's fields are in the text for it."""
    for name, said in found.items():
        if said.value and name not in release.PAGE:
            print(f"  {name.replace('_', ' '):<15} {said.value}  ({said.where})")


def _sound(file: Path) -> str:
    size = f"{file.stat().st_size / 1e6:.0f} MB"
    if file.suffix != ".aiff":
        return f"{file.suffix[1:].upper()}, {bandcamp.length(_seconds(file))}, {size}"
    found = aiff.sound(file)
    length = bandcamp.length(found.seconds)
    return f"{found.rate / 1000:g} kHz, {found.bits}-bit AIFF, {length}, {size}"


def cmd_check(file: Path) -> int:
    """`mph deliver --check`: what a file says about itself, and whether a club player
    can take it (REQ-MST-13)."""
    path = file.expanduser()
    if not path.is_file():
        print(f"there's no file at {path}", file=sys.stderr)
        return 2
    unsafe = aiff.unsafe(path)
    if not unsafe:
        print(f"{path.name}: {_sound(path)}")
        tag = aiff.tag_of(path)
        fields = {frame: name for name, frame in release.FRAMES.items()}
        for frame, value in tag.texts.items() if tag else ():
            print(f"  {fields.get(frame, frame).replace('_', ' '):<15} {value}")
        if tag is not None and tag.version < id3.VERSION:
            print(f"  a tag in an older form (ID3v2.{tag.version}), which mph doesn't read")
        elif tag is None or not tag.artwork:
            print("  no tag" if tag is None else "  no artwork")
    for problem in unsafe:
        print(f"  ✗ {problem}")
    if not unsafe:
        print("  ✓ every CDJ since the first CDJ-2000 can play it")
    return 1 if unsafe else 0
