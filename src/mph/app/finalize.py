"""What the Finalize view shows (spec/components/companion-app.md, REQ-UX-18): a track's
release, to look over, to fill in and to export.

It lays out what mph's own modules say of the release (spec/components/release.md) as plain
data: what the finished file will say about itself and where each value comes from, its
cover, the text for its Bandcamp page, which version goes out and where to, how the work on
it goes and what came of it. The tables of what goes into it and of what it left out are
``finalize_contents``', and what the form's buttons do is in ``finalize_form``.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any
from urllib.parse import quote

from mph import release, setart
from mph.app import finalize_contents, finder, guard, jobs, views
from mph.app.desk import Desk
from mph.app.finalize_contents import OWN, RENDER, LeftOut, Line, Table
from mph.app.jobs import Key, Work
from mph.app.views import Crumb, Frame
from mph.bench import (
    covers,
    delivery,
    excluded,
    feedback,
    ideas,
    packing,
    projects,
    releases,
    score,
)
from mph.bench.releases import TYPED
from mph.bench.score import Score
from mph.config import Config
from mph.release import Said

ON_PLAYER = ("title", release.MIX, "artist", "genre", "key", "bpm", "year")
MORE = (
    *("label", "album", "album_artist", "track", "remixer"),
    *("original_artist", "original_title", "comment"),
)
ON_PAGE = (release.TAGS, release.CREDITS)
FIELDS = (*ON_PLAYER, *MORE, *ON_PAGE)
LABELS = {"bpm": "Tempo (BPM)", "track": "Track number"}
HINTS = {
    release.MIX: "Shown after the title, in brackets",
    release.TAGS: "What people find it by, with commas between them",
    release.CREDITS: "Who played, sang, mixed or mastered it",
}
TONICS = ("C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B")
KEYS = tuple(f"{tonic} {quality}" for quality in ("minor", "major") for tonic in TONICS)

DRAWN, NONE = "drawn", "none"  # where a cover comes from, when it isn't the user's OWN
ON = "on"  # what a browser sends for a box that is ticked, and only then
COVERS, RELEASE, OFFER = "covers", "release", "offer"  # the long work there is
IN_USE = "in-use"  # the name of the artwork in use, among the covers' addresses
SHOWS = frozenset({".jpg", ".jpeg", ".png", ".webp", ".gif"})  # what every browser can show
PICTURES = ".jpg"  # a command's words that end like this are a cover, which the page shows
FAILED = ("not delivered: ", "not offered: ")  # how a command starts to say why
WIDE = 85  # letters of a text that fit on a line of its box, about
ROWS = (6, 40)  # the fewest and the most lines it shows before it scrolls


@dataclass(frozen=True, slots=True)
class Went:
    """How the last thing that the user did on the form went."""

    said: str = ""  # for the status area
    errors: Mapping[str, str] = field(default_factory=dict)  # by the name of its field
    sent: Mapping[str, str] = field(default_factory=dict)  # the form, when it wasn't saved
    allowed: str = ""  # what they said they may pass on, when no release could start with it
    started: str = ""  # the kind of long work that it started

    @property
    def saved(self) -> bool:
        return not self.sent


# --- what is known of a release --------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Known:
    """A track's release as it stands."""

    track: Score  # as its take plays it
    variant: str
    report: Mapping[str, Any]  # of the take's newest render; empty before its first
    typed: releases.Release
    own: Mapping[str, Said]  # what mph says of it without what was typed
    started: Mapping[str, str]  # what the user's last release gives it to start with

    @property
    def id(self) -> str:
        return self.track.id

    @property
    def address(self) -> str:
        return views.finalize_href(self.id, self.variant)


def track_of(benchmark_id: str) -> Score | views.Missing:
    """The mastered track that an address is for, or what to say when there is none."""
    try:
        found = releases.whole_track(benchmark_id)
    except score.ScoreError:
        return views.missing_benchmark(benchmark_id)
    if releases.mastered(found):
        return found
    return views.Missing(
        Frame("Not mastered yet"),
        f"{found.id} isn't mastered, and only a mastered track can be finalized: its score's "
        "[master] says no loudness.",
        (Crumb(f"{found.id} {found.title}".strip(), views.benchmark_href(found.id)),),
    )


def take_of(desk: Desk, track: Score, asked: str) -> str:
    """The take to finalize: the one asked for, else the newest one rendered, else the
    first there is."""
    names = [v.name for v in score.all_variants(track)]
    if asked in names:
        return asked
    made = (feedback.variant_of_report(r) for r in feedback.reports(desk.lib.renders, track.id))
    return next((name for name in made if name in names), names[0])


def known(desk: Desk, track: Score, variant: str) -> Known:
    """Raises ``releases.ReleaseError`` when what was typed can't be read."""
    take, _ = score.variant_of(track, variant)
    report = feedback.latest(desk.lib.renders, track.id, variant) or {}
    typed = releases.load(desk.cfg.data_dir, track.id)
    own = releases.said(desk.cfg, take, variant, report, by_hand=bool(typed.own), typed=False)
    return Known(take, variant, report, typed, own, releases.starts(desk.cfg, track.id, own))


def said(desk: Desk, found: Known) -> dict[str, Said]:
    """What it says about itself, with what was typed."""
    by_hand = bool(found.typed.own)
    return releases.said(desk.cfg, found.track, found.variant, found.report, by_hand=by_hand)


def lines(desk: Desk, found: Known) -> list[Line]:
    """Everything that its release can hold."""
    return finalize_contents.lines(desk, found.report, found.typed, said(desk, found))


def words(desk: Desk, found: Known) -> tuple[str, list[str]]:
    """The text for its page as mph writes it, and the sounds that may not be released."""
    levels = found.report.get("levels") or {}
    seconds = 0.0 if found.typed.own else float(levels.get("seconds") or 0)
    report = {**found.report, "id": found.id}
    return packing.words(desk.cfg, desk.runner, report, said(desk, found), seconds)


def values(desk: Desk, found: Known, text: str) -> dict[str, str]:
    """What each part of the form holds, by its name: as a browser sends it back."""
    typed, says = found.typed, said(desk, found)
    held = {name: says[name].value if name in says else "" for name in FIELDS}
    first = {name: value for name, value in found.started.items() if name not in typed.said}
    ticked = {"offer": ON} if typed.offer else {}
    before = releases.last(desk.cfg.data_dir, besides=found.id).to
    picked = str(typed.drawn.seed) if typed.drawn and covers.is_drawn(typed) else ""
    return {
        **held,
        **first,
        **ticked,
        "text": text,
        "cover_from": _cover_from(desk, found, says.get(release.ARTWORK)),
        "cover": picked,
        "version": OWN if typed.own else typed.begun.get("version", RENDER),
        "own": typed.own,
        "project_file": typed.project_file,
        "to": typed.to or before or str(delivery.DOCUMENTS),
    }


def _cover_from(desk: Desk, found: Known, image: Said | None) -> str:
    """Where its cover comes from, or "" while nobody has said. Covers that were drawn to
    choose from come before the artwork of a table."""
    typed = found.typed
    if covers.is_drawn(typed):
        return DRAWN
    if release.ARTWORK not in typed.said:
        if begun := typed.begun.get("cover_from"):
            return begun
        if covers.drawn(desk.cfg.data_dir, found.id):
            return DRAWN
    if image is None:
        return ""
    return OWN if image.value else NONE


# --- the parts of the form -------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Field:
    """One thing to fill in."""

    name: str
    label: str
    value: str
    where: str = ""  # where the value is from, or what mph would say
    hint: str = ""  # what goes in it
    error: str = ""
    choices: tuple[str, ...] = ()  # when it is one of a few
    number: bool = False
    lines: int = 1

    @property
    def key(self) -> str:
        return f"finalize-{self.name}"


@dataclass(frozen=True, slots=True)
class Small:
    """A cover to choose."""

    seed: str
    picture: str  # its address
    chosen: bool

    @property
    def label(self) -> str:
        return f"Cover {self.seed}"


@dataclass(frozen=True, slots=True)
class Cover:
    comes_from: str  # DRAWN, OWN, NONE, or "" while nobody has said
    small: tuple[Small, ...]
    outdated: bool  # the track has changed since they were drawn
    more_from: int  # the number of the first cover to draw next
    fetches: str  # the repository that is fetched first, or ""
    offer: bool
    offered_to: str
    picture: str  # the address of the user's own, or ""
    picture_name: str
    notes: tuple[str, ...]
    errors: Mapping[str, str]
    work: Work | None = None
    failed: str = ""  # why the last covers couldn't be drawn
    most: int = guard.MAX_PICTURE  # bytes of a picture that can be sent
    too_big: str = f"That picture is too big: Booth takes up to {guard.MAX_PICTURE // guard.MB} MB."


@dataclass(frozen=True, slots=True)
class Export:
    own: bool  # a version that the user finished
    rendered: str  # when mph's was, in words
    rendered_iso: str
    files: tuple[Field, ...]  # the version of the user's own, and what it came from
    to: Field
    chooser: bool  # whether the Mac's window can be opened


@dataclass(frozen=True, slots=True)
class Pull:
    """What became of offering the cover."""

    url: str
    why: str
    failed: bool


@dataclass(frozen=True, slots=True)
class Result:
    """What came of the last release."""

    name: str
    folder: str
    when: str
    when_iso: str
    sound: str
    notes: tuple[str, ...]
    tagged: bool
    unsafe: tuple[str, ...]
    text: str
    tags: str
    credits: str
    pull: Pull | None
    shows: bool  # whether the Finder can show it
    finder: bool = False  # whether there is a Finder
    # What it could hold and doesn't, a group under each heading,
    left_out: tuple[tuple[str, tuple[LeftOut, ...]], ...] = ()
    left_said: str = ""  # that in a few words, "24 recordings and 24 stems",
    playlist: str = ""  # and the address of the audio among it, as a playlist
    playlist_as: str = ""
    allowed: tuple[str, ...] = ()  # what it holds on the user's word

    @property
    def lines(self) -> int:
        return _rows(self.text)


@dataclass(frozen=True, slots=True)
class Problem:
    """What keeps the form from being saved or finalized, and where it is put right."""

    said: str
    href: str


@dataclass(frozen=True, slots=True)
class FinalizeView:
    frame: Frame
    id: str
    title: str
    project: str
    take: str
    others: tuple[Crumb, ...]  # the track's other takes
    address: str
    draft: str
    shown: str  # what every field said when the page was made
    saved: bool
    problems: tuple[Problem, ...]
    unreleasable: tuple[str, ...]  # sounds whose licence doesn't allow a release
    on_player: tuple[Field, ...]
    more: tuple[Field, ...]
    cover: Cover
    text: Field
    text_changed: bool
    rendered: bool
    on_page: tuple[Field, ...]
    export: Export
    contents: Table  # what goes in, and what doesn't
    work: Work | None
    failed: str  # why the last release wasn't made
    result: Result | None
    offering: Work | None
    result_problem: str = ""  # why a button beside the result did nothing
    status: str = ""

    @property
    def more_wrong(self) -> bool:
        """Whether something under "More" is to be put right, so that it opens."""
        return any(one.error for one in self.more)


def view(desk: Desk, track: Score, variant: str, went: Went | None = None) -> FinalizeView:
    went = went or Went()
    going = _going(desk, track, variant)
    found = known(desk, track, variant)
    mphs, unreleasable = words(desk, found)
    saved = values(desk, found, (found.typed.text or mphs).strip())
    held = went.sent or saved
    project = projects.current().owner(track.id).name
    whole = f"{track.id} {track.title}".strip()
    return FinalizeView(
        Frame(
            f"Finalize {track.title or track.id}",
            "projects",
            (
                Crumb("Projects", "/projects"),
                Crumb(project, views.project_href(ideas.slug(project))),
                Crumb(whole, views.benchmark_href(track.id, variant)),
            ),
        ),
        track.id,
        track.title or track.id,
        project,
        variant,
        tuple(
            Crumb(v.name, views.finalize_href(track.id, v.name))
            for v in score.all_variants(track)
            if v.name != variant
        ),
        found.address,
        f"finalize:{track.id}",
        held.get("shown") or json.dumps({n: saved[n] for n in (*FIELDS, "text")}),
        went.saved,
        tuple(
            Problem(why, f"#finalize-{name}")
            for name, why in went.errors.items()
            if name != RELEASE
        ),
        tuple(unreleasable),
        tuple(_field(found, name, held, went) for name in ON_PLAYER),
        tuple(_field(found, name, held, went) for name in MORE),
        cover(desk, found, held, went, going.get(COVERS)),
        Field("text", "Description", held.get("text", ""), lines=_rows(held.get("text", ""))),
        bool(found.typed.text) or release.ABOUT in found.typed.said,
        bool(found.report),
        tuple(_field(found, name, held, went) for name in ON_PAGE),
        _export(desk, found, held, went),
        _contents(desk, found, held, went),
        going.get(RELEASE),
        _failed(desk, (RELEASE, found.id)),
        _result(desk, found),
        going.get(OFFER),
        _wrong(went, RELEASE),
        # Long work that has ended by now says how it went, not that it has started.
        ended(desk, track, went.started)
        if went.started and went.started not in going
        else went.said,
    )


def _rows(text: str) -> int:
    """The lines that a text takes in its box."""
    fewest, most = ROWS
    return max(fewest, min(most, sum(1 + len(line) // WIDE for line in text.split("\n"))))


def label(name: str) -> str:
    return LABELS.get(name) or name.replace("_", " ").capitalize()


def _wrong(went: Went, name: str) -> str:
    return went.errors.get(name, "")


def _field(found: Known, name: str, held: Mapping[str, str], went: Went) -> Field:
    value = held.get(name, "")
    keys = () if name != "key" or value in ("", *KEYS) else (value,)
    return Field(
        name,
        label(name),
        value,
        _where(found, name),
        HINTS.get(name, ""),
        _wrong(went, name),
        ("", *keys, *KEYS) if name == "key" else (),
        name in release.NUMBERS,
        3 if name == release.CREDITS else 1,
    )


def _where(found: Known, name: str) -> str:
    """Where a value comes from (REQ-UX-18, step 2)."""
    there, start = found.own.get(name), found.started.get(name)
    if start is not None and found.typed.said.get(name, start) == start:
        return "as in your last release"
    if name in found.typed.said:
        mphs = f"; {there.where} says {there.value}" if there and there.value else ""
        return f"typed for this release{mphs}"
    return f"from {there.where}" if there is not None else ""


# --- the cover -------------------------------------------------------------------------------


def cover(
    desk: Desk, found: Known, held: Mapping[str, str], went: Went, drawing: Work | None
) -> Cover:
    cfg, typed = desk.cfg, found.typed
    small = _small(cfg, found, held.get("cover", ""))
    outdated = bool(small) and covers.outdated(cfg, found.track)
    own = own_picture(cfg, found.id)
    names = [int(one.seed) for one in small]
    return Cover(
        held.get("cover_from", ""),
        small,
        outdated,
        0 if outdated or not names else max(names) + 1,
        "" if setart.is_here(cfg.data_dir, cfg.artwork) else setart.page_of(cfg.artwork.setart),
        "offer" in held,
        setart.page_of(cfg.artwork.setart),
        picture_href(found, IN_USE, own) if own and own.suffix.lower() in SHOWS else "",
        own.name if own and own.name != covers.GIVEN else "",
        tuple(packing.too_small(own.read_bytes())) if own else (),
        {
            name: why
            for name, why in went.errors.items()
            if name in ("cover_from", "cover", "picture")
        },
        drawing,
        "" if typed.said.get(release.ARTWORK) == "" else _failed(desk, (COVERS, found.id)),
    )


def _small(cfg: Config, found: Known, chosen: str) -> tuple[Small, ...]:
    """The covers to choose from. The one picked stays when the small ones have gone."""
    there = covers.drawn(cfg.data_dir, found.id)
    picked = found.typed.drawn
    full = releases.folder(cfg.data_dir, found.id) / covers.FULL
    if picked and covers.is_drawn(found.typed) and picked.seed not in there and full.is_file():
        there[picked.seed] = full
    return tuple(
        Small(str(seed), picture_href(found, str(seed), path), str(seed) == chosen)
        for seed, path in sorted(there.items())
    )


def own_picture(cfg: Config, benchmark_id: str) -> Path | None:
    """The picture of the user's own: the one they gave, or one that a table names."""
    given = releases.folder(cfg.data_dir, benchmark_id) / covers.GIVEN
    if given.is_file():
        return given
    tables = (table for where, table in releases.tables(cfg, benchmark_id) if where != TYPED)
    named = next((t[release.ARTWORK] for t in tables if release.ARTWORK in t), "")
    return Path(named) if named and Path(named).is_file() else None


def picture_href(found: Known, name: str, path: Path) -> str:
    """Its address, a new one each time the picture is: a browser keeps what it has seen."""
    base = f"/benchmarks/{quote(found.id)}/finalize/covers/{name}"
    return f"{base}?take={quote(found.variant)}&v={path.stat().st_mtime_ns}"


def picture(desk: Desk, track: Score, name: str) -> Path | None:
    """The file behind such an address."""
    data_dir = desk.cfg.data_dir
    if name == IN_USE:
        return own_picture(desk.cfg, track.id)
    there = covers.drawn(data_dir, track.id)
    if name.isdigit() and int(name) in there:
        return there[int(name)]
    picked = releases.load(data_dir, track.id).drawn
    full = releases.folder(data_dir, track.id) / covers.FULL
    return full if picked and name == str(picked.seed) and full.is_file() else None


# --- what is exported ------------------------------------------------------------------------


def _export(desk: Desk, found: Known, held: Mapping[str, str], went: Went) -> Export:
    made = str(found.report.get("rendered_at", ""))
    came = "Its Renoise song or SuperCollider code"
    return Export(
        held.get("version") == OWN,
        views.when(made, desk.lib.tz) if made else "",
        made,
        (
            _path("own", "Your finished file", held, went, "A stereo WAV, AIFF or FLAC"),
            _path("project_file", "What it came from", held, went, came),
        ),
        _path("to", "Save it in", held, went, ""),
        finder.can_choose(desk.runner),
    )


def _contents(desk: Desk, found: Known, held: Mapping[str, str], went: Went) -> Table:
    return finalize_contents.table(
        lines(desk, found),
        finalize_contents.choice(found.typed),
        {**held, "allowed": went.allowed or went.sent.get("allowed", "")},
        first=finalize_contents.stems_first(desk, found.id, found.variant),
        error=_wrong(went, "allowed"),
    )


def _path(name: str, called: str, held: Mapping[str, str], went: Went, hint: str) -> Field:
    return Field(name, called, held.get(name, ""), hint=hint, error=_wrong(went, name))


# --- long work, and what came of it ----------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Part:
    """What of the page to show again while work goes on."""

    work: Work
    cover: Cover | None = None  # with the covers drawn so far


def progress(desk: Desk, track: Score, variant: str, kind: str) -> Part | None:
    """How work of a kind goes, or None when it has ended, or there is none."""
    work = _going(desk, track, variant).get(kind)
    if work is None:
        return None
    if kind != COVERS:
        return Part(work)
    found = known(desk, track, variant)
    picked = found.typed.drawn
    held = {"cover_from": DRAWN, "cover": str(picked.seed) if picked else ""}
    return Part(work, cover(desk, found, held, Went(), work))


def _going(desk: Desk, track: Score, variant: str) -> dict[str, Work]:
    """The long work that goes on for a track now, by its kind. A page looks at this before
    anything that the work leaves. The other way round, work could end in between, and the
    page would show what was there before and not ask again."""
    found = {kind: _work(desk, track, variant, kind) for kind in (COVERS, RELEASE, OFFER)}
    return {kind: work for kind, work in found.items() if work is not None}


def _work(desk: Desk, track: Score, variant: str, kind: str) -> Work | None:
    going = desk.jobs.look((kind, track.id))
    if going is None or going.ended:
        return None
    asks = f"/benchmarks/{quote(track.id)}/finalize/progress/{kind}?take={quote(variant)}"
    shown = jobs.work(kind, going, asks)
    return replace(shown, last="") if shown.last.endswith(PICTURES) else shown


def _failed(desk: Desk, key: Key) -> str:
    """Why the last work of a kind failed, in its command's own last words."""
    ended = desk.jobs.look(key)
    if ended is None or not ended.ended or not ended.failed:
        return ""
    return (ended.last or "it stopped").removeprefix(FAILED[0]).removeprefix(FAILED[1])


def _result(desk: Desk, found: Known) -> Result | None:
    done = delivery.last_delivery(desk.cfg.data_dir, found.id)
    if done is None:
        return None
    path, there = Path(done.path), finder.can_show(desk.runner)
    left = finalize_contents.left_out(desk, done.excluded)
    return Result(
        path.name,
        desk.written(path.parent),
        views.when(done.at, desk.lib.tz),
        done.at,
        done.sound,
        tuple(done.notes),
        done.tagged,
        tuple(done.unsafe),
        done.text,
        done.tags,
        done.credits,
        _pull(desk, found, done),
        there and path.exists(),
        there,
        left,
        excluded.in_words(done.excluded) if left else "",
        playlist_href(found) if delivery.playlist(done) else "",
        playlist_name(done),
        tuple(done.allowed),
    )


def playlist_href(found: Known) -> str:
    return f"/benchmarks/{quote(found.id)}/finalize/playlist?take={quote(found.variant)}"


def playlist_name(done: delivery.Delivered) -> str:
    return f"{done.title}{excluded.SUFFIX}"


def _pull(desk: Desk, found: Known, done: delivery.Delivered) -> Pull | None:
    """What became of offering this release's cover; an earlier one's isn't shown."""
    offered = covers.offered(desk.cfg.data_dir, found.id)
    if offered is None or offered.at < done.at:
        return None
    return Pull(offered.url, offered.why, offered.failed)


def ended(desk: Desk, track: Score, kind: str) -> str:
    """How work that has ended went, for the status area."""
    going = desk.jobs.look((kind, track.id))
    why = _failed(desk, (kind, track.id))
    if going is None:  # Booth was started again since
        return ""
    if kind == COVERS:
        return f"Couldn't draw the covers: {why}" if why else "The covers are drawn."
    if kind == OFFER:
        return f"The cover wasn't offered: {why}" if why else "The cover is offered to Setart."
    done = delivery.last_delivery(desk.cfg.data_dir, track.id)
    return f"Not finalized: {why}" if why or done is None else f"Finalized: {Path(done.path).name}"
