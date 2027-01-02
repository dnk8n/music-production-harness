"""An assembled track is played (spec/components/briefs.md, REQ-ASM-10)."""

from __future__ import annotations

import pytest

from mph.brief import feel
from mph.parts import registry
from mph.parts.registry import PATTERN, Part
from tests.brief import samples
from tests.brief.samples import (
    EIGHTHS,
    FOUR,
    OFFBEATS,
    PLAYED,
    SIXTEENTHS,
    grid,
    registry_of,
    sound,
)


def borrowed(pattern: Part, *others: Part, **fields: object) -> str | None:
    found = feel.borrowed(samples.work(registry_of(pattern, *others), **fields), pattern)
    return None if found is None else found.part.id


@pytest.mark.req("REQ-ASM-10")
def test_a_programmed_hat_or_percussion_borrows_a_played_patterns_feel() -> None:
    hat = grid("chh", "programmed", EIGHTHS)
    shaker = grid("shaker", "played", SIXTEENTHS, **PLAYED)
    rim = grid("rim", "played", OFFBEATS, drop=0.2)
    assert borrowed(hat, shaker, rim) == shaker.id  # one of its class
    own = grid("chh", "played", SIXTEENTHS, double=0.1)
    assert borrowed(hat, shaker, own) == own.id  # its own role's before its class's
    assert borrowed(grid("tom", "programmed", FOUR), shaker, rim) == rim.id
    assert borrowed(hat, rim) is None  # nothing of its class was played


@pytest.mark.req("REQ-ASM-10")
def test_a_pattern_that_was_played_keeps_its_own_feel() -> None:
    own = grid("chh", "played", EIGHTHS, drop=0.3)
    assert borrowed(own, grid("chh", "other", SIXTEENTHS, **PLAYED)) is None


@pytest.mark.req("REQ-ASM-10")
@pytest.mark.parametrize("role", ["kick", "clap", "snare", "bass", "bell", "clave", "dunun"])
def test_the_parts_that_hold_the_time_stay_as_they_were_written(role: str) -> None:
    played = [grid(r, "played", FOUR, **PLAYED) for r in ("chh", "rim", role)]
    assert borrowed(grid(role, "programmed", FOUR), *played) is None


@pytest.mark.req("REQ-ASM-10")
@pytest.mark.parametrize("role", ["tom", "conga", "cowbell", "tone"])
def test_a_drum_that_rings_borrows_no_double_taps(role: str) -> None:
    """Its second strike would land on the first while it still sounds."""
    lender = grid("rim", "played", SIXTEENTHS, double=0.15, fumble=0.2, nudge_ms=4.0)
    assert feel.lent(lender, role) == {"fumble": 0.2, "nudge_ms": 4.0}
    assert feel.lent(lender, "slap") == {"double": 0.15, "fumble": 0.2, "nudge_ms": 4.0}
    parts = [*samples.groove(), grid(role, "programmed", OFFBEATS), sound(role, "a", "mph_conga")]
    found = samples.assembled(registry_of(*parts, lender), form=[f"groove 16: kick {role}"])
    table = found.track["voices"][role]
    assert table["fumble"] == 0.2 and "double" not in table


@pytest.mark.req("REQ-ASM-10")
def test_the_feel_goes_into_the_score_and_the_closed_hat_leaves_the_open_hats_steps() -> None:
    parts = [p for p in samples.groove() if p.id != "pattern/chh/eighths"]
    busy = grid("chh", "sixteenths", SIXTEENTHS, chokes=["ohh"])
    lent = grid("shaker", "played", SIXTEENTHS, **PLAYED)
    found = samples.assembled(registry_of(*parts, busy, lent), form=["groove 16"])
    hat = found.track["voices"]["chh"]
    assert (hat["drop"], hat["nudge_ms"]) == (0.1, 3.0)
    bar, last = "x x . x x x . x x x . x x x . x", "x x . x x x . x x x . x . . . ."
    bars = hat["grid"].split(" | ")
    assert (bars[0], bars[-1], hat["chokes"]) == (bar, last, ["ohh"])  # it turns a phrase too
    assert "chance" not in found.track
    assert "Played, not programmed: the closed hat." in found.track["hear"]
    assert next(u.plays for u in found.used() if u.part is lent) == ("chh's feel",)


@pytest.mark.req("REQ-ASM-10")
def test_played_false_plays_every_note_as_it_was_written() -> None:
    parts = [p for p in samples.groove() if p.id != "pattern/chh/eighths"]
    busy = grid("chh", "sixteenths", SIXTEENTHS, chokes=["ohh"], **PLAYED)
    lent = grid("rim", "played", OFFBEATS, **PLAYED)
    found = samples.assembled(registry_of(*parts, busy, lent), form=["groove 16"], played=False)
    assert found.track["chance"] is False  # what a pattern was played with does nothing
    assert found.track["voices"]["chh"]["grid"] == SIXTEENTHS  # so its hats never cross
    assert all(v.feel is None for v in found.voices)
    assert "Played" not in found.track["hear"]


@pytest.mark.req("REQ-ASM-10")
def test_a_feel_that_no_take_has_passed_with_is_lent_to_nobody() -> None:
    """An agent's hat may have a feel of its own, and plays with it, until Dean has heard it."""
    written = samples.made(grid("shaker", "loose", SIXTEENTHS, **PLAYED))
    found = samples.assembled(
        registry_of(*samples.groove(), written), form=["groove 16: kick chh bass shaker"]
    )
    voices = {v.name: v for v in found.voices}
    assert voices["chh"].feel is None and "drop" not in found.track["voices"]["chh"]
    assert found.track["voices"]["shaker"]["drop"] == PLAYED["drop"]


@pytest.mark.req("REQ-ASM-10")
def test_deans_parts_lend_only_what_was_passed() -> None:
    """Every hat, shaker and piece of percussion among the repo's parts finds a feel."""
    found = registry.discover()
    work = samples.work(found, styles={"detroit-techno": 0.6, "jersey-garage": 0.4})
    loose = set().union(*feel.LOOSE)
    for part in found.of(PATTERN):
        lent = feel.borrowed(work, part)
        assert (lent is not None) == (part.role in loose and not feel.of(part.body)), part.id
        assert lent is None or (lent.stars or 0) >= 3
