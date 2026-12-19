"""How loud each take plays when Dean compares them (REQ-FBK-01): numbers
the view models give the player, so the browser computes none (REQ-APP-02)."""

from __future__ import annotations

import math
from typing import Any

import pytest

from mph.bench import listening


def report(lufs: object, trim: object = 0.0) -> dict[str, Any]:
    return {"levels": {"integrated_lufs": lufs}, "delivery_gain_db": trim}


@pytest.mark.req("REQ-FBK-01")
def test_a_take_plays_at_its_masters_loudness_plus_the_delivery_trim() -> None:
    assert listening.played_lufs(report(-10.0, -1.5)) == -11.5
    assert listening.played_lufs(report(-10)) == -10.0


@pytest.mark.req("REQ-FBK-01")
@pytest.mark.parametrize(
    "found", [{}, {"levels": None}, report(None), report(True), report(math.nan), report(-math.inf)]
)
def test_a_take_with_no_loudness_measured_plays_as_it_is(found: dict[str, Any]) -> None:
    assert listening.played_lufs(found) is None
    assert listening.volume(found, -14.0) == listening.LOUDEST


@pytest.mark.req("REQ-FBK-01")
def test_every_take_plays_at_the_quietest_takes_loudness() -> None:
    takes = [report(-8.0), report(-14.0), report(-11.0, -1.0), report(None)]
    quietest = listening.quietest(takes)
    assert quietest == -14.0
    assert listening.volume(takes[1], quietest) == 1.0
    assert listening.volume(takes[0], quietest) == round(10 ** (-6 / 20), 4)
    assert listening.volume(takes[2], quietest) == round(10 ** (-2 / 20), 4)
    assert listening.quietest([]) is None
    assert listening.volume(takes[0], None) == 1.0


@pytest.mark.req("REQ-FBK-01")
def test_a_stem_plays_at_its_level_in_the_take_as_delivered() -> None:
    take = report(-8.0, -2.0)  # its delivered file was turned down 2 dB
    matched = listening.stem_volume(take, -16.0, matched=True)
    assert matched == round(listening.volume(take, -16.0) * 10 ** (-2 / 20), 4)
    assert listening.stem_volume(take, -16.0, matched=False) == round(10 ** (-2 / 20), 4)
    assert listening.stem_volume(report(-8.0, 3.0), None, matched=False) == 1.0  # never louder
