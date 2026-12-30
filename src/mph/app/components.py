"""The Components view: every component Booth draws, in each of its states
(spec/components/companion-app.md, REQ-APP-11).

Made from fixed, made-up data, so Dean can judge the look without reading
code and the tests can scan every state for accessibility (REQ-APP-09).
"""

from __future__ import annotations

import io
import math
import struct
import wave
from collections.abc import Mapping
from dataclasses import dataclass, replace
from pathlib import Path

from mph.app import finalize_contents, views
from mph.app.finalize import DRAWN, Cover, Field, Pull, Result, Small
from mph.app.finalize_contents import LeftOut, Line, Table
from mph.app.jobs import Work
from mph.app.views import (
    Badge,
    Cell,
    HistoryLine,
    IdeaRow,
    Measurements,
    MeasureRow,
    Playable,
    RatingForm,
    TakeTab,
)
from mph.bench import contents, ratings
from mph.bench.contents import MADE, RECORDINGS, STEMS, Choice, Inside, Row

DEMO_PLAY = Playable(
    "/components/tone.wav", "A made-up take", "/components", 0.71, 1.0, "BM-DEMO", "a"
)
PICTURE = "/static/booth.svg"
TEMPO = "Tempo (BPM) is a number from 20 to 400"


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
class ComponentsView:
    frame: views.Frame
    badges: tuple[Badge, ...]
    play: Playable
    stars: tuple[int, ...]
    tabs: tuple[TakeTab, ...]
    measurements: Measurements
    forms: tuple[tuple[str, RatingForm], ...]
    history: tuple[HistoryLine, ...]
    ideas: tuple[IdeaRow, ...]
    release: ReleaseParts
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


def _stems() -> tuple[tuple[str, str, views.Stems], ...]:
    said, button = "This is a trial: its master alone.", "Render stems"
    going = Work("stems", "Rendering the stems of BM-DEMO-01 renoise", "", "/components")
    failed = "SuperCollider isn't installed"
    return (
        ("A take whose stems weren't rendered", "trial", views.Stems(said, button)),
        ("While they are rendered", "going", views.Stems(said, button, going)),
        ("When that failed", "failed", views.Stems(said, button, failed=failed)),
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
            Badge("idea", "idea"),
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
        (
            IdeaRow(
                1,
                "variant",
                "dub-chords",
                "Dub chords on the offbeat",
                "Like Basic Channel.",
                "2026-12-18",
                "2026-12-18T16:05:00+00:00",
            ),
        ),
        _release(),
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
