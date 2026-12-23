"""The last step: a finished track handed over (spec/components/mastering.md, REQ-MST-02).

``mph deliver`` renders a mastered take in full, needs all of its checks to pass, writes
what the track says about itself into its file (``mph.release``, ``mph.id3``), makes sure
that the sound in it is still the render's and that a club player can take it
(``mph.aiff``), and saves the take's bundle with that file in it.
"""

from __future__ import annotations

import argparse
import shutil
import sys
import tempfile
from collections.abc import Mapping
from contextlib import closing, nullcontext
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from mph import aiff, id3, jpeg, release
from mph.bench import bundle, commands, feedback, projects, score
from mph.bench.score import Score
from mph.catalogue import db
from mph.config import Config, MasterTargets
from mph.proc import Runner
from mph.release import Said

MADE_BY = "made with mph"


class NotDeliveredError(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class Asked:
    """What ``mph deliver`` was asked for."""

    benchmark_id: str
    variant: str = ""  # the first take, unless it is named
    to: Path = Path("~/Documents")
    audio_only: bool = False


@dataclass(frozen=True, slots=True)
class Take:
    """A take rendered in full, every check passed."""

    score: Score
    report: dict[str, Any]
    folder: Path  # its render folder
    file: Path  # and the file that the render delivered


@dataclass(frozen=True, slots=True)
class Named:
    """What the finished file says about itself, and its name."""

    found: Mapping[str, Said]
    tag: id3.Tag
    name: str


def dispatch(args: argparse.Namespace, cfg: Config, runner: Runner, home: Path) -> int:
    if args.check is not None:
        return cmd_check(args.check)
    asked = Asked(args.id, args.variant, args.to, audio_only=args.audio_only)
    return cmd_deliver(cfg, runner, asked, home)


def cmd_deliver(cfg: Config, runner: Runner, asked: Asked, home: Path) -> int:
    if refused := refusal(cfg, asked, home):
        print(refused, file=sys.stderr)
        return 2
    try:
        take = _in_full(cfg, runner, asked, home)
        named = _named(cfg, runner, take)
        with tempfile.TemporaryDirectory(prefix="mph-") as work:
            made = _tagged(take, named, Path(work) / named.name)
            finished = bundle.Finished(named.name, made, _in_a_line(named))
            saved = _save(cfg, runner, take, finished, asked)
        unsafe = _checked(take, named, saved)
    except (NotDeliveredError, jpeg.CoverError, aiff.AiffError) as exc:
        print(f"\nnot delivered: {exc}", file=sys.stderr)
        return 1
    _say(take, named, saved, unsafe)
    return 1 if unsafe else 0


def refusal(cfg: Config, asked: Asked, home: Path) -> str:
    """Why this can't be delivered at all, or ""."""
    if asked.benchmark_id not in score.available():
        return f"no such benchmark: {asked.benchmark_id} (see `mph bench list`)"
    try:
        found, _ = _asked_for(asked, home)
    except score.ScoreError as exc:
        return str(exc)
    if found.excerpt is not None:
        return f"{found.id} is a block of {found.excerpt.of}: deliver the whole track"
    if found.mastering is None or found.mastering.loudness is None:
        return f"{found.id} isn't mastered: its [master] has no `loudness` (REQ-MST-05)"
    return commands.in_a_source(cfg, asked.to)


# --- the take ------------------------------------------------------------------------------


def _asked_for(asked: Asked, home: Path) -> tuple[Score, str]:
    """The take's score and its name: the first that can render here, unless one is named."""
    from mph.bench import render  # noqa: PLC0415 - heavy audio imports, on demand

    found, variant, _ = render.take(asked.benchmark_id, asked.variant, "auto", home)
    return found, variant.name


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
    file = feedback.delivered(renders, report)
    stems = report["files"].get("stems", ())
    return file is not None and all((file.parent / stem).is_file() for stem in stems)


# --- what it says about itself -----------------------------------------------------------------


def _named(cfg: Config, runner: Runner, take: Take) -> Named:
    project = projects.current().owner(take.score.id)
    own = project.release
    everywhere = {k: v for k, v in own.items() if k in release.FIELDS}
    tables = (
        (f"[release.{take.score.id}] in its project", own.get(take.score.id, {})),
        ("[release] in its project", everywhere),
        ("[release] in your config", cfg.release),
    )
    found = release.said(tables, known(take, cfg.master))
    artwork = b""
    if image := found.get(release.ARTWORK):
        artwork = jpeg.cover(runner, project.folder / Path(image.value).expanduser())
    name = feedback.UNSAFE_IN_NAMES.sub("-", release.title(found)).strip(" .")
    return Named(found, id3.Tag(release.texts(found), artwork), f"{name}{take.file.suffix}")


def known(take: Take, targets: MasterTargets) -> dict[str, Said]:
    """What mph can say about a take itself."""
    own, report = take.score.mastering, take.report
    assert own is not None and own.loudness is not None  # noqa: S101 - or it was refused
    streaming = own.loudness <= targets.streaming_lufs_integrated
    which = f"{take.score.id}, {feedback.variant_of_report(report)} take {report['score_hash']}"
    return {
        "title": Said(take.score.title or take.score.id, "its score"),
        release.MIX: Said("Streaming master" if streaming else "Club master", "its loudness"),
        "bpm": Said(f"{take.score.bpm:g}", "its score"),
        "year": Said(str(report["rendered_at"])[:4], "the day it was rendered"),
        "comment": Said(f"{which}, {MADE_BY}", "its report"),
    }


# --- the file ----------------------------------------------------------------------------------


def _tagged(take: Take, named: Named, out: Path) -> Path:
    """The finished file: the render's, with its tag. Only an AIFF holds one that a
    club player reads, so a WAV goes out as it is."""
    if take.file.suffix != ".aiff":
        return Path(shutil.copyfile(take.file, out))
    return aiff.tagged(take.file, out, id3.write(named.tag))


def _save(cfg: Config, runner: Runner, take: Take, finished: bundle.Finished, asked: Asked) -> Path:
    """Saves the finished file, in the take's bundle unless it was asked for alone, and
    returns where it is. Its last delivery's file, under the title it had then, goes."""
    into = asked.to.expanduser()
    into.mkdir(parents=True, exist_ok=True)
    if asked.audio_only:
        return _replaced(take, finished.path, into / finished.name)
    catalogue = cfg.data_dir / db.FILENAME
    with closing(db.connect(catalogue)) if catalogue.is_file() else nullcontext() as conn:
        whole = bundle.make(
            take.report, take.folder, runner=runner, conn=conn, data_dir=cfg.data_dir,
            finished=finished,
        )  # fmt: skip
    target = commands.place_for(into / whole.name, take.folder)
    if not target.exists():
        return bundle.write_folder(whole, target) / finished.name
    for old in target.glob(f"*{take.file.suffix}"):
        if _same_sound(old, take.file):
            old.unlink()
    readme = next(e for e in whole.entries if e.name == bundle.README)
    (target / bundle.README).write_bytes(readme.data)
    return Path(shutil.copyfile(finished.path, target / finished.name))


def _replaced(take: Take, made: Path, target: Path) -> Path:
    """Writes the file alone, over an earlier delivery of the same take but over nothing
    else: "name 2" and so on beside another file."""
    out, count = target, 1
    while out.exists() and not _same_sound(out, take.file):
        count += 1
        out = target.with_name(f"{target.stem} {count}{target.suffix}")
    return Path(shutil.copyfile(made, out))


def _same_sound(file: Path, rendered: Path) -> bool:
    try:
        return aiff.sound_hash(file) == aiff.sound_hash(rendered)
    except aiff.AiffError:  # a WAV, or a file that mph didn't write
        return file.read_bytes() == rendered.read_bytes()


def _checked(take: Take, named: Named, saved: Path) -> list[str]:
    """Reads the saved file back: its sound must be the render's and its tag the one
    asked for. Returns what a club player would refuse (REQ-MST-13)."""
    if not _same_sound(saved, take.file):
        raise NotDeliveredError(f"the sound in {saved} isn't the render's")
    if saved.suffix != ".aiff":
        return []
    if aiff.tag_of(saved) != named.tag:
        raise NotDeliveredError(f"the tag in {saved} isn't what was written")
    return aiff.unsafe(saved)


# --- what it says to people ---------------------------------------------------------------------


def _in_a_line(named: Named) -> str:
    artist = named.found["artist"]
    by = f" by {artist.value}" if artist.where else ""
    return f"{release.title(named.found)}{by}, tagged for a DJ's player"


def _say(take: Take, named: Named, saved: Path, unsafe: list[str]) -> None:
    print(f"\ndelivered {saved}")
    if saved.suffix != ".aiff":
        print("  not tagged: only an AIFF is (audio.delivery_format in your config)")
        return
    show(named.found)
    print(f"  {_sound(saved)}, the render's own samples")
    if missing := release.missing(named.found):
        table = f"[release] in {projects.PROJECT_FILE}, or in your config for all your music"
        print(f"  nobody has said its {', '.join(missing)}: say it in {table}")
    for problem in unsafe:
        print(f"  ✗ {problem}")
    if not unsafe:
        print("  ✓ every CDJ since the first CDJ-2000 can play it")


def show(found: Mapping[str, Said]) -> None:
    for name, said in found.items():
        print(f"  {name.replace('_', ' '):<15} {said.value}  ({said.where or 'a stand-in'})")


def _sound(file: Path) -> str:
    found = aiff.sound(file)
    seconds = round(found.seconds)
    return (
        f"{found.rate / 1000:g} kHz, {found.bits}-bit AIFF, {seconds // 60}:{seconds % 60:02d}, "
        f"{file.stat().st_size / 1e6:.0f} MB"
    )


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
