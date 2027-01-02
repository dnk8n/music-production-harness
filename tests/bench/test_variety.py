"""How much the drums change within a phrase (spec/components/benchmarks.md, REQ-BEN-29)."""

from __future__ import annotations

import pytest

from mph.bench import score, variety

FOUR = "X . . . X . . . X . . . X . . ."
PUSHED = "X . . . X . . . X . . . X . g ."
EMPTY = " ".join("." * 16)


def drums(bars: int = 8, *, sections: str = "", **grids: str) -> score.Score:
    text = f'id = "BM-OWN-00"\nbpm = 120\nbars = {bars}\n{sections}' + "".join(
        f'\n[voices.{name}]\ngrid = "{grid}"\nsound = {{ role = "hat" }}\n'
        for name, grid in grids.items()
    )
    return score.load_text(text)


def measured(loaded: score.Score) -> dict[str, object]:
    return variety.of(loaded, score.events(loaded))


@pytest.mark.req("REQ-BEN-29")
@pytest.mark.parametrize(
    ("grid", "different", "in_a_row"),
    [
        (FOUR, 1.0, 8.0),  # a loop
        (f"{FOUR} | {PUSHED}", 2.0, 1.0),
        (" | ".join([FOUR] * 3 + [PUSHED]), 2.0, 3.0),
        (" | ".join([FOUR] * 7 + [PUSHED]), 2.0, 7.0),  # a loop with a fill at its end
        (FOUR.replace("X", "x"), 1.0, 8.0),
    ],
)
def test_a_phrase_has_as_many_bars_as_it_has_different_ones(
    grid: str, different: float, in_a_row: float
) -> None:
    found = measured(drums(kick=grid))
    assert (found["phrases"], found["different_bars"]) == (1, different)
    assert found["same_bar_in_a_row"] == in_a_row


@pytest.mark.req("REQ-BEN-29")
def test_a_bar_is_what_all_the_drums_strike_in_it_however_loud() -> None:
    quiet = FOUR.replace("X", "x", 1)
    assert measured(drums(kick=f"{FOUR} | {quiet}"))["different_bars"] == 1.0
    both = drums(kick=f"{FOUR} | {PUSHED}", hat=" | ".join([FOUR, FOUR, PUSHED, PUSHED]))
    assert measured(both)["different_bars"] == 4.0  # two of the kick's over two of the hat's


@pytest.mark.req("REQ-BEN-29")
@pytest.mark.req("REQ-BEN-20")
def test_it_says_what_was_written_and_what_chance_played() -> None:
    loaded = drums(kick=FOUR, chh="x x x x x x x x x x x x x x x x")
    loose = score.load_text(
        'id = "BM-OWN-00"\nbpm = 120\nbars = 8\n'
        '[voices.chh]\ngrid = "x x x x x x x x x x x x x x x x"\ndrop = 0.5\n'
        'sound = { role = "hat" }\n'
    )
    assert measured(loaded)["different_bars_played"] == 1.0
    found = measured(loose)
    assert found["different_bars"] == 1.0
    assert isinstance(found["different_bars_played"], float)
    assert found["different_bars_played"] > 6  # half its hits are missed, others in each bar


@pytest.mark.req("REQ-BEN-29")
def test_phrases_are_counted_from_where_each_section_starts() -> None:
    sections = (
        "sections = ["
        '{ name = "intro", bars = [1, 4], play = ["kick"] }, '
        '{ name = "groove", bars = [5, 20], play = ["kick"] }, '
        '{ name = "out", bars = [21, 24], play = ["hat"] }]\n'
    )
    loaded = drums(24, sections=sections, kick=" | ".join([FOUR] * 4 + [PUSHED] * 4), hat=FOUR)
    found = measured(loaded)
    assert found["phrases"] == 2  # the groove's two: the others are too short for one
    assert found["different_bars"] == 2.0


@pytest.mark.req("REQ-BEN-29")
def test_a_take_without_a_phrase_of_drums_says_nothing() -> None:
    assert measured(drums(4, kick=FOUR)) == {}  # no longer than a few bars
    assert measured(drums(8, kick=f"{FOUR} | {EMPTY}")) == {}  # silent in every other


@pytest.mark.req("REQ-BEN-29")
def test_deans_loved_tracks_change_and_the_take_that_didnt_move_is_one_bar() -> None:
    """Dean, 2027-01-01, of a version of the Jersey garage shuffle at 2 stars: "Don't repeat
    the same bar over and over for a phrase, make some variation"."""
    loved = [score.load(name) for name in ("BM-RAVE-01", "BM-RAVE-02", "BM-ACL-05")]
    shuffle = score.load("BM-DRUM-02")
    assert measured(shuffle)["different_bars"] == 1.0
    assert measured(shuffle)["different_bars_played"] == 1.0
    for track in loved:
        found = measured(track)["different_bars"]
        assert isinstance(found, float) and found > 4, track.id
