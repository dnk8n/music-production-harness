"""A take written out whole: a score of its own within a benchmark's (REQ-BEN-07)."""

from __future__ import annotations

import tomllib
from pathlib import Path

import pytest

from mph.bench import render, score
from mph.bench.score import ScoreError
from mph.parts import backfill
from tests.bench.test_render import cfg_for, renoise_ready

# A beat that swings in a room, with an even take that is whole and a copy of it.
BEAT = """
id = "BM-WHO"
title = "A beat"
hear = "a beat"
styles = { techno = 1.0 }
bpm = 120
bars = 2
swing = 0.6
seed = 3

[voices.kick]
grid = "X . . . X . . . X . . . X . . ."
sound = { synth = "mph_kick" }
mix = { send = { room = -9 } }

[voices.chh]
grid = "x x x x x x x x x x x x x x x x"
sound = { synth = "mph_hat", role = "hat" }
drop = 0.5

[sends.room]
kind = "reverb"
decay_s = 0.5

[variants.even]
title = "even, and bare"
engine = "renoise"
whole = true
bpm = 140

[variants.even.voices.rim]
grid = ". . . x . . x . . . x . . . . ."
sound = { synth = "mph_rim" }

[variants.even-copy]
like = "even"
engine = "supercollider"
"""


@pytest.mark.req("REQ-BEN-07")
def test_a_whole_take_plays_its_own_tables_and_has_only_what_the_score_is_about() -> None:
    loaded = score.load_text(BEAT)
    even, variant = score.variant_of(loaded, "even")
    assert (variant.title, variant.engine, even.variant) == ("even, and bare", "renoise", "even")
    # Its own voices, and none of the score's swing, mix or chances.
    assert [v.name for v in even.voices] == ["rim"]
    assert (even.swing, even.mixed, even.voices[0].strip) == (0.5, False, None)
    # What the score is about, but for the tempo it gives itself.
    assert (even.id, even.title, even.hear) == ("BM-WHO", "A beat", "a beat")
    assert (even.bars, even.seed, even.bpm) == (2, 3, 140)
    own = score.load_text(
        BEAT.replace("whole = true\n", 'whole = true\nhear = "a rim"\nseed = 9\n')
    )
    told, _ = score.variant_of(own, "even")
    assert (told.hear, told.seed) == ("a rim", 9)
    # One `like` it is whole too, and plays the same.
    copy, other = score.variant_of(loaded, "even-copy")
    assert other.engine == "supercollider" and score.events(copy) == score.events(even)


@pytest.mark.req("REQ-BEN-07")
def test_a_whole_take_stays_as_it_was_when_the_score_changes() -> None:
    before, _ = score.variant_of(score.load_text(BEAT), "even")
    changed = score.load_text(
        BEAT.replace("swing = 0.6", "swing = 0.7")
        .replace("decay_s = 0.5", "decay_s = 2")
        .replace("X . . . X . . . X . . . X . . .", "X . . . . . . . . . X . . . . .")
    )
    after, _ = score.variant_of(changed, "even")
    assert after.digest() == before.digest()
    plain = [score.variant_of(s, "supercollider")[0] for s in (score.load_text(BEAT), changed)]
    assert plain[0].digest() != plain[1].digest()


@pytest.mark.req("REQ-BEN-07")
def test_mistakes_in_a_whole_take_are_reported_under_its_name() -> None:
    with pytest.raises(ScoreError, match="variant even is written out whole, so it lists every"):
        score.load_text(BEAT[: BEAT.index("[variants.even.voices.rim]")])
    with pytest.raises(ScoreError, match=r"variant even: .*a grid needs"):
        score.load_text(BEAT.replace(". . . x . . x", ". . . q . . x"))
    with pytest.raises(ScoreError, match="variant even: whole"):
        score.load_text(BEAT.replace("whole = true", 'whole = "yes"'))
    # A take that changes what it names is asked for no more than that.
    with pytest.raises(ScoreError, match=r"variant even changes unknown voices \['rim'\]"):
        score.load_text(BEAT.replace("whole = true", "whole = false"))
    track = BEAT.replace("bars = 2", 'bars = 8\nsections = [{ name = "a", bars = [1, 8] }]')
    with pytest.raises(ScoreError, match="variant even is written out whole, and a track's takes"):
        score.load_text(track)


@pytest.mark.req("REQ-BEN-07")
@pytest.mark.req("REQ-BEN-10")
def test_what_can_play_a_whole_take_follows_from_its_own_voices(tmp_path: Path) -> None:
    """A score that ducks renders in SuperCollider alone, and a bare take of it in either."""
    ducked = BEAT.replace(
        "[sends.room]", '[sidechain]\ntrigger = "kick"\ntargets = ["chh"]\n\n[sends.room]'
    )
    loaded = score.load_text(ducked)
    assert loaded.supercollider_only
    bare, take = score.variant_of(loaded, "even")
    assert bare.supercollider_only == ""
    home = renoise_ready(tmp_path, cfg_for(tmp_path))
    assert render.can_render(take, home, only=bare.supercollider_only) == ""
    assert render.first_take(loaded, home, "renoise").name == "even"


@pytest.mark.req("REQ-BEN-07")
@pytest.mark.req("REQ-PRT-02")
def test_a_whole_takes_parts_are_its_own() -> None:
    raw = tomllib.loads(BEAT)
    found = backfill.applied_variant(raw, "even", {})
    assert set(found["voices"]) == {"rim"}
    assert (found["bpm"], found.get("swing"), "sends" in found) == (140, None, False)
    assert found["styles"] == {"techno": 1.0}
    plain = backfill.applied_variant(raw, "supercollider", {})
    assert set(plain["voices"]) == {"kick", "chh"} and plain["swing"] == 0.6


@pytest.mark.req("REQ-BEN-07")
@pytest.mark.req("REQ-BEN-27")
def test_the_takes_dean_rated_keep_their_hashes() -> None:
    """BM-DRUM-09's jungle takes have 5 stars, and its other takes changed under them
    (2027-01-02). BM-DRUM-02's four takes have 4 and 5, and got a whole one beside them."""
    breaks = score.load("BM-DRUM-09")
    jungle = {
        n: score.variant_of(breaks, n)[0].digest() for n in ("jungle", "jungle-supercollider")
    }
    assert jungle == {"jungle": "24a6dde328cc7289", "jungle-supercollider": "fae61b2f17a8741a"}
    shuffle = score.load("BM-DRUM-02")
    rated = ("renoise", "supercollider", "synth-kit", "fresh-take")
    assert [score.variant_of(shuffle, n)[0].digest() for n in rated] == [
        "efe7894e8965b802",
        "73e197f320d92472",
        "4b79b72d778ef157",
        "510827e5be4e85c5",
    ]
