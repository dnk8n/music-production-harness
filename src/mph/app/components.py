"""The Components view: every component Booth draws, in each of its states
(spec/components/companion-app.md, REQ-APP-11).

Made from fixed, made-up data, so Dean can judge the look without reading
code and the tests can scan every state for accessibility (REQ-APP-09).
"""

from __future__ import annotations

import io
import json
import math
import struct
import wave
from collections.abc import Mapping
from dataclasses import dataclass, replace
from pathlib import Path

from mph import doctor
from mph.app import finalize_contents, health, renders, sounds, views, work
from mph.app.finalize import DRAWN, Cover, Field, Pull, Result, Small
from mph.app.finalize_contents import LeftOut, Line, Table
from mph.app.inbox import InboxWork
from mph.app.jobs import Work
from mph.app.sounds import Filter, MadeRow, SoundHit, Step
from mph.app.views import (
    Badge,
    Cell,
    Crumb,
    HistoryLine,
    IdeaForm,
    IdeaItem,
    IdeaWent,
    Measurements,
    MeasureRow,
    Playable,
    RatingForm,
    Rendering,
    TakeTab,
)
from mph.app.work import Notice, Queued
from mph.bench import contents, ideas, ratings
from mph.bench.contents import MADE, RECORDINGS, STEMS, Choice, Inside, Row
from mph.catalogue import shares

DEMO_PLAY = Playable(
    "/components/tone.wav", "A made-up take", "/components", 0.71, 1.0, "BM-DEMO", "a"
)
PICTURE = "/static/booth.svg"
TEMPO = "Tempo (BPM) is a number from 20 to 400"
HERE = "/components"  # where every made-up form posts: nothing is saved
WHEN = ("18 Dec 2026, 17:05", "2026-12-18T16:05:00Z")
FAILED = "Couldn't render BM-DEMO-03, renoise: Renoise isn't open"


@dataclass(frozen=True, slots=True)
class WorkParts:
    """Long work as the views show it (REQ-APP-26, REQ-UX-01, REQ-UX-08)."""

    lines: tuple[tuple[str, str, work.Line], ...]  # what each shows, its key, and the line
    part: InboxWork
    renderings: tuple[tuple[str, Rendering], ...]
    play_after: Rendering


@dataclass(frozen=True, slots=True)
class IdeaParts:
    """Ideas where they would go (REQ-UX-10)."""

    items: tuple[IdeaItem, ...]
    forms: tuple[tuple[str, IdeaForm], ...]


@dataclass(frozen=True, slots=True)
class ReleaseParts:
    """What the Finalize view is made of (REQ-UX-18)."""

    fields: tuple[Field, ...]
    path: Field
    covers: tuple[tuple[str, str, Cover], ...]  # what each shows, and its key
    upload: Cover
    contents: tuple[tuple[str, str, Table], ...]
    working: Work
    finished: tuple[tuple[str, str, Result], ...]


@dataclass(frozen=True, slots=True)
class SoundParts:
    """What the sound views are made of (REQ-UX-11 to REQ-UX-14)."""

    filters: tuple[Filter, ...]
    hits: tuple[SoundHit, ...]
    made: tuple[MadeRow, ...]
    lineage: Step
    picked: str  # the made-up selection's sounds, as the browser keeps them
    marks: tuple[tuple[str, str, str], ...]  # an edited sound, and since when it is to share
    terms: str = shares.TERMS


@dataclass(frozen=True, slots=True)
class ComponentsView:
    frame: views.Frame
    badges: tuple[Badge, ...]
    play: Playable
    stars: tuple[int, ...]
    tabs: tuple[TakeTab, ...]
    measurements: Measurements
    forms: tuple[tuple[str, RatingForm], ...]
    history: tuple[HistoryLine, ...]
    ideas: IdeaParts
    work: WorkParts
    findings: tuple[health.FindingRow, ...]
    release: ReleaseParts
    sounds: SoundParts
    command: str
    gone: views.Gone
    stems: tuple[tuple[str, str, views.Stems], ...]  # what each shows, and its key
    empty: str
    problem: str

    @property
    def rated(self) -> int:
        """The history's count, with three ratings not shown."""
        return len(self.history) + 3


def _form(
    key: str, stars: int, status: str | None, *, clears: bool, error: str = "", said: str = ""
) -> RatingForm:
    return RatingForm(
        "/components",
        "take",
        key,
        "0123456789abcdef",
        stars,
        status,
        clears,
        f"Save rating for {key}",
        f"components:{key}",
        views.rating_meanings(clears),
        "0:42 hats too loud" if error else "",
        error,
        said,
    )


def _cover(
    comes_from: str = DRAWN, seeds: int = 0, errors: Mapping[str, str] | None = None
) -> Cover:
    small = tuple(Small(str(n), PICTURE, n == 1) for n in range(seeds))
    page = "https://github.com/dnk8n/setart"
    return Cover(
        comes_from=comes_from,
        small=small,
        outdated=False,
        more_from=seeds,
        fetches=page if not seeds else "",
        offer=True,
        offered_to=page,
        picture="",
        picture_name="",
        notes=(),
        errors=errors or {},
    )


PAGE, CC0 = "https://example.org/sounds/1", "public domain (CC0)"
STEM, RAIN = "stems/rain.wav", "samples/Rain on a window.wav"


def _contents() -> tuple[tuple[str, str, Table], ...]:
    rain = (Inside("made-up", "Rain on a window, by nobody"),)
    song, has = "Made up.xrns", "has inside: Rain on a window, by nobody"
    pack = ("Street", "plays Street (street)", "from Made-up Pack", "commercial pack")
    track = contents.of_the_track("Made up (Club master).aiff")
    rows = (
        *track,
        Row(song, MADE, song, "the Renoise song, which has a recording inside", inside=rain),
        Row("report.json", MADE, "report.json", "every check and measurement"),
        Row("stems/bass.wav", STEMS, "Acid (bass)", "plays one of mph's own synths"),
        Row(STEM, STEMS, "Rain (rain)", has, inside=rain),
        Row(
            *(RAIN, RECORDINGS, "Rain on a window", "plays Rain (rain)", "by nobody", CC0, PAGE),
            path=Path(RAIN), inside=rain,
        ),
        Row("samples/street.wav", RECORDINGS, *pack, inside=rain),
    )  # fmt: skip
    lines, before = [Line(row) for row in rows], (*track, *contents.before_a_render())
    chosen, unsaid = Choice(stems=True, put_in=(STEM,)), finalize_contents.UNSAID
    return (
        (
            "With something private put in",
            "private-in",
            finalize_contents.table(lines, chosen, {}, first=True, error=unsaid),
        ),
        (
            "Of a take that was never rendered",
            "not-rendered",
            finalize_contents.table([Line(row) for row in before], Choice(), {}, first=False),
        ),
    )


def _left_out() -> tuple[tuple[str, tuple[LeftOut, ...]], ...]:
    song, place = "Made up.xrns", "~/Music/Made up"
    says = "the Renoise song, which has a recording inside"
    recordings = (
        LeftOut(
            *(RAIN, "Rain on a window by nobody", "plays Rain (rain)", CC0, PAGE),
            *(f"{place}/rain.wav", "/made up/rain.wav"), there=False,
        ),
        LeftOut(RAIN, "Street from Made-up Pack", "plays Street", "", "", "", "", there=False),
    )  # fmt: skip
    there = LeftOut(song, song, says, "", "", f"{place}/{song}", f"/made up/{song}", there=True)
    return ((MADE, (there,)), (RECORDINGS, recordings))


def _release() -> ReleaseParts:
    drawing = Work("covers", "Drawing covers", "fetching Setart", "/components")
    done = Result(
        name="Made up (Club master).zip",
        folder="~/Music/Releases",
        when="18 Dec 2026, 17:05",
        when_iso="2026-12-18T16:05:00+00:00",
        sound="48 kHz, 24-bit AIFF, 5:30, 95 MB, the render's own samples",
        notes=(),
        tagged=True,
        unsafe=(),
        text="A made-up track.\n\nHouse, 124 BPM, 5:30",
        tags="house, made up",
        credits="Mixed by nobody",
        pull=Pull("https://example.org/setart/pull/1", "", failed=False),
        shows=True,
        finder=True,
        left_out=_left_out(),
        left_said="2 recordings and 1 song",
        playlist="/components",
        playlist_as="Made up (Club master), excluded.m3u8",
        allowed=("the stem of Rain (rain)",),
    )
    refused = replace(
        done,
        notes=("The cover is 1000 x 1000 pixels, and Bandcamp takes 1400 x 1400 or more.",),
        unsafe=("its artwork is a progressive JPEG, which older players can't show",),
        pull=Pull("", "gh isn't signed in: run `gh auth login`", failed=True),
        tags="",
        credits="",
        left_out=(),
        allowed=(),
    )
    return ReleaseParts(
        (
            Field("made-up-title", "Title", "Made up", "from its score"),
            Field("made-up-mix", "Mix", "", hint="Shown after the title, in brackets"),
            Field("made-up-tempo", "Tempo (BPM)", "fast", "from its score", error=TEMPO),
            Field("made-up-key", "Key", "A minor", choices=("", "A minor", "C major")),
            Field("made-up-credits", "Credits", "", hint="Who played it", lines=3),
        ),
        Field("made-up-path", "Your finished file", "~/mix.wav", error="There's no file there"),
        (
            ("Before any is drawn", "none-drawn", _cover(errors={"cover": "Draw some covers"})),
            ("While they are drawn", "some-drawn", replace(_cover(seeds=3), work=drawing)),
            ("Of an older version", "all-drawn", replace(_cover(seeds=6), outdated=True)),
            ("When it failed", "failed", replace(_cover(), failed="GitHub didn't answer")),
        ),
        replace(
            _cover("own", errors={"picture": "ffmpeg can't read that as an image"}),
            picture=PICTURE,
            notes=refused.notes,
        ),
        _contents(),
        Work("release", "Making the release", "drawing cover 2 at full size", "/components"),
        (("One that went well", "done", done), ("One with problems", "refused", refused)),
    )


def _rendering(take: str, kind: str = renders.RENDER, **more: object) -> Rendering:
    made_up = Rendering(kind, HERE, "BM-DEMO", take, f"Render {take}")
    return replace(made_up, **more)  # type: ignore[arg-type]


def _work() -> WorkParts:
    running = Queued(
        "Rendering BM-DEMO-02, renoise", HERE, "rendering, never rendered", "Runs now", "", "", True
    )
    waiting = Queued(
        "Finalizing Demo track", HERE, "", "Next", renders.RENDER, "made-up", False, HERE
    )
    done = Notice(1, "Demo track is finalized", HERE, *WHEN, False, HERE, "", HERE)
    failed = Notice(2, FAILED, HERE, *WHEN, True, "", HERE, HERE)
    return WorkParts(
        (
            (
                "While work goes on",
                "work-going",
                work.Line("Rendering BM-DEMO-02, renoise", HERE, "1 more waits", going=True),
            ),
            (
                "Work that ended",
                "work-done",
                work.Line("Demo track is finalized", HERE, "2 more in the Inbox", seen=1),
            ),
            ("Work that failed", "work-failed", work.Line(FAILED, HERE, failed=True, seen=2)),
        ),
        InboxWork((running, waiting), (done, failed), back=HERE),
        (
            ("Not rendered yet", _rendering("never-rendered")),
            (
                "Waiting its turn",
                _rendering(
                    "waiting", place="Next", said="Rendering BM-DEMO, waiting", off=HERE, back=HERE
                ),
            ),
            (
                "Rendering",
                _rendering(
                    "running",
                    place="Runs now",
                    said="Rendering BM-DEMO, running",
                    last="rendering, never rendered",
                ),
            ),
            ("When it failed", _rendering("failed", button="Try again", failed=FAILED)),
        ),
        _rendering("pruned"),
    )


def _ideas() -> IdeaParts:
    def item(n: int, kind: str, status: str, **more: object) -> IdeaItem:
        found = IdeaItem(
            n,
            kind,
            f"made-up-{n}",
            f"A made-up {views.IDEA_KINDS[kind].lower()}",
            "What it is, and why." if n % 2 else "",
            views.IDEA_STATUS[status],
            "A new benchmark in Demo drums" if kind == ideas.BENCHMARK else "A new project",
            "",
            *WHEN,
        )
        return replace(found, **more)  # type: ignore[arg-type]

    refused = IdeaWent(
        "Not saved: An id here looks like BM-DRUM-01.",
        ideas.BENCHMARK,
        "made-up",
        {"ref": "An id here looks like BM-DRUM-01."},
        {"title": "Half-time shuffle", "notes": "", "ref": "drums 1"},
    )
    form = views.idea_form(ideas.PROJECT, "", HERE)
    return IdeaParts(
        (
            item(1, ideas.PROJECT, ideas.OPEN, drop=HERE),
            item(2, ideas.BENCHMARK, ideas.OPEN, drop=HERE, just_added=True),
            item(3, ideas.PROJECT, ideas.BUILT, href=HERE),
            item(4, ideas.BENCHMARK, ideas.DROPPED, dropped=WHEN[0], undo=HERE),
            item(5, ideas.PROJECT, ideas.DROPPED, undo=HERE, just_dropped=True),
        ),
        (
            ("A form to add one", replace(form, action=HERE)),
            (
                "One that was refused",
                replace(
                    views.idea_form(ideas.BENCHMARK, "made-up", HERE, refused, "BM-DRUM-04"),
                    action=HERE,
                ),
            ),
        ),
    )


def _findings() -> tuple[health.FindingRow, ...]:
    return (
        health.FindingRow(
            "component:renoise",
            health.STATES[doctor.Status.FAIL][0],
            "Renoise not found (renders and songs)",
            "mph install renoise",
            True,
        ),
        health.FindingRow(
            "secrets:freesound",
            health.STATES[doctor.Status.WARN][0],
            "No Freesound key: downloads are off",
            "mph secrets set freesound",
            True,
        ),
        health.FindingRow(
            "component:ffmpeg", health.STATES[doctor.Status.OK][0], "ffmpeg 7.1", "", False
        ),
        health.FindingRow(
            "source:library",
            health.STATES[doctor.Status.SKIP][0],
            "Not checked: no sources configured",
            "",
            False,
        ),
    )


def _tone(key: str, label: str) -> Playable:
    return Playable(DEMO_PLAY.src, label, "/components", key=key)


def _sounds() -> SoundParts:
    moved = views.Gone(
        views.SCAN,
        "This sample from your library isn't where the catalogue last saw it. "
        "If it moved, scan the library again:",
        sounds.SCAN,
    )
    emptied = views.Gone(
        views.REFRESH,
        "mph made this sound. The cache was emptied and no stash keeps it, so make it again:",
        sounds.REFRESH,
    )
    kick, loop = (
        _tone("made-up-kick", "made-up kick.wav"),
        _tone("made-up-loop", "made-up loop.wav"),
    )
    song = Step("c" * 64, "made-up song.wav", "", "/components", _tone("song", "song"), None, False)
    drums = replace(
        song,
        digest="b" * 64,
        name="The drums of made-up song.wav",
        recipe="stems(model=htdemucs_ft, part=drums)",
        play=None,
        gone=emptied,
        inputs=(song,),
    )
    cut = replace(
        drums,
        digest="a" * 64,
        name="0 to 0.5 s of the drums of made-up song.wav",
        recipe="trim(start=0, end=0.5)",
        play=_tone("cut", "cut"),
        gone=None,
        here=True,
        inputs=(drums,),
    )
    found = Crumb("made-up song.wav", "/components")
    return SoundParts(
        (
            Filter("q", "Words", "kick", hint="In its name, its folders or its labels"),
            Filter("role", "Role", "kick", choices=(("", "Any role"), ("kick", "kick"))),
            Filter("bpm", "Tempo (BPM)", "124", hint="Half and double time match too", number=True),
            Filter("key", "Key", "purple", "“purple” isn't a key.", "Such as Am, F# or Ab minor"),
        ),
        (
            SoundHit(
                "d" * 64,
                kick.label,
                "/components",
                "Made-up Kit / Kicks",
                ("kick", "one-shot", "0.3 s", "-13.9 LUFS"),
                "kick, from its folders, 100% sure; “kick” in its name",
                "your own recording",
                kick,
            ),
            SoundHit(
                "e" * 64,
                "made-up shaker.wav",
                "/components",
                "Made-up Kit",
                ("shaker", "one-shot"),
                "",
                "your own recording",
                None,
                moved,
            ),
        ),
        (
            MadeRow(
                "f" * 64,
                loop.label,
                "trim(start=0, end=1.94)",
                "/components",
                (found,),
                "1.94 s",
                "17 Dec 2026, 15:20",
                "2026-12-17T14:20:00+00:00",
                "picks",
                loop,
                None,
            ),
            MadeRow(
                "0" * 64,
                "The vocals of made-up song.wav",
                "stems(model=htdemucs_ft, part=vocals)",
                "/components",
                (found,),
                "3.9 s",
                "17 Dec 2026, 15:10",
                "2026-12-17T14:10:00+00:00",
                "",
                None,
                emptied,
            ),
        ),
        cut,
        json.dumps(
            [
                {
                    "src": kick.src,
                    "label": kick.label,
                    "href": "/components",
                    "key": kick.key,
                    "level": 1,
                },
                {
                    "src": loop.src,
                    "label": loop.label,
                    "href": "/components",
                    "key": loop.key,
                    "level": 0.5,
                },
            ]
        ),
        (("made-up-1", cut.name, ""), ("made-up-2", loop.label, "18 Dec 2026, 17:05")),
    )


def _stems() -> tuple[tuple[str, str, views.Stems], ...]:
    def asked(take: str, **more: object) -> views.Stems:
        part = _rendering(take, renders.STEMS, **{"button": "Render stems", **more})
        return views.Stems("This is a trial: its master alone.", part)

    going = {"place": "Runs now", "said": "Rendering the stems of BM-DEMO, going"}
    return (
        ("A take whose stems weren't rendered", "trial", asked("trial")),
        ("While they are rendered", "going", asked("going", **going)),
        (
            "When this checkout can't render them",
            "elsewhere",
            views.Stems("This is a trial: its master alone. This checkout can't render it."),
        ),
    )


def view() -> ComponentsView:
    tab = TakeTab(
        "renoise",
        "the take made in Renoise",
        "/components?take=renoise",
        True,
        True,
        False,
        (Badge("ok", "resolved"),),
        4,
        DEMO_PLAY,
    )
    return ComponentsView(
        views.Frame("Components"),
        (
            Badge("ok", "measurements pass"),
            Badge("bad", "measurements fail"),
            Badge("mid", "unresolved", "agents work on it"),
            Badge("none", "not rendered"),
        ),
        DEMO_PLAY,
        tuple(range(ratings.MOST + 1)),
        (
            tab,
            TakeTab("supercollider", "", "/components?take=sc", False, True, False, (), None, None),
            TakeTab("synth-kit", "", "/components?take=kit", False, True, True, (), None, None),
            TakeTab(
                "fresh-take", "", "/components?take=fresh", False, False, False, (), None, None
            ),
        ),
        Measurements(
            ("renoise", "supercollider"),
            (
                MeasureRow("Timing", "≤ 5 ms", (Cell("1.2", True), Cell("7.9", False, "hat late"))),
                MeasureRow("Swing", "", (Cell("54", True, "", "54 to 58"), None)),
            ),
        ),
        (
            ("A take not rated yet", _form("fresh", 0, None, clears=False)),
            ("A take with its own rating", _form("rated", 4, ratings.RESOLVED, clears=True)),
            ("A save that worked", _form("saved", 3, None, clears=True, said="Saved.")),
            (
                "A save that failed",
                _form("failed", 0, None, clears=False, error=ratings.NO_RATING),
            ),
        ),
        (
            HistoryLine(
                4,
                views.stars_text(4),
                "resolved",
                "18 Dec 2026, 17:05",
                "2026-12-18T16:05:00+00:00",
                "Tight.",
                (),
            ),
            HistoryLine(
                2,
                views.stars_text(2),
                "unresolved by its stars",
                "17 Dec 2026, 09:30",
                "2026-12-17T08:30:00+00:00",
                "",
                ("for every take", "an earlier render"),
            ),
        ),
        _ideas(),
        _work(),
        _findings(),
        _release(),
        _sounds(),
        "mph bench render BM-DEMO-01 --variant renoise",
        views.Gone(
            views.RENDER,
            "A sound isn't on disk now. Render the take again to make it:",
            "mph bench render BM-DEMO-01 --variant renoise --stems --force-rerender",
        ),
        _stems(),
        "Nothing here yet.",
        "Something went wrong, and this says what to do.",
    )


TONE_RATE = 22050


def tone(seconds: float = 1.0, hz: float = 440.0, level: float = 0.1) -> bytes:
    """A quiet sine tone as a WAV file, made in memory: the repo holds no audio."""
    frames = int(TONE_RATE * seconds)
    samples = (
        int(level * 32767 * math.sin(2 * math.pi * hz * n / TONE_RATE)) for n in range(frames)
    )
    out = io.BytesIO()
    with wave.open(out, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(TONE_RATE)
        wav.writeframes(b"".join(struct.pack("<h", s) for s in samples))
    return out.getvalue()
