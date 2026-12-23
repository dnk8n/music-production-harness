"""mph's own mastering before its limiter: what nobody hears taken out, the low end
in mono, tape-like warmth and the bus compressor (spec/components/mastering.md,
REQ-MST-08 to REQ-MST-10)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from scipy import signal

from mph.bench import audio, limiter, mastering, render, score
from tests.bench.test_limiter import hats
from tests.bench.test_mastering import CLUB_FIRST, SC, mastered
from tests.bench.test_render import cfg_for, runner

RATE = 48000


def tone(hz: float, level: float, seconds: float = 4.0) -> np.ndarray:
    return level * np.sin(2 * np.pi * hz * np.arange(round(seconds * RATE)) / RATE)


def level_at(signal_: np.ndarray, hz: float) -> float:
    """How loud one frequency is in a steady sound, in dB."""
    middle = signal_[RATE : 3 * RATE]
    turning = np.exp(-2j * np.pi * hz * np.arange(len(middle)) / RATE) * np.hanning(len(middle))
    return audio.db(4 * abs(np.dot(middle, turning)) / len(middle))


def through_a_converter(data: np.ndarray) -> float:
    """The highest peak (dBFS) behind a filter like many players' converters': 6 dB down
    at half the rate, so some of what lies just under it comes back above."""
    half = 4 * signal.firwin(193, 1 / 4, window=("kaiser", 9.0))
    return audio.db(float(np.abs(signal.upfirdn(half, data, 4, axis=0)).max()))


@pytest.mark.req("REQ-MST-08")
def test_what_nobody_hears_is_gone_before_the_limiter() -> None:
    sound = np.stack([tone(50, 0.3) + tone(19000, 0.3)] * 2, axis=1)
    kept = mastering.heard(sound, RATE)
    assert np.allclose(kept[RATE:-RATE], sound[RATE:-RATE], atol=1e-4)
    too_high = np.stack([tone(22000, 0.5)] * 2, axis=1)
    for rate in (RATE, 2 * RATE):
        gone = mastering.heard(audio.resample(too_high, RATE, rate), rate)[rate:-rate]
        assert audio.db(float(np.abs(gone).max())) < -90, rate

    def held(data: np.ndarray) -> np.ndarray:
        chain = limiter.Chain.of(data, RATE, to_rate=RATE, true_peak=-0.3)
        return chain.finished(12.0).audio

    # A hat made of noise runs up to half the rate. Held at -0.3 dBTP by mph's meter, it
    # still goes past full scale in a player; without what is too high to hear, it doesn't.
    before, now = held(hats()), held(mastering.master(hats(), RATE, mastering.Asked())[0])
    for out in (before, now):
        assert audio.true_peak_dbtp(out, RATE) == pytest.approx(-0.3, abs=0.02)
    assert through_a_converter(before) > 0.2
    assert through_a_converter(now) < -0.2


@pytest.mark.req("REQ-MST-09")
def test_the_low_end_is_summed_to_mono_and_nothing_else_moves() -> None:
    low, high = tone(50, 0.4), tone(1000, 0.2)
    left_only = np.stack([low + high, np.zeros_like(low)], axis=1)
    out = mastering.mono_below(left_only, RATE, 120.0)
    # The bass that was on the left is in both sides alike; the 1 kHz stays where it was.
    assert level_at(out[:, 0], 50) == pytest.approx(level_at(out[:, 1], 50), abs=0.6)
    assert level_at(out[:, 1], 1000) < level_at(out[:, 0], 1000) - 60
    # What a mono system plays, the sum, keeps every sample.
    assert np.allclose(out.sum(axis=1), left_only.sum(axis=1), atol=1e-12)
    side = (out[:, 0] - out[:, 1]) / 2
    was = (left_only[:, 0] - left_only[:, 1]) / 2
    assert level_at(side, 50) < level_at(was, 50) - 25  # an octave and a bit under the corner
    mono = np.stack([low, low], axis=1)
    assert np.allclose(mastering.mono_below(mono, RATE, 120.0), mono)


@pytest.mark.req("REQ-MST-10")
def test_warmth_takes_what_it_is_asked_off_the_peaks_and_adds_harmonics() -> None:
    data = np.stack([tone(100, 0.5)] * 2, axis=1)
    for take in (1.0, 3.0):
        out = mastering.warm(data, RATE, take)[RATE:-RATE]
        assert audio.db(np.ptp(out[:, 0])) == pytest.approx(-take, abs=0.2), take  # its swing
    out = mastering.warm(data, RATE, 3.0)
    heard = {n: level_at(out[:, 0], 100 * n) - level_at(out[:, 0], 100) for n in (2, 3, 5)}
    assert -45 < heard[3] < -15  # the third harmonic leads, as tape's does,
    assert -60 < heard[2] < heard[3]  # and the second, an octave up, sits under it
    # The lopsided curve leaves no shift behind.
    assert abs(out[RATE:-RATE, 0].mean()) < 1e-4
    # The top isn't bent: a hat's own peaks go through as they came.
    top = np.stack([tone(9000, 0.5)] * 2, axis=1)
    assert np.allclose(mastering.warm(top, RATE, 3.0)[RATE:-RATE], top[RATE:-RATE], atol=0.02)
    silent = np.zeros((RATE, 2))
    assert np.array_equal(mastering.warm(silent, RATE, 3.0), silent)


@pytest.mark.req("REQ-MST-10")
@pytest.mark.req("REQ-AUD-04")
def test_warmth_adds_no_aliasing() -> None:
    data = np.stack([tone(1900, 0.7)] * 2, axis=1)
    out = mastering.warm(data, RATE, 3.0)
    assert audio.inharmonic_db(out, RATE, 1900.0, (1.0, 3.0)) < -80


def swelling() -> audio.Audio:
    """Four seconds quiet, four loud, four quiet: noise from 100 Hz to 10 kHz."""
    noise = np.random.default_rng(3).standard_normal(12 * RATE)
    band = signal.butter(2, [100, 10000], "bandpass", fs=RATE, output="sos")
    level = np.repeat([0.05, 0.3, 0.05], 4 * RATE)
    return np.stack([signal.sosfilt(band, noise) * level] * 2, axis=1)


@pytest.mark.req("REQ-MST-10")
def test_the_compressor_takes_what_it_is_asked_off_the_loudest_part() -> None:
    data = swelling()
    for take in (1.0, 2.0, 4.0):
        out, did = mastering.glue(data, RATE, take)
        assert did.loudest_db == pytest.approx(take, abs=0.02)
        turned = -audio.louder_by(data, out, RATE)
        assert turned == pytest.approx(take, abs=0.3), take
        quiet = np.sqrt((out[RATE : 3 * RATE] ** 2).mean() / (data[RATE : 3 * RATE] ** 2).mean())
        assert audio.db(quiet) > -0.35 * take  # what is quiet is hardly touched
    # Both channels turn down alike, so nothing moves in the picture.
    leaning = data * [1.0, 0.4]
    out, _ = mastering.glue(leaning, RATE, 2.0)
    assert np.allclose(out[:, 1], 0.4 * out[:, 0])


@pytest.mark.req("REQ-MST-01")
@pytest.mark.req("REQ-MST-10")
def test_what_is_taken_off_is_read_where_the_mix_was_loudest_going_in() -> None:
    data = swelling()
    pressed = data.copy()
    pressed[4 * RATE : 8 * RATE] *= 10 ** (-20 / 20)  # now the quiet parts are the loudest
    assert audio.louder_by(data, pressed, RATE) == pytest.approx(-20.0, abs=0.01)
    assert audio.louder_by(data[:0], pressed[:0], RATE) == 0.0


@pytest.mark.req("REQ-MST-10")
def test_the_compressor_lets_a_hit_through_and_does_not_hear_the_kick() -> None:
    t = np.arange(8 * RATE) / RATE
    since = t % 0.5
    kick = 0.8 * np.exp(-since / 0.1) * np.sin(2 * np.pi * 50 * since)
    pad = 0.2 * np.sin(2 * np.pi * 440 * t)
    bed = np.stack([pad, pad], axis=1)
    alone, was = mastering.glue(bed, RATE, 2.0)
    _, did = mastering.glue(bed + kick[:, None], RATE, 2.0)
    assert did.threshold_db == pytest.approx(was.threshold_db, abs=1.0)
    assert did.most_db < 3.0  # a kick on every beat pumps nothing
    # A clap over the pad comes through before the compressor has turned down.
    clap = bed.copy()
    clap[4 * RATE : 4 * RATE + RATE // 10] *= 4
    out, _ = mastering.glue(clap, RATE, 3.0)
    gain = np.abs(out[:, 0]).reshape(-1, RATE // 100).max(axis=1) / np.abs(clap[:, 0]).reshape(
        -1, RATE // 100
    ).max(axis=1)
    first, last = gain[4 * 100], gain[4 * 100 + 9]
    assert audio.db(first / last) > 1.0
    assert alone.shape == bed.shape


@pytest.mark.req("REQ-MST-09")
@pytest.mark.req("REQ-MST-10")
def test_the_stages_run_in_order_and_only_when_asked() -> None:
    data = swelling()
    plain, glued = mastering.master(data, RATE, mastering.Asked())
    assert np.array_equal(plain, mastering.heard(data, RATE)) and glued is None
    out, glued = mastering.master(data, RATE, mastering.Asked(120.0, 1.0, 2.0))
    assert glued is not None and glued.loudest_db == pytest.approx(2.0, abs=0.02)
    want = mastering.mono_below(plain, RATE, 120.0)
    want = mastering.warm(want, RATE, 1.0)
    assert np.array_equal(out, mastering.glue(want, RATE, 2.0)[0])


STAGED = CLUB_FIRST.replace("loudness = -8", "loudness = -12") + (
    "mono_below = 120\nwarmth = 1.5\nglue = 2\nclipper = 2\n"
)


@pytest.mark.req("REQ-MST-09")
@pytest.mark.req("REQ-MST-10")
def test_a_score_asks_for_its_masters_stages() -> None:
    loaded = mastered(STAGED)
    assert loaded.mastering is not None
    own = loaded.mastering
    assert (own.mono_below, own.warmth, own.glue, own.clipper) == (120.0, 1.5, 2.0, 2.0)
    assert loaded.digest() != mastered(CLUB_FIRST.replace("-8", "-12")).digest()
    # Asked for as nothing, a stage is as if it weren't there.
    off = CLUB_FIRST + "mono_below = 20\nwarmth = 0\nglue = 0\nclipper = 0\n"
    assert mastered(off).digest() == mastered(CLUB_FIRST + "mono_below = 20\n").digest()
    # A block keeps the mono low end, as it keeps its Maximizer, and leaves the rest to the
    # whole track, whose loudest part sets them.
    part = score.excerpt(loaded, 2, 3, id="BM-MIX-X").mastering
    assert part is not None and part.mono_below == 120.0
    assert (part.warmth, part.glue, part.clipper, part.loudness) == (0.0, 0.0, 0.0, None)


@pytest.mark.req("REQ-MST-09")
@pytest.mark.req("REQ-MST-10")
@pytest.mark.parametrize(
    ("master", "message"),
    [
        ("mono_below = 120", "mono_below comes before a maximizer, so it needs one"),
        (
            "maximizer = { boost = 2, ceiling = -1 }\nglue = 2",
            "glue belongs to mph's own mastering",
        ),
        (
            "maximizer = { boost = 2, ceiling = -1 }\nloudness = -8\nwarmth = 9",
            "warmth is what its curve takes off the highest peaks, from 0 to 6 dB, not 9",
        ),
        (
            "maximizer = { boost = 2, ceiling = -1 }\nmono_below = 5",
            "mono_below is the frequency its low end is mono under, from 20 to 300 Hz, not 5",
        ),
        ("maximizer = { boost = 2, ceiling = -1 }\nmono_below = true", "from 20 to 300 Hz"),
    ],
)
def test_mistakes_in_a_masters_stages_are_explained(master: str, message: str) -> None:
    only = (
        'id = "X"\nbpm = 120\nbars = 1\n[voices.kick]\ngrid = "x . . . x . . . x . . . x . . ."\n'
    )
    with pytest.raises(score.ScoreError, match=message):
        score.load_text(only + "[master]\n" + master + "\n")


@pytest.mark.req("REQ-MST-09")
@pytest.mark.req("REQ-MST-10")
def test_a_supercollider_take_goes_through_its_scores_stages(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(render, "load", lambda _: mastered(STAGED))
    outcome = render.run("BM-MIX", cfg_for(tmp_path), runner(), None, engine=SC)
    did = outcome.report["mastering"]
    assert isinstance(did, dict)
    assert (did["mono_below_hz"], did["warmth_db"], did["clipper_db"]) == (120.0, 1.5, 2.0)
    assert did["glue_db"] == pytest.approx(2.0, abs=0.02)
    assert did["held_db"] >= 0.0 and did["boost_db"] > 0.0
    assert outcome.passed
    # The null test holds the mix from before all of it.
    same = next(
        m
        for m in outcome.report["measurements"]  # type: ignore[attr-defined]
        if m["name"].startswith("determinism")
    )
    assert same["passed"] and same["note"] == "before mph's limiter (REQ-AUD-05)"
