"""Mastering: Renoise's Maximizer on the master track and the loudness a
mastered take must reach (spec/components/mastering.md, REQ-MST-01, REQ-MST-05).

The Maximizer's place on the master track, and what the bridge tool sets on
it, are in ``tests/renoise/test_mixer.py``.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from mph.bench import checks, render, score
from mph.bench.mix import Strip
from mph.renoise import bridge
from tests.bench.fake_renoise import FakeRenoise
from tests.bench.test_mix import MIXED
from tests.bench.test_render import cfg_for, renoise_ready, runner
from tests.renoise.test_mixer import ARRANGED

MASTERED = """
[master]
highpass = 25
maximizer = { boost = 4.5, ceiling = -1.5 }
loudness = -14
"""
ONLY = 'id = "X"\nbpm = 120\nbars = 4\n[voices.kick]\ngrid = "x . . . x . . . x . . . x . . ."\n'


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
    ],
)
def test_mastering_mistakes_are_explained(master: str, message: str) -> None:
    with pytest.raises(score.ScoreError, match=message):
        score.load_text(ONLY + "[master]\n" + master + "\n")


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


@pytest.mark.lua
@pytest.mark.req("REQ-MST-05")
def test_a_mastered_renoise_take_checks_its_loudness_as_delivered(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    line = "maximizer = { boost = 4.5, ceiling = -1.5 }"
    assert line in ARRANGED
    loaded = score.load_text(ARRANGED.replace(line, f"{line}\nloudness = -14"))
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
