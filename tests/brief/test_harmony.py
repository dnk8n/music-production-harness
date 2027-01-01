"""A track's key, and how its pitched parts move to it (spec/components/briefs.md:
REQ-ASM-09)."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import pytest

from mph.brief import harmony
from mph.brief.assembly import Voice
from mph.catalogue.names import SHARP_NAMES
from mph.parts.registry import Part
from tests.brief import samples
from tests.brief.samples import grid, line, registry_of, sound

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
@pytest.mark.req("REQ-PRT-01")
def test_a_pattern_that_says_its_key_moves_from_it() -> None:
    """An E flat triad fits A flat's key better than C minor's, but was written in it."""
    held = " ".join(["D#4"] * 16)
    guessed = line("strings", "held", held, HELD, take="one")
    written = replace(guessed, id="pattern/strings/written", key="C minor", sources=())
    chords = [replace(p, body={**p.body, "chord": [0, 4, 7]}) for p in (guessed, written)]
    moves = harmony.of("C minor", chords).moves
    assert moves[guessed.id] != 0 and moves[written.id] == 0
    for key, move in (("D minor", 2), ("F# minor", -6), ("G minor", -5), ("Eb major", 0)):
        assert harmony.of(key, chords[1:]).moves[written.id] == move, key
    home = harmony.of(None, [replace(chords[1], role="bass"), chords[0]])
    assert home.key == "C minor"  # the bass's own word for it


@pytest.mark.req("REQ-ASM-09")
def test_a_line_drawn_alone_is_heard_with_the_rest_of_its_take() -> None:
    """A take in A minor has a line of one E, which fits other keys as well as its own
    until the bass it was played with is heard."""
    bass, gate = tune("bass", "A", "one"), "x - - - . . . . . . . . . . . ."
    chord = line("strings", "one-note", " ".join(["E4"] * 16), gate, take="one")
    other = tune("organ", "C", "two")
    played = harmony.by_take([bass, chord, other, samples.grid("kick", "four", take="one")])
    assert {take: [p.id for p in lines] for take, lines in played.items()} == {
        next(iter(bass.takes)): [bass.id, chord.id],
        next(iter(other.takes)): [other.id],
    }
    assert harmony.of("C minor", [chord]).moves == {chord.id: -4}  # taken for E minor
    assert harmony.of("C minor", [chord], played).moves == {chord.id: 3}
    home = harmony.of(None, [replace(chord, role="bass"), other], played)
    assert (home.key, dict(home.moves)) == ("A minor", {chord.id: 0, other.id: -3})
    told = [replace(bass, key="E minor"), chord]  # the bass's own word for it goes for both
    assert harmony.of("C minor", [chord], harmony.by_take(told)).moves == {chord.id: -4}


@pytest.mark.req("REQ-ASM-09")
def test_notes_outside_the_scale_count_against_a_move() -> None:
    """The notes of C major are A minor's too, so in another minor key it goes where they
    are that key's own, and not to the major chord that shares its tonic."""
    major = [16.0, 0, 6, 0, 10, 6, 0, 12, 0, 8, 0, 6]  # sixteenths of each pitch, from C
    for key, move in (("A minor", 0), ("C minor", 3), ("F minor", -4), ("G minor", -2)):
        assert harmony.move_to(major, key) == move == harmony.between("C major", key), key
    pedal = [16.0, *([0] * 11)]  # one note is in every one of them, and stays
    assert harmony.move_to(pedal, "C minor") == harmony.move_to(pedal, "C major") == 0


@pytest.mark.req("REQ-ASM-09")
def test_a_pitch_moves_to_the_nearest_note_of_its_keys_chord() -> None:
    assert harmony.to_chord(440.0, "A minor") == (0, "A")
    assert harmony.to_chord(440.0, "F major") == (0, "A")  # its third
    assert harmony.to_chord(440.0, "F minor") == (-1, "G#")
    assert harmony.to_chord(466.16, "D minor") == (-1, "A")  # its fifth
    assert harmony.to_chord(125.0, "C minor") == (0.79, "C")  # between two notes
    for hz in (55.0, 71.0, 320.0, 1000.0):  # never as far as half the widest gap, a fourth
        assert all(abs(harmony.to_chord(hz, f"{t} minor")[0]) <= 2.5 for t in SHARP_NAMES)


@pytest.mark.req("REQ-ASM-09")
def test_a_synth_drum_that_rings_is_tuned_to_the_track() -> None:
    drums = [grid(role, "four", take="one") for role in ("conga", "tom", "rim")]
    synths = [sound(r, "synth", f"mph_{r}", take="one") for r in ("conga", "tom", "rim")]
    asked = {"form": ["groove 16: conga tom rim"], "key": "C minor"}
    found = {v.name: v for v in samples.assembled(registry_of(*drums, *synths), **asked).voices}
    assert found["conga"].table["params"] == {"tune": -0.49}
    assert found["tom"].table["params"] == {"tune": 0.79}
    assert "params" not in found["rim"].table  # a click has no pitch
    assert "tuned by -0.49 of a semitone, to the D# of C minor" in found["conga"].fitted
    own = sound("conga", "synth", "mph_conga", take="one", body={"params": {"tune": 3}})
    kept = samples.assembled(registry_of(drums[0], own), form=["groove 16: conga"], key="C minor")
    assert kept.voices[0].table["params"] == {"tune": 3}
    keyless = samples.assembled(registry_of(drums[0], synths[0]), form=["groove 16: conga"])
    assert "params" not in keyless.voices[0].table


@pytest.mark.req("REQ-ASM-09")
def test_a_pad_plays_its_patterns_chord_or_its_synths_and_not_both() -> None:
    plain = line("pad", "x", " ".join(["C3"] * 16), HELD)
    opened = replace(plain, body={**plain.body, "chord": [0, 7, 15]})

    def pad(pattern: Part, synth: str, **body: Any) -> Voice:
        played = sound("pad", "x", synth, body=body, pitched=True)
        parts = registry_of(*samples.groove(), pattern, played)
        return samples.assembled(parts, form=["groove 16: kick pad"]).voices[1]

    own = pad(plain, "mph_pad", params={"cutoff": 900})
    assert own.table["params"] == {"cutoff": 900} and "chord" not in own.table
    alone = pad(opened, "mph_pad", params={"cutoff": 900})
    assert alone.table["params"] == {"cutoff": 900, "chord": 0}
    assert alone.table["chord"] == [0, 7, 15]
    assert "its synth plays its pattern's chord, and adds none of its own" in alone.fitted
    lent = pad(plain, "mph_strings")
    assert lent.table["chord"] == [0, 3, 7] and "params" not in lent.table
    assert "with the minor triad that mph's pad synth plays on each note" in lent.fitted
    assert pad(opened, "mph_strings").table["chord"] == [0, 7, 15]


@pytest.mark.req("REQ-ASM-09")
@pytest.mark.parametrize("synth", ["mph_keys", "mph_rave"])
def test_a_synth_that_is_a_chord_plays_its_patterns_chord_alone(synth: str) -> None:
    """mph's electric piano and its rave stab each play a chord of their own."""
    plain = line("stab", "x", " ".join(["C3"] * 16), HELD)
    opened = replace(plain, body={**plain.body, "chord": [0, 4, 7]})
    played = sound("stab", "x", synth, pitched=True)
    for pattern, params in ((plain, None), (opened, {"chord": 0})):
        parts = registry_of(*samples.groove(), pattern, played)
        voice = samples.assembled(parts, form=["groove 16: kick stab"]).voices[1]
        assert voice.table.get("params") == params


@pytest.mark.req("REQ-ASM-09")
@pytest.mark.req("REQ-BEN-25")
def test_a_recording_of_a_chord_plays_that_one_under_patterns_it_agrees_with() -> None:
    """A minor one plays no major chord, nor the other way round, while another sound can."""

    def recorded(name: str, *chord: int) -> Part:
        held = {"role": "stab", "hash": "ab" * 32, "why": "a chord", "root": "C3"}
        body = {"sound": {**held, "chord": list(chord)}}
        return replace(sound("stab", name, pitched=True), body=body)

    plain = line("stab", "x", " ".join(["C3"] * 16), HELD)
    minor, major = recorded("minor", 0, 3, 7), recorded("major", -5, 0, 4)
    for chord, fits in (([0, 3, 7], minor), ([0, 4, 7, 11], major)):
        pattern = replace(plain, body={**plain.body, "chord": chord})
        assert [harmony.agree(pattern, s) for s in (minor, major)] == [fits is minor, fits is major]
        for seed in range(1, 6):
            parts = registry_of(*samples.groove(), pattern, minor, major)
            voice = samples.assembled(
                parts, form=["groove 16: kick stab"], sounds="library", seed=seed
            ).voices[1]
            assert voice.sound is not None and voice.sound.part is fits
            assert "chord" not in voice.table and voice.table["sound"]["chord"]
            assert "its recording is of a chord, and plays that one alone" in voice.fitted
    bare = replace(plain, body={**plain.body, "chord": [0, 7, 12]})
    assert harmony.agree(plain, minor) and harmony.agree(bare, major)  # no third to clash with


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
