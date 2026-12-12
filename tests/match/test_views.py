"""How close a candidate sounds to its reference (spec/components/matching.md, REQ-MAT-03)."""

from __future__ import annotations

import math

import numpy as np
import pytest

from mph.match import views
from mph.match.matchfile import VIEWS

RATE = 22050
NOTES = (220.0,)


def tone(
    hz: float = 220.0, seconds: float = 1.0, swell: float = 0.0, noise: float = 0.0
) -> np.ndarray:
    t = np.arange(round(seconds * RATE)) / RATE
    wave = sum(np.sin(2 * np.pi * n * hz * t) / n for n in range(1, 8))
    if swell:
        wave = wave * np.minimum(1.0, t / swell)
    if noise:
        wave = wave + noise * np.random.default_rng(1).standard_normal(len(t))
    return np.asarray(wave)


def apart(a: np.ndarray, b: np.ndarray) -> dict[str, float]:
    """As a search measures: the candidate at the reference's level first."""
    rms = float(np.sqrt(np.mean(a**2)))
    return views.distances(
        views.look(a, RATE, NOTES), views.look(views.scaled_to(b, rms), RATE, NOTES)
    )


@pytest.mark.req("REQ-MAT-03")
def test_a_sound_is_no_distance_from_itself_at_any_level() -> None:
    same = apart(tone(), tone())
    assert same == dict.fromkeys(VIEWS, 0.0)
    louder = apart(tone(), 3 * tone())  # scaled to the reference's level first
    assert all(louder[v] == pytest.approx(0.0, abs=1e-6) for v in VIEWS)


@pytest.mark.req("REQ-MAT-03")
def test_the_pitch_view_hears_a_semitone_as_a_hundred_cents() -> None:
    found = apart(tone(220.0), tone(220.0 * 2 ** (1 / 12)))
    assert found["pitch"] == pytest.approx(100.0, abs=5.0)
    assert found["spectrum"] > 0 and found["mel"] > 0


@pytest.mark.req("REQ-MAT-03")
def test_the_loudness_view_hears_a_swell() -> None:
    found = apart(tone(), tone(swell=0.6))
    assert found["loudness"] > 1.0  # dB, on average
    assert found["pitch"] == pytest.approx(0.0, abs=2.0)  # same note


@pytest.mark.req("REQ-MAT-03")
def test_the_noise_view_hears_breath_against_tone() -> None:
    clean = apart(tone(), tone())["noise"]
    breathy = apart(tone(), tone(noise=0.5))["noise"]
    assert breathy > clean + 0.5  # log10 of flatness: noise flattens the spectrum


@pytest.mark.req("REQ-MAT-03")
def test_sounds_that_are_never_voiced_together_are_an_octave_apart() -> None:
    quiet = np.zeros(RATE)
    reference = views.look(tone(), RATE, NOTES)
    found = views.distances(reference, views.look(quiet, RATE, NOTES))
    assert found["pitch"] == views.MISS_CENTS
    silent = views.look(quiet, RATE, NOTES)
    assert views.distances(silent, silent)["noise"] == 0.0  # never heard: nothing to compare


@pytest.mark.req("REQ-MAT-03")
def test_each_view_counts_by_its_spread_and_weight() -> None:
    raws = [dict.fromkeys(VIEWS, float(n)) for n in (1, 2, 3)]
    raws[0]["pitch"] = 0.0
    scales = views.scales_of(raws)
    assert scales["mel"] == 2.0  # the median
    zero = views.scales_of([dict.fromkeys(VIEWS, 0.0)])
    assert min(zero.values()) > 0  # never 0
    one = dict.fromkeys(VIEWS, 2.0)
    assert views.total(one, scales, {}) == pytest.approx(7.0)  # seven views, each 2 / 2
    assert views.total(one, scales, {"pitch": 3.0}) == pytest.approx(9.0)
    # A candidate that blew up is as far as can be, and leaves the scales alone.
    blown = dict.fromkeys(VIEWS, math.inf)
    assert views.scales_of([*raws, blown, blown]) == views.scales_of([*raws, *raws[1:]])
    assert views.scales_of([blown])["mel"] > 0
    assert views.total(blown, scales, {}) == math.inf


@pytest.mark.req("REQ-MAT-03")
def test_stereo_is_heard_in_mono_and_silence_stays_silent() -> None:
    stereo = np.stack([tone(), np.zeros(RATE)], axis=1)
    assert np.allclose(views.mono(stereo), tone() / 2)
    assert not views.scaled_to(np.zeros(4), 0.5).any()


def placed(
    wave: np.ndarray, left: float = 1.0, right: float = 1.0, side: float = 0.0
) -> np.ndarray:
    """A mono wave in stereo: each channel's gain, and a decorrelated side added."""
    other = side * np.random.default_rng(2).standard_normal(len(wave)) * float(np.std(wave))
    return np.stack([left * wave + other, right * wave - other], axis=1)


@pytest.mark.req("REQ-MAT-03")
def test_the_space_views_hear_how_wide_a_sound_is_and_where_it_sits() -> None:
    middle = placed(tone())
    same = apart(middle, tone())  # mono is as narrow as can be heard, and in the middle
    assert all(same[v] == pytest.approx(0.0, abs=1e-6) for v in VIEWS)
    leftish = apart(middle, placed(tone(), left=1.0, right=0.5))
    assert leftish["pan"] == pytest.approx(6.02, abs=0.1)  # half as loud on the right
    assert leftish["width"] > 0  # an uneven pair has a side
    wide = apart(middle, placed(tone(), side=0.5))
    assert wide["width"] > 20 and wide["pan"] < 1  # as wide, and still in the middle
    alike = apart(placed(tone(), side=0.5), placed(tone(), side=0.5))
    assert alike["width"] == pytest.approx(0.0, abs=1e-6)
    hard = views.look(placed(tone(), right=0.0), RATE, NOTES)
    assert hard.pan.max() == views.PAN_DB  # one side only: as far as is heard


@pytest.mark.req("REQ-MAT-01")
def test_the_analysis_says_how_wide_each_quarter_is_and_where_it_sits() -> None:
    from mph.match import describe  # noqa: PLC0415

    t = np.arange(RATE) / RATE
    tone = np.sin(2 * np.pi * 220 * t)
    other = np.sin(2 * np.pi * 330 * t)
    left = np.stack([tone, 0.5 * tone], 1)  # 6 dB louder on the left, narrow
    wide = np.stack([tone + other, tone - other], 1)  # as much side as mid
    quarters = describe.space(np.concatenate([left, wide]), RATE)
    assert len(quarters) == 8
    narrow, place = quarters[0]
    assert place == pytest.approx(6.0, abs=0.1) and narrow == pytest.approx(-9.5, abs=0.2)
    assert quarters[-1] == pytest.approx((0.0, 0.0), abs=0.1)
    assert describe.space(tone, RATE)[0] == (describe.MONO_DB, 0.0)  # mono sits in the middle


@pytest.mark.req("REQ-MAT-01")
def test_the_analysis_says_where_a_hit_starts_and_how_long_it_rings() -> None:
    from mph.match import describe  # noqa: PLC0415

    t = np.arange(RATE) / RATE
    hit = np.sin(2 * np.pi * 60 * t) * np.exp(-t / 0.05)  # 20 dB down every 115 ms
    late = np.concatenate([np.zeros(RATE // 100), hit])[:RATE]  # 10 ms of silence first
    shape = describe.shape(late, RATE)
    assert shape is not None
    assert shape.onset_s == pytest.approx(0.010, abs=0.002)
    assert shape.peak_s < 0.03
    twenty, forty, sixty = shape.falls_s
    assert twenty == pytest.approx(0.010 + 0.115, abs=0.01)
    assert forty == pytest.approx(0.010 + 0.230, abs=0.01)
    assert sixty == pytest.approx(0.010 + 0.345, abs=0.01)
    held = describe.shape(np.sin(2 * np.pi * 60 * t), RATE)
    assert held is not None and held.falls_s == (None, None, None)  # it never dies away
    assert describe.shape(np.zeros(RATE), RATE) is None
