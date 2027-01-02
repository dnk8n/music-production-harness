"""A voice that plays Surge XT in the Renoise take (spec/components/renoise.md:
REQ-REN-13, REQ-REN-15)."""

from __future__ import annotations

import base64
import re
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from mph.bench import audio, checks, levels, render, sc, score
from mph.bench.audio import Match
from mph.bench.score import Event, Plugged, Route, ScoreError, Turn
from mph.renoise import bridge, mixplan, surge
from mph.renoise import plan as song_plan
from tests.bench import fake_renoise
from tests.bench.fake_renoise import PLUGIN_LEVEL, FakeRenoise
from tests.bench.test_render import cfg_for, renoise_ready, runner
from tests.renoise.test_surge import fxp

GATE = "x" + " ." * 15
BASS = f"""
id = "BM-PLUG"
title = "A bass that plays Surge XT in Renoise"
bpm = 120
bars = 2
sections = [{{ name = "Groove", bars = [1, 2], play = ["kick", "bass"] }}]

[voices.kick]
grid = "X . . . X . . . X . . . X . . ."
sound = {{ synth = "mph_kick909" }}

[voices.bass]
notes = "{" ".join(["C2"] * 16)}"
gate = "{GATE}"
sound = {{ synth = "mph_bass" }}
"""
PLUGGED = """
[voices.bass.renoise]
plugin = "Surge XT"
patch = "patches_factory/Basses/Acid Classic.fxp"
turn = [["A Osc 1 Type", "Sine", 0.0909], ["A Filter 1 Cutoff", "233.08 Hz", 0.4375]]
"""


LFO_TO_AMP = '["Voice LFO 1", "a_vca_level", -48]'
BUILT = PLUGGED.replace("Basses/Acid Classic", "Templates/Init Saw")
BUILT += f'route = [{LFO_TO_AMP}, ["Filter EG", "a_pitch", 3], ["Voice LFO 3", "a_pan", 1, 2]]\n'
TRAIN = "function process(state) state.output = {0, 1} return state end"
PAN_2 = '["Voice LFO 1", "a_pan", 1, 2]'
BUILT += f'formula = {{ a_lfo2 = "{TRAIN}" }}\n'
INIT = '<patch revision="21"><meta name="Init Saw" /><parameters>'
INIT += '<a_vca_level type="2" value="0.000000" /><a_pan type="2" value="0.000000" />'
INIT += '<a_lfo2_shape type="0" value="0" />'
INIT += '<a_pitch type="2" value="0.000000"><modrouting source="6" depth="2.000000" '
INIT += 'muted="0" source_index="0" /></a_pitch></parameters></patch>'


def plugged(table: str = PLUGGED) -> score.Score:
    return score.load_text(BASS + table)


@pytest.mark.req("REQ-REN-15")
def test_a_voice_names_a_patch_and_the_knobs_its_recipe_turned() -> None:
    bass = plugged().voice("bass")
    assert bass.renoise == Plugged(
        "Surge XT",
        "patches_factory/Basses/Acid Classic.fxp",
        turn=(Turn("A Osc 1 Type", "Sine", 0.0909), Turn("A Filter 1 Cutoff", "233.08 Hz", 0.4375)),
    )
    assert plugged().voice("kick").renoise is None
    as_vst3 = plugged(PLUGGED.replace('plugin = "Surge XT"', 'plugin = "Surge XT"\nkind = "VST3"'))
    assert as_vst3.voice("bass").renoise.kind == "VST3"  # type: ignore[union-attr]
    windows = PLUGGED.replace("patches_factory/Basses/", "patches_factory\\\\Basses\\\\")
    assert plugged(windows).voice("bass").renoise.patch.startswith("patches_factory/Basses/")  # type: ignore[union-attr]
    assert plugged().voice("bass").renoise.transpose == 0  # type: ignore[union-attr]
    up = plugged(PLUGGED + "transpose = 24\n").voice("bass").renoise
    assert up is not None and up.transpose == 24


@pytest.mark.req("REQ-REN-15")
@pytest.mark.parametrize(
    ("change", "message"),
    [
        (('plugin = "Surge XT"', 'plugin = ""'), "names the plug-in"),
        (('plugin = "Surge XT"', 'plugin = "Surge XT"\nkind = "CLAP"'), 'kind is "AU" or "VST3"'),
        (('plugin = "Surge XT"', 'plugin = "Surge XT"\nvolume = 2'), "has no volume: it takes"),
        (("patches_factory/Basses/Acid Classic.fxp", "/etc/passwd.fxp"), "inside the plug-in's"),
        (("patches_factory/Basses/Acid Classic.fxp", "../../x.fxp"), "inside the plug-in's"),
        (("Acid Classic.fxp", "Acid Classic.wav"), "names a patch file"),
        (('"Sine", 0.0909', '"Sine", 1.5'), "raw value from 0 to 1"),
        (('"Sine", 0.0909', '"Sine"'), "turn lists"),
        (('["A Osc 1 Type", "Sine", 0.0909]', '["", "Sine", 0.0909]'), "turn lists"),
        (('"Sine", 0.0909', '"Sine", true'), "turn lists"),
        (
            ('"A Filter 1 Cutoff", "233.08 Hz"', '"A Osc 1 Type", "Sine"'),
            "turns A Osc 1 Type twice",
        ),
        (('plugin = "Surge XT"', 'plugin = "Surge XT"\ntranspose = 24.5'), "a whole number"),
        (('plugin = "Surge XT"', 'plugin = "Surge XT"\ntranspose = 49'), "from -48 to 48"),
        (('plugin = "Surge XT"', 'plugin = "Surge XT"\ntranspose = -49'), "from -48 to 48"),
        (('plugin = "Surge XT"', 'plugin = "Surge XT"\ntranspose = "24"'), "a whole number"),
        (('plugin = "Surge XT"', 'plugin = "Surge XT"\ntranspose = true'), "a whole number"),
        (('plugin = "Surge XT"', 'plugin = "Surge XT"\nducked = "yes"'), "true or false"),
        (('plugin = "Surge XT"', 'plugin = "Surge XT"\ngain_db = 13'), "from -30 to 12"),
        (('plugin = "Surge XT"', 'plugin = "Surge XT"\ngain_db = "-6"'), "gain_db is dB"),
        (('plugin = "Surge XT"', 'plugin = "Surge XT"\nroute = "LFO"'), "route is a list"),
        (('plugin = "Surge XT"', 'plugin = "Surge XT"\nformula = { lfo3 = "x" }'), "formula gives"),
        (
            ('plugin = "Surge XT"', 'plugin = "Surge XT"\nformula = { a_lfo12 = "x" }'),
            "formula gives",
        ),
        (
            ('plugin = "Surge XT"', 'plugin = "Surge XT"\nformula = { a_lfo2 = " " }'),
            "formula gives",
        ),
        (('plugin = "Surge XT"', 'plugin = "Surge XT"\nformula = "x"'), "formula gives"),
        (
            (
                'plugin = "Surge XT"',
                'plugin = "Surge XT"\nroute = [["Voice LFO 1", "a_pan", 1, 9]]',
            ),
            "route lists",
        ),
        (
            (
                'plugin = "Surge XT"',
                'plugin = "Surge XT"\nroute = [["Voice LFO 1", "a_pan", 1, 0]]',
            ),
            "route lists",
        ),
        (
            ('plugin = "Surge XT"', f'plugin = "Surge XT"\nroute = [{PAN_2}, {PAN_2}]'),
            "routes Voice LFO 1's output 2 to a_pan twice",
        ),
        (
            (
                'plugin = "Surge XT"',
                'plugin = "Surge XT"\nroute = [["Voice LFO 1", "a_vca_level"]]',
            ),
            "route lists",
        ),
        (
            ('plugin = "Surge XT"', 'plugin = "Surge XT"\nroute = [["Voice LFO 1", "A VCA", 1]]'),
            "route lists",
        ),
        (
            (
                'plugin = "Surge XT"',
                'plugin = "Surge XT"\nroute = [["Voice LFO 1", "a_vca_level", nan]]',
            ),
            "route lists",
        ),
        (
            ('plugin = "Surge XT"', 'plugin = "Surge XT"\nroute = [["LFO 9", "a_vca_level", 1]]'),
            "route's sources are Velocity",
        ),
        (
            ('plugin = "Surge XT"', f'plugin = "Surge XT"\nroute = [{LFO_TO_AMP}, {LFO_TO_AMP}]'),
            "routes Voice LFO 1 to a_vca_level twice",
        ),
    ],
)
def test_renoise_table_mistakes(change: tuple[str, str], message: str) -> None:
    old, new = change
    assert old in PLUGGED
    with pytest.raises(ScoreError, match=message):
        plugged(PLUGGED.replace(old, new, 1))


@pytest.mark.req("REQ-REN-15")
def test_a_voice_built_from_a_plain_patch_has_its_routings_written_in_before_it_loads(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    data = tmp_path / "Surge XT"
    patch_file = data / "patches_factory" / "Templates" / "Init Saw.fxp"
    patch_file.parent.mkdir(parents=True)
    patch_file.write_bytes(made := fxp(surge.Patch(INIT), b"Init Saw"))
    monkeypatch.setattr(surge, "DATA", data)
    bass = plugged(BUILT).voice("bass")
    assert bass.renoise is not None
    assert bass.renoise.route == (
        Route("Voice LFO 1", "a_vca_level", -48.0),
        Route("Filter EG", "a_pitch", 3.0),
        Route("Voice LFO 3", "a_pan", 1.0, output=2),
    )
    assert bass.renoise.formula == (("a_lfo2", TRAIN),)

    xml = render.patches([bass])["bass"].xml

    # Written as Surge XT writes them: inside the knob's element, after any it had.
    routing = '<modrouting source="{}" depth="{}" muted="0" source_index="0" />'
    held = routing.format(17, "-48.000000")
    assert f'<a_vca_level type="2" value="0.000000">{held}</a_vca_level>' in xml
    had, added = routing.format(6, "2.000000"), routing.format(16, "3.000000")
    assert f'<a_pitch type="2" value="0.000000">{had}{added}</a_pitch>' in xml
    # A formula's second output, from Voice LFO 3, turned to Formula and running its code.
    second = routing.format(19, "1.000000").replace('index="0"', 'index="1"')
    assert f'<a_pan type="2" value="0.000000">{second}</a_pan>' in xml
    assert '<a_lfo2_shape type="0" value="9" />' in xml
    code = base64.b64encode(TRAIN.encode()).decode()
    assert f'<formulae><formula scene="0" i="2" formula="{code}" interpreter="1001" />' in xml
    assert patch_file.read_bytes() == made  # read where it is, never written
    lacking = plugged(BUILT.replace('"a_pitch"', '"a_vcf_level"')).voice("bass")
    with pytest.raises(sc.RenderError, match=r"bass: .*Init Saw.fxp: the patch has no a_vcf_level"):
        render.patches([lacking])


@pytest.mark.req("REQ-REN-15")
def test_only_a_synth_voice_plays_a_plug_in() -> None:
    with pytest.raises(ScoreError, match="is a table of its own"):
        score.load_text(
            BASS.replace(
                'sound = { synth = "mph_bass" }',
                'sound = { synth = "mph_bass" }\nrenoise = "Surge XT"',
            )
        )
    sung = BASS.replace(f'gate = "{GATE}"', f'gate = "{GATE}"\nsyllables = "la{" -" * 15}"')
    with pytest.raises(ScoreError, match="not a recording's clips, a break's slices or a voice"):
        score.load_text(sung + PLUGGED)


@pytest.mark.req("REQ-REN-15")
def test_only_the_renoise_take_hears_the_table(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    with_table, without = plugged(), score.load_text(BASS)
    assert with_table.digest() != without.digest()
    loaded = {"BM-PLUG": with_table, "BM-BARE": without}
    monkeypatch.setattr(render, "load", loaded.__getitem__)
    sc_take, _, engine = render.take("BM-PLUG", "supercollider", "auto", tmp_path)
    assert engine == "supercollider" and sc_take.voice("bass").renoise is None
    bare, _, _ = render.take("BM-BARE", "supercollider", "auto", tmp_path)
    assert sc_take.digest() == bare.digest()  # the table never re-renders this take
    monkeypatch.setattr(render, "pick_engine", lambda wanted, home, only="": wanted)
    monkeypatch.setattr(surge, "installed", lambda: True)
    renoise_take, _, engine = render.take("BM-PLUG", "renoise", "auto", tmp_path)
    assert engine == "renoise" and renoise_take.voice("bass").renoise is not None
    # A transpose of none leaves a table's hash as it was before there were
    # transposes; one that moves the notes is a new Renoise take.
    assert plugged(PLUGGED + "transpose = 0\n").digest() == with_table.digest()
    assert plugged(PLUGGED + "transpose = 24\n").digest() != with_table.digest()


PADDED = (
    BASS.replace('play = ["kick", "bass"]', 'play = ["kick", "bass", "pad"]')
    + f"""
[voices.pad]
notes = "{" ".join(["C3"] * 16)}"
gate = "{GATE}"
sound = {{ synth = "mph_bass" }}

[sidechain]
trigger = "kick"
targets = ["pad"]
depth_db = 12
"""
)
DUCKED = PADDED + PLUGGED + "ducked = true\n"


@pytest.mark.req("REQ-REN-15")
@pytest.mark.req("REQ-BEN-12")
def test_the_renoise_take_ducks_a_voice_whose_table_says_so(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # A patch that rings on holds under the kick where the synth it stands in
    # for doesn't: Dean's stab pick rang 15 dB under its peak 350 ms after a
    # note, where the SuperCollider stab was silent by 200 ms (2026-12-05).
    ducked, plain = score.load_text(DUCKED), score.load_text(PADDED + PLUGGED)
    table = ducked.voice("bass").renoise
    assert table is not None and table.ducked
    assert ducked.sidechain is not None and ducked.sidechain.targets == ("pad",)
    taken = score.renoise_take(ducked).sidechain
    assert taken is not None and taken.targets == ("pad", "bass")
    # Left out or false, it keeps the hash a table had before there was one.
    assert score.load_text(PADDED + PLUGGED + "ducked = false\n").digest() == plain.digest()
    assert ducked.digest() != plain.digest()
    monkeypatch.setattr(render, "load", {"BM-PLUG": ducked, "BM-PLAIN": plain}.__getitem__)
    sc_take, _, _ = render.take("BM-PLUG", "supercollider", "auto", tmp_path)
    plain_take, _, _ = render.take("BM-PLAIN", "supercollider", "auto", tmp_path)
    assert sc_take.sidechain is not None and sc_take.sidechain.targets == ("pad",)
    assert sc_take.digest() == plain_take.digest()  # the SuperCollider take is as it was
    monkeypatch.setattr(render, "pick_engine", lambda wanted, home, only="": wanted)
    monkeypatch.setattr(surge, "installed", lambda: True)
    renoise_take, _, _ = render.take("BM-PLUG", "renoise", "auto", tmp_path)
    assert renoise_take.sidechain is not None
    assert renoise_take.sidechain.targets == ("pad", "bass")


@pytest.mark.req("REQ-REN-15")
def test_a_tables_gain_belongs_to_the_renoise_take_only(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    quieter, plain = plugged(PLUGGED + "gain_db = -6\n"), plugged()
    table = quieter.voice("bass").renoise
    assert table is not None and table.gain_db == -6.0
    assert plugged(PLUGGED + "gain_db = 0\n").digest() == plain.digest()  # none keeps the hash
    assert quieter.digest() != plain.digest()
    monkeypatch.setattr(render, "load", {"BM-PLUG": quieter, "BM-PLAIN": plain}.__getitem__)
    sc_take, _, _ = render.take("BM-PLUG", "supercollider", "auto", tmp_path)
    plain_take, _, _ = render.take("BM-PLAIN", "supercollider", "auto", tmp_path)
    assert sc_take.digest() == plain_take.digest()  # the SuperCollider take is as it was


@pytest.mark.lua
@pytest.mark.req("REQ-REN-15")
@pytest.mark.req("REQ-BEN-09")
def test_a_tables_gain_moves_the_plug_ins_fader_once_its_level_is_matched(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # The level is matched on one hit, so a patch that washes between its hits
    # sits louder in the mix than that hit says: Dean heard the Bells ride and
    # open hat dominate, and had them brought down about 13 dB in all, by
    # standard levelling practice (2026-12-12). A fader goes past the limits
    # that guard a matched gain.
    data = tmp_path / "Surge XT"
    patch_file = data / "patches_factory" / "Basses" / "Acid Classic.fxp"
    patch_file.parent.mkdir(parents=True)
    patch_file.write_bytes(fxp(surge.Patch(ACID), b"Acid Classic"))
    monkeypatch.setattr(surge, "DATA", data)
    quieter = plugged(PLUGGED + "gain_db = -30\n")
    monkeypatch.setattr(render, "load", {"BM-PLUG": quieter}.__getitem__)
    cfg = cfg_for(tmp_path)
    home = renoise_ready(tmp_path, cfg)
    fake = FakeRenoise(bridge.jobs_dir(cfg))

    outcome = render.run("BM-PLUG", cfg, runner(), None, home=home, clock=fake.clock())

    one_shot, rate = audio.read(outcome.folder / "sounds" / "bass.wav")
    matched = levels.gain_db(quieter.voice("bass"), levels.hit_loudness(one_shot, rate))
    faded = round(matched - 30, 2)
    assert faded < levels.GAIN_RANGE_DB[0]
    main = fake.performed[2]["songs"][0]
    assert {t["name"]: t for t in main["tracks"]}["bass"]["volume"] == round(
        levels.linear(faded), 6
    )
    entry = next(k for k in outcome.report["kit"] if k["voice"] == "bass")  # type: ignore[attr-defined]
    assert entry["gain_db"] == faded


@pytest.mark.lua
@pytest.mark.req("REQ-BEN-09")
def test_a_patch_too_quiet_for_its_level_plays_as_loud_as_it_may_and_is_said_to(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    data = tmp_path / "Surge XT"
    patch_file = data / "patches_factory" / "Basses" / "Acid Classic.fxp"
    patch_file.parent.mkdir(parents=True)
    patch_file.write_bytes(fxp(surge.Patch(ACID), b"Acid Classic"))
    monkeypatch.setattr(surge, "DATA", data)
    monkeypatch.setattr(fake_renoise, "PLUGIN_LEVEL", 0.001)
    faded = plugged(PLUGGED + "gain_db = -6\n")  # which moves it, but from where it is
    monkeypatch.setattr(render, "load", {"BM-PLUG": faded}.__getitem__)
    cfg = cfg_for(tmp_path)
    home = renoise_ready(tmp_path, cfg)
    clock = FakeRenoise(bridge.jobs_dir(cfg)).clock()

    outcome = render.run("BM-PLUG", cfg, runner(), None, home=home, clock=clock, stems=False)

    loudness = levels.hit_loudness(*audio.read(outcome.folder / "sounds" / "bass.wav"))
    entry = next(k for k in outcome.report["kit"] if k["voice"] == "bass")  # type: ignore[attr-defined]
    under = round(levels.DEFAULT_TARGET_DB - loudness - 12, 1)
    assert under > 20 and (entry["gain_db"], entry["under_db"]) == (6.0, under)
    assert entry["why"] == (
        "the score names this patch and the knobs it turns; it is so quiet that it stays "
        f"{under:g} dB under its level, since mph turns a sound up by 12 dB at most"
    )


KICK_TABLE = """
[voices.kick.renoise]
plugin = "Surge XT"
patch = "patches_factory/Drums/Kick.fxp"
ducked = true
"""


@pytest.mark.req("REQ-REN-15")
@pytest.mark.parametrize(
    ("text", "message"),
    [
        (BASS + PLUGGED + "ducked = true\n", r"needs the score's \[sidechain\]"),
        (DUCKED.replace('targets = ["pad"]', 'targets = ["pad", "bass"]'), "not its target"),
        (PADDED + KICK_TABLE, "not its trigger"),
    ],
)
def test_a_voice_the_renoise_take_ducks_is_one_the_sidechain_leaves_alone(
    text: str, message: str
) -> None:
    with pytest.raises(ScoreError, match=message):
        score.load_text(text)


@pytest.mark.req("REQ-REN-15")
def test_a_voice_that_plays_by_chance_gets_its_level_from_every_render_of_its_note() -> None:
    # Each render plays its note its own way: Bass N4's gain came out +4.54 dB
    # in one take and +3.37 in the next (Dean's Mac, 2026-12-05), and two
    # renders left the Bells' level up to 9 dB adrift (2026-12-12).
    rate = 48000
    tone = np.sin(2 * np.pi * 220 * np.arange(rate // 2) / rate)[:, None] * np.ones((1, 2))
    loud, soft = 0.5 * tone, 0.25 * tone  # 6 dB apart
    first = levels.hit_loudness(loud, rate)
    assert render.plugged_loudness([loud, soft], False, rate) == first
    both = render.plugged_loudness([loud, soft], True, rate)
    assert both == pytest.approx(first + 10 * np.log10((1 + 0.25) / 2), abs=0.01)
    eight = render.plugged_loudness([loud] * 2 + [soft] * 6, True, rate)
    assert eight == pytest.approx(first + 10 * np.log10((2 + 6 * 0.25) / 8), abs=0.01)
    assert render.CHANCE_LEVEL_RENDERS == 8
    assert levels.mean_loudness([first, float("-inf")]) == pytest.approx(first - 3.01, abs=0.01)
    assert levels.mean_loudness([float("-inf")] * 2) == float("-inf")


ACID = '<patch revision="21"><meta name="Acid Classic" /><parameters>'
ACID += '<a_osc1_type type="0" value="0" /></parameters></patch>'


@pytest.mark.lua
@pytest.mark.req("REQ-REN-15")
def test_a_renoise_take_plays_the_voice_on_surge_xt_at_its_own_level(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    data = tmp_path / "Surge XT"  # Surge XT's data folder, its patches read where they are
    patch_file = data / "patches_factory" / "Basses" / "Acid Classic.fxp"
    patch_file.parent.mkdir(parents=True)
    patch_file.write_bytes(fxp(surge.Patch(ACID), b"Acid Classic"))
    monkeypatch.setattr(surge, "DATA", data)
    monkeypatch.setattr(render, "load", {"BM-PLUG": plugged()}.__getitem__)
    cfg = cfg_for(tmp_path)
    home = renoise_ready(tmp_path, cfg)
    fake = FakeRenoise(bridge.jobs_dir(cfg))

    outcome = render.run("BM-PLUG", cfg, runner(), None, home=home, clock=fake.clock())

    framing, level, (main, templates) = (job["songs"] for job in fake.performed)
    # Every song with Surge XT starts with a bar of nothing, which each render
    # is cut after: Surge XT loses the notes that start in a render's first
    # moments (REQ-REN-13; the fake loses those in its first 0.4 s).
    lead = {"lines": 32, "name": "lead-in"}  # a bar at 8 lines a beat
    assert [s.get("lead") for s in (*framing, *level, main, templates)] == [lead] * 4
    # First Renoise loads Surge XT bare, so mph learns how it frames the plug-in's state.
    (bare,) = framing
    assert [t["plugin"] for t in bare["tracks"]] == [{"name": "Surge XT", "settings": []}]
    assert bare["renders"] == []
    # The patch goes into that framing, and the recipe's knobs are turned by raw value.
    (bass,) = level[0]["tracks"]
    plugin: dict[str, Any] = bass["plugin"]
    found = surge.find(plugin["chunk"])
    assert surge.name(found.patch) == "Acid Classic"
    assert "property list's jucePluginState" in found.container  # Renoise's framing, kept
    assert plugin["settings"] == [
        {"name": "A Osc 1 Type", "value": 0.0909, "unit": "raw", "shows": "Sine"},
        {"name": "A Filter 1 Cutoff", "value": 0.4375, "unit": "raw", "shows": "233.08 Hz"},
    ]
    assert plugin["types"] == 1
    # Then its first note alone, at full velocity and unit volume, sets its level.
    assert bass["volume"] == 1.0
    assert [n.get("note", "off") for n in bass["notes"]] == [36, "off"]  # MIDI's C2, let go
    # After a warm-up, it is rendered twice: two renders that differ would show a
    # patch that plays by chance, and this one plays the same both times.
    assert [r.get("solo") for r in level[0]["renders"]] == [None, 1, 1]
    assert [Path(r["file"]).name for r in main["renders"][:3]] == [
        "warm-up.wav",
        "render.wav",
        "again.wav",
    ]
    one_shot, rate = audio.read(outcome.folder / "sounds" / "bass.wav")
    assert float(np.abs(one_shot[:480]).max()) == pytest.approx(PLUGIN_LEVEL, rel=0.05)  # whole
    gain_db = levels.gain_db(plugged().voice("bass"), levels.hit_loudness(one_shot, rate))
    tracks = {t["name"]: t for t in main["tracks"]}
    assert tracks["bass"]["plugin"] == plugin and "zones" not in tracks["bass"]
    assert tracks["bass"]["volume"] == round(levels.linear(gain_db), 6)
    assert tracks["kick"]["sample"].endswith("sounds/kick.wav")  # a sample of its synth
    # Its templates come from Surge XT too, and the take passes.
    assert {t["name"]: t.get("plugin") for t in templates["tracks"]}["bass"] == plugin
    report = outcome.report
    assert [m for m in report["measurements"] if not m["passed"]] == []  # type: ignore[attr-defined]
    entry = next(k for k in report["kit"] if k["voice"] == "bass")  # type: ignore[attr-defined]
    assert entry["sound"] == "Surge XT: patches_factory/Basses/Acid Classic.fxp"
    assert entry["turned"] == [["A Osc 1 Type", "Sine"], ["A Filter 1 Cutoff", "233.08 Hz"]]
    assert entry["gain_db"] == gain_db and entry["chance"] is False
    # The bass's first note, on the music's first line, starts the stem.
    stem, _ = audio.read(outcome.folder / "stems" / "bass.wav")
    assert float(np.abs(stem[:480]).max()) > 0.5 * PLUGIN_LEVEL * levels.linear(gain_db)


@pytest.mark.lua
@pytest.mark.req("REQ-REN-15")
def test_a_transposed_voice_plays_every_song_with_its_notes_moved(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # Surge XT's Bass N4 is made two octaves under the keys it's played on, so
    # the score moves its notes up two octaves: in the level job, the take and
    # the templates alike, so the take still matches its templates.
    data = tmp_path / "Surge XT"
    patch_file = data / "patches_factory" / "Basses" / "Acid Classic.fxp"
    patch_file.parent.mkdir(parents=True)
    patch_file.write_bytes(fxp(surge.Patch(ACID), b"Acid Classic"))
    monkeypatch.setattr(surge, "DATA", data)
    moved = plugged(PLUGGED + "transpose = 24\n")
    monkeypatch.setattr(render, "load", {"BM-PLUG": moved}.__getitem__)
    cfg = cfg_for(tmp_path)
    home = renoise_ready(tmp_path, cfg)
    fake = FakeRenoise(bridge.jobs_dir(cfg))

    outcome = render.run("BM-PLUG", cfg, runner(), None, home=home, clock=fake.clock())

    _, level, (main, templates) = (job["songs"] for job in fake.performed)
    for song in (*level, main, templates):
        bass = next(t for t in song["tracks"] if t["name"] == "bass")
        assert {n["note"] for n in bass["notes"] if not n.get("off")} == {60}  # MIDI's C4, not C2
    # The fake Surge XT plays a sine at the note it gets, so the stem is up there too.
    stem, rate = audio.read(outcome.folder / "stems" / "bass.wav")
    part = audio.mono(stem)[: rate // 4]
    spectrum = np.abs(np.fft.rfft(part * np.hanning(len(part))))
    peak_hz = float(np.fft.rfftfreq(len(part), 1 / rate)[int(np.argmax(spectrum))])
    assert peak_hz == pytest.approx(261.63, abs=5)
    report = outcome.report
    assert [m for m in report["measurements"] if not m["passed"]] == []  # type: ignore[attr-defined]
    entry = next(k for k in report["kit"] if k["voice"] == "bass")  # type: ignore[attr-defined]
    assert entry["transpose"] == 24
    assert "its notes are moved +24 semitones" in entry["why"]


@pytest.mark.lua
@pytest.mark.req("REQ-REN-13")
def test_without_its_lead_in_surge_xt_loses_the_notes_a_render_starts_with(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # As on Dean's Mac (2026-12-05): the level job's one note, at the very start
    # of its render, came out silent, so the voice got no gain at all, and the
    # take's first notes were lost.
    data = tmp_path / "Surge XT"
    patch_file = data / "patches_factory" / "Basses" / "Acid Classic.fxp"
    patch_file.parent.mkdir(parents=True)
    patch_file.write_bytes(fxp(surge.Patch(ACID), b"Acid Classic"))
    monkeypatch.setattr(surge, "DATA", data)
    monkeypatch.setattr(render, "load", {"BM-PLUG": plugged()}.__getitem__)
    monkeypatch.setattr(song_plan, "lead_in_bars", lambda _score: 0)
    cfg = cfg_for(tmp_path)
    home = renoise_ready(tmp_path, cfg)
    fake = FakeRenoise(bridge.jobs_dir(cfg))

    outcome = render.run("BM-PLUG", cfg, runner(), None, home=home, clock=fake.clock())

    one_shot, _ = audio.read(outcome.folder / "sounds" / "bass.wav")
    assert float(np.abs(one_shot).max()) == 0.0
    entry = next(k for k in outcome.report["kit"] if k["voice"] == "bass")  # type: ignore[attr-defined]
    assert entry["gain_db"] == 0.0
    failed = {m["name"] for m in outcome.report["measurements"] if not m["passed"]}  # type: ignore[attr-defined]
    assert "velocity: worst level error" in failed


HATS = """
id = "BM-PLUG-HATS"
title = "An open hat that plays Surge XT, choked by a closed hat"
bpm = 120
bars = 2

[voices.chh]
grid = "x x . x x x . x x x . x x x . x"
sound = { synth = "mph_hat909" }
chokes = ["ohh"]

[voices.ohh]
grid = ". . o . . . o . . . o . . . o ."
sound = { synth = "mph_hat909" }

[voices.ohh.renoise]
plugin = "Surge XT"
patch = "patches_3rdparty/Emu/Drums/T8 Cymbal.fxp"
"""
CYMBAL = '<patch revision="21"><meta name="T8 Cymbal" /><parameters /></patch>'


@pytest.mark.lua
@pytest.mark.req("REQ-REN-13")
@pytest.mark.parametrize("choked", [True, False])
def test_a_choke_cuts_a_plug_in_that_rings_on_after_its_note_off(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, choked: bool
) -> None:
    # The fake Surge XT, like Surge XT's T8 Cymbal on Dean's Mac (2026-12-05),
    # rings on after a note-off: only the Choke silences the open hat when the
    # closed hat plays.
    data = tmp_path / "Surge XT"
    patch_file = data / "patches_3rdparty" / "Emu" / "Drums" / "T8 Cymbal.fxp"
    patch_file.parent.mkdir(parents=True)
    patch_file.write_bytes(fxp(surge.Patch(CYMBAL), b"T8 Cymbal"))
    monkeypatch.setattr(surge, "DATA", data)
    monkeypatch.setattr(render, "load", {"BM-PLUG-HATS": score.load_text(HATS)}.__getitem__)
    if not choked:
        off = {
            mode: tuple(r for r in roles if r != mixplan.CHOKE)
            for mode, roles in mixplan.MODES.items()
        }
        monkeypatch.setattr(mixplan, "MODES", off)
    cfg = cfg_for(tmp_path)
    home = renoise_ready(tmp_path, cfg)
    fake = FakeRenoise(bridge.jobs_dir(cfg))

    outcome = render.run("BM-PLUG-HATS", cfg, runner(), None, home=home, clock=fake.clock())

    _, _, (main, _) = (job["songs"] for job in fake.performed)
    ohh = main["mix"]["tracks"][1]
    assert [d["name"] for d in ohh["devices"]] == ["Choke", "Filter"]
    measured = {m["name"]: m for m in outcome.report["measurements"]}  # type: ignore[attr-defined]
    choke = measured["choke: chh cuts ohh (dB left)"]
    if choked:
        assert choke["passed"] and choke["value"] == -200.0  # silent
        assert [m for m in measured.values() if not m["passed"]] == []
    else:
        assert not choke["passed"] and choke["value"] > -6.0  # still ringing


@pytest.mark.lua
@pytest.mark.req("REQ-REN-15")
@pytest.mark.req("REQ-AUD-05")
def test_a_voice_that_plays_by_chance_is_left_out_of_the_null_test(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # Surge XT seeds its chance from the clock: an oscillator that isn't
    # retriggered starts each note at a random point, so its renders differ.
    data = tmp_path / "Surge XT"
    patch_file = data / "patches_factory" / "Basses" / "Acid Classic.fxp"
    patch_file.parent.mkdir(parents=True)
    loose = ACID.replace("</parameters>", '<a_osc1_retrigger type="0" value="0" /></parameters>')
    patch_file.write_bytes(fxp(surge.Patch(loose), b"Acid Classic"))
    monkeypatch.setattr(surge, "DATA", data)
    monkeypatch.setattr(render, "load", {"BM-PLUG": plugged()}.__getitem__)
    cfg = cfg_for(tmp_path)
    home = renoise_ready(tmp_path, cfg)
    fake = FakeRenoise(bridge.jobs_dir(cfg))

    outcome = render.run("BM-PLUG", cfg, runner(), None, home=home, clock=fake.clock())

    _, _, more, (main, _) = (job["songs"] for job in fake.performed)
    # Its note plays differently each time, so it is rendered six times more
    # for its level: eight renders in all.
    assert [Path(r["file"]).name for r in more[0]["renders"]] == [
        "level-warm-up.wav",
        *(f"level-bass-{n}.wav" for n in range(2, 8)),
    ]
    bass = 1 + [t["name"] for t in main["tracks"]].index("bass")
    assert [(Path(r["file"]).name, r.get("mute")) for r in main["renders"][:4]] == [
        ("warm-up.wav", None),
        ("render.wav", None),  # the take as it plays, delivered
        ("steady.wav", [bass]),  # and twice without the bass, for the null test
        ("again.wav", [bass]),
    ]
    report = outcome.report
    measured = {m["name"]: m for m in report["measurements"]}  # type: ignore[attr-defined]
    assert [m for m in measured.values() if not m["passed"]] == []
    left_out = "without bass, which plays by chance (REQ-REN-15)"
    assert measured["determinism: null test of a second render (dBFS)"]["note"].endswith(left_out)
    # Its notes start anywhere in their cycle, so no template fits them: the
    # kick alone is timed.
    timing = measured["timing: worst hit error (ms)"]
    assert timing["note"].startswith("8 hits checked") and timing["note"].endswith(left_out)
    entry = next(k for k in report["kit"] if k["voice"] == "bass")  # type: ignore[attr-defined]
    assert entry["chance"] is True
    assert "it plays by chance (its note rendered twice came out " in entry["why"]
    assert "its level is the mean of 8 renders of its note" in entry["why"]


DUCK = """
[sidechain]
trigger = "kick"
targets = ["bass"]
depth_db = 12
"""


@pytest.mark.lua
@pytest.mark.req("REQ-REN-15")
@pytest.mark.req("REQ-BEN-12")
@pytest.mark.parametrize("by_chance", [True, False])
def test_a_ducked_voice_that_plays_by_chance_has_its_dips_measured_in_the_whole_mix(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, by_chance: bool
) -> None:
    # Its stem and its dry render are two renders, which part at every note:
    # Bass N4's own dip read 130 dB where 24 was wanted (Dean's Mac, 2026-12-05).
    data = tmp_path / "Surge XT"
    patch_file = data / "patches_factory" / "Basses" / "Acid Classic.fxp"
    patch_file.parent.mkdir(parents=True)
    loose = ACID.replace("</parameters>", '<a_osc1_retrigger type="0" value="0" /></parameters>')
    patch_file.write_bytes(fxp(surge.Patch(loose if by_chance else ACID), b"Acid Classic"))
    monkeypatch.setattr(surge, "DATA", data)
    monkeypatch.setattr(render, "load", {"BM-PLUG": plugged(DUCK + PLUGGED)}.__getitem__)
    cfg = cfg_for(tmp_path)
    home = renoise_ready(tmp_path, cfg)
    fake = FakeRenoise(bridge.jobs_dir(cfg))

    outcome = render.run("BM-PLUG", cfg, runner(), None, home=home, clock=fake.clock())

    measured = {m["name"]: m for m in outcome.report["measurements"]}  # type: ignore[attr-defined]
    own = [name for name in measured if name.startswith("sidechain: bass")]
    whole = measured["sidechain: whole mix 100-200 ms after the kick (dB)"]["note"]
    if by_chance:
        assert own == []
        assert whole.endswith("; measured here only: bass plays by chance (REQ-REN-15)")
    else:
        assert len(own) == 4 and measured["sidechain: bass dip (dB)"]["passed"]
        assert "by chance" not in whole


@pytest.mark.lua
@pytest.mark.req("REQ-REN-15")
@pytest.mark.req("REQ-BEN-12")
def test_a_voice_its_table_ducks_is_ducked_in_the_renoise_take(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    data = tmp_path / "Surge XT"
    patch_file = data / "patches_factory" / "Basses" / "Acid Classic.fxp"
    patch_file.parent.mkdir(parents=True)
    patch_file.write_bytes(fxp(surge.Patch(ACID), b"Acid Classic"))
    monkeypatch.setattr(surge, "DATA", data)
    monkeypatch.setattr(render, "load", {"BM-PLUG": score.load_text(DUCKED)}.__getitem__)
    cfg = cfg_for(tmp_path)
    home = renoise_ready(tmp_path, cfg)
    fake = FakeRenoise(bridge.jobs_dir(cfg))

    outcome = render.run("BM-PLUG", cfg, runner(), None, home=home, clock=fake.clock())

    measured = {m["name"]: m for m in outcome.report["measurements"]}  # type: ignore[attr-defined]
    # Its track dips under the kick and renders again without it, as a target does.
    assert measured["sidechain: bass dip (dB)"]["passed"]
    entry = next(k for k in outcome.report["kit"] if k["voice"] == "bass")  # type: ignore[attr-defined]
    assert entry["ducked"] is True
    assert "the kick ducks it in this take, as the score says" in entry["why"]


ACCENTED = BASS.replace(
    f'gate = "{GATE}"',
    'gate = "x . . . . . . . x . . . . . . ."\naccent = ". . . . . . . . X . . . . . . ."',
)


@pytest.mark.lua
@pytest.mark.req("REQ-REN-15")
@pytest.mark.req("REQ-REN-13")
@pytest.mark.parametrize("by_chance", [True, False])
def test_a_voice_with_accents_gets_its_level_from_a_plain_note(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, by_chance: bool
) -> None:
    # A plug-in hears an accent as velocity, so a voice with accents hits its
    # plain notes softer: matched at full velocity, Bass N4 sat too low for the
    # mix to pump (Dean's Mac, 2026-12-05). Its level note is hit as the take
    # hits a plain one. Played by chance, its accents can't be held to its plain
    # notes: each template is played its own way.
    data = tmp_path / "Surge XT"
    patch_file = data / "patches_factory" / "Basses" / "Acid Classic.fxp"
    patch_file.parent.mkdir(parents=True)
    loose = ACID.replace("</parameters>", '<a_osc1_retrigger type="0" value="0" /></parameters>')
    patch_file.write_bytes(fxp(surge.Patch(loose if by_chance else ACID), b"Acid Classic"))
    monkeypatch.setattr(surge, "DATA", data)
    monkeypatch.setattr(
        render, "load", {"BM-PLUG": score.load_text(ACCENTED + PLUGGED)}.__getitem__
    )
    cfg = cfg_for(tmp_path)
    home = renoise_ready(tmp_path, cfg)
    fake = FakeRenoise(bridge.jobs_dir(cfg))

    outcome = render.run("BM-PLUG", cfg, runner(), None, home=home, clock=fake.clock())

    jobs = [job["songs"] for job in fake.performed]
    assert len(jobs) == (4 if by_chance else 3)  # by chance: more renders of its level note
    level, (main, _) = jobs[1], jobs[-1]
    (bass,) = level[0]["tracks"]
    assert [n["volume"] for n in bass["notes"] if not n.get("off")] == [0x60]  # as a plain note
    take = next(t for t in main["tracks"] if t["name"] == "bass")
    assert [n["volume"] for n in take["notes"] if not n.get("off")] == [0x60, 0x80] * 2
    measured = {m["name"]: m for m in outcome.report["measurements"]}  # type: ignore[attr-defined]
    accents = [name for name in measured if name.startswith("accent: bass")]
    entry = next(k for k in outcome.report["kit"] if k["voice"] == "bass")  # type: ignore[attr-defined]
    if by_chance:
        assert accents == []
        assert "the checks that hold one render of it to another leave it out" in entry["why"]
    else:
        # The fake Surge XT follows velocity in a straight line: 2.5 dB louder.
        assert measured["accent: bass louder (dB)"]["value"] == pytest.approx(2.5, abs=0.1)


@pytest.mark.req("REQ-BEN-07", "REQ-REN-15")
def test_a_take_on_a_plug_in_that_isnt_here_is_skipped(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A track from a brief can play Surge XT on the computer of someone who never chose
    it, and still makes a track there."""
    monkeypatch.setattr(surge, "DATA", tmp_path / "Surge XT")
    track = plugged(PLUGGED + '[variants.quiet]\ntitle = "a quiet bass"\nbass.gain_db = -3\n')
    monkeypatch.setattr(render, "load", {"BM-PLUG": track}.__getitem__)
    home = renoise_ready(tmp_path, cfg_for(tmp_path))
    takes = {take.name: take for take in score.all_variants(track)}

    def plays_in(name: str) -> str:
        return render.take("BM-PLUG", name, "auto", home)[2]

    why = "Surge XT isn't installed here, and in Renoise it plays bass "
    why += "(run `mph install surge-xt --yes`: it's free)"
    assert render.can_render(takes["renoise"], home, track) == why
    with pytest.raises(sc.RenderError, match=re.escape(why)):
        plays_in("renoise")  # asked for by its name, it has to
    assert render.can_render(takes["renoise"], home, score.load_text(BASS)) == ""
    assert render.can_render(takes["supercollider"], home, track) == ""
    assert plays_in("") == plays_in("quiet") == "supercollider"
    surge.DATA.mkdir()
    assert render.can_render(takes["renoise"], home, track) == ""
    assert plays_in("") == plays_in("quiet") == "renoise"


@pytest.mark.lua
@pytest.mark.req("REQ-REN-15")
def test_a_patch_surge_xt_lacks_stops_the_render(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(surge, "DATA", tmp_path / "Surge XT")
    surge.DATA.mkdir()
    monkeypatch.setattr(render, "load", {"BM-PLUG": plugged()}.__getitem__)
    cfg = cfg_for(tmp_path)
    home = renoise_ready(tmp_path, cfg)
    fake = FakeRenoise(bridge.jobs_dir(cfg))
    with pytest.raises(sc.RenderError, match=r"bass: Surge XT has no patch .*Acid Classic"):
        render.run("BM-PLUG", cfg, runner(), None, home=home, clock=fake.clock())
    assert fake.performed == []  # before Renoise starts


@pytest.mark.req("REQ-REN-13")
def test_a_plug_in_voices_velocity_is_judged_by_its_own_hits() -> None:
    # Surge XT's Happy Bass 2 doesn't follow velocity: its hits at 80% come
    # out as loud as its template at full velocity, on Dean's Mac (2026-12-05).
    def hits(levels: list[tuple[float, float, bool]]) -> list[Match]:
        return [
            Match(Event("rim", n, n * 0.125, velocity, accent=accent), 0.0, level)
            for n, (velocity, level, accent) in enumerate(levels)
        ]

    flat = {"rim": hits([(0.8, 1.0, False)] * 4 + [(1.0, 1.0, True)])}
    sampled = checks.velocity(flat)
    assert (sampled.value, sampled.passed, sampled.note) == (0.2, False, "rim step 0")
    plugged = checks.velocity(flat, plugged=["rim"])
    assert (plugged.value, plugged.passed) == (0.0, True)
    assert plugged.note == "rim step 0; rim against its own hits"
    # A hit that comes out unlike the voice's others at its velocity still fails,
    # plain and accented notes each held to their own.
    uneven = {"rim": hits([(0.8, 1.0, False)] * 3 + [(0.8, 0.7, False), (0.8, 0.5, True)])}
    found = checks.velocity(uneven, plugged=["rim"])
    assert (found.value, found.passed, found.note) == (
        0.3,
        False,
        "rim step 3; rim against its own hits",
    )
