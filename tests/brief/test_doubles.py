"""A line that follows another role's (spec/components/briefs.md, REQ-ASM-19)."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import pytest

from mph.brief import doubles, explain, forms, harmony, together
from mph.brief.assembly import Assembly, Voice, closest
from mph.parts.registry import Follows, Part
from tests.brief import samples
from tests.brief.samples import grid, line, registry_of, sound

SON = "x . . x . . x . . . x . x . . ."  # a clave
SUB = ("F1 - - - G#1 - - - C2 - - - D#2 - - -", "x - - . X - - . x - - . x - - .")
OVER = ("F2 - - - G#2 - - - C3 - - - D#3 - - -", "x - . . x . . . x - . . x - . .")
ANOTHER = ("C2 - - C2 - - D#2 - - - G1 - - - - -", "x - . x - . x - - . x - - - . .")
PLAYS = ["groove 16: kick sub reese"]


def reese(name: str = "over", *rows: str, octaves: int = 1, **fields: Any) -> Part:
    follows = Follows("sub", octaves)
    return line("reese", name, *(rows or OVER), **{"follows": follows, **fields})


def parts(*patterns: Part) -> list[Part]:
    """A groove with these patterns, and a sound for each role they may have."""
    sounds = [
        sound(role, "x", synth, pitched=True)
        for role, synth in (("sub", "mph_sub"), ("reese", "mph_reese"), ("bleep", "mph_bleep"))
    ]
    return [*samples.groove(), *sounds, *patterns]


def voice(made: Assembly, name: str) -> Voice:
    return next(v for v in made.voices if v.name == name)


# --- whose line it plays ------------------------------------------------------------------


@pytest.mark.req("REQ-ASM-19")
def test_it_plays_the_line_of_the_track_it_is_in() -> None:
    """The notes, rhythm and accents of this track's sub, an octave up, each no longer
    than the longest of its own."""
    sub = line("sub", "other", *ANOTHER, take="other")
    made = samples.assembled(registry_of(*parts(sub, reese())), form=PLAYS)
    found = voice(made, "reese")
    assert found.pattern.part.name == "over" and found.line is sub
    assert found.table["notes"] == harmony.transposed(sub.body, 12)["notes"]
    assert found.table["gate"] == "x - . x - . x - . . x - . . . ."  # two steps at most
    said = "plays the line of the sub, an octave over it"
    assert said in found.fitted and said in "\n".join(explain.lines(made))
    assert found.pattern.part.id in made.moved  # not as it was written


@pytest.mark.req("REQ-ASM-19")
def test_it_plays_as_it_was_written_beside_its_own_line_or_when_pinned_or_alone() -> None:
    own, other = line("sub", "own", *SUB), line("sub", "other", *ANOTHER)
    pin = {"reese": "pattern/reese/over"}
    for patterns, asked in (
        ((own, reese()), {"form": PLAYS}),
        ((other, reese()), {"form": PLAYS, "parts": pin}),
        ((reese(),), {"form": ["groove 16: kick reese"]}),
        ((reese(),), {"form": PLAYS}),  # the sub is left out, for want of a pattern
    ):
        found = voice(samples.assembled(registry_of(*parts(*patterns)), **asked), "reese")
        assert found.line is None and found.table["gate"] == OVER[1]


@pytest.mark.req("REQ-ASM-12")
@pytest.mark.req("REQ-ASM-19")
def test_it_plays_in_the_rhythm_that_the_track_gave_the_line() -> None:
    """Even beside the line it was written with, once that one has another rhythm."""
    own = [line("bass", "own", *SUB), reese(follows=Follows("bass", 1)), grid("clave", "son", SON)]
    there = [p for p in parts(*own) if p.id != "pattern/bass/rolling"]
    made = samples.assembled(registry_of(*there), form=["groove 16: kick bass reese"])
    bass, found = voice(made, "bass"), voice(made, "reese")
    assert bass.rhythm is not None and bass.table["gate"] != SUB[1]
    struck = [[s in "xX" for s in row.split()] for row in (bass.table["gate"], found.table["gate"])]
    assert struck[0] == struck[1]
    assert found.table["notes"] == harmony.transposed(bass.table, 12)["notes"]


@pytest.mark.req("REQ-ASM-19")
def test_it_follows_what_plays_in_its_section_or_else_what_plays_first() -> None:
    own, other = line("sub", "own", *SUB), line("sub", "other", *ANOTHER)
    made = samples.assembled(
        registry_of(*parts(own, other, reese(octaves=2))),
        form=["air 8: kick reese", "groove 8: kick sub reese", "drop 8: kick sub reese"],
        parts={"sub": "pattern/sub/own", "drop": {"sub": "pattern/sub/other"}},
    )
    plays = {v.name: v.line and v.line.name for v in made.voices if v.role == "reese"}
    assert plays == {"reese": "own", "reese_drop": "other"}


@pytest.mark.req("REQ-ASM-19")
def test_one_that_follows_a_follower_plays_what_that_one_does() -> None:
    """And two that follow each other, which say nothing, both play as they were written."""
    other = line("sub", "other", *ANOTHER)
    bleep = line("bleep", "up", *OVER, follows=Follows("reese", 1))
    plays = ["groove 16: kick sub reese bleep"]
    made = samples.assembled(registry_of(*parts(other, reese(), bleep)), form=plays)
    assert voice(made, "bleep").table["notes"] == harmony.transposed(other.body, 24)["notes"]
    each = reese("round", follows=Follows("bleep", 1))
    made = samples.assembled(registry_of(*parts(each, bleep)), form=["groove 16: reese bleep"])
    assert [v.table["gate"] for v in made.voices] == [OVER[1]] * 2


# --- what it says of the track ------------------------------------------------------------


@pytest.mark.req("REQ-ASM-09")
@pytest.mark.req("REQ-ASM-19")
def test_it_moves_to_the_tracks_key_with_the_line_it_plays() -> None:
    """Its own key says nothing, and it isn't heard when the track's is found."""
    sub = line("sub", "other", *ANOTHER, key="C minor")
    high = reese(key="A minor")
    made = samples.assembled(registry_of(*parts(sub, high)), form=PLAYS, key="D minor")
    assert voice(made, "sub").table["notes"].startswith("D2 - - D2")
    assert voice(made, "reese").table["notes"].startswith("D3 - - D3")
    assert made.moved >= {sub.id, high.id}


@pytest.mark.req("REQ-ASM-18")
@pytest.mark.req("REQ-ASM-19")
def test_it_goes_as_well_as_the_line_it_follows() -> None:
    """Written a semitone over what the track plays, it plays the sub's line there."""
    held = "x" + " -" * 15
    sour, sub = (
        line(role, "held", " ".join([note] * 16), held, key="C minor", **fields)
        for role, note, fields in (
            ("reese", "C#3", {"follows": Follows("sub", 1)}),
            ("sub", "C2", {}),
        )
    )
    work = samples.work(registry_of(sub, sour), key="C minor")
    work.lines += [sub, replace(sub, id="pattern/bass/held", role="bass")]
    for plays, worth in ((PLAYS, 1.0), (["groove 16: kick bass reese"], 0.0)):
        work.sections = forms.written(plays)
        assert together.line(work, sour) == worth


@pytest.mark.req("REQ-ASM-12")
@pytest.mark.req("REQ-ASM-19")
def test_it_is_nobodys_beat_where_the_track_has_the_line_it_follows() -> None:
    """Dean's own reese says nothing more of whose track it is than the sub does, and by
    itself it is a line of Dean's as any other is."""
    own, other = line("sub", "own", *SUB, take="hit"), line("sub", "other", *ANOTHER)
    high = reese(take="hit")
    for sub, plays, pins, roles in (
        (own, PLAYS, {}, ("sub",)),
        (other, PLAYS, {}, ()),
        (other, ["groove 16: kick reese"], {}, ("reese",)),
        (other, PLAYS, {"reese": high.id}, ("reese",)),  # as it was written
    ):
        made = samples.assembled(registry_of(*parts(sub, high)), form=plays, parts=pins)
        named, shared = closest(made.brief, made.voices)
        assert (shared if named == "BM-HIT-00" else ()) == roles


# --- how it is played ---------------------------------------------------------------------


@pytest.mark.req("REQ-ASM-19")
def test_a_note_held_over_the_end_lets_go_where_it_should() -> None:
    """A gate goes round: the last note's hold may be the first steps of the next round."""
    short = reese("short", "F2 - - -", "x - . .")
    line_ = {"notes": "F1 - - - - - G1 -", "gate": "- - . x - - - -"}
    over = doubles.played(short, line_)
    assert over == {"notes": "F2 - - - - - G2 -", "gate": ". . . x - . . ."}
    long = reese("long", "F2 - - -", "- . . x")  # two steps, over its end
    assert doubles.played(long, line_)["gate"] == ". . . x - . . ."
    assert doubles.longest("x - - - | - - - -") == 8  # held all the way round
    assert doubles.longest(". . . .") == 0


@pytest.mark.req("REQ-PRT-03")
@pytest.mark.req("REQ-ASM-19")
def test_a_line_is_anothers_when_it_strikes_every_note_of_it_octaves_up() -> None:
    sub = {"notes": SUB[0], "gate": SUB[1]}
    for octaves in (0, 1, 3):
        assert harmony.over(harmony.transposed(sub, 12 * octaves), sub) == octaves
    for other in (
        harmony.transposed(sub, 7),
        {**sub, "gate": "x - - . x - - . x - - . . x - ."},  # struck late, where no note is
        {**sub, "notes": "F2 - - - G#2 - - - C3 - - - F3 - - -"},
        {"notes": f"{SUB[0]} | {SUB[0]}", "gate": f"{SUB[1]} | {SUB[1]}"},
        {"grid": SON},
    ):
        assert harmony.over(other, sub) is None
    assert harmony.strokes_a_bar(sub) == 4
