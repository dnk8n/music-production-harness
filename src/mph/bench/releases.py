"""What was typed for a track's release, kept (spec/components/release.md, REQ-REL-05).

``data_dir/releases/<benchmark id>/`` belongs to one track: ``release.json`` holds what
the user typed in Booth and how it was exported last, and beside it are the picture they
gave and the covers drawn for it (``mph.bench.covers``). All that is the user's own, and
mph never prunes it. ``room`` is where it keeps the private files of a release
(``mph.bench.excluded``), which ``mph prune`` looks after (REQ-RET-09). ``said`` puts what
was typed before the project's ``[release]`` and the config's.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from mph import release, retention
from mph.bench import feedback, projects, score
from mph.bench.score import Score
from mph.config import Config, MasterTargets
from mph.release import Said

FOLDER = retention.RELEASES
FILE = "release.json"
TYPED = "typed for this release"
MADE_BY = "made with mph"
AGAIN = ("artist", "label")  # what the next release starts with, when nothing else says it


class ReleaseError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class Drawn:
    """The cover that Setart drew for a track, when that is its artwork (REQ-REL-07)."""

    seed: int
    track: str  # a digest of what it was drawn from
    setart: str  # the repository that drew it,
    commit: str  # and which version of it


@dataclass(frozen=True, slots=True)
class Release:
    """One track's release, as the user left it."""

    said: Mapping[str, Any] = field(default_factory=dict)  # fields of a [release] table
    text: str = ""  # the Bandcamp text, when the user changed it
    drawn: Drawn | None = None
    to: str = ""  # the folder it goes to
    with_stems: bool = False  # what goes in (REQ-REL-11): every stem that isn't private,
    put_in: tuple[str, ...] = ()  # and what else the user changed of its list, by name
    left_out: tuple[str, ...] = ()
    own: str = ""  # a file the user finished (REQ-REL-10), in place of mph's render,
    project_file: str = ""  # and the song or code it came from
    offer: bool = True  # whether a drawn cover goes back to Setart (REQ-REL-09)
    # What Booth's form was told to use and hasn't got yet, such as a cover still to be picked.
    begun: Mapping[str, str] = field(default_factory=dict)


def whole_track(benchmark_id: str) -> Score:
    """The track that a benchmark is, or is a block of."""
    if benchmark_id not in score.available():
        raise score.ScoreError(f"no such benchmark: {benchmark_id} (see `mph bench list`)")
    found = score.load(benchmark_id)
    return found if found.excerpt is None else whole_track(found.excerpt.of)


def mastered(found: Score) -> bool:
    """Whether a track can be released: its score says how loud its master is."""
    return found.mastering is not None and found.mastering.loudness is not None


def folder(data_dir: Path, benchmark_id: str) -> Path:
    return data_dir / FOLDER / benchmark_id


def room(data_dir: Path, report: Mapping[str, Any]) -> Path:
    """Where the private files of a take's release are kept (REQ-RET-09)."""
    own = folder(data_dir, str(report["id"])) / retention.PRIVATE
    return own / feedback.variant_of_report(dict(report)) / str(report["score_hash"])


def load(data_dir: Path, benchmark_id: str) -> Release:
    """What was typed before, or an empty release."""
    path = folder(data_dir, benchmark_id) / FILE
    if not path.is_file():
        return Release()
    try:
        raw = json.loads(path.read_text("utf-8"))
        raw.pop("stems", None)  # it was on until somebody turned it off, so nobody asked for it
        drawn = raw.pop("drawn", None)
        raw |= {name: tuple(raw.get(name, ())) for name in ("put_in", "left_out")}
        found = Release(**raw, drawn=Drawn(**drawn) if drawn else None)
    except (ValueError, TypeError, AttributeError) as exc:
        raise ReleaseError(f"{path} isn't one that mph wrote: {exc}") from exc
    if wrong := release.problems(found.said, str(path)):
        raise ReleaseError("; ".join(wrong))
    return found


def save(data_dir: Path, benchmark_id: str, typed: Release) -> Path:
    path = folder(data_dir, benchmark_id) / FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_suffix(".partial")
    partial.write_text(json.dumps(asdict(typed), indent=1, ensure_ascii=False) + "\n", "utf-8")
    partial.replace(path)
    return path


def last(data_dir: Path, besides: str) -> Release:
    """The release of another track that was saved last, for the next one to start with."""
    found = [
        p for p in (data_dir / FOLDER).glob(f"*/{FILE}") if p.is_file() and p.parent.name != besides
    ]
    if not found:
        return Release()
    newest = max(found, key=lambda p: (p.stat().st_mtime_ns, p.parent.name))
    try:
        return load(data_dir, newest.parent.name)
    except ReleaseError:
        return Release()  # it only gives a start


# --- what the finished track says ----------------------------------------------------------


def tables(cfg: Config, benchmark_id: str) -> list[tuple[str, Mapping[str, Any]]]:
    """Every ``[release]`` table that counts for a track, the nearest first (REQ-MST-12),
    each with where it is. An artwork's path is whole in all of them."""
    project = projects.current().owner(benchmark_id)
    own = project.release
    everywhere = {k: v for k, v in own.items() if k in release.FIELDS}
    typed = load(cfg.data_dir, benchmark_id)
    here = folder(cfg.data_dir, benchmark_id)
    return [
        (TYPED, _placed(typed.said, here)),
        (
            f"[release.{benchmark_id}] in its project",
            _placed(own.get(benchmark_id, {}), project.folder),
        ),
        ("[release] in its project", _placed(everywhere, project.folder)),
        ("[release] in your config", _placed(cfg.release, here)),
    ]


def _placed(table: Mapping[str, Any], folder: Path) -> Mapping[str, Any]:
    image = table.get(release.ARTWORK)
    return {**table, release.ARTWORK: str(folder / Path(image).expanduser())} if image else table


def known(
    found: Score,
    variant: str,
    report: Mapping[str, Any],
    targets: MasterTargets,
    *,
    by_hand: bool = False,
) -> dict[str, Said]:
    """What mph can say about a take itself, or about a version that the user finished
    ``by_hand`` from it. Its ``report`` may be empty: it hasn't been rendered yet."""
    own = found.mastering
    quiet = (
        own is not None
        and own.loudness is not None
        and own.loudness <= targets.streaming_lufs_integrated
    )
    take = " ".join(filter(None, (variant, "take", str(report.get("score_hash", "")))))
    comment = f"{found.id}, {take}, {MADE_BY}"
    rendered = str(report.get("rendered_at", ""))[:4]
    says = {
        "title": Said(found.title or found.id, "its score"),
        release.MIX: Said("Streaming master" if quiet else "Club master", "its loudness"),
        "bpm": Said(f"{found.bpm:g}", "its score"),
        "year": Said(rendered, "the day it was rendered"),
        "comment": Said(comment, "its report"),
        release.ABOUT: Said(projects.current().owner(found.id).about, "its project"),
    }
    if by_hand:
        says["year"] = Said(f"{datetime.now(UTC):%Y}", "the day it is released")
        says["comment"] = Said(f"started from {comment}", "its report")
    return {name: one for name, one in says.items() if one.value}


def said(
    cfg: Config,
    found: Score,
    variant: str,
    report: Mapping[str, Any],
    *,
    by_hand: bool = False,
    typed: bool = True,
) -> dict[str, Said]:
    """Everything a finished track says about itself, and where each value came from, with
    what was ``typed`` for this release or without it."""
    knows = known(found, variant, report, cfg.master, by_hand=by_hand)
    return release.said(tables(cfg, found.id)[0 if typed else 1 :], knows)


def starts(cfg: Config, benchmark_id: str, own: Mapping[str, Said]) -> dict[str, str]:
    """What the user's last release gives this one to start with, for want of a table that
    says it (REQ-REL-05)."""
    before = last(cfg.data_dir, besides=benchmark_id).said
    return {name: str(before[name]) for name in AGAIN if before.get(name) and name not in own}


def differing(
    typed: Mapping[str, str], own: Mapping[str, Said], started: Mapping[str, str]
) -> dict[str, Any]:
    """What to keep of the fields in a form: those that don't say what mph says without
    them. One that ``started`` from the last release is kept as it was left."""
    kept = {}
    for name, text in typed.items():
        value = release.read(name, text)
        there = own[name].value if name in own else ""
        if release.written(value) != there or (name in started and name not in own):
            kept[name] = value
    return kept


def file_name(found: Mapping[str, Said]) -> str:
    """The title as the name of a file or a folder: "Acid clave (Club master)"."""
    return feedback.UNSAFE_IN_NAMES.sub("-", release.title(found)).strip(" .")
