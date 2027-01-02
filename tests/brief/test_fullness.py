"""A full section is full: a floor, a middle and a top (spec/components/briefs.md,
REQ-ASM-14)."""

from __future__ import annotations

from typing import Any

import pytest

from mph.brief import explain, fullness
from mph.parts.registry import Part
from tests.brief import samples
from tests.brief.samples import (
    EIGHTHS,
    FOUR,
    OFFBEATS,
    SIXTEENTHS,
    grid,
    part,
    registry_of,
    sound,
)

HELD = "x" + " -" * 15
EMPTY = " ".join("." * 16)


def missing(plays: str, *more: Part) -> list[str]:
    """What the fullest section of a track that plays these roles has none of."""
    found = samples.assembled(registry_of(*samples.groove(), *more), form=["in 8: kick", plays])
    said = [line for line in explain.gaps(found) if "its fullest section" in line]
    assert len(said) == len(found.thin)
    assert all(words.startswith("  ! in groove (bars 9 to 24)") for words in said)
    kinds = {"no bass": "floor", "nothing is held": "middle", "nothing fine": "top"}
    return [kind for words in said for sign, kind in kinds.items() if sign in words]


def pad(root: str, gate: str = HELD, **body: Any) -> Part:
    """A pad in the bass's own key, so it plays the note it says."""
    notes = " ".join([root] * 16)
    return part("pattern", "pad", "held", {"notes": notes, "gate": gate, **body}, key="A minor")


@pytest.mark.req("REQ-ASM-14")
def test_a_beat_by_itself_is_missing_all_three() -> None:
    assert missing("groove 16: kick clap") == ["floor", "middle", "top"]
    assert missing("groove 16: kick clap ohh") == ["floor", "middle", "top"]  # four a bar
    assert missing("groove 16: kick clap chh bass") == ["middle"]
    assert missing("groove 16: kick clap chh bass pad", pad("E3")) == []


@pytest.mark.req("REQ-ASM-14")
def test_a_hat_that_is_alone_on_top_is_one_that_fills_it() -> None:
    """Upbeats alone are drawn only beside a shaker, which keeps a bar moving anyway."""
    known = [p for p in samples.groove() if p.role != "chh" or p.kind != "pattern"]
    known += [grid("chh", "upbeats", OFFBEATS), grid("chh", "all", SIXTEENTHS)]
    known += [grid("ride", "beats", FOUR), sound("ride", "x", "mph_ride909")]
    known += [grid("shaker", "all", SIXTEENTHS), sound("shaker", "x", "mph_shaker")]

    def hats(plays: str) -> set[str]:
        found = set()
        for seed in range(1, 21):
            track = samples.assembled(
                registry_of(*known), form=["in 8: kick chh", plays], seed=seed
            )
            found |= {v.pattern.part.name for v in track.voices if v.role == "chh"}
        return found

    assert hats("groove 16: kick chh ohh bass ride") == {"all"}
    assert hats("groove 16: kick chh ohh bass shaker") == {"all", "upbeats"}


@pytest.mark.req("REQ-ASM-14")
def test_a_top_may_be_several_voices_that_share_it() -> None:
    """Hats on the upbeats leave the beats empty, until a ride plays there."""
    plays = "groove 16: kick bass ohh ride"

    def ride(row: str, **body: Any) -> tuple[Part, Part]:
        drum = part("sound", "ride", "x", {"sound": {"synth": "mph_ride909"}})
        return part("pattern", "ride", "x", {"grid": row, **body}), drum

    assert missing(plays, *ride(OFFBEATS)) == ["middle", "top"]  # on the same four steps
    assert missing(plays, *ride(FOUR)) == ["middle"]
    assert missing(plays, *ride(f"{FOUR} | {EMPTY}")) == ["middle", "top"]  # every other bar
    assert missing(plays, *ride(f"{SIXTEENTHS} | {EMPTY}")) == ["middle"]  # ten on average
    pulse = part("pattern", "ride", "x", {"pulse": 4}), ride("")[1]
    assert missing(plays, *pulse) == ["middle"]


@pytest.mark.req("REQ-ASM-14")
@pytest.mark.req("REQ-ASM-21")
def test_a_top_that_rests_where_its_phrase_turns_is_as_full_as_in_its_other_bars() -> None:
    bars = [*[EIGHTHS] * 3, f"{EIGHTHS[:-7]}. . . ."]
    assert fullness.moving([{"grid": " | ".join(bars)}]) == 1.0
    assert fullness.moving([{"grid": OFFBEATS}]) == 0.5


@pytest.mark.req("REQ-ASM-14")
def test_what_is_held_must_be_over_the_bass_and_half_a_bar_long() -> None:
    plays = "groove 16: kick clap chh bass pad"
    assert missing(plays, pad("E2")) == ["middle"]
    assert missing(plays, pad("E2", chord=[0, 12])) == []  # its chord goes over C3
    assert missing(plays, pad("F2")) == []  # and so does the fifth its synth adds to this
    assert missing(plays, pad("E3", "x - - - . . . . x - - - . . . .")) == ["middle"]
    short = pad("E3", "x - - - - - - - . . . . . . . .")
    assert missing(plays, short) == []


@pytest.mark.req("REQ-ASM-14")
def test_a_long_recording_fills_the_middle_and_a_played_loop_the_top() -> None:
    rain = part("pattern", "rain", "under", {"grid": "X" + " ." * 15})
    plays = "groove 16: kick clap chh bass rain"
    drum = part("sound", "rain", "street", {"sound": {"synth": "mph_shaker"}, "seconds": 0.5})
    assert missing(plays, rain, drum) == ["middle"]
    held = part("sound", "rain", "street", {"sound": {"synth": "mph_shaker"}, "seconds": 15})
    assert missing(plays, rain, held) == []
    loop = part("pattern", "tamb", "loop", {"grid": "X" + " ." * 15}, tags=("loop",))
    beads = part("sound", "tamb", "beads", {"sound": {"synth": "mph_beads"}})
    assert missing("groove 16: kick bass tamb", loop, beads) == ["middle"]


@pytest.mark.req("REQ-ASM-14")
@pytest.mark.req("REQ-ASM-22")
def test_rain_that_grows_through_the_whole_track_fills_nothing() -> None:
    """It can hardly be heard in the fullest section, which comes before the end."""
    rain = part("pattern", "place", "air", {"grid": "X" + " ." * 15})
    street = part("sound", "place", "street", {"sound": {"synth": "mph_weather"}, "seconds": 15})
    parts = registry_of(*samples.groove(), rain, street)
    groove = "groove 16: kick clap chh bass place"
    (said,) = samples.assembled(parts, form=["in 8: kick place", groove]).thin
    assert "nothing is held" in said
    assert samples.assembled(parts, form=["in 8: kick", groove]).thin == ()  # a scene's own


@pytest.mark.req("REQ-ASM-14")
def test_only_the_fullest_section_is_asked() -> None:
    found = samples.assembled(
        registry_of(*samples.groove(), pad("E3")),
        form=["in 8: kick", "groove 16: kick chh bass pad", "out 8: kick clap"],
    )
    assert found.thin == ()
