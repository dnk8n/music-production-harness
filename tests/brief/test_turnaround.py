"""A phrase comes round (spec/components/briefs.md, REQ-ASM-21)."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import pytest

from mph.bench.score import bars_of
from mph.brief import turnaround
from tests.brief import samples
from tests.brief.samples import BACKBEAT, EIGHTHS, FOUR, OFFBEATS, SIXTEENTHS, grid, registry_of

HAND = ". . x . . . X X . . x . . . X X"
GHOSTED = ". . g . X . . g . . . . X . . ."
PUSHED = "X . . . X . . . X . . . X . g ."
HELD_BACK = "X . . . . . x . . . X . . . . ."
FORM = ["groove 16"]


def turned(role: str, row: str, **more: Any) -> tuple[list[str], str]:
    """The bars a drum's grid is written out to, and how they turn."""
    body, said = turnaround.turned({"grid": row, **more}, role)
    return [" ".join(bar) for bar in bars_of(body["grid"])], said


# --- how each drum turns -----------------------------------------------------------------


@pytest.mark.req("REQ-ASM-21")
@pytest.mark.parametrize(
    ("role", "bar", "fourth", "eighth"),
    [
        # a soft push into the next bar, or a stroke that near to it left out
        ("kick", FOUR, PUSHED, PUSHED),
        ("kick", "X . . . . . x . . . X . . . x .", HELD_BACK, HELD_BACK),
        # a pickup, and then a fill
        ("clap", BACKBEAT, ". . . . X . . . . . . . X . . g", ". . . . X . . . . . . . X . g x"),
        ("snare", GHOSTED, f"{GHOSTED[:-1]}g", f"{GHOSTED[:-3]}g x"),
        # room for them at the end of the bar, and then a whole beat of it
        ("chh", SIXTEENTHS, f"{SIXTEENTHS[:-3]}. .", f"{SIXTEENTHS[:-7]}. . . ."),
        # soft strokes where the hand rested, over a beat and then over two
        ("conga", HAND, ". . x . . . X X . . x . g g X X", ". . x . . . X X g g x g g g X X"),
    ],
)
def test_a_bar_is_written_out_over_a_phrase_that_turns_at_its_fourth_and_eighth(
    role: str, bar: str, fourth: str, eighth: str
) -> None:
    bars, said = turned(role, bar)
    phrase = [bar, bar, bar, fourth, bar, bar, bar, eighth]
    assert bars == (phrase[:4] if fourth == eighth else phrase)  # no longer than it must be
    assert said


@pytest.mark.req("REQ-ASM-21")
def test_a_bar_in_triplets_turns_on_its_own_grid() -> None:
    assert turned("kick", "X . . X . . X . . X . .")[0][3] == "X . . X . . X . . X . g"
    hats = turned("chh", samples.TRIPLETS)[0]
    assert (hats[3], hats[7]) == ("x . x x . x x . x x . .", "x . x x . x x . x . . .")
    claps = turned("clap", ". . . X . . . . . X . .")[0]
    assert (claps[3], claps[7]) == (". . . X . . . . . X . g", ". . . X . . . . . X g x")


@pytest.mark.req("REQ-ASM-21")
@pytest.mark.parametrize(
    ("role", "row", "more"),
    [
        ("shaker", SIXTEENTHS, {}),  # what keeps time over the others goes on
        ("ohh", OFFBEATS, {}),
        ("kick", f"{FOUR} | {FOUR[:-3]}x .", {}),  # two bars go somewhere already
        ("chh", EIGHTHS, {"ramp": [0.4, 1.0]}),  # these count its strokes
        ("conga", HAND, {"velocities": [1.0, 0.8, 0.6, 1.0, 0.8, 0.6]}),
        ("clap", "x . . . . . . . . . . . . . . .", {}),  # no backbeat
        ("clap", ". . . . X . . . . . . . X . . x", {}),  # it picks up in every bar
        ("conga", "x . . . . . . . x x x x x x x x", {}),  # it has no rest left to fill
    ],
)
def test_what_moves_already_or_has_nothing_to_turn_plays_as_written(
    role: str, row: str, more: dict[str, Any]
) -> None:
    body = {"grid": row, **more}
    assert turnaround.turned(body, role) == (body, "")


@pytest.mark.req("REQ-ASM-21")
def test_a_drum_without_a_grid_has_no_bar_to_turn() -> None:
    assert turnaround.turned({"pulse": 8}, "chh") == ({"pulse": 8}, "")
    assert turnaround.loop({"pulse": 8}, "chh") == {"pulse": 8}


@pytest.mark.req("REQ-ASM-21")
@pytest.mark.req("REQ-PRT-05")
def test_a_bar_that_was_written_out_is_known_again_as_that_bar() -> None:
    for role, row in (("kick", FOUR), ("clap", BACKBEAT), ("chh", EIGHTHS), ("conga", HAND)):
        body = {"grid": row, "drop": 0.1}
        assert turnaround.loop(turnaround.turned(body, role)[0], role) == body
    other = {"grid": f"{FOUR} | {FOUR} | {FOUR} | {FOUR[:-3]}X ."}  # it turns in its own way
    assert turnaround.loop(other, "kick") == other
    assert turnaround.loop({"grid": FOUR}, "kick") == {"grid": FOUR}


# --- in a track --------------------------------------------------------------------------


def grids(**fields: Any) -> dict[str, list[list[str]]]:
    """The bars of each drum of a groove."""
    found = samples.assembled(registry_of(*samples.groove()), **{"form": FORM, **fields})
    tables = found.track["voices"].items()
    return {name: bars_of(table["grid"]) for name, table in tables if "grid" in table}


@pytest.mark.req("REQ-ASM-21")
def test_a_tracks_drums_turn_and_its_voices_say_how() -> None:
    found = samples.assembled(registry_of(*samples.groove()), form=FORM)
    assert {name: len(bars) for name, bars in grids().items()} == {
        "kick": 4,
        "clap": 8,
        "chh": 8,
        "ohh": 1,
    }
    said = {v.name: v.fitted for v in found.voices}
    assert "pushes out of every fourth bar with a soft stroke" in said["kick"]
    assert "picks up at the end of every fourth bar, and fills every eighth" in said["clap"]
    assert "leaves the end of every fourth bar open" in said["chh"]


@pytest.mark.req("REQ-ASM-21")
@pytest.mark.req("REQ-ASM-09")
def test_a_phrase_starts_with_its_section() -> None:
    """A groove that comes in at bar 7 has its fills in bars 14 and 22, not 8 and 16."""
    found = samples.assembled(registry_of(*samples.groove()), form=["intro 6: bass", "groove 16"])
    clap = bars_of(found.track["voices"]["clap"]["grid"])
    assert [n + 1 for n in range(22) if clap[n % 8][-1] == "x" and n >= 6] == [14, 22]


@pytest.mark.req("REQ-ASM-21")
def test_a_pattern_the_brief_pins_or_wants_as_written_is() -> None:
    pinned = grids(parts={"kick": "pattern/kick/four"})
    assert (len(pinned["kick"]), len(pinned["clap"])) == (1, 8)
    assert {len(bars) for bars in grids(played=False).values()} == {1}


@pytest.mark.req("REQ-ASM-21")
@pytest.mark.req("REQ-ASM-16")
def test_a_drum_a_track_already_had_goes_on_as_it_did() -> None:
    known = registry_of(*samples.groove())
    first = samples.assembled(known, form=FORM)
    assert first.drawn.parts["phrase kick pattern/kick/four"] == "turns"
    # a record from before mph turned them says nothing of how they went
    before = {k: v for k, v in first.drawn.parts.items() if not k.startswith("phrase ")}
    had = replace(first.drawn, parts=before, played=frozenset({"pattern/kick/four"}))
    kept = samples.again(known, had, form=FORM)
    assert kept.track["voices"]["kick"]["grid"] == FOUR
    assert len(bars_of(kept.track["voices"]["clap"]["grid"])) == 8  # this one is new to it
    assert samples.again(known, kept.drawn, form=FORM).track == kept.track
    new = grid("kick", "new", "X . . . . . x . . . X . . . x .", tags=("broken",))
    found = samples.again(
        registry_of(*known.parts.values(), new), kept.drawn, form=FORM, tags={"kick": ["broken"]}
    )
    assert len(bars_of(found.track["voices"]["kick"]["grid"])) == 4  # and so is this kick
