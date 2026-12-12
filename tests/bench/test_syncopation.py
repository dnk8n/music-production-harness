"""How syncopated each part is (spec/components/benchmarks.md, REQ-BEN-21)."""

from __future__ import annotations

import pytest

from mph.bench import score, syncopation

BASE = """
id = "BM-OWN-00"
bpm = 120
bars = 2
"""


def drums(**grids: str) -> score.Score:
    text = BASE + "".join(
        f'\n[voices.{name}]\ngrid = "{grid}"\nsound = {{ role = "hat" }}\n'
        for name, grid in grids.items()
    )
    return score.load_text(text)


def measured(loaded: score.Score) -> dict[str, object]:
    return syncopation.of(loaded, score.events(loaded))


@pytest.mark.req("REQ-BEN-21")
def test_each_step_has_its_metrical_weight() -> None:
    # On a bar of 48: the downbeat, the third beat, beats two and four, the eighths,
    # a triplet inside a beat, and a sixteenth.
    assert [syncopation.weight(p) for p in (0, 24, 12, 36, 6, 4, 8, 3, 45)] == [
        0,
        -1,
        -2,
        -2,
        -3,
        -3,
        -3,
        -4,
        -4,
    ]
    assert syncopation.weight(48) == 0  # the next bar's downbeat


@pytest.mark.req("REQ-BEN-21")
@pytest.mark.parametrize(
    ("grid", "per_bar"),
    [
        ("X . . . X . . . X . . . X . . .", 0.0),  # four to the floor: never against the beat
        (". . . . x . . . . . . . x . . .", 3.0),  # a backbeat: each clap before a heavier silence
        (". . . . x . . . . . . . x . . g", 5.0),  # a ghost pickup into the bar adds 4
        (". . x . . . x . . . x . . . x .", 7.0),  # offbeat hats
        ("x . . x . . x . x . . x . . x .", 4.0),  # 3-3-2, the tresillo, twice
        (". x . . x . . x . . x .", 7.0),  # triplets just after each beat
    ],
)
def test_longuet_higgins_and_lee(grid: str, per_bar: float) -> None:
    assert measured(drums(part=grid))["voices"] == {"part": per_bar}


@pytest.mark.req("REQ-BEN-21")
def test_the_drums_together_add_their_parts() -> None:
    loaded = drums(
        kick="X . . . X . . . X . . . X . . .",
        clap=". . . . x . . . . . . . x . . g",
        chh=". . x . . . x . . . x . . . x .",
    )
    assert measured(loaded) == {"voices": {"kick": 0.0, "clap": 5.0, "chh": 7.0}, "drums": 12.0}


@pytest.mark.req("REQ-BEN-21")
def test_missed_notes_are_silence_and_second_strikes_arent_notes() -> None:
    every = drums(hat="x . . . x . . . x . . . x . . .")
    missing = score.load_text(
        BASE + '\n[voices.hat]\ngrid = "x . . . ? . . . x . . . ? . . ."\nmaybe = 0.0\n'
    )
    assert measured(every)["voices"] == {"hat": 0.0}
    assert measured(missing)["voices"] == {"hat": 0.0}  # beats 2 and 4 rest, lighter than 1 and 3
    pushed = score.load_text(BASE + '\n[voices.hat]\ngrid = ". . . x . . . . . . . x . . . ."\n')
    doubled = score.load_text(BASE + '\n[voices.hat]\ngrid = ". . . d . . . . . . . d . . . ."\n')
    # Pushed ahead of beats 2 and 4 (3 + 4): a double tap's second strike changes nothing.
    assert measured(pushed)["voices"] == measured(doubled)["voices"] == {"hat": 7.0}


@pytest.mark.req("REQ-BEN-21")
def test_a_note_slid_into_isnt_a_new_note() -> None:
    melodic = """
[voices.bass]
notes = "C2 D2 C2 C2 C2 C2 C2 C2 C2 C2 C2 C2 C2 C2 C2 C2"
gate  = "x x . . . . . . . . . . . . . ."
sound = { synth = "mph_acid" }
"""
    plain = score.load_text(BASE + melodic)
    slid = score.load_text(BASE + melodic + 'slide = "S . . . . . . . . . . . . . . ."\n')
    assert measured(plain) == {"voices": {"bass": 3.0}, "drums": None}
    assert measured(slid) == {"voices": {"bass": 0.0}, "drums": None}


@pytest.mark.req("REQ-BEN-21")
def test_a_part_is_averaged_over_the_bars_it_plays_in() -> None:
    track = score.load("BM-LTDJ-05")
    found = score.events(track)
    report = syncopation.of(track, found)
    voices = report["voices"]
    assert isinstance(voices, dict)
    assert "source" not in voices and "vox" not in voices  # clips are recordings
    assert voices["kick"] < 1 and voices["clap"] == 3.0  # a backbeat, wherever it plays
    assert report["drums"] == pytest.approx(
        sum(v for k, v in voices.items() if not track.voice(k).melodic), abs=0.02
    )
    assert syncopation.measure(set(), syncopation.SIXTEENTH, 4) == 0.0
