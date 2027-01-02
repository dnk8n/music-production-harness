"""The last step: a finished track handed over (spec/components/mastering.md, REQ-MST-02,
and spec/components/release.md, REQ-REL-01, REQ-REL-11 and REQ-REL-13).

``mph deliver`` takes a mastered take's newest render, or makes one when something has
changed since, and needs all of its checks to pass; or it takes the version that the user
finished by hand (``mph.bench.own``). Before any of that it says what the user has to confirm
for what they put in. What it does with the finished sound is ``mph.bench.delivery``'s.
"""

from __future__ import annotations

import argparse
import itertools
import sys
import tempfile
import textwrap
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from mph import aiff, id3, jpeg, release
from mph.bench import (
    bundle,
    commands,
    contents,
    covers,
    delivery,
    excluded,
    feedback,
    own,
    packing,
    projects,
    releases,
    sc,
    score,
)
from mph.bench.contents import Choice, Listed, Row
from mph.bench.delivery import Asked, Delivered, NotDeliveredError, Take
from mph.bench.score import Score
from mph.catalogue import shares
from mph.config import Config
from mph.deliver import DeliveryError
from mph.proc import Runner
from mph.release import Said

FAILURES = (
    NotDeliveredError, DeliveryError, jpeg.CoverError, aiff.AiffError, releases.ReleaseError,
)  # fmt: skip


def dispatch(args: argparse.Namespace, cfg: Config, runner: Runner, home: Path) -> int:
    if args.check is not None:
        return cmd_check(args.check)
    if args.contents:
        return cmd_contents(cfg, runner, delivery.asked_for(args), home)
    return cmd_deliver(cfg, runner, delivery.asked_for(args), home)


def cmd_deliver(cfg: Config, runner: Runner, asked: Asked, home: Path) -> int:
    try:
        if refused := refusal(cfg, asked, home) or _unanswered(cfg, runner, asked, home):
            print(refused, file=sys.stderr)
            return 2
        with tempfile.TemporaryDirectory(prefix="mph-") as work:
            take = _finished(cfg, runner, asked, home, Path(work))
            done, found = delivery.hand_over(cfg, runner, asked, take, work=Path(work), say=_now)
    except FAILURES as exc:
        print(f"\nnot delivered: {exc}", file=sys.stderr)
        return 1
    _say(done, found)
    return delivery.UNSAFE if done.unsafe else 0


def cmd_contents(cfg: Config, runner: Runner, asked: Asked, home: Path) -> int:
    """`mph deliver ID --contents`: what the release can hold, and what of it goes in."""
    if refused := refusal(cfg, asked, home):
        print(refused, file=sys.stderr)
        return 2
    listed = listed_now(cfg, runner, asked, home)
    for group, rows in itertools.groupby(listed.rows, key=lambda row: row.group):
        print(f"\n{group}")
        for row in rows:
            there = "in " if listed.choice.takes(row) else "out"
            print(f"  {there}  {row.name}\n         {_line(row)}")
    print(
        "\nChange it with --include NAME, --exclude NAME, and --stems for all that isn't private."
    )
    return 0


def _now(line: str) -> None:
    """Said at once, not when the work is over: Booth's page shows it meanwhile."""
    print(line, flush=True)


def refusal(cfg: Config, asked: Asked, home: Path) -> str:
    """Why this can't be delivered at all, or "": said before anything is rendered."""
    if why := _at_odds(asked):
        return why
    if asked.benchmark_id not in score.available():
        return f"no such benchmark: {asked.benchmark_id} (see `mph bench list`)"
    try:
        found, variant = _asked_for(asked, home)
    except (score.ScoreError, sc.RenderError) as exc:  # no such take, or no Renoise for it
        return str(exc)
    if found.excerpt is not None:
        return f"{found.id} is a block of {found.excerpt.of}: deliver the whole track"
    if not releases.mastered(found):
        return f"{found.id} isn't mastered: its [master] has no `loudness` (REQ-MST-05)"
    return _no_file(cfg, asked, releases.said(cfg, found, variant, {}))


def _at_odds(asked: Asked) -> str:
    """Which of the options don't go together, or ""."""
    if asked.project_file is not None and asked.own is None:
        return "--project-file goes with --own: it is what your own version came from"
    if asked.stems and (asked.audio_only or asked.own is not None):
        return "stems go with mph's own render and what made it, not --audio-only or --own"
    if asked.audio_only and (asked.choice != Choice() or asked.playlist):
        return "--audio-only saves the finished file alone, so there is nothing to choose"
    return ""


def _no_file(cfg: Config, asked: Asked, found: Mapping[str, Said]) -> str:
    """Which of the files it needs isn't there, or can't be written, or ""."""
    for file in (asked.own, asked.project_file):
        if file is not None and not file.is_file():
            return f"there's no file at {file}"
    image = found.get(release.ARTWORK)
    drawn = covers.is_drawn(releases.load(cfg.data_dir, asked.benchmark_id))
    if image and image.value and not drawn and not Path(image.value).is_file():
        return f"there's no artwork at {image.value}"
    return bundle.in_a_source(cfg, asked.to)


# --- its list, before anything is made (REQ-REL-11, REQ-REL-13) -----------------------------


def listed_now(cfg: Config, runner: Runner, asked: Asked, home: Path) -> Listed:
    """What the release can hold as far as its newest render says, and what is asked of it."""
    found, variant = _asked_for(asked, home)
    report, by_hand = _newest(cfg, found.id, variant) or {}, asked.own is not None
    says = releases.said(cfg, found, variant, report, by_hand=by_hand)
    take = packing.of_the_take(cfg, runner, report)
    if by_hand and report:
        take = contents.by_hand(asked.project_file, take, packing.rendered_in(cfg, report))
    file = packing.will_be(cfg, says, by_hand=by_hand)
    return Listed([*packing.of_the_track(file, says), *take], asked.choice)


def _unanswered(cfg: Config, runner: Runner, asked: Asked, home: Path) -> str:
    """What the user has to put right in what they chose, or to confirm for it, or ""."""
    choice = asked.choice
    if not choice.put_in and not choice.left_out:
        return ""
    listed = listed_now(cfg, runner, asked, home)
    names = {row.name for row in listed.rows}
    if unknown := [name for name in (*choice.put_in, *choice.left_out) if name not in names]:
        return (
            f"there's no {unknown[0]} on its list. `mph deliver {asked.benchmark_id} --contents`"
            " shows that, and there is more on it once the take is rendered"
        )
    if gone := [row for row in listed.rows if row.name in choice.put_in and row.gone]:
        return f"{gone[0].title} isn't on this computer, so it can't go in"
    if fixed := [row for row in listed.rows if row.name in choice.left_out and row.fixed]:
        return f"{fixed[0].name} is in every release"
    code = contents.word(listed.private)
    return "" if code == asked.agreed or not code else _to_confirm(listed.private, code)


def _to_confirm(rows: Iterable[Row], code: str) -> str:
    each = "\n".join(f"  {row.name}\n    {_line(row)}" for row in rows)
    terms = textwrap.fill(shares.WORD, 90, initial_indent="  ", subsequent_indent="  ")
    return (
        "mph can't say that you may pass these on, so they go in only if you do:\n\n"
        f"{each}\n\nThese are the terms:\n\n{terms}\n\n"
        f"If that is so, ask again with --agree {code}. Nothing is saved until then."
    )


def _line(row: Row) -> str:
    """ "Night rain, by its maker: plays Atmosphere (rain), CC BY 4.0"."""
    title = "" if row.title == row.name else " ".join(filter(None, (row.title, row.whose)))
    about = ", ".join(filter(None, (row.says, row.licence, row.link)))
    return ": ".join(filter(None, (title, about))) + (" [private]" if row.private else "")


# --- the take ------------------------------------------------------------------------------


def _asked_for(asked: Asked, home: Path) -> tuple[Score, str]:
    """The take's score and its name: the first that can render here, unless one is named."""
    from mph.bench import render  # noqa: PLC0415 - heavy audio imports, on demand

    found, variant, _ = render.take(asked.benchmark_id, asked.variant, "auto", home)
    return found, variant.name


def _finished(cfg: Config, runner: Runner, asked: Asked, home: Path, work: Path) -> Take:
    if asked.own is None:
        return _rendered(cfg, runner, asked, home)
    found, variant = _asked_for(asked, home)
    report = _newest(cfg, found.id, variant)
    if report is None:
        raise NotDeliveredError(
            f"{found.id} [{variant}] was never rendered, so nothing says what your version is "
            "made of: render it first"
        )
    _now(f"reading {asked.own.name}")
    mine = own.finished(asked.own, work / "own.aiff", cfg.audio)
    folder = cfg.data_dir / commands.RENDERS / found.id / str(report["score_hash"])
    return Take(found, report, folder, mine.file, mine)


def _rendered(cfg: Config, runner: Runner, asked: Asked, home: Path) -> Take:
    """The take as it is now: its newest render, a trial too, unless something has changed
    since. Only a render in full has the stems that were asked for."""
    found, variant = _asked_for(asked, home)
    renders = cfg.data_dir / commands.RENDERS
    before = _newest(cfg, found.id, variant)
    pruned = before is not None and not _there(renders, before, stems=asked.stems)
    done = commands.render_jobs(
        cfg, runner, [(found.id, variant, True)], home=home, force=pruned, stems=asked.stems
    )
    report = _newest(cfg, found.id, variant)
    if report is None or (done.failed and not done.made):
        raise NotDeliveredError(f"{found.id} [{variant}] didn't render: {done.why}")
    if wrong := [str(c["name"]) for c in report["measurements"] if not c["passed"]]:
        raise NotDeliveredError(f"it fails {len(wrong)} of its checks: {'; '.join(wrong)}")
    file = feedback.delivered(renders, report)
    assert file is not None  # noqa: S101 - it was just rendered, or it was whole
    return Take(found, report, file.parent, file)


def _newest(cfg: Config, benchmark_id: str, variant: str) -> dict[str, Any] | None:
    found = commands.latest_reports(cfg, benchmark_id)
    return next((r for r in found if feedback.variant_of_report(r) == variant), None)


def _there(renders: Path, report: dict[str, Any], *, stems: bool) -> bool:
    """Whether a render still has its file (REQ-RET-01), and the ``stems`` it was made with."""
    if feedback.delivered(renders, report) is None:
        return False
    return not stems or feedback.has_stems(renders, report)


# --- what it says to people ---------------------------------------------------------------------


def _say(done: Delivered, found: Mapping[str, Said]) -> None:
    for note in done.notes:  # what may keep it from being released comes first
        print(f"  ! {note}")
    print(f"\ndelivered {done.path}")
    if done.tagged:
        _say_file(done, found)
    else:
        print("  not tagged: only an AIFF is (audio.delivery_format in your config)")
    if done.allowed:
        print(f"  in it because you said that you may pass it on: {', '.join(done.allowed)}")
    if done.excluded:
        print(f"\nnot in it: {excluded.in_words(done.excluded)}")
    for one in done.excluded:
        about = ", ".join(filter(None, (one.says, one.licence, one.link)))
        print(f"  {' '.join(filter(None, (one.title, one.whose)))}: {about}")
        print(f"    {one.where or 'not on this computer'}")
    if done.playlist:
        print(f"\nthe audio among them is a playlist in {done.playlist}")


def _say_file(done: Delivered, found: Mapping[str, Said]) -> None:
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


def cmd_check(file: Path) -> int:
    """`mph deliver --check`: what a file says about itself, and whether a club player
    can take it (REQ-MST-13)."""
    path = file.expanduser()
    if not path.is_file():
        print(f"there's no file at {path}", file=sys.stderr)
        return 2
    unsafe = aiff.unsafe(path)
    if not unsafe:
        print(f"{path.name}: {delivery.sound(path)}")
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
