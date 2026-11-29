"""scripts/surge_lab.py, the Surge XT sound lab (spec/components/renoise.md: REQ-REN-14).

Surge XT itself only runs on Dean's Mac, so here a fake one plays: a patch's
oscillator, filter, effect and decay decide what a note sounds like."""

from __future__ import annotations

import importlib.util
import json
import os
import random
import sys
import tomllib
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType
from typing import Any

import numpy as np
import pyloudnorm
import pytest

from mph import config
from mph.bench import score
from mph.proc import Result
from mph.renoise import surge
from tests.fakes import FakeRunner

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "surge_lab.py"
RATE = 48000


def seeded(seed: int) -> random.Random:
    return random.Random(seed)  # noqa: S311 - for variety, not secrecy


@pytest.fixture(scope="module")
def lab() -> Iterator[ModuleType]:
    spec = importlib.util.spec_from_file_location("surge_lab", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["surge_lab"] = module  # its dataclasses look their module up
    spec.loader.exec_module(module)
    yield module
    del sys.modules["surge_lab"]


# The fake Surge XT's parameters: its name for each, the patch's, and a
# choice's steps (None for a continuous one).
CHOICES = ("Classic", "Sine", "Noise", "Audio In")
KNOBS: dict[str, tuple[str, tuple[str, ...] | None]] = {
    "A Osc 1 Type": ("a_osc1_type", CHOICES),
    "B Osc 1 Type": ("b_osc1_type", CHOICES),
    "A Filter 1 Type": ("a_filter1_type", ("Off", "Low Pass", "High Pass")),
    "FX A1 FX Type": ("fx_a1_type", ("Off", "Chorus", "Vocoder")),
    "A Amp EG Decay": ("a_amp_eg_decay", None),
    "A Filter 1 Cutoff": ("a_filter1_cutoff", None),
}


def patch_xml(name: str, category: str, *, osc: int = 0, filt: int = 0, fx: int = 0,
              decay: float = 0.5) -> str:  # fmt: skip
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<patch revision="21">
    <meta name="{name}" category="{category}" comment="" author="test" />
    <parameters>
        <a_osc1_type type="0" value="{osc}" />
        <b_osc1_type type="0" value="0" />
        <a_filter1_type type="0" value="{filt}" />
        <fx_a1_type type="0" value="{fx}" />
        <a_amp_eg_decay type="2" value="{decay:.6f}" />
        <a_filter1_cutoff type="2" value="0.500000" />
    </parameters>
</patch>
"""


@dataclass
class FakeSynth:
    """Surge XT as the lab plays it. A note is a saw, a sine or noise (the
    oscillator), smoothed or sharpened (the filter), widened (the chorus),
    and dies away over the decay after its note-off. Audio In and the
    vocoder need an input, so they are silent."""

    now: surge.Patch | None = None
    loads: int = 0
    plays: list[tuple[list[Any], float]] = field(default_factory=list)

    def load(self, patch: surge.Patch) -> None:
        self.now, self.loads = patch, self.loads + 1

    def patch(self) -> surge.Patch:
        assert self.now is not None
        return self.now

    def knobs(self) -> list[Any]:
        values = surge.values(self.patch())
        found = []
        for name, (storage, steps) in KNOBS.items():
            value = float(values[storage])
            if steps:
                raw, shows = value / (len(steps) - 1), steps[int(value)]
                found.append(Knob(name, len(steps), raw, f"{shows} "))
            else:
                found.append(Knob(name, 0, value, f"{value:.2f} "))
        return found

    def turn(self, values: Mapping[str, float]) -> list[Any]:
        changed: dict[str, float | int] = {}
        for name, raw in values.items():
            storage, steps = KNOBS[name]
            changed[storage] = round(raw * (len(steps) - 1)) if steps else raw
        self.now = surge.set_values(self.patch(), changed)
        return [k for k in self.knobs() if k.name in values]

    def play(self, notes: Sequence[Any], seconds: float, rate: int) -> np.ndarray:
        self.plays.append((list(notes), seconds))
        values = surge.values(self.patch())
        osc, filt, fx = (int(values[k]) for k in ("a_osc1_type", "a_filter1_type", "fx_a1_type"))
        decay = 0.01 + float(values["a_amp_eg_decay"])
        out = np.zeros((round(seconds * rate), 2), np.float32)
        if osc == CHOICES.index("Audio In") or fx == 2:  # the vocoder
            return out
        noise = np.random.default_rng(1)
        for note in notes:
            first = round(note.at_s * rate)
            t = np.arange(max(0, len(out) - first)) / rate
            hz = 440 * 2 ** ((note.pitch - 69) / 12)
            wave = (
                (2 * ((t * hz) % 1) - 1, np.sin(2 * np.pi * hz * t), noise.uniform(-1, 1, len(t)))
            )[osc]
            if filt == 1:
                wave = np.convolve(wave, np.ones(24) / 24, "same")
            elif filt == 2:  # high pass
                wave = np.diff(wave, prepend=0.0)
            sound = wave * note.velocity / 127 * np.exp(-np.maximum(t - note.length_s, 0) / decay)
            late = round(0.007 * rate) if fx == 1 else 0
            out[first:, 0] += 0.5 * sound
            out[first + late :, 1] += 0.5 * sound[: len(sound) - late]
        return out


Knob: Any = None  # the lab's Knob, set by the fixture below


@pytest.fixture(autouse=True)
def _knob(lab: ModuleType) -> None:
    global Knob  # noqa: PLW0603 - the fake builds the lab's own knobs
    Knob = lab.Knob


def fxp(xml: str) -> bytes:
    """A Surge XT patch file: a VST2 program whose chunk is the patch."""
    state = surge.Patch(xml).state()
    name = (surge.name(surge.Patch(xml)) or "").encode()[:28].ljust(28, b"\0")
    head = surge.FXP.pack(b"CcnK", surge.FXP.size - 8 + len(state), b"FPCh", 1, b"cjs3", 1, 1,
                          name, len(state))  # fmt: skip
    return head + state


PATCHES = {
    "patches_factory/Basses/Sub Saw.fxp": patch_xml("Sub Saw", "Basses", osc=0, filt=1),
    "patches_factory/Basses/Sine Bass.fxp": patch_xml("Sine Bass", "Basses", osc=1, decay=0.1),
    "patches_factory/Leads/Bright Lead.fxp": patch_xml("Bright Lead", "Leads", osc=0, fx=1),
    "patches_factory/Percussion/Hat.fxp": patch_xml("Hat", "Percussion", osc=2, filt=2, decay=0.04),
    "patches_3rdparty/Some Author/Pads/Wide Pad.fxp": patch_xml(
        "Wide Pad", "Pads", filt=1, fx=1, decay=0.8
    ),
    "patches_3rdparty/Some Author/FX/Input.fxp": patch_xml("Input", "FX", osc=3),
}


@pytest.fixture
def surge_data(tmp_path: Path) -> Path:
    data = tmp_path / "Surge XT"
    for rel, xml in PATCHES.items():
        (data / rel).parent.mkdir(parents=True, exist_ok=True)
        (data / rel).write_bytes(fxp(xml))
    (data / "patches_factory" / "Basses" / "Broken.fxp").write_bytes(b"CcnK")
    return data


def by_name(found: Sequence[Any]) -> dict[str, Any]:
    return {Path(f.path).stem: f for f in found}


@pytest.mark.req("REQ-REN-14")
def test_the_survey_measures_every_patch_and_keeps_what_hasnt_changed(
    lab: ModuleType, surge_data: Path
) -> None:
    synth, said = FakeSynth(), list[str]()
    found = by_name(lab.survey(synth, surge_data, {}, say=said.append))
    assert set(found) == {"Sub Saw", "Sine Bass", "Bright Lead", "Hat", "Wide Pad", "Input",
                          "Broken"}  # fmt: skip
    assert "too short" in found["Broken"].error and not found["Broken"].heard
    assert not found["Input"].heard  # Audio In: silent without an input
    assert found["Input"].measures == {"level_db": lab.SILENT_DB}
    pad = found["Wide Pad"]
    assert (pad.name, pad.source, pad.category) == ("Wide Pad", "Some Author",
                                                    "pads some author pads")  # fmt: skip
    assert (found["Hat"].source, found["Hat"].category) == ("factory", "percussion percussion")
    assert synth.loads == 6  # every patch that reads

    kept = {f.path: f for f in found.values()}
    assert lab.survey(synth, surge_data, kept) == list(kept.values())
    assert synth.loads == 6  # nothing changed, so nothing played again
    lead = surge_data / "patches_factory" / "Leads" / "Bright Lead.fxp"
    lead.write_bytes(fxp(patch_xml("Bright Lead", "Leads", osc=1)))
    later = lead.stat().st_mtime + 10
    os.utime(lead, (later, later))  # the same size, so known by its time
    again = by_name(lab.survey(synth, surge_data, kept))
    assert synth.loads == 7
    assert again["Bright Lead"].measures != found["Bright Lead"].measures
    assert len(lab.survey(synth, surge_data, {}, limit=2)) == 2


@pytest.mark.req("REQ-REN-14")
def test_a_notes_shape_is_measured_as_the_ear_hears_it(lab: ModuleType,
                                                       surge_data: Path) -> None:  # fmt: skip
    found = by_name(lab.survey(FakeSynth(), surge_data, {}))
    hat, sine, pad = (found[n].measures for n in ("Hat", "Sine Bass", "Wide Pad"))
    assert hat["centroid_hz"] > 4000 and hat["flatness"] > 0.3
    assert sine["centroid_hz"] < 400 and sine["flatness"] < 0.05 and sine["low"] > 0.5
    assert hat["release_s"] == pytest.approx(0.05 * np.log(100), abs=0.02)  # to -40 dB
    assert sine["release_s"] == pytest.approx(0.11 * np.log(100), abs=0.02)
    assert pad["width"] > 0.3 and sine["width"] == 0
    assert sine["attack_s"] < 0.01 and sine["sustain_db"] == pytest.approx(0, abs=0.5)

    t = np.arange(RATE) / RATE
    swell = (np.minimum(t / 0.2, 1) * np.sin(2 * np.pi * 220 * t))[:, None].repeat(2, axis=1)
    measured = lab.measure(swell, RATE, 1.0)
    assert measured["attack_s"] == pytest.approx(0.18, abs=0.01)  # 90% of the way up
    assert lab.measure(np.zeros((RATE, 2)), RATE, 1.0) == {"level_db": lab.SILENT_DB}


@pytest.mark.req("REQ-REN-14")
def test_each_voice_has_measurements_that_suit_it(lab: ModuleType) -> None:
    roles = lab.ROLES
    assert set(roles) >= {"kick", "chh", "bass", "stabs", "organ", "strings", "horn"}
    assert roles["chh"].drum and ("amp", "eg", "decay") in roles["chh"].turns
    assert not roles["bass"].drum and ("amp", "eg", "decay") not in roles["bass"].turns
    hat = {"attack_s": 0.0, "release_s": 0.1, "centroid_hz": 8000.0, "flatness": 0.6}
    assert lab.fit(roles["chh"], hat) == 1.0
    duller = lab.fit(roles["chh"], {**hat, "centroid_hz": 2250.0})  # an octave under its range
    assert duller == pytest.approx(np.exp(-1))
    assert lab.fit(roles["chh"], {**hat, "centroid_hz": 1125.0}) < duller


@pytest.mark.req("REQ-REN-14")
def test_a_voice_is_cast_from_suited_heard_patches_that_differ(
    lab: ModuleType, surge_data: Path
) -> None:
    found = lab.survey(FakeSynth(), surge_data, {})
    named = [Path(f.path).stem for f in lab.cast(lab.ROLES["bass"], found, 4)]
    assert sorted(named) == ["Sine Bass", "Sub Saw"]  # a lead isn't a bass
    assert [Path(f.path).stem for f in lab.cast(lab.ROLES["chh"], found, 4)] == ["Hat"]
    closer = {f.path: n for n, f in enumerate(found) if Path(f.path).stem in {"Sine Bass"}}
    assert [Path(f.path).stem for f in lab.cast(lab.ROLES["bass"], found, 4, closer)] == [
        "Sine Bass"  # ranked by the distance to the song's, and only those measured against it
    ]

    def made(name: str, centroid: float) -> Any:
        return lab.Found(name, name, "basses", "factory", "", {"level_db": -10.0,
                         "centroid_hz": centroid, "low": 0.5})  # fmt: skip

    picks = lab.diverse([made("a", 200), made("b", 210), made("c", 1200)], lab.ROLES["bass"], 2)
    assert [p.path for p in picks] == ["a", "c"]  # not two of the same


TINY = """
id = "tiny-block"
bpm = 120
bars = 12

[voices.kick]
grid = "X . . . x . . . X . . . x . . ."
sound = { synth = "mph_kick909" }

[voices.bass]
notes  = "C2 -  -  -  G2 -  -  -  C2 -  -  -  G2 -  -  -"
accent = "X  .  .  .  .  .  .  .  X  .  .  .  .  .  .  ."
gate   = "x  .  .  .  x  .  .  .  x  .  .  .  x  .  .  ."
sound = { synth = "mph_acid" }

[voices.strings_a]
notes = "{rest} | {rest} | E4 {held} | {rest}"
gate  = "{off} | {off} | x {held} | {off}"
chord = [0, 7]
sound = { synth = "mph_pad" }

[voices.strings_b]
notes = "{rest} | {rest} | {rest} | A3 {held}"
gate  = "{off} | {off} | {off} | x {held}"
chord = [0, 4]
sound = { synth = "mph_pad" }
"""


@pytest.fixture
def tiny() -> score.Score:
    text = TINY.replace("{rest}", " ".join("-" * 16)).replace("{held}", " ".join("-" * 15))
    return score.parse(tomllib.loads(text.replace("{off}", " ".join("." * 16))))


@pytest.mark.req("REQ-REN-14")
def test_a_voice_plays_its_part_of_the_block_as_the_renoise_take_does(
    lab: ModuleType, tiny: score.Score
) -> None:
    events = score.events(tiny)
    kick, seconds = lab.part(tiny, events, "kick")
    assert {n.pitch for n in kick} == {60}  # a hit at middle C
    assert [n.velocity for n in kick[:2]] == [127, 102]  # X, then x
    assert max(n.at_s for n in kick) == 15.5  # 8 bars of 2 s
    assert seconds == 15.5 + 0.125 + lab.TAIL_S  # a hit lasts a sixteenth, then the tail
    bass, _ = lab.part(tiny, events, "bass")
    assert [(n.pitch, n.velocity) for n in bass[:2]] == [(36, 127), (43, 95)]  # plain at 0.75
    strings, seconds = lab.part(tiny, events, "strings")  # both string parts, from bar 3
    assert [(n.pitch, n.at_s, n.length_s) for n in strings] == [
        (64, 0.0, 2.0), (71, 0.0, 2.0), (57, 2.0, 2.0), (61, 2.0, 2.0),
        (64, 8.0, 2.0), (71, 8.0, 2.0), (57, 10.0, 2.0), (61, 10.0, 2.0),
    ]  # fmt: skip
    assert seconds == 12 + lab.TAIL_S
    assert lab.part(tiny, events, "horn") == ([], 0.0)
    assert lab.midi([lab.Note(60, 0.0, 0.5, 100), lab.Note(62, 0.5, 0.5, 90)]) == [
        (bytes([0x90, 60, 100]), 0.0), (bytes([0x80, 60, 0]), 0.5),  # the note-off first
        (bytes([0x90, 62, 90]), 0.5), (bytes([0x80, 62, 0]), 1.0),
    ]  # fmt: skip


@pytest.mark.req("REQ-REN-14")
def test_dimensions_are_found_by_the_words_in_surge_xts_parameter_names(
    lab: ModuleType,
) -> None:
    synth = FakeSynth()
    synth.load(surge.Patch(PATCHES["patches_factory/Basses/Sub Saw.fxp"]))
    knobs = synth.knobs()
    named = {d: [k.name for k in ks] for d, ks in lab.dimensions(lab.ROLES["bass"], knobs).items()}
    assert named == {
        ("osc", "type"): ["A Osc 1 Type"],  # scene B's left out
        ("filter", "type"): ["A Filter 1 Type"],
        ("fx", "type"): ["FX A1 FX Type"],
    }
    assert ("amp", "eg", "decay") in lab.dimensions(lab.ROLES["kick"], knobs)
    assert lab.refused([lab.Knob("A Osc 1 Type", 4, 1.0, "Audio In ")])
    assert not lab.refused([lab.Knob("A Filter 1 Cutoff", 0, 1.0, "Audio In")])
    rng = seeded(1)
    assert {lab.new_value(knobs[0], rng) for _ in range(30)} == {1 / 3, 2 / 3, 1.0}


@pytest.mark.req("REQ-REN-14")
def test_variants_turn_surge_xts_dimensions_and_wild_ones_turn_more(
    lab: ModuleType, surge_data: Path
) -> None:
    synth = FakeSynth()
    found = by_name(lab.survey(synth, surge_data, {}))
    base = found["Sub Saw"]
    patches = {base.path: surge.Patch(PATCHES[base.path])}
    suited, wild = lab.vary(synth, lab.ROLES["bass"], [base], patches, count=3, wild=3,
                            rng=seeded(4))  # fmt: skip
    assert suited and wild
    own = {"a_osc1_type", "a_filter1_type", "fx_a1_type"}
    for variant in suited:
        assert set(variant.changes) <= own  # a bass doesn't turn its envelope
        assert lab.fit(lab.ROLES["bass"], variant.measures) >= lab.SUITS
    assert any(set(v.changes) - own for v in wild)  # a wild one may turn anything
    for variant in suited + wild:
        assert variant.changes and "b_osc1_type" not in variant.changes
        assert variant.changes == lab.surge.changes(patches[base.path], variant.patch)
        assert surge.value(variant.patch, "a_osc1_type") != "3"  # never Audio In
        assert surge.value(variant.patch, "fx_a1_type") != "2"  # nor the vocoder
        apart = np.linalg.norm(lab.point(variant.measures) - lab.point(base.measures))
        assert apart >= lab.DIFFERENT
    assert lab.vary(synth, lab.ROLES["bass"], [], patches, count=3, wild=3,
                    rng=seeded(4)) == ([], [])  # fmt: skip


@pytest.fixture
def ffmpeg() -> FakeRunner:
    def encode(argv: Sequence[str]) -> Result:
        assert Path(argv[argv.index("-i") + 1]).is_file()  # the WAV it encodes
        Path(argv[-1]).write_bytes(b"mp3")
        return Result(0)

    return FakeRunner(responses={"ffmpeg": encode})


@pytest.mark.req("REQ-REN-14")
def test_the_lab_plays_every_candidate_as_an_mp3_with_a_page_and_recipes(
    lab: ModuleType, surge_data: Path, tiny: score.Score, ffmpeg: FakeRunner,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    here = surge_data.parent
    monkeypatch.setattr(lab.score, "load", lambda block: tiny)
    monkeypatch.setattr(lab, "horn_match", lambda block: here / "absent" / "horn.toml")
    out, said = here / "surge-lab" / "tiny-block", list[str]()
    made = lab.Lab(config.load(), FakeSynth(), ffmpeg, surge_data, out, "tiny-block",
                   seeded(4), say=said.append)  # fmt: skip
    candidates = made.run(["bass", "kick", "strings", "horn"], 2, (2, 1), 0)

    voices = [c.voice for c in candidates]
    assert voices[:2] == ["bass", "bass"] and "kick" in voices and "strings" in voices
    assert "horn: plays nothing in tiny-block" in said
    assert any(line.startswith("dimension osc type: A Osc 1 Type") for line in said)
    assert "dimension drift: none" in said
    assert sorted(p.name for p in out.glob("*.wav")) == []  # only the MP3s are kept
    for c in candidates:
        assert (out / c.file).read_bytes() == b"mp3"
        assert c.file.startswith(f"{c.voice}-{c.number:02d}-")
    page = (out / "index.html").read_text("utf-8")
    assert page.count("<audio") == len(candidates) and "<h2>strings</h2>" in page
    recipes = json.loads((out / "lab.json").read_text("utf-8"))
    assert [r["patch"] for r in recipes] == [c.patch for c in candidates]
    turned = [r for r in recipes if r["how"].startswith(("turned", "wild"))]
    assert turned and all(r["changes"] for r in turned)
    assert all(r["changes"] == {} for r in recipes if r["how"] == "as it comes")
    assert len(json.loads((out / "knobs.json").read_text("utf-8"))) == len(KNOBS)
    assert (out.parent / "survey.json").is_file()  # shared by every block's run
    encoded = [argv for argv, _ in ffmpeg.calls]
    assert all("libmp3lame" in argv for argv in encoded) and len(encoded) == len(candidates)


@pytest.mark.req("REQ-REN-14")
def test_a_candidate_without_an_mp3_says_why(lab: ModuleType, tmp_path: Path) -> None:
    synth = FakeSynth()
    patch = surge.Patch(PATCHES["patches_factory/Basses/Sub Saw.fxp"])
    candidate = lab.Candidate("bass", 1, "Sub Saw", "x.fxp", {}, "as it comes", "factory",
                              {}, 1.0)  # fmt: skip
    broken = FakeRunner(responses={"ffmpeg": Result(1, stderr="no encoder\n")})
    notes = [lab.Note(36, 0.0, 0.5, 100)]
    lab.audition(synth, broken, tmp_path, candidate, patch=patch, notes=notes, seconds=1.0)
    assert (candidate.file, candidate.how) == ("", "as it comes (no MP3: no encoder)")
    assert not list(tmp_path.iterdir())
    assert "<audio" not in lab.row(candidate)


@pytest.mark.req("REQ-REN-14")
def test_every_candidate_plays_at_one_loudness(lab: ModuleType) -> None:
    t = np.arange(4 * RATE) / RATE
    quiet = (0.01 * np.sin(2 * np.pi * 440 * t))[:, None].repeat(2, axis=1)
    meter = pyloudnorm.Meter(RATE)
    assert meter.integrated_loudness(lab.loud(quiet, RATE)) == pytest.approx(-18, abs=0.1)
    spiky = quiet.copy()
    spiky[RATE] = 0.9
    assert np.abs(lab.loud(spiky, RATE)).max() == pytest.approx(10 ** (-1 / 20), rel=1e-3)


@pytest.mark.req("REQ-REN-14")
def test_an_unknown_voice_is_named_before_anything_starts(
    lab: ModuleType, capsys: pytest.CaptureFixture[str]
) -> None:
    assert lab.main(["--voices", "bass,trumpet"]) == 2
    assert "no voice called trumpet" in capsys.readouterr().out


class FakeParameter:
    """A parameter as pedalboard 0.9.26 lists one of Surge XT's: a choice of
    2,147,483,647 steps, whatever it really is (Dean's Mac, 2026-11-29)."""

    def __init__(self, name: str, shows: Sequence[str]) -> None:
        self.name, self.valid_values = name, list(shows)
        self.raw_value, self.string_value = 0.0, shows[0] if shows else ""
        self.num_steps, self.is_discrete = 2_147_483_647, True


class FakePlugin:
    def __init__(self) -> None:
        listed = [
            FakeParameter("A Osc 1 Type", CHOICES),
            FakeParameter("A Filter 1 Cutoff", [f"{hz} Hz" for hz in range(1001)]),
        ]
        hidden = [FakeParameter(f"MIDI CC 0|{n}", ["0"]) for n in range(3)]
        self.parameters = {p.name.lower().replace(" ", "_"): p for p in listed}
        self._parameters = listed + hidden


@pytest.mark.req("REQ-REN-14")
def test_pedalboards_knobs_are_surge_xts_own_with_their_real_choices(
    lab: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = ModuleType("pedalboard")
    fake.load_plugin = lambda path: FakePlugin()  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "pedalboard", fake)
    host = lab.Pedalboard("/Library/Audio/Plug-Ins/VST3/Surge XT.vst3")
    knobs = {k.name: k for k in host.knobs()}
    assert set(knobs) == {"A Osc 1 Type", "A Filter 1 Cutoff"}  # no hidden MIDI CCs
    assert (knobs["A Osc 1 Type"].steps, knobs["A Filter 1 Cutoff"].steps) == (4, 0)
    many = lab.Knob("A Osc 1 Type", 2_147_483_647, 0.5, "Sine")
    assert 0 <= lab.new_value(many, seeded(1)) <= 1  # at once, without listing every step
    assert lab.scene_b("FX B1 FX Type") and lab.scene_b("B Osc 1 Type")
    assert not lab.scene_b("FX A1 FX Type") and not lab.scene_b("Global Volume")
