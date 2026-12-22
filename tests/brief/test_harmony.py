"""A track's key, and how its pitched parts move to it (spec/components/briefs.md:
REQ-ASM-09)."""

from __future__ import annotations

from dataclasses import replace

import pytest

from mph.brief import harmony
from mph.parts.registry import Part
from tests.brief import samples
from tests.brief.samples import line

ALL = " ".join(["x"] * 16)
HELD = "x" + " -" * 15


def scale(root: str) -> str:
    """Sixteen notes that say plainly which minor key they are in."""
    notes = {
        "A": "A2 A2 A2 C3 E3 E3 A2 D3 F3 E3 C3 A2 G2 A2 E3 A2",
        "C": "C3 C3 C3 D#3 G3 G3 C3 F3 G#3 G3 D#3 C3 A#2 C3 G3 C3",
        "D": "D3 D3 D3 F3 A3 A3 D3 G3 A#3 A3 F3 D3 C3 D3 A3 D3",
    }
    return notes[root]


def tune(role: str, root: str, take: str) -> Part:
    return line(role, f"in-{root.lower()}-{take}", scale(root), ALL, take=take)


@pytest.mark.req("REQ-ASM-09")
def test_parts_played_together_play_as_they_were_written() -> None:
    bass, stabs = tune("bass", "A", "one"), tune("stabs", "A", "one")
    assert harmony.of(None, [bass, stabs]) == harmony.Harmony()
    kick = samples.grid("kick", "four")
    assert harmony.of("A minor", [kick]) == harmony.Harmony("A minor")  # a drum has no key


@pytest.mark.req("REQ-ASM-09")
def test_the_bass_sets_the_key_and_the_rest_move_to_it() -> None:
    bass, stabs, organ = (
        tune("bass", "A", "one"),
        tune("stabs", "C", "two"),
        tune("organ", "D", "x"),
    )
    found = harmony.of(None, [stabs, bass, organ])
    assert found.key == "A minor"
    assert dict(found.moves) == {bass.id: 0, stabs.id: -3, organ.id: -5}


@pytest.mark.req("REQ-ASM-09")
def test_parts_of_one_take_move_as_one() -> None:
    """The stabs alone fit the key best where they are, but they go with their bass."""
    bass = tune("bass", "C", "two")
    stabs = line("stabs", "one-chord", " ".join(["C3"] * 16), ALL, take="two")
    joined = tune("organ", "C", "three")
    linked = samples.part("pattern", "strings", "x", dict(joined.body), take="three")
    assert [len(f) for f in harmony.families([bass, joined, stabs, linked])] == [2, 2]
    found = harmony.of("A minor", [bass, stabs, joined, linked])
    assert len(set(found.moves.values())) == 1 and found.moves[stabs.id] == -3


@pytest.mark.req("REQ-ASM-09")
def test_patterns_that_share_a_take_through_another_are_one_family() -> None:
    a, b, c = (tune(r, "A", t) for r, t in (("bass", "one"), ("stabs", "two"), ("organ", "two")))
    both = replace(a, id="pattern/pad/both", sources=(*a.sources, *b.sources))
    assert len(harmony.families([a, b, c])) == 2
    assert len(harmony.families([a, b, c, both])) == 1


@pytest.mark.req("REQ-ASM-09")
def test_the_briefs_key_moves_every_family_no_further_than_a_tritone() -> None:
    bass = tune("bass", "A", "one")
    for key, move in (("A minor", 0), ("C minor", 3), ("D# minor", -6), ("Eb minor", -6)):
        assert harmony.of(key, [bass]).moves[bass.id] == move, key
    with pytest.raises(ValueError, match="not a key"):
        harmony.of("H minor", [bass])


@pytest.mark.req("REQ-ASM-09")
def test_a_pitch_counts_for_as_long_as_it_sounds_with_its_whole_chord() -> None:
    body = {"notes": " ".join(["A2"] * 16), "gate": HELD, "chord": [0, 3, 7]}
    sounding = harmony.pitches(body)
    assert [n for n, value in enumerate(sounding) if value] == [0, 4, 9]  # C, E and A
    assert sounding[9] == 16  # a whole bar of sixteenths
    twice = {**body, "gate": f"{HELD} | {'. ' * 15}.", "notes": " ".join(["A2"] * 32)}
    assert harmony.pitches(twice)[9] == 8  # a bar, on average


@pytest.mark.req("REQ-ASM-09")
def test_moving_a_line_moves_every_note_and_nothing_else() -> None:
    body = {"notes": "A1 C#2 | Bb3 B3", "gate": "x . | x x", "chord": [0, 3]}
    assert harmony.transposed(body, 3)["notes"] == "C2 E2 | C#4 D4"
    assert harmony.transposed(body, -2) == {**body, "notes": "G1 B1 | G#3 A3"}
    assert harmony.transposed(body, 0) == body
    sung = {"phrases": {"call": {"notes": "C3 D3", "gate": "x x"}, "rest": {"gate": ". ."}}}
    moved = harmony.transposed(sung, 2)["phrases"]
    assert moved == {"call": {"notes": "D3 E3", "gate": "x x"}, "rest": {"gate": ". ."}}
