"""Mastering: Renoise's Maximizer on the master track, the loudness and true
peaks a mastered take must keep to, and a track's two masters, the club one
first and a streaming one beside it (spec/components/mastering.md,
REQ-MST-01, REQ-MST-05, REQ-MST-06).

The Maximizer's place on the master track, and what the bridge tool sets on
it, are in ``tests/renoise/test_mixer.py``.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from mph.bench import audio, checks, render, sc, score
from mph.bench.mix import Strip
from mph.proc import Runner
from mph.renoise import bridge
from tests.bench.fake_renoise import FakeRenoise
from tests.bench.test_mix import MIXED
from tests.bench.test_render import cfg_for, renoise_ready, runner
from tests.renoise.test_mixer import ARRANGED

SC = "supercollider"
MASTERED = """
[master]
highpass = 25
maximizer = { boost = 4.5, ceiling = -1.5 }
loudness = -14
"""
ONLY = 'id = "X"\nbpm = 120\nbars = 4\n[voices.kick]\ngrid = "x . . . x . . . x . . . x . . ."\n'
CLUB_MASTER = (
    "master = { maximizer = { boost = 11, ceiling = -1.2 }, loudness = -8, true_peak = -0.3 }"
)
CLUB = f'\n[variants.club]\ntitle = "mastered for the club"\nengine = "renoise"\n{CLUB_MASTER}\n'
CLUB_FIRST = """
[master]
highpass = 25
maximizer = { boost = 11, ceiling = -1.2 }
loudness = -8
true_peak = -0.3
"""
STREAMING = (
    '\n[variants.streaming]\ntitle = "mastered for streaming"\nengine = "renoise"\n'
    "master = { maximizer = { boost = 5, ceiling = -2 }, loudness = -14, true_peak = -1 }\n"
)


def mastered(master: str = MASTERED) -> score.Score:
    return score.load_text(MIXED.format(master=master))


@pytest.mark.req("REQ-MST-01")
@pytest.mark.req("REQ-MST-05")
def test_the_master_carries_a_maximizer_and_the_loudness_it_reaches() -> None:
    loaded = mastered()
    assert loaded.mastering == score.Mastering(boost=4.5, ceiling=-1.5, loudness=-14.0)
    assert loaded.master == Strip(highpass=25.0)
    plain = mastered("[master]\nhighpass = 25\n")
    assert plain.mastering is None and loaded.digest() != plain.digest()
    # Measuring voices leaves the master out, the Maximizer too.
    assert score.unmixed(loaded).mastering is None
    # An excerpt goes through the same Maximizer, so it sounds as it does in
    # the master, but the loudness is the whole track's to reach.
    part = score.excerpt(loaded, 2, 3, id="BM-MIX-X")
    assert part.mastering == score.Mastering(boost=4.5, ceiling=-1.5, loudness=None)
    # A Maximizer alone makes a mixed score with a plain master strip.
    alone = score.load_text(ONLY + "[master]\nmaximizer = { boost = 0, ceiling = -1 }\n")
    assert alone.mixed and alone.master == Strip()
    assert alone.mastering == score.Mastering(boost=0.0, ceiling=-1.0)


@pytest.mark.req("REQ-MST-01")
@pytest.mark.req("REQ-MST-05")
@pytest.mark.parametrize(
    ("master", "message"),
    [
        ("loudness = -14", "the master's loudness needs a maximizer to reach it"),
        ("maximizer = 3", r"maximizer is \{ boost = dB, ceiling = dB \}, not 3"),
        ("maximizer = { boost = 2 }", r"maximizer is \{ boost = dB, ceiling = dB \}"),
        ("maximizer = { boost = 19, ceiling = -1 }", "boost goes from 0 to 18 dB, not 19"),
        ("maximizer = { boost = true, ceiling = -1 }", "boost goes from 0 to 18 dB, not True"),
        ("maximizer = { boost = 2, ceiling = 0.5 }", "ceiling goes from -6 to 0 dB, not 0.5"),
        (
            "maximizer = { boost = 2, ceiling = -1 }\nloudness = 3",
            "loudness is integrated LUFS, between -40 and 0, not 3",
        ),
        ("maximiser = { boost = 2, ceiling = -1 }", "a strip takes .*, not maximiser"),
        ("true_peak = -1", "the master's true_peak needs a maximizer to hold it"),
        (
            "maximizer = { boost = 2, ceiling = -1 }\ntrue_peak = 0.5",
            "true_peak is dBTP, from -6 to 0, not 0.5",
        ),
        (
            'maximizer = { boost = 2, ceiling = -1 }\ntrue_peak = "-1"',
            "true_peak is dBTP, from -6 to 0, not '-1'",
        ),
        (
            "maximizer = { boost = 2, ceiling = -1 }\nsettle = true",
            "the master settles under a loudness, so it needs one",
        ),
        ("maximizer = { boost = 2, ceiling = -1 }\nloudness = -8\nsettle = 1", "settle is"),
    ],
)
def test_mastering_mistakes_are_explained(master: str, message: str) -> None:
    with pytest.raises(score.ScoreError, match=message):
        score.load_text(ONLY + "[master]\n" + master + "\n")


@pytest.mark.req("REQ-MST-05")
def test_a_master_may_set_the_true_peaks_its_delivery_holds() -> None:
    loaded = mastered(MASTERED + "true_peak = -0.3\n")
    assert loaded.mastering == score.Mastering(4.5, -1.5, -14.0, true_peak=-0.3)
    assert loaded.digest() != mastered().digest()
    # A master that doesn't set one keeps the hash it had before it could.
    assert mastered().digest() == "6cec9d8a1a9cbb90"


@pytest.mark.req("REQ-MST-08")
def test_a_master_may_settle_under_its_loudness() -> None:
    loaded = mastered(MASTERED + "settle = true\n")
    assert loaded.mastering == score.Mastering(4.5, -1.5, -14.0, settle=True)
    assert loaded.digest() != mastered().digest()
    # Off is what every master was before there was a choice, so it keeps its hash.
    assert mastered(MASTERED + "settle = false\n").digest() == mastered().digest()
    # An excerpt has no loudness to settle under (REQ-MST-05).
    assert score.excerpt(loaded, 2, 3, id="BM-MIX-X").mastering == score.Mastering(4.5, -1.5)
    # A variant's master is a Renoise take's own, and only mph's limiter settles.
    with pytest.raises(score.ScoreError, match=r"its master takes maximizer, .*; the strip"):
        score.load_text(
            MIXED.format(master=CLUB_FIRST)
            + STREAMING.replace("true_peak", "settle = true, true_peak")
        )


@pytest.mark.req("REQ-MST-01")
def test_a_renoise_masters_report_says_what_the_maximizer_took_off() -> None:
    rate = 48000
    at = np.arange(8 * rate) / rate
    quiet = np.repeat(0.05 * np.sin(2 * np.pi * 440 * at)[:, None], 2, axis=1)
    into = np.where(at[:, None] >= 4, 4 * quiet, quiet)  # its second half is the loud one
    out = np.where(at[:, None] >= 4, into * 10 ** (3 / 20), into * 10 ** (5 / 20))
    own = score.Mastering(6.0, -1.0, compressor=score.Compressor(-18.0, 2.0, 30.0, 250.0, 0.0))
    made = render.Rendered(master=out, steady=into)
    held = render._held_in_renoise(made, own, rate)
    # Of its 6 dB, where the track is loudest: the ceiling turned 1 dB of them down again.
    assert held == pytest.approx(2.0, abs=0.05)
    did = render._by_renoise(own, render.Worked(held_db=held))
    assert (did["maximizer_db"], did["held_db"]) == (6.0, 2.0)
    assert did["compressor"] == {
        **{"threshold": -18.0, "ratio": 2.0, "attack_ms": 30.0, "release_ms": 250.0, "makeup": 0.0}
    }
    # A trial has no render from before the Maximizer, and one that leaves out a voice that
    # plays by chance isn't what went into it.
    assert render._held_in_renoise(replace(made, steady=None), own, rate) is None
    assert render._held_in_renoise(replace(made, chance=("bells",)), own, rate) is None


@pytest.mark.req("REQ-MST-03")
def test_a_delivered_file_is_checked_for_clipping_dc_and_a_wide_low_end() -> None:
    rate = 48000
    at = np.arange(2 * rate) / rate
    bass, tune = 0.4 * np.sin(2 * np.pi * 50 * at), 0.2 * np.sin(2 * np.pi * 700 * at)

    def failed(left: np.ndarray, right: np.ndarray) -> list[str]:
        data = np.stack([left, right], axis=1)
        found = checks.delivered(data, rate, 24, -0.3)
        assert len(found) == 4
        return [c.name.split(" (")[0] for c in found if not c.passed]

    assert failed(bass + tune, bass - tune) == []  # wide above the bass is as it should be
    assert failed(bass + tune, 0.3 * bass + tune) == []  # a bass a little to one side
    turned = 0.4 * np.sin(2 * np.pi * 50 * at + np.pi / 2)
    assert failed(bass + tune, turned + tune) == ["channels alike below 120 Hz"]
    assert failed(bass + 0.01, bass) == ["DC offset as delivered"]
    clipped = np.clip(3 * bass, -1, 1)
    assert failed(clipped, clipped) == ["true peak as delivered", "samples at full scale"]
    silent = np.zeros(rate)
    assert failed(silent, silent) == []


@pytest.mark.req("REQ-MST-05")
def test_the_delivery_trim_holds_true_peaks_at_the_rate_delivered() -> None:
    rate = 96000
    seconds = np.arange(rate) / rate
    tone = np.stack([np.sin(2 * np.pi * 1000 * seconds)] * 2, axis=1)  # about 0 dBTP
    peak = audio.true_peak_dbtp(audio.resample(tone, rate, 48000), 48000)
    trim = render._ceiling_gain(tone, rate, 48000, -0.3)
    assert trim == pytest.approx(-0.3 - peak) and trim < 0
    assert render._ceiling_gain(tone / 2, rate, 48000, -0.3) == 0.0  # under it: left alone


@pytest.mark.req("REQ-MST-05")
@pytest.mark.req("REQ-FBK-01")
def test_a_reports_levels_are_the_delivered_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A tone at 30 kHz is in a 96 kHz master and not in the file that is played."""
    real = render._render_supercollider

    def whistling(
        runner: Runner, tools: sc.Tools, setup: render.Setup, *, stems: bool = True
    ) -> render.Rendered:
        rendered = real(runner, tools, setup, stems=stems)
        seconds = np.arange(len(rendered.master)) / setup.rate
        return replace(
            rendered,
            master=rendered.master + 0.5 * np.sin(2 * np.pi * 30000 * seconds)[:, None],
        )

    monkeypatch.setattr(render, "_render_supercollider", whistling)
    outcome = render.run("BM-DRUM-01", cfg_for(tmp_path, rate=96000), runner(), None, engine=SC)
    trim, levels = outcome.report["delivery_gain_db"], outcome.report["levels"]
    played, rate = audio.read(outcome.folder / "BM-DRUM-01.aiff")
    heard = levels["integrated_lufs"] + trim  # type: ignore[index]
    assert heard == pytest.approx(audio.integrated_lufs(played, rate), abs=0.02)
    peak = levels["true_peak_dbtp"] + trim  # type: ignore[index]
    assert peak == pytest.approx(audio.true_peak_dbtp(played, rate), abs=0.02)
    master, own = audio.read(outcome.folder / "master.wav")
    assert (rate, own) == (48000, 96000)
    assert audio.integrated_lufs(master, own) > heard + 1.0


@pytest.mark.req("REQ-MST-06")
def test_a_club_master_is_a_renoise_take_with_its_own_maximizer_loudness_and_peaks() -> None:
    loaded = score.load_text(MIXED.format(master=MASTERED) + CLUB)
    club, variant = score.variant_of(loaded, "club")
    assert variant.engine == "renoise" and variant.as_scored  # the parts play as written
    assert club.mastering == score.Mastering(11.0, -1.2, -8.0, true_peak=-0.3)
    assert club.master == loaded.master  # through the score's own master strip
    assert loaded.mastering == score.Mastering(4.5, -1.5, -14.0)  # the streaming one stays
    # An excerpt's club master sounds as the track's does; the loudness is
    # the whole track's to reach.
    part, _ = score.variant_of(score.excerpt(loaded, 2, 3, id="BM-MIX-X"), "club")
    assert part.mastering == score.Mastering(11.0, -1.2, None, true_peak=-0.3)


@pytest.mark.req("REQ-MST-06")
def test_a_tracks_own_master_is_for_the_club_and_streaming_is_a_variant() -> None:
    # Dean, 2026-12-12: master for a competent DJ playing out on club gear, with
    # streaming second, so a track's own master is its club master.
    loaded = score.load_text(MIXED.format(master=CLUB_FIRST) + STREAMING)
    assert loaded.mastering == score.Mastering(11.0, -1.2, -8.0, true_peak=-0.3)
    streaming, variant = score.variant_of(loaded, "streaming")
    assert variant.engine == "renoise" and variant.as_scored  # the same parts, played
    assert streaming.mastering == score.Mastering(5.0, -2.0, -14.0, true_peak=-1.0)
    assert streaming.master == loaded.master and streaming.chance == loaded.chance
    # A block cut from it goes through the club master; the loudness is the track's.
    part = score.excerpt(loaded, 2, 3, id="BM-MIX-X")
    assert part.mastering == score.Mastering(11.0, -1.2, None, true_peak=-0.3)


@pytest.mark.req("REQ-MST-01")
@pytest.mark.req("REQ-MST-06")
def test_a_variants_master_has_a_compressor_only_when_it_says_so() -> None:
    # The two are measured together, so one that names its Maximizer alone means it alone.
    glued = CLUB_FIRST + "compressor = { threshold = -16 }\nmono_below = 120\n"
    own = "compressor = { threshold = -12 }, maximizer = { boost = 5, ceiling = -2 }"
    also = '[variants.gentle]\nengine = "renoise"\nmaster = { ' + own + " }\n"
    loaded = score.load_text(MIXED.format(master=glued) + STREAMING + also)
    assert loaded.mastering is not None and loaded.mastering.compressor is not None
    streaming = score.variant_of(loaded, "streaming")[0].mastering
    assert streaming is not None and streaming.compressor is None
    assert streaming.mono_below == 120.0  # its low end is the track's (REQ-MST-09)
    gentle = score.variant_of(loaded, "gentle")[0].mastering
    assert gentle is not None and gentle.compressor is not None
    assert gentle.compressor.threshold == -12.0


@pytest.mark.req("REQ-MST-06")
@pytest.mark.parametrize(
    ("variant", "message"),
    [
        ('engine = "renoise"\nmaster = { loudness = -8 }', r"its master is \{ maximizer = "),
        (
            'engine = "renoise"\n'
            "master = { maximizer = { boost = 9, ceiling = -1 }, highpass = 30 }",
            "the strip stays the score's, so not highpass",
        ),
        (
            "master = { maximizer = { boost = 9, ceiling = -1 } }",
            'a master is made in Renoise .*: add engine = "renoise"',
        ),
        (
            'engine = "renoise"\n'
            "master = { maximizer = { boost = 9, ceiling = -1 }, true_peak = 1 }",
            "variant club: the master's true_peak is dBTP, from -6 to 0, not 1",
        ),
    ],
)
def test_club_master_mistakes_are_explained(variant: str, message: str) -> None:
    with pytest.raises(score.ScoreError, match=message):
        score.load_text(MIXED.format(master=MASTERED) + "\n[variants.club]\n" + variant + "\n")
    if (
        "true_peak = 1" in variant
    ):  # and a score with no Maximizer of its own has no master to replace
        plain = ONLY + '[variants.club]\nengine = "renoise"\n' + CLUB_MASTER + "\n"
        with pytest.raises(score.ScoreError, match="give the score its main master first"):
            score.load_text(plain)


@pytest.mark.req("REQ-MST-05")
def test_the_loudness_check_says_which_way_to_move_the_maximizer() -> None:
    near = checks.loudness({"integrated_lufs": -14.3}, 0.0, -14.0, -1.0)
    assert (near.value, near.limit, near.passed, near.note) == (-14.3, "-14 +/- 0.5", True, "")
    # A trim to keep true peaks under the ceiling counts against the loudness.
    trimmed = checks.loudness({"integrated_lufs": -15.0}, -0.4, -14.0, -1.0)
    assert trimmed.value == pytest.approx(-15.4) and not trimmed.passed
    assert trimmed.note == (
        "the delivery turned it down 0.40 dB to keep true peaks under -1 dBTP: lower the "
        "Maximizer's ceiling; raise the Maximizer's boost by about 1.4 dB"
    )
    loud = checks.loudness({"integrated_lufs": -12.0}, 0.0, -14.0, -1.0)
    assert not loud.passed and loud.note == "lower the Maximizer's boost by about 2.0 dB"
    club = checks.loudness({"integrated_lufs": -8.2}, -0.2, -8.0, -0.3)  # REQ-MST-06
    assert club.passed and "to keep true peaks under -0.3 dBTP" in club.note


@pytest.mark.lua
@pytest.mark.req("REQ-MST-05")
def test_a_mastered_renoise_take_checks_its_loudness_as_delivered(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    line = "maximizer = { boost = 4.5, ceiling = -1.5 }"
    assert line in ARRANGED  # settling is for mph's own limiter: the Maximizer's boost is set
    loaded = score.load_text(ARRANGED.replace(line, f"{line}\nloudness = -14\nsettle = true"))
    monkeypatch.setattr(render, "load", lambda _: loaded)
    cfg = cfg_for(tmp_path)
    home = renoise_ready(tmp_path, cfg)
    fake = FakeRenoise(bridge.jobs_dir(cfg))
    report = render.run("BM-ARR", cfg, runner(), None, home=home, clock=fake.clock()).report
    measured = {m["name"]: m for m in report["measurements"]}  # type: ignore[attr-defined]
    loudness = measured["integrated loudness as delivered (LUFS)"]
    levels = report["levels"]
    delivered = levels["integrated_lufs"] + report["delivery_gain_db"]  # type: ignore[index]
    assert loudness["value"] == pytest.approx(delivered, abs=0.01)
    assert loudness["limit"] == "-14 +/- 0.5"
    assert loudness["passed"] == (abs(loudness["value"] + 14) <= 0.5)


@pytest.mark.lua
@pytest.mark.req("REQ-MST-06")
@pytest.mark.req("REQ-MST-07")
def test_a_club_master_renders_to_its_own_loudness_and_reports_its_shape(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    line = "maximizer = { boost = 4.5, ceiling = -1.5 }"
    loaded = score.load_text(ARRANGED.replace(line, f"{line}\nloudness = -14") + CLUB)
    monkeypatch.setattr(render, "load", lambda _: loaded)
    cfg = cfg_for(tmp_path)
    home = renoise_ready(tmp_path, cfg)
    fake = FakeRenoise(bridge.jobs_dir(cfg))
    outcome = render.run(
        "BM-ARR", cfg, runner(), None, home=home, clock=fake.clock(), variant="club"
    )
    report = outcome.report
    assert report["variant"] == "club"
    measured = {m["name"]: m for m in report["measurements"]}  # type: ignore[attr-defined]
    assert measured["integrated loudness as delivered (LUFS)"]["limit"] == "-8 +/- 0.5"
    levels = report["levels"]
    assert {"max_short_term_lufs", "loudness_range_lu"} <= set(levels)  # type: ignore[call-overload]
    # The fake has no Maximizer, so all of the boost reads as held off, but for what the
    # ceiling would have turned down (REQ-MST-01).
    did = report["mastering"]
    assert did == {"maximizer_db": 11.0, "held_db": pytest.approx(11.0 - 1.2, abs=0.1)}
