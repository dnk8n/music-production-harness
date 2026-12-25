"""A track's cover, drawn by Setart from the track itself (spec/components/release.md,
REQ-REL-06, REQ-REL-07 and REQ-REL-09; ADR-0018).

``mph cover ID`` draws six small ones to choose from, ``--pick N`` makes one of them the
track's artwork at full size, and ``--offer`` sends the album it came from to Setart's
repository. The covers are kept with what was typed for the release (``mph.bench.releases``),
with the facts they were drawn from beside them, so a later track draws them afresh.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from mph import checkout, jpeg, release, setart
from mph.bench import arrangement, bundle, projects, releases, score
from mph.bench.releases import Drawn
from mph.bench.score import Score
from mph.config import Config
from mph.proc import Runner

AT_ONCE = 6
SMALL = "covers"  # the folder of those to choose from, each named for its seed
FULL = "cover.jpg"  # the one that was picked
GIVEN = "own.jpg"  # a picture of the user's own, as a page takes it
TRACK = "track.json"  # what they were drawn from
OFFERED = "offered.json"  # what became of the pull request
Say = Callable[[str], None]


@dataclass(frozen=True, slots=True)
class Offered:
    """What came of offering a cover to Setart: a pull request, or why there is none."""

    url: str = ""
    why: str = ""
    failed: bool = False
    at: str = ""


def dispatch(args: argparse.Namespace, cfg: Config, runner: Runner) -> int:
    try:
        found = releases.whole_track(args.id)
        if args.offer:
            offered = offer(cfg, runner, found, print)
            print(f"offered: {offered.url}" if offered.url else f"not offered: {offered.why}")
            return 1 if offered.failed else 0
        if args.pick is not None:
            path = pick(cfg, runner, found, args.pick, print)
            print(f"{path} is now the artwork of {found.id}: `mph deliver` puts it in the file")
            return 0
        choices(cfg, runner, found, args.start, print)
    except (setart.SetartError, releases.ReleaseError, score.ScoreError) as exc:
        print(exc, file=sys.stderr)
        return 1
    more = f"see six more with `--from {args.start + AT_ONCE}`"
    print(f"pick one with `mph cover {found.id} --pick N`, or {more}")
    return 0


# --- what it is drawn from -----------------------------------------------------------------


def facts(cfg: Config, found: Score) -> dict[str, Any]:
    """What a cover is drawn from: the track as it stands, under the title and in the key
    that it is released with."""
    says = releases.said(cfg, found, "", {})
    key = says.get("key")
    return arrangement.described(found, title=says["title"].value, key=key.value if key else "")


def digest(drawn_from: Mapping[str, Any]) -> str:
    text = json.dumps(drawn_from, sort_keys=True, ensure_ascii=False)
    return hashlib.blake2b(text.encode(), digest_size=8).hexdigest()


def _album(cfg: Config, runner: Runner, found: Score, seed: int) -> tuple[setart.Album, str]:
    """The album that Setart makes of the track, and the digest of what it is drawn from.
    Small covers of an older version of the track go."""
    here = releases.folder(cfg.data_dir, found.id)
    here.mkdir(parents=True, exist_ok=True)
    drawn_from = facts(cfg, found)
    now, path = digest(drawn_from), here / TRACK
    if outdated(cfg, found):
        shutil.rmtree(here / SMALL, ignore_errors=True)
    more = {"link": _page(runner, found), "made_with": f"[mph]({bundle.REPO})"}
    whole = {**drawn_from, **{name: value for name, value in more.items() if value}}
    _write(path, json.dumps(whole, ensure_ascii=False).encode())
    return setart.Album(setart.album_name(str(drawn_from["title"]), found.id), path, seed), now


def _drawn_from(path: Path) -> str:
    try:
        raw = json.loads(path.read_text("utf-8"))
        return digest({k: v for k, v in raw.items() if k not in ("link", "made_with")})
    except (ValueError, AttributeError):
        return ""


def _page(runner: Runner, found: Score) -> str:
    """Where anyone can read the track, when its score is on GitHub already."""
    state = checkout.state(runner) or {}
    there = checkout.published(runner, str(state.get("commit", "")))
    score_file = projects.current().owner(found.id).path(found.id)
    return there.link(score_file) if there and not state["uncommitted"] else ""


def _write(path: Path, data: bytes) -> Path:
    """Whole or not at all: Booth shows a picture as soon as its file is there."""
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(f".{path.name}.partial")
    partial.write_bytes(data)
    partial.replace(path)
    return path


# --- drawing -------------------------------------------------------------------------------


def choices(cfg: Config, runner: Runner, found: Score, start: int, say: Say) -> None:
    """Draws six small covers to choose from, ``start`` being the first one's number."""
    studio = setart.ready(runner, cfg.data_dir, cfg.artwork, say)
    album, _ = _album(cfg, runner, found, start)
    into = releases.folder(cfg.data_dir, found.id) / SMALL

    def each(seed: int, picture: Path) -> None:
        say(str(_write(into / f"{seed}.jpg", picture.read_bytes())))

    seeds = range(start, start + AT_ONCE)
    setart.draw(runner, studio, album, seeds, each, scale=setart.SMALL)


def drawn(data_dir: Path, benchmark_id: str) -> dict[int, Path]:
    """The small covers there are to choose from, by their numbers."""
    found = (releases.folder(data_dir, benchmark_id) / SMALL).glob("*.jpg")
    return dict(sorted((int(p.stem), p) for p in found if p.stem.isdigit()))


def outdated(cfg: Config, found: Score) -> bool:
    """Whether the track has changed since the small covers were drawn."""
    path = releases.folder(cfg.data_dir, found.id) / TRACK
    return path.is_file() and _drawn_from(path) != digest(facts(cfg, found))


def pick(cfg: Config, runner: Runner, found: Score, seed: int, say: Say) -> Path:
    """Draws one cover at full size and makes it the track's artwork."""
    done = _in_full(cfg, runner, found, seed, say)
    typed = releases.load(cfg.data_dir, found.id)
    said = {**typed.said, release.ARTWORK: FULL}
    releases.save(cfg.data_dir, found.id, replace(typed, said=said, drawn=done))
    return releases.folder(cfg.data_dir, found.id) / FULL


def _in_full(cfg: Config, runner: Runner, found: Score, seed: int, say: Say) -> Drawn:
    studio = setart.ready(runner, cfg.data_dir, cfg.artwork, say)
    album, now = _album(cfg, runner, found, seed)
    full = releases.folder(cfg.data_dir, found.id) / FULL

    def keep(_: int, picture: Path) -> None:
        _write(full, picture.read_bytes())

    setart.draw(runner, studio, album, [seed], keep)
    return Drawn(seed, now, studio.repo, studio.commit)


def given(cfg: Config, runner: Runner, benchmark_id: str, picture: Path) -> Path:
    """Keeps a picture of the user's own for the track, square and at full size."""
    return _write(releases.folder(cfg.data_dir, benchmark_id) / GIVEN, jpeg.large(runner, picture))


def is_drawn(typed: releases.Release) -> bool:
    """Whether the artwork in use is one that Setart drew."""
    return typed.drawn is not None and typed.said.get(release.ARTWORK) == FULL


def drawn_by(typed: releases.Release) -> str:
    """The page of the Setart that drew the artwork in use, or ""."""
    drawn = typed.drawn if is_drawn(typed) else None
    return setart.page_of(drawn.setart) if drawn else ""


def brought_up_to_date(cfg: Config, runner: Runner, found: Score, say: Say) -> str:
    """Draws the picked cover at full size when it isn't there yet, or the track has changed
    since. When it can't be drawn the older one stays, and without one the track goes
    without. Returns why it couldn't, or ""."""
    typed = releases.load(cfg.data_dir, found.id)
    picked = typed.drawn
    if picked is None or not is_drawn(typed):
        return ""
    full = releases.folder(cfg.data_dir, found.id) / FULL
    if full.is_file() and picked.track == digest(facts(cfg, found)):
        return ""
    again = " again, as the track has changed since" if picked.track else " at full size"
    say(f"drawing cover {picked.seed}{again}")
    try:
        _drew(cfg, found.id, picked, _in_full(cfg, runner, found, picked.seed, say))
    except setart.SetartError as exc:
        if picked.track and full.is_file():
            return f"its cover couldn't be drawn again, so it is the older one: {exc}"
        _drew(cfg, found.id, picked, None)
        return f"its cover couldn't be drawn, so it has none: {exc}"
    return ""


def _drew(cfg: Config, benchmark_id: str, picked: Drawn, done: Drawn | None) -> None:
    """Keeps how the picked cover was drawn, or that there is none. Drawing takes a while, so
    what the user typed or picked in Booth meanwhile stays."""
    typed = releases.load(cfg.data_dir, benchmark_id)
    if typed.drawn != picked or not is_drawn(typed):
        return
    said = {k: v for k, v in typed.said.items() if done or k != release.ARTWORK}
    releases.save(cfg.data_dir, benchmark_id, replace(typed, said=said, drawn=done))


def chosen(cfg: Config, typed: releases.Release, seed: int) -> releases.Release:
    """The release with one of the small covers as its artwork. A new one is drawn at full
    size when the release is made (``brought_up_to_date``)."""
    if typed.drawn is not None and is_drawn(typed) and typed.drawn.seed == seed:
        return typed
    said = {**typed.said, release.ARTWORK: FULL}
    return replace(typed, said=said, drawn=Drawn(seed, "", cfg.artwork.setart, ""))


# --- giving it back ------------------------------------------------------------------------


def offer(cfg: Config, runner: Runner, found: Score, say: Say) -> Offered:
    """Offers the picked cover's album to Setart as a pull request, and keeps what came of
    it for the release's page."""
    typed = releases.load(cfg.data_dir, found.id)
    if typed.drawn is None or not is_drawn(typed):
        raise setart.SetartError(
            f"no cover is picked for {found.id}: draw some with `mph cover {found.id}`"
        )
    at = datetime.now(UTC).isoformat(timespec="seconds")
    try:
        studio = setart.ready(runner, cfg.data_dir, cfg.artwork, say)
        album, _ = _album(cfg, runner, found, typed.drawn.seed)
        title = str(facts(cfg, found)["title"])
        url = setart.offer(runner, studio, album, f'Cover for "{title}"', _body(title, album))
        done = Offered(url, "" if url else f"{studio.page} has it already", at=at)
    except setart.SetartError as exc:
        done = Offered("", str(exc), failed=True, at=at)
    record = json.dumps(asdict(done), ensure_ascii=False)
    _write(releases.folder(cfg.data_dir, found.id) / OFFERED, record.encode())
    return done


def offered(data_dir: Path, benchmark_id: str) -> Offered | None:
    """What came of the last offer, or None when there was none."""
    path = releases.folder(data_dir, benchmark_id) / OFFERED
    return Offered(**json.loads(path.read_text("utf-8"))) if path.is_file() else None


def _body(title: str, album: setart.Album) -> str:
    folder = f"albums/{album.name.replace('-', '_')}"
    return (
        f'A cover for "{title}", drawn from who plays in which bars. [mph]({bundle.REPO}) had '
        f"Setart write the album: code and a brief, and no picture. `{folder}/brief.md` has the "
        "command that draws it."
    )
