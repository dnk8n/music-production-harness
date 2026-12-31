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

from mph.app import sounds, views
from mph.app.finalize import DRAWN, Cover, Field, Pull, Result, Small, Work
from mph.app.sounds import Filter, MadeRow, SoundHit, Step
from mph.app.views import (
    Badge,
    Cell,
    Crumb,
    HistoryLine,
    IdeaRow,
    Measurements,
    MeasureRow,
    Playable,
    RatingForm,
    TakeTab,
)
from mph.bench import ratings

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
    sounds: SoundParts
    command: str
    gone: views.Gone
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
    )
    refused = replace(
        done,
        notes=("The cover is 1000 x 1000 pixels, and Bandcamp takes 1400 x 1400 or more.",),
        unsafe=("its artwork is a progressive JPEG, which older players can't show",),
        pull=Pull("", "gh isn't signed in: run `gh auth login`", failed=True),
        tags="",
        credits="",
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
        Work("release", "Making the release", "drawing cover 2 at full size", "/components"),
        (("One that went well", "done", done), ("One with problems", "refused", refused)),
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
                "made here",
                kick,
            ),
            SoundHit(
                "e" * 64,
                "made-up shaker.wav",
                "/components",
                "Made-up Kit",
                ("shaker", "one-shot"),
                "",
                "made here",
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
        _sounds(),
        "mph bench render BM-DEMO-01 --variant renoise",
        views.Gone(
            views.RENDER,
            "A sound isn't on disk now. Render the take again to make it:",
            "mph bench render BM-DEMO-01 --variant renoise --stems --force-rerender",
        ),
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
