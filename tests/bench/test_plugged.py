"""A voice that plays Surge XT in the Renoise take (spec/components/renoise.md: REQ-REN-15)."""

from __future__ import annotations

from pathlib import Path

import pytest

from mph.bench import render, score
from mph.bench.score import Plugged, ScoreError, Turn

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
turn = [["A Osc 1 Type", "Sine", 0.0667], ["A Filter 1 Cutoff", "233.08 Hz", 0.4375]]
"""


def plugged(table: str = PLUGGED) -> score.Score:
    return score.load_text(BASS + table)


@pytest.mark.req("REQ-REN-15")
def test_a_voice_names_a_patch_and_the_knobs_its_recipe_turned() -> None:
    bass = plugged().voice("bass")
    assert bass.renoise == Plugged(
        "Surge XT",
        "patches_factory/Basses/Acid Classic.fxp",
        turn=(Turn("A Osc 1 Type", "Sine", 0.0667), Turn("A Filter 1 Cutoff", "233.08 Hz", 0.4375)),
    )
    assert plugged().voice("kick").renoise is None
    as_vst3 = plugged(PLUGGED.replace('plugin = "Surge XT"', 'plugin = "Surge XT"\nkind = "VST3"'))
    assert as_vst3.voice("bass").renoise.kind == "VST3"  # type: ignore[union-attr]
    windows = PLUGGED.replace("patches_factory/Basses/", "patches_factory\\\\Basses\\\\")
    assert plugged(windows).voice("bass").renoise.patch.startswith("patches_factory/Basses/")  # type: ignore[union-attr]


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
        (('"Sine", 0.0667', '"Sine", 1.5'), "raw value from 0 to 1"),
        (('"Sine", 0.0667', '"Sine"'), "turn lists"),
        (('["A Osc 1 Type", "Sine", 0.0667]', '["", "Sine", 0.0667]'), "turn lists"),
        (('"Sine", 0.0667', '"Sine", true'), "turn lists"),
    ],
)
def test_renoise_table_mistakes(change: tuple[str, str], message: str) -> None:
    old, new = change
    assert old in PLUGGED
    with pytest.raises(ScoreError, match=message):
        plugged(PLUGGED.replace(old, new, 1))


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
    renoise_take, _, engine = render.take("BM-PLUG", "renoise", "auto", tmp_path)
    assert engine == "renoise" and renoise_take.voice("bass").renoise is not None
