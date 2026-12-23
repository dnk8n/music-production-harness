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
from dataclasses import dataclass

from mph.app import views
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
from mph.bench import ratings

DEMO_PLAY = Playable(
    "/components/tone.wav", "A made-up take", "/components", 0.71, 1.0, "BM-DEMO", "a"
)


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
