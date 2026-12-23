"""mph's own limiter, which masters a SuperCollider take to its score's
loudness (spec/components/mastering.md, REQ-MST-08)."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import numpy as np
import pyloudnorm
import pytest
from scipy import signal

from mph.bench import audio, checks, limiter, mastering, render, score
from mph.config import AudioPolicy
from tests.bench.test_mastering import CLUB_FIRST, SC, mastered
from tests.bench.test_render import cfg_for, runner

RATE = 48000


def beat(seconds: float = 8.0) -> audio.Audio:
    """A kick-like thump every half second over a quiet pad: loud peaks, as a
    dance track's kick makes them. The right channel is 0.8 of the left."""
    t = np.arange(round(seconds * RATE)) / RATE
    since = t % 0.5
    mono = 0.05 * np.sin(2 * np.pi * 220 * t) + 0.9 * np.exp(-since / 0.05) * np.sin(
        2 * np.pi * 55 * since
    )
    return np.stack([mono, 0.8 * mono], axis=1)


@pytest.mark.req("REQ-MST-08")
def test_the_look_ahead_is_each_samples_least_over_the_span_after_it() -> None:
    rng = np.random.default_rng(1)
    for count, span in ((1, 1), (5, 3), (17, 9), (100, 5), (1001, 241)):
        values = rng.random(count)
        padded = np.concatenate((values, np.full(span, values[-1])))  # the end repeats
        want = np.array([padded[i : i + span].min() for i in range(count)])
        assert np.array_equal(limiter.running_min(values, span), want), (count, span)


def hats(seconds: float = 4.0) -> audio.Audio:
    """Bursts of bright noise, as hats are: much of what is highest in them falls
    between two samples."""
    t = np.arange(round(seconds * RATE)) / RATE
    noise = np.random.default_rng(5).standard_normal(len(t))
    bright = signal.sosfilt(signal.butter(4, 12000, "highpass", fs=RATE, output="sos"), noise)
    burst = 0.5 * bright * np.exp(-(t % 0.25) / 0.02)
    return np.stack([burst, burst], axis=1)


def to_loudness(
    data: audio.Audio,
    target: float,
    *,
    true_peak: float = -0.3,
    rate: int = RATE,
    clip_db: float = 0.0,
    settle: bool = False,
) -> limiter.Mastered:
    chain = limiter.Chain.of(data, rate, to_rate=RATE, true_peak=true_peak, clip_db=clip_db)
    return limiter.to_loudness(chain, target, settle=settle)


@pytest.mark.req("REQ-MST-08")
def test_the_limiter_holds_true_peaks_at_its_ceiling_in_both_channels_alike() -> None:
    data = beat()
    out = limiter.limit(data, RATE, 12.0, -2.1)
    assert np.abs(out).max() <= 10 ** (-2.1 / 20) + 1e-9
    assert audio.true_peak_dbtp(out, RATE) == pytest.approx(-2.1, abs=0.02)
    heard = np.abs(out[:, 0]) > 1e-6  # one gain for both: the right stays 0.8 of the left
    assert np.allclose(out[heard, 1], 0.8 * out[heard, 0])
    quiet = data * 0.01  # under the ceiling, only the boost changes it
    assert np.allclose(limiter.limit(quiet, RATE, 6.0, -2.1), quiet * 10 ** (6 / 20))


@pytest.mark.req("REQ-MST-08")
def test_the_limiter_holds_the_peaks_between_samples_too() -> None:
    """A limiter that reads only the samples lets a hat's peaks a dB and more past its
    ceiling, and the delivery then turned the whole track down for them (issue #105)."""
    data = hats()
    samples = np.abs(data).max(axis=1)
    let_by = limiter.limit(data, RATE, 12.0, -1.0, peaks=samples)
    assert audio.true_peak_dbtp(let_by, RATE) > 0.2
    held = limiter.limit(data, RATE, 12.0, -1.0)
    assert audio.true_peak_dbtp(held, RATE) == pytest.approx(-1.0, abs=0.1)
    # Read at the rate it is delivered at, whatever rate the master is made at.
    double = audio.resample(data, RATE, 2 * RATE)
    peaks = limiter.true_peaks(double, 2 * RATE, RATE)
    assert len(peaks) == len(double)
    out = limiter.limit(double, 2 * RATE, 12.0, -1.0, peaks=peaks)
    delivered = audio.resample(out, 2 * RATE, RATE)
    assert audio.true_peak_dbtp(delivered, RATE) == pytest.approx(-1.0, abs=0.1)


@pytest.mark.req("REQ-MST-10")
def test_the_clipper_rounds_off_what_the_limiter_lets_past() -> None:
    data = beat()
    clipped = limiter.clip(data * 2.0, RATE, -1.0)
    assert audio.true_peak_dbtp(clipped, RATE) < -0.9
    under = data * 0.1  # nothing reaches its knee, so nothing changes
    assert np.array_equal(limiter.clip(under, RATE, -1.0), under)
    # With 3 dB of it, the limiter takes less off the sound around each peak for the same
    # loudness, so the beat keeps more of its shape; the true peaks are held all the same.
    alone, shared = to_loudness(data, -10.0), to_loudness(data, -10.0, clip_db=3.0)
    assert shared.loudness == pytest.approx(-10.0, abs=0.06)
    assert shared.boost_db < alone.boost_db - 0.3
    for made in (alone, shared):
        assert audio.true_peak_dbtp(made.audio, RATE) == pytest.approx(-0.3, abs=0.02)
        assert made.trim_db == pytest.approx(0.0, abs=0.02)


@pytest.mark.req("REQ-MST-08")
@pytest.mark.req("REQ-MST-03")
def test_holding_a_lopsided_kicks_peaks_leaves_the_master_centred() -> None:
    """A kick swings further one way than the other, so taking its peaks off shifts the
    middle of the wave, which a file mustn't leave with (DC)."""

    kicks = limiter.centred(beat(), RATE)
    assert audio.offset_db(kicks) < checks.DC_LIMIT_DBFS - 10.0
    assert audio.offset_db(limiter.limit(kicks, RATE, 12.0, -0.3)) > checks.DC_LIMIT_DBFS
    for clip_db in (0.0, 3.0):
        made = to_loudness(kicks, -9.0, clip_db=clip_db)
        assert made.boost_db > 12.0
        assert audio.offset_db(made.audio) < checks.DC_LIMIT_DBFS - 10.0
        assert audio.true_peak_dbtp(made.audio, RATE) == pytest.approx(-0.3, abs=0.05)
    t = np.arange(4 * RATE) / RATE  # and it touches nothing that is heard
    sub = 0.5 * np.sin(2 * np.pi * 30 * t)[:, None].repeat(2, axis=1)
    middle = slice(RATE, -RATE)  # a second in from either end, where the wave stops
    assert np.allclose(limiter.centred(sub, RATE)[middle], sub[middle], atol=1e-4)


@pytest.mark.req("REQ-MST-01")
@pytest.mark.req("REQ-MST-03")
@pytest.mark.req("REQ-MST-09")
def test_a_kick_that_renoises_maximizer_held_leaves_mph_centred() -> None:
    """It moves the middle of the wave too, after the strip's high-pass, so nothing in
    Renoise puts it back."""
    kicks = limiter.centred(beat(), RATE)
    own = score.Mastering(12.0, -0.7, -8.0, mono_below=120.0)
    held = np.clip(kicks * 10 ** (12 / 20), -1, 1) * 10 ** (-0.7 / 20)
    assert audio.offset_db(held) > checks.DC_LIMIT_DBFS
    made = render.Rendered(master=held, steady=kicks)
    out, worked = render._mastered(made, own, "renoise", RATE, AudioPolicy(RATE, RATE, 24, "aiff"))
    assert audio.offset_db(out.master) < checks.DC_LIMIT_DBFS - 10.0
    summed = mastering.mono_below(held, RATE, 120.0)  # and its low end is one
    assert np.array_equal(out.master, limiter.centred(summed, RATE))
    # What it is compared with, and what the Maximizer held, are from before all that.
    assert out.steady is kicks
    assert worked.held_db == render.maximizer_held(own, kicks, held, RATE)
    alone = render.out_of_renoise(held, replace(own, mono_below=0.0), RATE)
    assert np.array_equal(alone, limiter.centred(held, RATE))


@pytest.mark.req("REQ-MST-08")
def test_the_gain_falls_before_a_peak_and_comes_back_after() -> None:
    data = np.full((RATE, 2), 0.1)
    at = RATE // 2
    data[at] = 1.0
    gain = limiter.limit(data, RATE, 0.0, -6.0)[:, 0] / data[:, 0]
    ahead = round(limiter.LOOKAHEAD_S * RATE)
    assert gain[at] <= 10 ** (-6 / 20) + 1e-9  # the peak held at the ceiling
    assert gain[at - ahead // 2] < 1  # falling before it
    assert gain[at - 2 * ahead] == pytest.approx(1.0)  # but not long before
    after = at + round(10 * limiter.RELEASE_S * RATE)
    assert gain[after] == pytest.approx(1.0, abs=1e-3)  # and back ten release times after


@pytest.mark.req("REQ-MST-08")
def test_the_boost_is_the_one_that_reaches_the_loudness_asked_for() -> None:
    made = to_loudness(beat(), -12.0)
    delivered = made.audio * 10 ** (made.trim_db / 20)
    assert made.loudness == pytest.approx(-12.0, abs=limiter.TOLERANCE_LU)
    assert pyloudnorm.Meter(RATE).integrated_loudness(delivered) == pytest.approx(
        made.loudness, abs=1e-6
    )
    assert audio.true_peak_dbtp(delivered, RATE) <= -0.3 + 1e-6
    assert 0.0 < made.boost_db < limiter.BOOST_DB[1]


@pytest.mark.req("REQ-MST-08")
def test_out_of_reach_it_keeps_the_most_boost_and_too_loud_is_turned_down() -> None:
    loudest = to_loudness(beat(), 0.0)
    assert loudest.boost_db == limiter.BOOST_DB[1] and loudest.loudness < -1.0
    turned_down = to_loudness(beat(), -30.0)
    assert turned_down.boost_db < 0.0
    assert turned_down.loudness == pytest.approx(-30.0, abs=limiter.TOLERANCE_LU)


@pytest.mark.req("REQ-MST-08")
@pytest.mark.req("REQ-MST-05")
def test_the_boost_is_measured_at_the_rate_the_file_is_delivered_at() -> None:
    """Hiss goes on above 24 kHz in a 96 kHz master, where a meter counts it, and the
    delivery takes it out."""
    hiss = 0.1 * np.random.default_rng(1).standard_normal((4 * 2 * RATE, 2))
    made = to_loudness(hiss, -20.0, rate=2 * RATE)
    delivered = audio.resample(made.audio, 2 * RATE, RATE) * 10 ** (made.trim_db / 20)
    assert audio.integrated_lufs(delivered, RATE) == pytest.approx(-20.0, abs=0.06)
    assert audio.integrated_lufs(made.audio, 2 * RATE) > -18.0


@pytest.mark.req("REQ-MST-08")
@pytest.mark.req("REQ-MST-06")
def test_a_master_that_may_settle_stops_where_a_db_more_adds_a_third_of_a_lu() -> None:
    t = np.arange(8 * RATE) / RATE
    full = beat() + 0.2 * np.sin(2 * np.pi * 440 * t)[:, None]  # a pad the ceiling soon holds

    def at(boost: float) -> float:
        return audio.integrated_lufs(limiter.limit(full, RATE, boost, -0.3), RATE)

    settled, pressed = to_loudness(full, -1.0, settle=True), to_loudness(full, -1.0)
    boost = settled.boost_db
    assert settled.settled and not pressed.settled
    assert (boost, pressed.boost_db) == (12.0, limiter.BOOST_DB[1])
    assert at(boost + 1) - at(boost) <= limiter.SATURATED_LU < at(boost) - at(boost - 1)
    assert settled.limited_loudness == pytest.approx(at(boost), abs=0.05)
    assert pressed.loudness - settled.loudness < 0.5  # 6 dB more bought next to nothing
    # A loudness it reaches before that is reached as it would be without settling.
    reached = to_loudness(full, -8.0, settle=True)
    assert not reached.settled
    assert reached.boost_db == to_loudness(full, -8.0).boost_db < boost


@pytest.mark.req("REQ-MST-08")
@pytest.mark.req("REQ-AUD-05")
def test_a_mastered_tracks_supercollider_take_is_mastered_to_its_loudness(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    loaded = mastered(CLUB_FIRST.replace("loudness = -8", "loudness = -12"))
    monkeypatch.setattr(render, "load", lambda _: loaded)
    outcome = render.run("BM-MIX", cfg_for(tmp_path), runner(), None, engine="supercollider")
    report = outcome.report
    assert report["engine"] == "supercollider"
    measured = {m["name"]: m for m in report["measurements"]}  # type: ignore[attr-defined]
    loudness = measured["integrated loudness as delivered (LUFS)"]
    assert (loudness["limit"], loudness["passed"]) == ("-12 +/- 0.5", True)
    assert loudness["note"].startswith("mastered by mph's limiter, ")
    levels = report["levels"]
    delivered = levels["integrated_lufs"] + report["delivery_gain_db"]  # type: ignore[index]
    assert loudness["value"] == pytest.approx(delivered, abs=0.01)
    # The null test compares the two renders from before the limiter.
    same = measured["determinism: samples differing in a second render"]
    assert (same["passed"], same["note"]) == (True, "before mph's limiter (REQ-AUD-05)")
    # The master it keeps is the limited one, its true peaks at the score's limit already,
    # so the delivery has next to nothing left to turn down.
    master, rate = audio.read(outcome.folder / "master.wav")
    assert audio.true_peak_dbtp(master, rate) == pytest.approx(-0.3, abs=0.05)
    assert report["delivery_gain_db"] == pytest.approx(0.0, abs=0.05)


@pytest.mark.req("REQ-MST-08")
def test_an_excerpt_and_an_unmastered_score_render_as_they_are_in_supercollider(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    whole = mastered(CLUB_FIRST)
    for loaded in (score.excerpt(whole, 1, 2, id="BM-MIX-X"), mastered("")):
        monkeypatch.setattr(render, "load", lambda _, loaded=loaded: loaded)
        report = render.run(
            loaded.id, cfg_for(tmp_path), runner(), None, engine="supercollider"
        ).report
        names = {m["name"] for m in report["measurements"]}  # type: ignore[attr-defined]
        assert "integrated loudness as delivered (LUFS)" not in names, loaded.id


@pytest.mark.req("REQ-MST-08")
def test_a_settled_take_passes_under_its_loudness_and_says_why(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def loudness(master: str, benchmark: str = "BM-MIX") -> dict[str, object]:
        monkeypatch.setattr(render, "load", lambda _: mastered(master))
        report = render.run(benchmark, cfg_for(tmp_path), runner(), None, engine=SC).report
        found = {m["name"]: m for m in report["measurements"]}  # type: ignore[attr-defined]
        return found["integrated loudness as delivered (LUFS)"]  # type: ignore[no-any-return]

    club = CLUB_FIRST.replace("loudness = -8", "loudness = -1")  # out of reach
    pressed, settled = loudness(club), loudness(f"{club}settle = true\n")
    assert (pressed["limit"], pressed["passed"]) == ("-1 +/- 0.5", False)
    assert (settled["limit"], settled["passed"]) == ("up to -1 +/- 0.5", True)
    assert str(settled["note"]).endswith(
        "settled where the limiter saturates: more boost would only squash it"
    )
    # Settled over its loudness, which only a track that starts too loud could do, it fails.
    hot = checks.loudness({"integrated_lufs": -5.0}, 0.0, -8.0, -0.3, boost_db=0.0, settled=True)
    assert not hot.passed


@pytest.mark.req("REQ-MST-08")
def test_the_check_says_what_the_limiter_did() -> None:
    trimmed = checks.loudness({"integrated_lufs": -11.7}, -0.4, -12.0, -0.3, boost_db=9.5)
    assert (trimmed.value, trimmed.passed) == (-12.1, True)
    assert trimmed.note == (
        "mastered by mph's limiter, 9.50 dB of boost (REQ-MST-08); "
        "then down 0.40 dB to keep true peaks under -0.3 dBTP"
    )
    short = checks.loudness({"integrated_lufs": -14.0}, 0.0, -11.0, -0.3, boost_db=18.0)
    assert not short.passed
    assert short.note.endswith("as loud as it goes: ask the score for less loudness")
    # Too loud even turned down as far as the limiter goes: the score has to ask for more.
    hot = checks.loudness({"integrated_lufs": -5.0}, 0.0, -14.0, -0.3, boost_db=-18.0)
    assert not hot.passed
    assert hot.note == (
        "mastered by mph's limiter, -18.00 dB of boost (REQ-MST-08); "
        "as quiet as it goes: ask the score for more loudness"
    )


@pytest.mark.req("REQ-MST-08")
def test_a_search_that_never_lands_keeps_the_nearest_and_silence_stays_silent() -> None:
    def made(boost: float) -> limiter.Mastered:  # jumps over the target at 9 dB
        loudness = -12.2 if boost < 9.0 else -11.9
        return limiter.Mastered(np.zeros((1, 2)), boost, loudness, 0.0)

    found = limiter._search(made, -12.0)
    assert found.loudness == -11.9
    assert limiter.limit(np.zeros((0, 2)), RATE, 6.0, -2.1).shape == (0, 2)
