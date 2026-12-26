"""Rave roots, two whole tracks made the way rave records were (spec/tracks/rave-roots.md).

What both promise: the form their spec draws, a sub with nothing but a kick beside it, a
drop that is one note alone, and everyone who made a recording named on the project's
page. That they pass every check with and without their recordings is measured with the
real SuperCollider (the README's "What was measured"; a minute or two each).
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from mph.bench import projects, score
from mph.bench.score import Voice

FOLDER = projects.EXAMPLES / "rave-roots"
SPEC = Path(__file__).parents[2] / "spec" / "tracks" / "rave-roots.md"
BOTH = ("BM-RAVE-01", "BM-RAVE-02")
ROW = re.compile(r"^\| (\d+)-(\d+) \| ([a-z ]+) \|", re.MULTILINE)
LOW_HZ = 80  # under this there is a kick and the sub, and nothing else
LOW = {"mph_sub", "mph_kick909"}


@pytest.mark.req("REQ-BEN-04")
@pytest.mark.req("REQ-TRK-01")
@pytest.mark.parametrize("benchmark", BOTH)
def test_its_sections_are_the_ones_its_spec_draws(benchmark: str) -> None:
    text = SPEC.read_text("utf-8")
    own = text[text.index(f"### {benchmark}:") :].split("\n### ")[0]
    drawn = [(name, (int(a), int(b))) for a, b, name in ROW.findall(own)]
    loaded = score.load(benchmark)
    assert drawn == [(s.name, (s.first, s.last)) for s in loaded.sections]
    assert drawn[-1][1][1] == loaded.bars and f"{loaded.bpm:g} BPM" in own
    title = re.search(rf"^### {benchmark}: (.+)$", text, re.MULTILINE)
    assert title is not None and title[1] == loaded.title


def _lowest(voice: Voice) -> float:
    """How low a voice's own high-pass lets it reach, at its lowest."""
    assert voice.strip is not None
    lane = voice.strip.lane("highpass")
    return min(hz for _, hz in lane.points) if lane else voice.strip.highpass or 0.0


@pytest.mark.req("REQ-BEN-28")
@pytest.mark.parametrize("benchmark", BOTH)
def test_only_a_kick_sounds_beside_the_sub(benchmark: str) -> None:
    loaded = score.load(benchmark)
    low = {v.name for v in loaded.voices if _lowest(v) < LOW_HZ}
    # The jungle's own break brings its kick with it.
    assert {v.sound.synth for v in loaded.voices if v.name in low - {"break"}} == LOW
    assert loaded.mastering is not None and loaded.mastering.mono_below == 120


@pytest.mark.req("REQ-BEN-28")
@pytest.mark.parametrize(("benchmark", "drop"), [("BM-RAVE-01", 17), ("BM-RAVE-02", 9)])
def test_the_drop_is_one_falling_note_with_no_other_bass(benchmark: str, drop: int) -> None:
    """Two notes of one pitch at once partly cancel, so the line waits a bar."""
    loaded = score.load(benchmark)
    assert dict(loaded.voice("boom").params)["drop"] == 24
    struck = {(e.voice, e.step // 16 + 1) for e in score.events(loaded)}
    falls = [bar for voice, bar in struck if voice == "boom"]
    assert drop in falls
    for voice in (v for v in loaded.voices if v.sound.role == "sub" and v.name != "boom"):
        assert not [b for b in falls if (voice.name, b) in struck and _up(voice, b)], voice.name


def _up(voice: Voice, bar: int) -> bool:
    """Whether a voice's fader is up halfway through a bar."""
    assert voice.strip is not None
    lane = voice.strip.lane("level")
    return lane is None or _at(lane.points, bar + 0.5) > -60


def _at(points: tuple[tuple[float, float], ...], bar: float) -> float:
    """A lane's value partway through a bar: the line between the points round it."""
    before = [p for p in points if p[0] <= bar]
    after = [p for p in points if p[0] > bar]
    if not before or not after:
        return (before or after)[-1 if before else 0][1]
    (a, x), (b, y) = before[-1], after[0]
    return x + (y - x) * (bar - a) / (b - a)


@pytest.mark.req("REQ-PRJ-02")
@pytest.mark.req("REQ-BEN-16")
@pytest.mark.parametrize("project", ["acid-clave", "rave-roots"])
def test_everyone_who_made_a_recording_is_named_on_the_projects_page(project: str) -> None:
    """Some of them ask for credit, and a page that leaves one out breaks their licence."""
    page = (projects.EXAMPLES / project / "README.md").read_text("utf-8")
    owner = projects.current().find(project)
    pinned = {v.sound.source for b in owner.scores for v in score.load(b).voices if v.sound.hash}
    assert pinned and all(source.startswith("freesound ") for source in pinned)
    for source in sorted(pinned):
        number = source.removeprefix("freesound ")
        assert f"[{number}](https://freesound.org/s/{number}/)" in page, source


@pytest.mark.req("REQ-BEN-25")
@pytest.mark.parametrize("benchmark", BOTH)
def test_a_recorded_chord_says_which_notes_it_holds(benchmark: str) -> None:
    """So that a synth in its place plays the same harmony."""
    pinned = [v.sound for v in score.load(benchmark).voices if v.sound.root]
    chords = {s.source: s.chord for s in pinned if "chord" in s.why}
    assert chords and all(chord or source.endswith(" 307100") for source, chord in chords.items())
