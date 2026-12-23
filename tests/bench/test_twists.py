"""Effects that twist: a phaser, a drive and a chorus as sends, settings that
move, words thrown into an echo, and how wide a strip is (spec/components/mix.md,
REQ-MIX-06 to REQ-MIX-08).

The score rules, the SuperCollider graph and a render with the fake scsynth.
The real effects are measured in ``test_real_supercollider.py``.
"""

from __future__ import annotations

import math
from dataclasses import replace
from pathlib import Path

import pytest

from mph.bench import mix, render, sc, scmix, score
from mph.bench.mix import Lane
from tests.bench.test_mix import args_of, plan_for, started
from tests.bench.test_render import cfg_for, runner

TWISTED = """
id = "BM-TWIST"
title = "Twisted"
bpm = 120
bars = 4

[voices.kick]
grid = "X . . . X . . . X . . . X . . ."
sound = { role = "kick" }

[voices.stab]
gate  = "x - - - x - - - x - - - x - - -"
notes = "C4 C4 C4 C4 C4 C4 C4 C4 C4 C4 C4 C4 C4 C4 C4 C4"
sound = { synth = "mph_stab" }
throws = { echo = ". . . . X X X X . . . . . . . ." }

[voices.stab.mix]
lowpass = 2000
send = { echo = -4, phaser = -6 }

[voices.stab.automate]
resonance = [[1, 0.1], [5, 0.9]]
pan = [[1, -1], [5, 1]]

[sends.phaser]
kind = "phaser"
beats = 32
high = 5000

[sends.grit]
kind = "drive"
drive = 20

[sends.grit.automate]
drive = [[1, 0], [5, 24]]

[sends.echo]
kind = "delay"
beats = 0.75
send = { hall = -12 }

[sends.echo.automate]
beats = [[1, 0.75], [3, 0.75], [4, 0.375]]
feedback = [[1, 0.4], [5, 0.8]]
lowpass = [[1, 8000], [5, 500]]

[sends.hall]
kind = "reverb"
decay_s = 2

[sends.hall.automate]
decay_s = [[1, 2], [5, 7]]
"""
FOUR = 'grid = "x . . . x . . . x . . . x . . ."\nsound = { role = "kick" }'


def twisted(old: str = "", new: str = "") -> score.Score:
    assert old in TWISTED, old
    return score.load_text(TWISTED.replace(old, new) if old else TWISTED)


# --- a phaser, a drive and settings that move (REQ-MIX-06) ------------------------------------


@pytest.mark.req("REQ-MIX-06")
def test_a_phaser_and_a_drive_start_with_their_settings_in_the_synths_units(
    tmp_path: Path,
) -> None:
    loaded = twisted()
    phaser, grit = loaded.sends[:2]
    assert dict(phaser.settings) == {"beats": 32.0, "low": 300.0, "high": 5000.0}
    assert dict(grit.settings) == {"drive": 20.0, "tone": 5000.0}
    bundles = sc.build(plan_for(tmp_path, loaded), score.events(loaded))
    bus = scmix.SEND_BUS
    assert args_of(started(bundles, "mph_phaser")[0]) == {
        "in": bus, "out": bus + 2, "time": 16.0, "low": 300.0, "high": 5000.0,
    }  # fmt: skip
    assert args_of(started(bundles, "mph_drive")[0]) == {
        "in": bus + 4, "out": bus + 6, "drive": 20.0, "tone": 5000.0,
    }  # fmt: skip
    # Neither has a delay line, so they need no more of SuperCollider's memory.
    delays = replace(loaded, sends=loaded.sends[2:])
    assert scmix.memory_kb(loaded, 48000) == scmix.memory_kb(delays, 48000)


@pytest.mark.req("REQ-MIX-06")
def test_an_effects_settings_move_on_control_buses(tmp_path: Path) -> None:
    loaded = twisted()
    grit, echo, hall = loaded.sends[1:]
    assert grit.lanes == (Lane("drive", ((1.0, 0.0), (5.0, 24.0))),)
    assert [lane.target for lane in echo.lanes] == ["beats", "feedback"]
    assert echo.strip.lane("lowpass") is not None  # its return strip's, as on any strip
    assert hall.lanes[0].at(3) == pytest.approx(4.5)  # evenly, in seconds
    assert echo.highest("beats") == 0.75 and echo.highest("lowpass") == 3000.0
    bundles = sc.build(plan_for(tmp_path, loaded), score.events(loaded))
    setup = bundles[0].messages
    maps = {(m.args[0], m.args[1]): m.args[2] for m in setup if m.address == "/n_map"}
    sets = {m.args[0]: m.args[1] for m in setup if m.address == "/c_set"}
    stab, effects = scmix.STRIP_NODE + 1, scmix.EFFECT_NODE
    assert {(stab, "resonance"), (stab, "pan"), (effects + 1, "drive"), (effects + 2, "time"),
            (effects + 2, "feedback"), (effects + 3, "decay")} <= set(maps)  # fmt: skip
    time = maps[(effects + 2, "time")]
    assert sets[time] == pytest.approx(0.375)  # beats, in seconds
    lines = [args_of(m) for m in started(bundles, "mph_line")]
    bent = next(line for line in lines if line["bus"] == time)
    assert (bent["from"], bent["to"]) == (pytest.approx(0.375), pytest.approx(0.1875))
    strips = {m.args[1]: args_of(m) for m in started(bundles, "mph_strip")}
    assert (strips[stab]["resonance"], strips[stab]["pan"]) == (0.1, -1.0)  # where they start


@pytest.mark.req("REQ-MIX-06")
@pytest.mark.req("REQ-TRK-03")
def test_an_excerpt_plays_the_effects_as_its_track_does() -> None:
    part = score.excerpt(twisted(), 3, 4, id="BM-TWIST-X")
    echo = part.sends[2]
    assert echo.lanes[0].points == ((1.0, 0.75), (2.0, 0.375), (3.0, 0.375))
    assert echo.lanes[1].at(1) == pytest.approx(0.6)


@pytest.mark.req("REQ-MIX-06")
@pytest.mark.parametrize(
    ("old", "new", "message"),
    [
        ("beats = 32", "", "a phaser needs beats"),
        ("beats = 32", "beats = 300", "a sweep's beats goes above 0 up to 256"),
        ("high = 5000", "high = 5", "send phaser, high needs a frequency"),
        ("drive = 20\n", "", "a drive needs drive"),
        ("drive = 20\n", "drive = 40\n", "drive goes from 0 to 36 dB, not 40"),
        ("drive = 20\n", "drive = 20\ntone = 3\n", "send grit, tone needs a frequency"),
        ("[5, 0.8]]", "[5, 1.0]]", "feedback goes from 0 to 0.98"),
        ("[4, 0.375]]", "[4, 9]]", "beats goes above 0 up to 8"),
        ("[5, 7]]", "[5, 40]]", "decay_s goes from above 0 up to 30 s"),
        ("[5, 0.9]]", "[5, 1.4]]", "resonance goes from 0 to 1, not 1.4"),
        ("pan = [[1, -1], [5, 1]]", "pan = [[1, -2]]", "pan goes from -1 \\(left\\)"),
        ("decay_s = [[1, 2], [5, 7]]", "damping = [[1, 900]]", "automates 'damping'"),
        ("[sends.hall.automate]", "[master.automate]\npan = [[1, 0]]\n[sends.hall.automate]",
         "the master has no sends and no pan"),
        ("bpm = 120", "bpm = 11", "echo comes after 0.75 beats, longer than the 4 seconds"),
    ],
)  # fmt: skip
def test_mistakes_with_effects_are_explained(old: str, new: str, message: str) -> None:
    with pytest.raises(score.ScoreError, match=message):
        twisted(old, new)


@pytest.mark.req("REQ-MIX-06")
def test_a_send_cant_feed_one_named_after_its_own_setting() -> None:
    """The name would mean two things in its ``automate`` table."""
    with pytest.raises(score.ScoreError, match="feeds a send called drive, which is one of its"):
        score.load_text(
            f'id = "X"\nbpm = 120\nbars = 1\n[voices.kick]\n{FOUR}\n'
            '[sends.grit]\nkind = "drive"\ndrive = 6\n'
            'send = { drive = -6 }\n[sends.drive]\nkind = "drive"\ndrive = 6\n'
        )


@pytest.mark.req("REQ-MIX-06")
@pytest.mark.req("REQ-REN-10")
@pytest.mark.parametrize(
    ("send", "strip", "why"),
    [
        ('kind = "phaser"\nbeats = 8', "", "a phaser in its mix"),
        ('kind = "drive"\ndrive = 8', "", "a drive in its mix"),
        ('kind = "reverb"\ndecay_s = 2\n[sends.fx.automate]\ndecay_s = [[1, 2], [2, 3]]', "",
         "effect settings that move"),
        ('kind = "reverb"\ndecay_s = 2', "pan = [[1, -1], [2, 1]]", "effect settings that move"),
        ('kind = "reverb"\ndecay_s = 2', "lowpass = [[1, 100], [2, 900]]", ""),
    ],
)  # fmt: skip
def test_only_supercollider_plays_the_new_effects_so_far(send: str, strip: str, why: str) -> None:
    moves = f"[voices.kick.automate]\n{strip}\n" if strip else ""
    track = score.load_text(
        f'id = "X"\nbpm = 120\nbars = 2\n[voices.kick]\n{FOUR}\n'
        f"mix = {{ send = {{ fx = -6 }} }}\n{moves}[sends.fx]\n{send}\n"
        '[[sections]]\nname = "All"\nbars = [1, 2]\nplay = ["kick"]\n'
    )
    assert track.supercollider_only == why
    takes = [take.name for take in score.standard_variants(track)]
    assert ("renoise" in takes) == (not why)


@pytest.mark.req("REQ-MIX-06")
@pytest.mark.req("REQ-MIX-04")
def test_a_twisted_score_passes_its_checks(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(render, "load", lambda _: twisted())
    outcome = render.run("BM-TWIST", cfg_for(tmp_path), runner(), None, engine="supercollider")
    assert [m for m in outcome.report["measurements"] if not m["passed"]] == []  # type: ignore[attr-defined]


# --- a chorus, and how wide a strip is (REQ-MIX-08) -------------------------------------------


WIDE = f"""
id = "BM-WIDE"
title = "Two sides of a chord"
bpm = 120
bars = 2

[voices.kick]
{FOUR}

[voices.pad]
notes = "C3 - - - - - - - - - - - - - - -"
gate  = "x  - - - - - - - - - - - - - - ."
sound = {{ synth = "mph_strings" }}
mix = {{ width = 1.5, send = {{ wide = -4 }} }}

[voices.pad.automate]
width = [[1, 0], [3, 2]]

[sends.wide]
kind = "chorus"
rate = 0.5
width = 0.5

[sends.wide.automate]
sweep_ms = [[1, 2], [3, 4]]
rate = [[1, 0.5], [3, 0.8]]
"""


@pytest.mark.req("REQ-MIX-08")
def test_a_chorus_starts_with_its_settings_in_seconds_and_they_move(tmp_path: Path) -> None:
    loaded = score.load_text(WIDE)
    (wide,) = loaded.sends
    assert dict(wide.settings) == {"rate": 0.5, "sweep_ms": 3.7, "tone": 8000.0}
    bundles = sc.build(plan_for(tmp_path, loaded), score.events(loaded))
    bus = scmix.SEND_BUS
    assert args_of(started(bundles, "mph_chorus")[0]) == {
        "in": bus, "out": bus + 2, "rate": 0.5, "sweep": pytest.approx(0.0037), "tone": 8000.0,
    }  # fmt: skip
    setup = bundles[0].messages
    maps = {(m.args[0], m.args[1]): m.args[2] for m in setup if m.address == "/n_map"}
    lines = [args_of(m) for m in started(bundles, "mph_line")]
    swept = next(ln for ln in lines if ln["bus"] == maps[(scmix.EFFECT_NODE, "sweep")])
    assert (swept["from"], swept["to"]) == (pytest.approx(0.002), pytest.approx(0.004))
    # Its two delay lines are held in SuperCollider's memory with the rest.
    assert scmix.memory_kb(loaded, 48000) > scmix.memory_kb(replace(loaded, sends=()), 48000)


@pytest.mark.req("REQ-MIX-08")
def test_a_strips_width_reaches_its_synth_only_when_it_has_one(tmp_path: Path) -> None:
    loaded = score.load_text(WIDE)
    pad = loaded.voice("pad").strip
    assert pad is not None and pad.width == 1.5 and pad.widens and pad.start("width") == 0.0
    strips = started(sc.build(plan_for(tmp_path, loaded), score.events(loaded)), "mph_strip")
    found = {m.args[1]: args_of(m) for m in strips}
    assert "width" not in found[scmix.STRIP_NODE]  # the kick has none of its own
    assert (found[scmix.STRIP_NODE + 1]["wd"], found[scmix.STRIP_NODE + 1]["width"]) == (1, 0.0)
    returned = next(a for a in found.values() if a["in"] == scmix.SEND_BUS + 2)
    assert (returned["wd"], returned["width"]) == (1, 0.5)
    # A score that sets none keeps the hash it had before strips could.
    plain = WIDE.replace("width = 1.5, ", "").replace("width = [[1, 0], [3, 2]]", "pan = [[1, 0]]")
    as_it_is = plain.replace("send = { wide", "width = 1, send = { wide")
    assert as_it_is != plain
    assert score.load_text(plain).digest() == score.load_text(as_it_is).digest()
    assert score.load_text(plain).digest() != loaded.digest()


@pytest.mark.req("REQ-MIX-08")
@pytest.mark.parametrize(
    ("old", "new", "message"),
    [
        ("rate = 0.5\nwidth", "width", "a chorus needs rate"),
        ("rate = 0.5\nwidth", "rate = 12\nwidth", "rate goes from 0.02 to 10 sweeps a second"),
        ("rate = 0.5\nwidth", "rate = 1\nsweep_ms = 30\nwidth", "sweep_ms goes from 0.1 to 20"),
        ("rate = 0.5\nwidth", "rate = 1\ntone = 2\nwidth", "send wide, tone needs a frequency"),
        ("width = 1.5", "width = 3", "width goes from 0 \\(mono\\) through 1"),
        ("[3, 2]]", "[3, -1]]", "width goes from 0 \\(mono\\) through 1"),
        ("[3, 4]]", "[3, 44]]", "sweep_ms goes from 0.1 to 20 ms, not 44"),
    ],
)
def test_mistakes_with_a_chorus_or_a_width_are_explained(old: str, new: str, message: str) -> None:
    assert old in WIDE, old
    with pytest.raises(score.ScoreError, match=message):
        score.load_text(WIDE.replace(old, new))


@pytest.mark.req("REQ-MIX-08")
@pytest.mark.req("REQ-REN-10")
@pytest.mark.parametrize(
    ("strip", "sends", "why"),
    [
        ("send = { fx = -6 }", '[sends.fx]\nkind = "chorus"\nrate = 1', "a chorus in its mix"),
        ("width = 0.5", "", "a strip's width in its mix"),
        ("width = 1", "", ""),
        ("send = { fx = 0 }", '[sends.fx]\nkind = "reverb"\ndecay_s = 2\nwidth = 0',
         "a strip's width in its mix"),
        ("level = -1", "[master]\nwidth = 1.2", "a strip's width in its mix"),
    ],
)  # fmt: skip
def test_only_supercollider_widens_so_far(strip: str, sends: str, why: str) -> None:
    track = score.load_text(
        f'id = "X"\nbpm = 120\nbars = 2\n[voices.kick]\n{FOUR}\nmix = {{ {strip} }}\n{sends}\n'
        '[[sections]]\nname = "All"\nbars = [1, 2]\nplay = ["kick"]\n'
    )
    assert track.supercollider_only == why


@pytest.mark.req("REQ-MIX-08")
@pytest.mark.req("REQ-MIX-04")
def test_a_wide_score_passes_its_checks(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(render, "load", lambda _: score.load_text(WIDE))
    outcome = render.run("BM-WIDE", cfg_for(tmp_path), runner(), None, engine="supercollider")
    assert [m for m in outcome.report["measurements"] if not m["passed"]] == []  # type: ignore[attr-defined]


# --- throws (REQ-MIX-07) ----------------------------------------------------------------------


@pytest.mark.req("REQ-MIX-07")
def test_a_throw_opens_a_send_on_the_steps_it_marks_and_no_others() -> None:
    lane = twisted().voice("stab").strip.lane("echo")  # type: ignore[union-attr]
    assert lane is not None
    silent = mix.SILENT_DB
    # A strip takes 5 ms to move a control, so it opens and closes that much early: a
    # hit's attack is thrown whole, and the next note's isn't.
    early = mix.SMOOTH_S / 2.0  # bars of two seconds
    assert lane.points[:5] == (
        (1.0, silent),
        (1.25 - early, silent),
        (1.25 - early, -4.0),
        (1.5 - early, -4.0),
        (1.5 - early, silent),
    )
    assert [lane.at(bar) for bar in (1.1, 1.25, 1.5, 4.3)] == [silent, -4.0, silent, -4.0]


@pytest.mark.req("REQ-MIX-07")
def test_a_throws_row_repeats_as_a_pattern_does_and_runs_on_over_a_bar_line() -> None:
    row = f"{'. ' * 12}X X X X | X X X X {'. ' * 12}"
    lane = twisted(". . . . X X X X . . . . . . . .", row.strip()).voice("stab").strip.lane("echo")  # type: ignore[union-attr]
    assert lane is not None
    opens = [bar for n, (bar, level) in enumerate(lane.points) if level == -4.0 and n % 4 == 2]
    assert opens == pytest.approx([1.75, 3.75], abs=0.003)  # one throw each, not two
    assert lane.at(2.1) == -4.0 and lane.at(2.3) == mix.SILENT_DB
    triplets = twisted(". . . . X X X X . . . . . . . .", ". . . . . . . . . X X X")
    lane = triplets.voice("stab").strip.lane("echo")  # type: ignore[union-attr]
    assert lane is not None and lane.points[1] == pytest.approx((1.7475, mix.SILENT_DB))


@pytest.mark.req("REQ-MIX-07")
@pytest.mark.req("REQ-TRK-03")
def test_an_excerpt_throws_where_its_track_does() -> None:
    row = f"{' '.join('.' * 16)} | {' '.join('X' * 16)}"
    whole = twisted(". . . . X X X X . . . . . . . .", row)
    lane = score.excerpt(whole, 2, 3, id="BM-TWIST-X").voice("stab").strip.lane("echo")  # type: ignore[union-attr]
    assert lane is not None and lane.at(1.5) == -4.0 and lane.at(2.5) == mix.SILENT_DB


@pytest.mark.req("REQ-MIX-07")
@pytest.mark.parametrize(
    ("throws", "message"),
    [
        (
            '{ hall = "X . . . . . . . . . . . . . . ." }',
            "throws to 'hall', but its mix sends noth",
        ),
        ('{ echo = "X . . ." }', "each bar of a throws row has 16 steps"),
        ('{ echo = "x . . . . . . . . . . . . . . ." }', "X where the send is open"),
        ("{ }", "throws marks the steps a send opens on"),
        ('"echo"', "throws marks the steps a send opens on"),
    ],
)
def test_mistakes_with_throws_are_explained(throws: str, message: str) -> None:
    with pytest.raises(score.ScoreError, match=message):
        twisted('{ echo = ". . . . X X X X . . . . . . . ." }', throws)


@pytest.mark.req("REQ-MIX-07")
def test_a_send_is_thrown_or_automated_not_both() -> None:
    with pytest.raises(score.ScoreError, match="throws to 'echo' and automates it: do one"):
        twisted("pan = [[1, -1], [5, 1]]", "echo = [[1, -4], [5, 0]]")
    never = mix.thrown(mix.Strip(sends=(("echo", -3.0),)), "echo", [], bar_s=2.0, where="x")
    assert never.lanes == (Lane("echo", ((1.0, mix.SILENT_DB),)),)
    first = mix.thrown(mix.Strip(sends=(("echo", -3.0),)), "echo", [(1, 2)], bar_s=2.0, where="x")
    assert first.lanes[0].points[0] == (1.0, -3.0)  # open from the start, not before it
    assert math.isclose(mix.between(0.2, 0.6, 0.5, octaves=False), 0.4)
