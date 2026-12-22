"""What a brief's knobs do over a track's sections (spec/components/briefs.md:
REQ-ASM-13)."""

from __future__ import annotations

import math

import pytest

from mph.brief import brief, turns
from mph.brief.brief import BriefError, Raw
from mph.brief.turns import Knob, Turns


def read(name: str, raw: object, table: str = "acid") -> Raw:
    """A knob as mph reads it from a brief."""
    fields = {"level": 1, "styles": {"house": 1}, "knobs": {table: {name: raw}}}
    return brief.parse("mine", fields).knobs[table][name]


def placed(name: str, raw: object, first: int, last: int) -> Knob:
    return turns.placed(name, read(name, raw), first, last)


# --- as a brief writes it ----------------------------------------------------------------


@pytest.mark.req("REQ-ASM-13")
@pytest.mark.parametrize(
    ("raw", "found"),
    [
        (300, 300.0),
        ((300,), 300.0),
        # Values are spread evenly from the section's first bar to its end.
        ((300, 900), ((9, 300), (17, 900))),
        ((300, 900, 600), ((9, 300), (13, 900), (17, 600))),
        # Points count their bars from the section's first, and hold at each end.
        (((1, 300), (5, 900)), ((9, 300), (13, 900), (17, 900))),
        (((3, 300), (9, 900)), ((9, 300), (11, 300), (17, 900))),
        # A bar with two points jumps there.
        (((1, 300), (5, 300), (5, 900)), ((9, 300), (13, 300), (13, 900), (17, 900))),
        # A half bar is a half bar, and points past the end are where it is heading.
        (((1, 300), (2.5, 900)), ((9, 300), (10.5, 900), (17, 900))),
        (((1, 100), (17, 900)), ((9, 100), (17, 300))),  # half way there, in octaves
        # Points that all say the same don't turn it.
        (((1, 300), (4, 300)), 300.0),
    ],
)
def test_a_knob_holds_turns_evenly_or_goes_from_point_to_point(raw: object, found: Knob) -> None:
    assert placed("cutoff", raw, 9, 16) == found


@pytest.mark.req("REQ-ASM-13")
@pytest.mark.parametrize(
    ("name", "raw", "said"),
    [
        ("cutoff", (300, (2, 900)), "mixes values with"),
        ("cutoff", ((4, 300), (2, 900)), "go in order of their bars, from bar 1"),
        ("cutoff", ((0, 300), (2, 900)), "go in order of their bars, from bar 1"),
        ("cutoff", ((math.nan, 300), (2, 900)), "go in order of their bars, from bar 1"),
        # A frequency turns in octaves, and there are none from nothing.
        ("cutoff", (0, 900), "needs a frequency from 10 to 30000 Hz, not 0"),
        ("cutoff", ((1, 300), (9, -5)), "needs a frequency from 10 to 30000 Hz, not -5"),
        ("highpass", 40000, "needs a frequency from 10 to 30000 Hz, not 40000"),
        ("decay", math.nan, "needs a number, not nan"),
        ("decay", (0.1, math.inf), "needs a number, not inf"),
    ],
)
def test_a_knob_that_cant_be_read_is_explained(name: str, raw: object, said: str) -> None:
    with pytest.raises(BriefError, match=said) as caught:
        read(name, raw)
    assert f"[knobs.acid] {name}" in str(caught.value)


@pytest.mark.req("REQ-ASM-13")
def test_a_send_can_be_shut() -> None:
    assert placed("echo", (-math.inf, 0), 9, 16) == ((9, -math.inf), (17, 0))


# --- over the sections it plays in -------------------------------------------------------


@pytest.mark.req("REQ-ASM-13")
def test_a_knob_rests_where_its_part_left_it_in_a_section_that_doesnt_set_it() -> None:
    rise = placed("cutoff", (300, 900), 9, 16)
    played = Turns(((1, 8, {}), (9, 16, {"cutoff": rise}), (17, 24, {})))
    assert played.names == ("cutoff",)
    assert played.over("cutoff", 400.0) == (
        *((1, 400), (9, 400)),
        *((9, 300), (17, 900)),  # it jumps where the section starts, and where it ends
        *((17, 400), (25, 400)),
    )


@pytest.mark.req("REQ-ASM-13")
def test_a_knob_stays_put_while_its_voice_is_away() -> None:
    rise = placed("cutoff", (300, 900), 1, 8)
    played = Turns(((1, 8, {"cutoff": rise}), (17, 24, {"cutoff": 500.0})))
    assert played.over("cutoff", 400.0) == ((1, 300), (9, 900), (17, 900), (17, 500), (25, 500))


@pytest.mark.req("REQ-ASM-13")
def test_sections_that_carry_on_from_each_other_leave_no_jump() -> None:
    """Three bars at one value are its first and its last."""
    first, then = placed("q", (300, 900), 1, 8), placed("q", (900, 300), 9, 16)
    played = Turns(((1, 8, {"q": first}), (9, 16, {"q": then}), (17, 20, {}), (21, 24, {})))
    assert played.over("q", 300.0) == ((1, 300), (9, 900), (17, 300), (25, 300))
    held = Turns(((1, 8, {"q": 300.0}), (9, 16, {})))
    assert held.over("q", 300.0) == 300.0  # and one that never moves is a number


@pytest.mark.req("REQ-ASM-13")
def test_a_part_of_a_turn_starts_and_ends_where_the_whole_one_is_then() -> None:
    whole = placed("q", (0, 100), 1, 16)
    assert turns.between(whole, "q", 5, 8) == ((5, 25), (9, 50))
    sweep = placed("cutoff", (100, 1600), 1, 16)  # a frequency turns in octaves
    assert turns.between(sweep, "cutoff", 5, 8) == ((5, 200), (9, 400))
    jumps = placed("q", ((1, 0), (9, 80), (9, 10)), 1, 16)
    assert turns.between(jumps, "q", 5, 8) == ((5, 40), (9, 80))  # before the jump at bar 9
    assert turns.between(jumps, "q", 9, 16) == ((9, 10), (17, 10))
    assert turns.between(7.0, "q", 5, 8) == 7.0


# --- in a score and in words -------------------------------------------------------------


@pytest.mark.req("REQ-ASM-13")
def test_a_turn_is_written_as_a_score_has_it_and_said_in_words() -> None:
    knob = ((1.0, 300.0), (5.33333, 900.25), (9.0, 400.0))
    assert turns.written(knob) == [[1, 300], [5.3333, 900.25], [9, 400]]
    assert turns.said("cutoff", 900.0) == "cutoff at 900"
    assert turns.said("cutoff", knob) == "cutoff turning between 300 and 900.25"
    assert turns.said("cutoff", knob[:2]) == "cutoff turning from 300 to 900.25"
    assert turns.said("cutoff", knob[1:]) == "cutoff turning from 900.25 to 400"
