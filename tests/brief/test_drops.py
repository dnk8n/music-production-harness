"""A sub drop that falls alone (spec/components/briefs.md, REQ-ASM-20)."""

from __future__ import annotations

from typing import Any

import pytest

from mph.parts.registry import PRODUCTION
from tests.brief import samples
from tests.brief.samples import registry_of

REST = " | ".join([". . . . . . . . . . . . . . . ."] * 7)
BOOM = [  # one long note in the first of eight bars
    samples.line(
        "boom",
        "one-fall",
        " | ".join(["A1 - - - - - - - - - - - - - - -", *["- " * 15 + "-"] * 7]),
        f"x - - - - - - - - - - - - - - . | {REST}",
    ),
    samples.sound("boom", "falls", "mph_sub", pitched=True),
]
FORM = ["start 8: kick", "drop 16: boom kick bass", "rest 8: kick bass", "again 8: boom kick bass"]


def bass_of(strip: dict[str, Any] | None = None, **fields: Any) -> tuple[dict[str, Any], str]:
    """The bass of a track with this strip on it, and how it was fitted, in words."""
    body = {"voices": {"bass": {"mix": strip or {}}}}
    mix = samples.part("mix", "house", "its-own", body, tags=(PRODUCTION,))
    others = [p for p in samples.groove() if p.kind != "mix"]
    found = samples.assembled(registry_of(*others, *BOOM, mix), **{"form": FORM, **fields})
    said = next(", ".join(v.fitted) for v in found.voices if v.name == "bass")
    return found.track["voices"]["bass"], said


@pytest.mark.req("REQ-ASM-20")
def test_a_bassline_waits_a_bar_where_a_boom_falls() -> None:
    """Twice in a section of sixteen bars, at 9 and 17, and where the last one starts."""
    bass, said = bass_of()
    first = [[9, -90], [10, -90], [10, 0], [17, 0], [17, -90], [18, -90], [18, 0]]
    last = [[33, 0], [33, -90], [34, -90], [34, 0], [41, 0]]
    assert bass["automate"] == {"level": [*first, *last]}
    assert "silent in bar 9, 17, 33, where a boom falls" in said


@pytest.mark.req("REQ-ASM-20")
def test_it_comes_back_as_loud_as_its_mix_has_it() -> None:
    bass, _ = bass_of({"level": -3, "highpass": 30})
    assert bass["mix"] == {"highpass": 30}
    assert bass["automate"]["level"][:3] == [[9, -90], [10, -90], [10, -3]]


@pytest.mark.req("REQ-ASM-20")
def test_a_track_with_no_boom_is_as_its_mix_has_it() -> None:
    bass, said = bass_of(form=["start 8: kick", "drop 16: kick bass"])
    assert "automate" not in bass and "silent" not in said
