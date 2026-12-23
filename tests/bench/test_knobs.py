"""Knobs that turn while a voice plays (spec/components/benchmarks.md, REQ-BEN-24).

The score rules, the OSC mph sends and a render with the fake scsynth; the real
303 is measured in ``test_real_supercollider.py``.
"""

from __future__ import annotations

import re
from dataclasses import replace
from importlib import resources
from pathlib import Path

import numpy as np
import pytest

from mph.bench import kit, render, sc, score
from mph.bench.mix import Lane
from tests.bench.test_mix import args_of, plan_for, started
from tests.bench.test_render import cfg_for, renoise_ready, runner

TURNING = """
id = "BM-TURN"
title = "A 303 whose knobs turn"
bpm = 120
bars = 4

[voices.kick]
grid = "X . . . X . . . X . . . X . . ."
sound = { role = "kick" }

[voices.acid]
notes  = "C2 C2 C3 C2 D#2 C2 G2 C2 C2 A#2 C2 C3 C2 F2 C2 G2"
accent = ".  .  X  .  .   .  .  .  .  .   .  .  .  .  .  ."
slide  = ".  .  .  .  S   .  .  .  .  .   .  .  .  .  .  ."
gate   = "x  x  x  .  x   x  x  x  x  x   .  x  x  x  x  x"
sound = { synth = "mph_acid" }
params = { resonance = 0.7, drive = 3 }

[voices.acid.knobs]
cutoff = [[1, 400], [5, 1600]]
square = [[1, 0], [3, 0], [3, 1]]

[voices.hat]
grid = "x . x . x . x . x . x . x . x ."
sound = { role = "hat", synth = "mph_hat" }
seconds = 0.1
knobs = { decay = [[1, 0.03], [5, 0.2]] }
"""


def turning(old: str = "", new: str = "") -> score.Score:
    assert old in TURNING, old
    return score.load_text(TURNING.replace(old, new) if old else TURNING)


# --- the score's rules --------------------------------------------------------------------


@pytest.mark.req("REQ-BEN-24")
def test_each_note_starts_where_its_knobs_stand() -> None:
    loaded = turning()
    acid = loaded.voice("acid")
    assert acid.knobs[0] == Lane("cutoff", ((1.0, 400.0), (5.0, 1600.0)))
    notes = {e.step: dict(e.knobs) for e in score.events(loaded) if e.voice == "acid"}
    assert notes[0] == {"cutoff": 400.0, "square": 0.0}
    assert notes[32] == {"cutoff": 800.0, "square": 1.0}  # half way, in octaves; and a jump
    assert notes[16]["cutoff"] == 565.7  # to four digits, so that knobs at rest read alike
    hats = [dict(e.knobs)["decay"] for e in score.events(loaded) if e.voice == "hat"]
    assert hats[0] == 0.03 and hats[16] == pytest.approx(0.115)  # evenly, in seconds
    assert all(e.knobs == () for e in score.events(loaded) if e.voice == "kick")


@pytest.mark.req("REQ-BEN-24")
@pytest.mark.req("REQ-TRK-03")
def test_an_excerpt_turns_the_knobs_as_its_track_does() -> None:
    whole, part = turning(), score.excerpt(turning(), 3, 4, id="BM-TURN-X")
    assert part.voice("acid").knobs == (
        Lane("cutoff", ((1.0, 800.0), (3.0, 1600.0))),
        Lane("square", ((1.0, 1.0), (3.0, 1.0))),
    )
    later = [e.knobs for e in score.events(whole) if e.voice == "acid" and e.step >= 32]
    assert [e.knobs for e in score.events(part) if e.voice == "acid"] == later


@pytest.mark.req("REQ-BEN-24")
@pytest.mark.parametrize(
    ("old", "new", "message"),
    [
        ("knobs = { decay = [[1, 0.03], [5, 0.2]] }", "knobs = {}", "knobs turn a synth's cont"),
        ("knobs = { decay = [[1, 0.03], [5, 0.2]] }", "knobs = 3", "knobs turn a synth's controls"),
        ("[[1, 0.03], [5, 0.2]]", "0.2", "needs a list of \\[bar, value\\] points"),
        ("[[1, 400], [5, 1600]]", "[[5, 400], [1, 1600]]", "go in order"),
        ("[[1, 400], [5, 1600]]", "[[1, 4]]", "knob cutoff needs a frequency from 10"),
        ("[3, 0], [3, 1]]", "[3, 0], [3, nan]]", "knob square needs a number"),
        ("decay = [[1, 0.03], [5, 0.2]]", "drive = [[1, 90]]", "drive goes from 0 to 36 dB"),
    ],
)
def test_mistakes_with_knobs_are_explained(old: str, new: str, message: str) -> None:
    with pytest.raises(score.ScoreError, match=message):
        turning(old, new)


@pytest.mark.req("REQ-BEN-24")
@pytest.mark.parametrize(
    "plays", ["slices = [1, 2, 3, 4, 5, 6, 7, 8]", "clips = { a = [1, 2] }\nbar_one_s = 0"]
)
def test_a_break_and_a_clip_have_no_knobs(plays: str) -> None:
    with pytest.raises(score.ScoreError, match="knobs can't be set on a break's slices or a song"):
        score.load_text(
            f'id = "X"\nbpm = 120\nbars = 2\n[voices.loop]\n{plays}\n'
            "knobs = { rate = [[1, 1]] }\n"
            f'sound = {{ role = "break", hash = "{"ab" * 32}", why = "it" }}\n'
        )


@pytest.mark.req("REQ-BEN-24")
@pytest.mark.parametrize("value", ["nan", "inf"])
def test_what_isnt_a_number_never_reaches_a_synth(value: str) -> None:
    with pytest.raises(score.ScoreError, match=f"acid, params: drive needs a number, not {value}"):
        turning("drive = 3", f"drive = {value}")


# --- what SuperCollider is told -----------------------------------------------------------


@pytest.mark.req("REQ-BEN-24")
def test_a_bells_pitch_turns_in_octaves_since_it_plays_no_notes(tmp_path: Path) -> None:
    bell = score.load_text(
        'id = "X"\nbpm = 120\nbars = 2\n[voices.bell]\nsound = { synth = "mph_bell" }\n'
        'grid = "x . . . . . . . . . . . . . . ."\nknobs = { freq = [[1, 400], [3, 1600]] }\n'
    )
    choices = kit.choose(bell, None, tmp_path)
    sc.check_knobs(bell, choices)
    bundles = sc.build(sc.Plan(bell, choices, 48000, tmp_path / "d"), score.events(bell))
    assert [args_of(m)["freq"] for m in started(bundles, "mph_bell")] == [400, 800]


@pytest.mark.req("REQ-BEN-24")
def test_every_synths_controls_are_read_from_its_definition() -> None:
    source = resources.files("mph.bench").joinpath("synthdefs.scd").read_text("utf-8")
    names = [*re.findall(r"SynthDef\(\\(\w+)", source), "mph_play1", "mph_sampler2"]
    assert len(names) > 40
    plays = [name for name in names if "amp" in sc.controls_of(name)]
    assert len(plays) > 30 and all("out" in sc.controls_of(name) for name in plays)
    acid = sc.controls_of("mph_acid")
    assert (acid["cutoff"], acid["square"], acid["drive"]) == (420.0, 0.0, 0.0)
    assert sc.controls_of("mph_sampler2")["cutoff"] == 20000.0
    with pytest.raises(sc.RenderError, match="has no SynthDef called mph_theremin"):
        sc.controls_of("mph_theremin")


@pytest.mark.req("REQ-BEN-24")
def test_a_knob_its_synth_hasnt_got_is_refused(tmp_path: Path) -> None:
    lost = turning("square = [[1, 0], [3, 0], [3, 1]]", "wobble = [[1, 0], [5, 1]]")
    with pytest.raises(sc.RenderError, match=r"acid turns wobble, and mph_acid has no such knob"):
        sc.check_knobs(lost, kit.choose(lost, None, tmp_path))
    # Nor one that mph sets itself on every note, such as how loud it is.
    louder = turning("square = [[1, 0], [3, 0], [3, 1]]", "amp = [[1, 0], [5, 1]]")
    has = r"it has accent, cutoff, decay, drive, envmod, glide, resonance, square\)"
    with pytest.raises(sc.RenderError, match=f"acid turns amp, and mph_acid .*{has}"):
        sc.check_knobs(louder, kit.choose(louder, None, tmp_path))
    higher = turning("square = [[1, 0], [3, 0], [3, 1]]", "freq = [[1, 65], [5, 130]]")
    with pytest.raises(sc.RenderError, match=r"acid turns freq, and mph_acid has no such knob"):
        sc.check_knobs(higher, kit.choose(higher, None, tmp_path))
    # A synth that stands in for a recording that isn't here takes what it can.
    away = score.load_text(
        'id = "X"\nbpm = 120\nbars = 1\n[voices.shout]\n'
        'grid = "x . . . . . . . . . . . . . . ."\nknobs = { rate = [[1, 1], [2, 2]] }\n'
        f'sound = {{ role = "vocal", hash = "{"ab" * 32}", why = "a shout" }}\n'
    )
    sc.check_knobs(away, kit.choose(away, None, tmp_path))
    assert sc.controls_of("mph_shout").get("rate") is None


@pytest.mark.req("REQ-BEN-24")
def test_a_stand_in_plays_as_short_as_the_recording_would(tmp_path: Path) -> None:
    """A synth has no `dur`, the sampler's length: its gate closes instead."""
    chopped = score.load_text(
        'id = "BM-CHOP"\nbpm = 120\nbars = 2\n[voices.chop]\n'
        'grid = "x . . . x . . . . . . . . . . ."\n'
        "knobs = { dur = [[1, 0.25], [2, 0.25], [2, 0.1], [3, 0.1]] }\n"
        f'sound = {{ role = "vocal", hash = "{"ab" * 32}", why = "a word" }}\n'
    )
    plan = plan_for(tmp_path, chopped)
    bundles = sc.build(plan, score.events(chopped))
    assert len(started(bundles, "mph_shout")) == 4
    closed = [(b.time_s, m.args) for b in bundles for m in b.messages if m.address == "/n_set"]
    assert [round(at, 6) for at, _ in closed] == [0.25, 0.75, 2.1, 2.6]
    assert [args for _, args in closed] == [(sc.FIRST_NODE + n, "gate", 0) for n in range(4)]
    # The recording itself has a `dur`, so nothing has to close its gate.
    there = replace(plan.choices[0], path=str(tmp_path / "word.wav"), synthdef="mph_play1")
    sampled = sc.build(replace(plan, choices=(there,)), score.events(chopped))
    assert [args_of(m)["dur"] for m in started(sampled, "mph_play1")] == [0.25, 0.25, 0.1, 0.1]
    assert not [m for b in sampled for m in b.messages if m.address == "/n_set"]
    # The voice's `seconds` is the same limit, set once for every hit.
    once = score.load_text(
        'id = "BM-CHOP"\nbpm = 120\nbars = 1\n[voices.chop]\nseconds = 0.3\n'
        'grid = "x . . . x . . . . . . . . . . ."\n'
        f'sound = {{ role = "keys", hash = "{"ab" * 32}", why = "a chord" }}\n'
    )
    bundles = sc.build(plan_for(tmp_path, once), score.events(once))
    ends = [b.time_s for b in bundles for m in b.messages if m.address == "/n_set"]
    assert len(started(bundles, "mph_keys")) == 2 and ends == pytest.approx([0.3, 0.8])


@pytest.mark.req("REQ-BEN-24")
def test_notes_start_with_their_knobs_and_a_slide_takes_the_new_ones(tmp_path: Path) -> None:
    loaded = turning()
    bundles = sc.build(plan_for(tmp_path, loaded), score.events(loaded))
    notes = [args_of(m) for m in started(bundles, "mph_acid")]
    assert (notes[0]["cutoff"], notes[0]["square"], notes[0]["resonance"]) == (400.0, 0.0, 0.7)
    assert notes[-1]["cutoff"] > 1500 and notes[-1]["square"] == 1.0  # type: ignore[operator]
    slides = [
        m.args for b in bundles for m in b.messages if m.address == "/n_set" if "freq" in m.args
    ]
    assert slides and all("cutoff" in args and "square" in args for args in slides)
    hats = [args_of(m)["decay"] for m in started(bundles, "mph_hat")]
    assert hats == sorted(hats) and hats[0] == 0.03  # type: ignore[type-var]


# --- measuring it -------------------------------------------------------------------------


@pytest.mark.req("REQ-BEN-24")
@pytest.mark.req("REQ-BEN-01")
def test_a_note_is_matched_against_its_own_setting() -> None:
    loaded = turning()
    found = score.events(loaded)
    templates = render.template_events(loaded, found)
    started = {e.kind for e in render._onsets([e for e in found if e.voice == "acid"])}
    assert started <= {t.kind for t in templates if t.voice == "acid"} and len(started) > 40
    accented = [t for t in templates if t.voice == "acid" and t.accent and not t.knobs]
    assert accented and all(
        any(t == replace(a, accent=False, time_s=t.time_s) for t in templates) for a in accented
    )  # each accent beside the same note without one, both with the knobs at rest
    hats = [t for t in templates if t.voice == "hat"]
    gaps = np.diff([t.time_s for t in hats])
    assert len(hats) == 32 and gaps.max() == render.TURNED_GAP_S  # packed, there are so many
    assert render.furthest(loaded.voice("acid")) == {"cutoff": 1600.0, "square": 1.0}


@pytest.mark.req("REQ-BEN-24")
@pytest.mark.req("REQ-AUD-04")
def test_a_turning_voice_renders_and_its_drive_is_probed_at_its_furthest(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(render, "load", lambda _: turning())
    cfg = cfg_for(tmp_path)
    cfg = replace(cfg, retention=replace(cfg.retention, keep_work=True))
    outcome = render.run("BM-TURN", cfg, runner(), None, engine="supercollider")
    measured = {m["name"]: m for m in outcome.report["measurements"]}  # type: ignore[attr-defined]
    assert [m for m in measured.values() if not m["passed"]] == []
    assert "aliasing: acid, driven, inharmonic energy (dB)" in measured
    work = outcome.folder / "work"  # a pass for each voice that turns, beside everyone else's
    passes = {"templates.osc", "templates-acid.osc", "templates-hat.osc"}
    assert {p.name for p in work.glob("templates*.osc")} == passes
    assert (work / "templates" / "kick.wav").is_file()  # split from theirs (REQ-TRK-06)
    assert (work / "probe-acid-driven.wav").is_file()


@pytest.mark.req("REQ-BEN-24")
@pytest.mark.req("REQ-BEN-10")
def test_only_supercollider_turns_knobs_so_far(tmp_path: Path) -> None:
    track = turning(
        "bars = 4\n",
        'bars = 4\nsections = [{ name = "All", bars = [1, 4], play = ["kick", "acid", "hat"] }]\n',
    )
    only = track.supercollider_only
    assert only == "knobs that turn while a voice plays"
    assert [take.name for take in score.standard_variants(track)] == ["supercollider"]
    home = renoise_ready(tmp_path, cfg_for(tmp_path))
    with pytest.raises(sc.RenderError, match=r"knobs that turn .*only SuperCollider can play"):
        render.pick_engine("renoise", home, only=only)
    assert render.pick_engine("auto", home, only=only) == "supercollider"
