"""scripts/surge_lab.py, the Surge XT sound lab (spec/components/renoise.md: REQ-REN-14).

Surge XT itself only runs on Dean's Mac, so here a fake one plays: a patch's
oscillator, filter, effect and decay decide what a note sounds like."""

from __future__ import annotations

import importlib.util
import json
import multiprocessing
import os
import random
import re
import signal
import sys
import threading
import tomllib
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import asdict, dataclass, field, replace
from multiprocessing.connection import Connection
from pathlib import Path
from types import ModuleType
from typing import Any

import numpy as np
import pyloudnorm
import pytest

from mph import config
from mph.bench import audio, score
from mph.match.matchfile import VIEWS, Match, Play, Reference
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
    "A Filter 1 Subtype": ("a_filter1_subtype", ("Clean", "Driven")),
    "FX A1 FX Type": ("fx_a1_type", ("Off", "Chorus", "Vocoder")),
    "A Amp EG Decay": ("a_amp_eg_decay", None),
    "A Filter 1 Cutoff": ("a_filter1_cutoff", None),
}


def patch_xml(name: str, category: str, *, osc: int = 0, filt: int = 0, fx: int = 0,
              decay: float = 0.5, sub: int = 0) -> str:  # fmt: skip
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<patch revision="21">
    <meta name="{name}" category="{category}" comment="" author="test" />
    <parameters>
        <a_osc1_type type="0" value="{osc}" />
        <b_osc1_type type="0" value="0" />
        <a_filter1_type type="0" value="{filt}" />
        <a_filter1_subtype type="0" value="{sub}" />
        <fx_a1_type type="0" value="{fx}" />
        <a_amp_eg_decay type="2" value="{decay:.6f}" />
        <a_filter1_cutoff type="2" value="0.500000" />
    </parameters>
</patch>
"""


@dataclass
class FakeSynth:
    """Surge XT as the lab plays it. A note is a saw, a sine or noise (the
    oscillator), smoothed or sharpened (the filter), driven by the filter's
    second subtype, widened (the chorus), and dies away over the decay after
    its note-off. Audio In and the vocoder need an input, so they are silent.
    As Surge XT does, it turns the types first, and a filter's type, turned
    even to the type it has, takes back the subtype it remembers for it (the
    first, here)."""

    now: surge.Patch | None = None
    loads: int = 0
    plays: list[tuple[list[Any], float]] = field(default_factory=list)
    turned: list[tuple[dict[str, str], dict[str, float]]] = field(default_factory=list)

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
        self.turned.append((surge.values(self.patch()), dict(values)))
        order = sorted(values, key=lambda name: not name.endswith(" Type"))
        changed: dict[str, float | int] = {}
        for name in order:
            storage, steps = KNOBS[name]
            changed[storage] = round(values[name] * (len(steps) - 1)) if steps else values[name]
            if storage == "a_filter1_type":
                changed["a_filter1_subtype"] = 0
        self.now = surge.set_values(self.patch(), changed)
        now = {k.name: k for k in self.knobs()}
        return [now[name] for name in order]

    def play(self, notes: Sequence[Any], seconds: float, rate: int) -> np.ndarray:
        self.plays.append((list(notes), seconds))
        values = surge.values(self.patch())
        osc, filt, fx, sub = (
            int(values[k])
            for k in ("a_osc1_type", "a_filter1_type", "fx_a1_type", "a_filter1_subtype")
        )
        decay = 0.01 + float(values["a_amp_eg_decay"])
        out = np.zeros((round(seconds * rate), 2), np.float32)
        if osc == CHOICES.index("Audio In") or fx == 2:  # the vocoder
            return out
        noise = np.random.default_rng(1)
        for note in notes:
            first = round(note.at_s * rate)
            t = np.arange(max(0, len(out) - first)) / rate
            hz = 440 * 2 ** ((note.pitch - 69) / 12)
            if osc == CHOICES.index("Classic"):  # only the oscillator it plays
                wave = 2 * ((t * hz) % 1) - 1
            elif osc == CHOICES.index("Sine"):
                wave = np.sin(2 * np.pi * hz * t)
            else:
                wave = noise.uniform(-1, 1, len(t))
            if filt == 1:
                wave = np.convolve(wave, np.ones(24) / 24, "same")
            elif filt == 2:  # high pass
                wave = np.diff(wave, prepend=0.0)
            if filt and sub:  # driven
                wave = np.tanh(4 * wave) / np.tanh(4)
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
    hat = kept["patches_factory/Percussion/Hat.fxp"]
    escaped = {**kept, hat.path: replace(hat, name="Hats &amp; More")}
    assert by_name(lab.survey(synth, surge_data, escaped))["Hat"].name == "Hats & More"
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


TINY_HORN = (
    TINY
    + """
[voices.horn]
notes = "{rest} | E3 {held} | {rest} | {rest}"
gate  = "{off} | x {held} | {off} | {off}"
sound = { synth = "mph_horn" }
"""
)


def tiny_score(text: str = TINY) -> score.Score:
    text = text.replace("{rest}", " ".join("-" * 16)).replace("{held}", " ".join("-" * 15))
    return score.parse(tomllib.loads(text.replace("{off}", " ".join("." * 16))))


@pytest.fixture
def tiny() -> score.Score:
    return tiny_score()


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
        ("filter", "subtype"): ["A Filter 1 Subtype"],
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
    own = {"a_osc1_type", "a_filter1_type", "a_filter1_subtype", "fx_a1_type"}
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
    monkeypatch.setattr(lab, "voice_match", lambda block, voice: here / "absent" / f"{voice}.toml")
    out, said = here / "surge-lab" / "tiny-block", list[str]()
    made = lab.Lab(config.load(), FakeSynth(), ffmpeg, surge_data, out, "tiny-block",
                   seeded(4), say=said.append)  # fmt: skip
    candidates = made.run(["bass", "kick", "strings", "horn"], 2, (2, 1), 0)
    assert not any("compared" in line for line in said)  # no match files: nothing to compare

    voices = [c.voice for c in candidates]
    assert {"bass", "kick", "strings"} <= set(voices)
    assert voices == sorted(voices, key=list(lab.ROLES).index)  # the lab's order, drums first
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
    assert turned and all(r["changes"] and r["turned"] for r in turned)
    assert all(r["changes"] == {} and r["turned"] == [] for r in recipes
               if r["how"] == "as it comes")  # fmt: skip
    for recipe in turned:  # its knobs, turned in order on its patch, make it again
        synth = FakeSynth()
        synth.load(surge.Patch(PATCHES[recipe["patch"]]))
        synth.turn({name: raw for name, _, raw in recipe["turned"]})
        made = surge.changes(surge.Patch(PATCHES[recipe["patch"]]), synth.patch())
        assert made == recipe["changes"]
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


@pytest.mark.req("REQ-REN-14")
@pytest.mark.req("REQ-REN-15")
def test_picks_print_as_the_scores_renoise_tables(
    lab: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:  # fmt: skip
    settings = tmp_path / "mph.toml"
    settings.write_text(f'[paths]\ndata_dir = "{(tmp_path / "data").as_posix()}"\n', "utf-8")
    monkeypatch.setenv("MPH_CONFIG", str(settings))
    out = tmp_path / "data" / "scratch" / "surge-lab" / "tiny-block"
    assert lab.main(["--block", "tiny-block", "--picks", "bass 2"]) == 2
    assert "the lab hasn't run for tiny-block" in capsys.readouterr().out

    turned = [("A Osc 1 Type", "Sine", 1 / 11), ("A Filter 1 Cutoff", "367.31 Hz", 0.4375)]
    acid = "patches_factory/Basses/Acid.fxp"
    bass = lab.Candidate("bass", 2, 'Acid "Classic", turned: Sine', acid, {"a_osc1_type": "1"},
                         "turned: ...", "factory", {}, 0.9, turned=turned)  # fmt: skip
    pad = lab.Candidate("strings", 1, "Pad", "patches_3rdparty/Someone/Pads/Pad.fxp", {},
                        "as it comes", "Someone", {}, 0.8)  # fmt: skip
    out.mkdir(parents=True)
    (out / "lab.json").write_text(json.dumps([asdict(bass), asdict(pad)]), "utf-8")
    assert lab.main(["--block", "tiny-block", "--picks", "Bass 2, strings 1"]) == 0
    printed = capsys.readouterr().out
    assert '# tiny-block\'s Surge XT lab, bass 2: Acid "Classic", turned: Sine' in printed
    played = tiny_score(TINY + printed)  # the score's own reading of them
    knobs = tuple(score.Turn(*knob) for knob in turned)  # every raw value as the lab turned it
    assert played.voice("bass").renoise == score.Plugged("Surge XT", acid, "", knobs)
    for strings in ("strings_a", "strings_b"):  # the lab's strings play both of the score's
        assert played.voice(strings).renoise == score.Plugged(
            "Surge XT", "patches_3rdparty/Someone/Pads/Pad.fxp", "", ()
        )
    assert played.voice("kick").renoise is None

    for picks, said in (
        ("bass 3", "the lab has no bass 3; it has bass 2"),
        ("horn 1", "the lab has no horn 1; its voices: bass, strings"),
        ("bass 2, bass 2", "bass is picked twice"),
        ("bass", '"bass" isn\'t a pick'),
        (" , ", "no picks"),
    ):
        assert lab.main(["--block", "tiny-block", "--picks", picks]) == 2
        assert capsys.readouterr().out.startswith(said)


class FakeParameter:
    """A parameter as pedalboard 0.9.26 lists one of Surge XT's: a choice of
    2,147,483,647 steps, whatever it really is (Dean's Mac, 2026-11-29).
    Each value it is set to goes in ``log``, by its name."""

    def __init__(self, name: str, shows: Sequence[str], log: list[str]) -> None:
        self.name, self.valid_values, self.log = name, list(shows), log
        self._raw, self.string_value = 0.0, shows[0] if shows else ""
        self.num_steps, self.is_discrete = 2_147_483_647, True

    @property
    def raw_value(self) -> float:
        return self._raw

    @raw_value.setter
    def raw_value(self, value: float) -> None:
        self.log.append(self.name)
        self._raw = value


class FakePlugin:
    """Surge XT's VST3 as pedalboard hosts it; each block it plays goes in
    ``log``, and the rate it plays it at in ``rates``."""

    def __init__(self) -> None:
        self.log: list[str] = []
        self.rates: list[int] = []
        listed = [
            FakeParameter("A Osc 1 Type", CHOICES, self.log),
            FakeParameter("A Filter 1 Cutoff", [f"{hz} Hz" for hz in range(1001)], self.log),
        ]
        hidden = [FakeParameter(f"MIDI CC 0|{n}", ["0"], self.log) for n in range(3)]
        self.parameters = {p.name.lower().replace(" ", "_"): p for p in listed}
        self._parameters = listed + hidden

    def __call__(self, midi: object, *, duration: float, sample_rate: int,
                 num_channels: int) -> np.ndarray:  # fmt: skip
        self.log.append("block")
        self.rates.append(sample_rate)
        return np.zeros((num_channels, round(duration * sample_rate)), np.float32)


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

    # A new type brings its unit's own settings on the next block: the type first.
    turned = host.turn({"A Filter 1 Cutoff": 0.25, "A Osc 1 Type": 1 / 3})
    assert [k.name for k in turned] == ["A Osc 1 Type", "A Filter 1 Cutoff"]
    assert host.plugin.log == ["A Osc 1 Type", "block", "A Filter 1 Cutoff", "block"]

    # It settles at the rate it last played at, such as a reference's own.
    host.play([lab.Note(60, 0.0, 0.1, 100)], 0.2, 22050)
    host.turn({"A Filter 1 Cutoff": 0.5})
    assert host.plugin.rates == [48000, 48000, 22050, 22050, 22050]
    # Started again after a crash, it takes the steps the first one read.
    again = lab.Pedalboard("/Library/Audio/Plug-Ins/VST3/Surge XT.vst3", host.steps)
    assert again.steps == host.steps and [k.name for k in again.knobs()] == list(knobs)


# The song's horn, as the fake plays it: a sine, smoothed, widened by the
# chorus, that dies away faster than the lead the fits start from.
SONG_HORN = patch_xml("Song Horn", "Brass", osc=1, filt=1, fx=1, decay=0.3)
SONG_RATE = 22050
HORN_MATCH = """
synth = "mph_horn"
why = "a test"

[reference]
path = "song.wav"
start_s = 0.5
end_s = 2.0
what = "a made-up horn, played by the fake Surge XT"
licence = "made by the test"

[play]
notes = ["E3"]
at_s = 0.1
length_s = 1.0

[knobs]
brass = [300, 3000, "log"]
"""


@pytest.fixture
def horn_match(lab: ModuleType, tmp_path: Path) -> Path:
    """A match for the horn whose reference the fake Surge XT plays."""
    synth = FakeSynth()
    synth.load(surge.Patch(SONG_HORN))
    played = synth.play([lab.Note(52, 0.6, 1.0, lab.PROBE_VELOCITY)], 2.0, SONG_RATE)
    folder = tmp_path / "matches"
    folder.mkdir()
    audio.write_float(folder / "song.wav", played, SONG_RATE)
    (folder / "horn.toml").write_text(HORN_MATCH, "utf-8")
    return folder / "horn.toml"


@pytest.mark.req("REQ-REN-14")
def test_a_fit_turns_the_knobs_that_change_the_sound_toward_the_songs(
    lab: ModuleType, surge_data: Path, horn_match: Path
) -> None:
    synth = FakeSynth()
    ear = lab.Ear.of(config.load(), synth, horn_match)
    assert ear.rate == SONG_RATE and [(n.pitch, n.at_s) for n in ear.notes] == [(52, 0.1)]
    lead = by_name(lab.survey(synth, surge_data, {}))["Bright Lead"]
    start = surge.Patch(PATCHES[lead.path])
    fits = lab.fit_patch(ear, lead, start, count=4, budget=60, seed=3, say=lambda line: None)
    assert fits and len(fits) <= lab.FITS_KEPT
    for fitted in fits:
        assert fitted.distance < fitted.start  # closer to the song's than as it came
        assert "B Osc 1 Type" not in fitted.turned  # scene B is left alone
        assert "A Filter 1 Cutoff" not in fitted.turned  # the fake doesn't hear it
        assert fitted.changes == surge.changes(start, fitted.patch)
        assert set(fitted.views) == {"spectrum", "mel", "loudness", "pitch", "noise", "width",
                                     "pan"}  # fmt: skip
    assert surge.value(fits[0].patch, "a_osc1_type") == "1"  # the song's is a sine
    assert [f.distance for f in fits] == sorted(f.distance for f in fits)

    names = ("A Osc 1 Pitch", "Global Volume", "FX B1 FX Type", "A Filter 1 Cutoff",
             "FX A1 Param 1", "A Amp EG Attack", "Polyphony Limit", "M1: Bright",
             "M3: -")  # fmt: skip
    knobs = [lab.Knob(name, 0, 0.5, "") for name in names]
    # A macro nothing is assigned to ("M3: -") turns nothing.
    assert [k.name for k in lab.eligible(knobs)] == [
        "A Filter 1 Cutoff", "FX A1 Param 1", "A Amp EG Attack", "M1: Bright"
    ]  # fmt: skip
    choice = lab.Knob("A Osc 1 Type", 4, 1 / 3, "Sine")
    assert lab.nudges(choice) == {0.0, 2 / 3} and lab.setting(choice, 0.9) == 1.0
    assert sorted(lab.nudges(lab.Knob("A Amp EG Attack", 0, 0.1, ""))) == pytest.approx([0, 0.4])


@pytest.mark.req("REQ-REN-14")
def test_a_fit_starts_from_the_patch_as_it_came_and_turns_only_what_moves(
    lab: ModuleType, horn_match: Path
) -> None:
    # Turning a filter's type, even to the type it has, takes back the
    # subtype Surge XT remembers for it: re-turning every knob to where the
    # patch has it drove the first horn fit off its start (Dean's Mac, 2026-11-29).
    synth, said = FakeSynth(), list[str]()
    ear = lab.Ear.of(config.load(), synth, horn_match)
    driven = patch_xml("Driven Lead", "Leads", osc=0, filt=1, sub=1, fx=1)
    base = lab.Found("patches_factory/Leads/Driven Lead.fxp", "Driven Lead", "Leads", "factory",
                     "stamp", {"level_db": -12.0})  # fmt: skip
    fits = lab.fit_patch(ear, base, surge.Patch(driven), count=4, budget=60, seed=5,
                         say=said.append)  # fmt: skip
    start = next(line for line in said if "as it came" in line)
    came, again = re.findall(r"as it came ([\d.]+), heard again ([\d.]+)", start)[0]
    assert came == again  # the search's first patch is the patch as it came
    assert fits and all(f.distance < f.start for f in fits)
    for before, values in synth.turned:  # every knob turned moves from where it was
        for name, raw in values.items():
            storage, steps = KNOBS[name]
            was = float(before[storage])
            assert (round(raw * (len(steps) - 1)) != was) if steps else (raw != was)
    for fitted in fits:
        assert fitted.turned == lab.in_turning_order(fitted.turned)  # the types first
        assert fitted.turned and set(fitted.turned) <= set(KNOBS)

    cutoff = lab.Knob("A Filter 1 Cutoff", 0, 0.5, "")
    kind = lab.Knob("A Filter 1 Type", 3, 0.5, "Low Pass")
    sub = lab.Knob("A Filter 1 Subtype", 2, 1.0, "Driven")
    assert lab.turns([cutoff, kind, sub], [0.5, 0.6, 0.9]) == {}  # each where the patch has it
    moved = lab.turns([cutoff, kind, sub], [0.7, 1.0, 1.0])
    assert list(moved.items()) == [("A Filter 1 Type", 1.0), ("A Filter 1 Cutoff", 0.7)]
    first = lab.first_patches([cutoff, kind], {"A Filter 1 Type": 1.0}, 6,
                              np.random.default_rng(1))  # fmt: skip
    assert first.shape == (6, 2) and list(first[0]) == [0.5, 0.5]  # the patch as it came
    assert list(first[1]) == [0.5, 1.0]  # then the nudge that came closer, on its own
    assert all(row[1] in (0.0, 0.5, 1.0) for row in first)  # a choice is on one of its steps


@dataclass
class WanderingSynth(FakeSynth):
    """The fake Surge XT, with a faint whistle in every other play, as some
    patches play a little differently each time."""

    def play(self, notes: Sequence[Any], seconds: float, rate: int) -> np.ndarray:
        out = super().play(notes, seconds, rate)
        if len(self.plays) % 2 == 0:
            t = np.arange(len(out)) / rate
            out += (0.01 * np.sin(2 * np.pi * 5000 * t)).astype(np.float32)[:, None]
        return out


@pytest.mark.req("REQ-REN-14")
def test_a_knob_counts_only_when_it_moves_the_sound_more_than_the_patch_wanders(
    lab: ModuleType, surge_data: Path, horn_match: Path
) -> None:
    # "Hats 1" measured 5.87, then 6.52, on Dean's Mac (2026-11-29): enough
    # to make a knob that does nothing look like one that matters.
    synth = WanderingSynth()
    ear = lab.Ear.of(config.load(), synth, horn_match)
    lead = by_name(lab.survey(synth, surge_data, {}))["Bright Lead"]
    patch = surge.Patch(PATCHES[lead.path])
    synth.load(patch)
    screened = lab.screen(ear, patch, lab.eligible(synth.knobs()))
    assert screened.wander > 0
    assert 0 < screened.change["A Filter 1 Cutoff"] <= screened.wander  # the fake doesn't hear it
    assert max(screened.change.values()) > screened.wander  # but it hears the oscillator


@dataclass
class FadingSynth(FakeSynth):
    """The fake Surge XT, whose filter's cutoff opened past FADES plays the
    song's own horn 40 dB down: as close as can be at the reference's level,
    which is how the matcher hears every try."""

    def play(self, notes: Sequence[Any], seconds: float, rate: int) -> np.ndarray:
        if float(surge.values(self.patch())["a_filter1_cutoff"]) <= FADES:
            return super().play(notes, seconds, rate)
        now, self.now = self.now, surge.Patch(SONG_HORN)
        try:
            return np.asarray(super().play(notes, seconds, rate) * np.float32(0.01))
        finally:
            self.now = now


FADES = 0.6  # where FadingSynth's cutoff fades it; the screen turns it to 0.8


@pytest.mark.req("REQ-REN-14")
def test_a_fit_never_keeps_a_patch_that_faded_however_close_it_sounds(
    lab: ModuleType, surge_data: Path, horn_match: Path
) -> None:
    # Seven of the first run's fits played silent on Dean's page (2026-12-04): heard at
    # the reference's level, a fit had faded toward silence unheard.
    synth = FadingSynth()
    ear = lab.Ear.of(config.load(), synth, horn_match)
    lead = by_name(lab.survey(synth, surge_data, {}))["Bright Lead"]
    patch = surge.Patch(PATCHES[lead.path])
    synth.load(patch)
    came = lab.screen(ear, patch, lab.eligible(synth.knobs())).loudness
    synth.load(patch)
    _, loudness = ear.hear()
    assert came == pytest.approx(loudness)  # the patch's own hit loudness, as it came
    synth.load(surge.set_values(patch, {"a_filter1_cutoff": 0.8}))
    faded, quiet = ear.hear()
    assert quiet == pytest.approx(came - 40, abs=3)  # the horn is quieter than the lead
    assert ear.total(faded, {v: 1.0 for v in faded}) < 1e-3  # and the song's own

    fits = lab.fit_patch(ear, lead, patch, count=4, budget=60, seed=3, say=lambda line: None)
    tried = [values.get("A Filter 1 Cutoff", 0.0) for _, values in synth.turned]
    assert max(tried) > FADES  # the search heard it faded
    assert fits and all(f.distance < f.start for f in fits)
    assert all(float(surge.value(f.patch, "a_filter1_cutoff") or 0) <= FADES for f in fits)


@pytest.mark.req("REQ-REN-14")
def test_a_long_fit_says_how_close_it_has_come_even_when_tries_tie(
    lab: ModuleType, surge_data: Path, horn_match: Path
) -> None:
    # A kick's fit on Dean's Mac stopped at its 200th render: two tries the
    # same distance off, and min() went on to compare their knobs (2026-11-29).
    synth, said = FakeSynth(), list[str]()
    ear = lab.Ear.of(config.load(), synth, horn_match)
    lead = by_name(lab.survey(synth, surge_data, {}))["Bright Lead"]
    lab.fit_patch(ear, lead, surge.Patch(PATCHES[lead.path]), count=4, budget=240, seed=3,
                  say=said.append)  # fmt: skip
    assert any(re.search(r": 200 renders, closest [\d.]+$", line) for line in said)


@pytest.mark.req("REQ-REN-14")
def test_the_horn_is_fitted_to_the_songs_own_and_other_voices_keep_their_candidates(
    lab: ModuleType, surge_data: Path, horn_match: Path, ffmpeg: FakeRunner,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    here = surge_data.parent
    monkeypatch.setattr(lab.score, "load", lambda block: tiny_score(TINY_HORN))
    gone = horn_match.with_name("gone.toml")  # a match whose recording isn't on this computer
    gone.write_text(HORN_MATCH.replace('path = "song.wav"', 'path = "gone.wav"'), "utf-8")
    where = {"match": gone}
    monkeypatch.setattr(lab, "voice_match", lambda block, voice: where["match"])
    out, said = here / "surge-lab" / "tiny-block", list[str]()
    made = lab.Lab(config.load(), FakeSynth(), ffmpeg, surge_data, out, "tiny-block",
                   seeded(4), say=said.append, fitting=lab.Fitting(40, 4, 1))  # fmt: skip
    alone = made.run(["horn"], 2, (1, 1), 0)
    assert any(line.startswith("horn isn't compared with its reference") for line in said)
    assert alone and not any(c.how.startswith("fitted") for c in alone)

    where["match"] = horn_match
    horns = made.run(["horn"], 2, (1, 1), 0)
    fitted = [c for c in horns if c.how.startswith("fitted")]
    assert fitted and fitted[0].name == "Bright Lead, fitted 1"
    assert fitted[0].how.startswith("fitted to the song's horn, ")
    assert "% closer than as it came, by turning" in fitted[0].how
    assert all(c.changes and c.closeness is not None for c in fitted)
    assert all(c.turned and len(c.turned) <= 4 for c in fitted)  # the knobs it was given
    assert all(c.closeness is not None for c in horns if c.how == "as it comes")
    assert any(line.startswith("horn: fitted from Bright Lead in") for line in said)
    assert sorted(p.name for p in out.glob("horn-*.mp3")) == sorted(c.file for c in horns)

    both = made.run(["bass"], 2, (1, 1), 0)
    assert [c.file for c in both if c.voice == "horn"] == [c.file for c in horns]  # kept
    assert both[0].voice == "bass"  # in the lab's order of voices
    page = (out / "index.html").read_text("utf-8")
    assert "<h2>bass</h2>" in page and "<h2>horn</h2>" in page


# A kick from a made-up library, as the fake Surge XT plays one: a short,
# smoothed sine, hit at the note the lab plays drums at.
SONG_KICK = patch_xml("Song Kick", "Drums", osc=1, filt=1, decay=0.05)
KICK_MATCH = """
synth = "mph_kick909"
why = "a test"

[reference]
path = "kick.wav"
start_s = 0.0
end_s = 0.5
what = "a made-up kick, played by the fake Surge XT"
licence = "made by the test"

[play]
notes = ["C2"]
at_s = 0.05
length_s = 0.1

[knobs]
tune = [35, 80, "log"]
"""


@pytest.mark.req("REQ-REN-14")
def test_a_drum_with_a_match_file_is_fitted_to_its_reference(
    lab: ModuleType, surge_data: Path, tiny: score.Score, ffmpeg: FakeRunner,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    here = surge_data.parent
    synth = FakeSynth()
    synth.load(surge.Patch(SONG_KICK))
    played = synth.play([lab.Note(lab.HIT, 0.05, 0.1, lab.PROBE_VELOCITY)], 0.5, SONG_RATE)
    folder = here / "matches"
    folder.mkdir()
    audio.write_float(folder / "kick.wav", played, SONG_RATE)
    (folder / "kick.toml").write_text(KICK_MATCH, "utf-8")
    monkeypatch.setattr(lab.score, "load", lambda block: tiny)
    monkeypatch.setattr(lab, "voice_match", lambda block, voice: folder / f"{voice}.toml")
    ear = lab.Ear.of(config.load(), FakeSynth(), folder / "kick.toml", drum=True)
    assert [n.pitch for n in ear.notes] == [lab.HIT]  # played as the lab plays a drum
    out, said = here / "surge-lab" / "tiny-block", list[str]()
    made = lab.Lab(config.load(), FakeSynth(), ffmpeg, surge_data, out, "tiny-block",
                   seeded(4), say=said.append, fitting=lab.Fitting(40, 4, 1))  # fmt: skip
    kicks = made.run(["kick", "bass"], 2, (1, 1), 0)
    fitted = [c for c in kicks if c.voice == "kick" and c.how.startswith("fitted")]
    assert fitted and fitted[0].how.startswith("fitted to its reference, ")
    assert any(line.startswith("kick: fitted from ") for line in said)
    assert all(
        c.closeness is not None for c in kicks if c.voice == "kick" and c.how == "as it comes"
    )
    assert all(c.closeness is None for c in kicks if c.voice == "bass")  # it has no match


# --- the note a patch plays, a target benchmark, the score's own sound (Dean, 2026-12-05) ---


def heard_as(lab: ModuleType, path: Path, notes: Sequence[str], *, weights: Any = ()) -> Any:
    """A match on a recording the test made, as target_match builds one."""
    rate, frames = audio.info(path)
    hz = tuple(lab.sc.hz(score.midi(n)) for n in notes)
    reference = Reference(path=str(path), start_s=0.0, end_s=frames / rate, what="a test")
    return Match("test", "", path.with_suffix(".toml"), "sample", reference,
                 Play(hz, 0.0, 0.1), (), weights=weights)  # fmt: skip


@dataclass
class OctavesDownSynth(FakeSynth):
    """The fake Surge XT with a patch that sounds two octaves under the keys
    it's played on, as Bass N4 does."""

    def play(self, notes: Sequence[Any], seconds: float, rate: int) -> np.ndarray:
        return super().play([replace(n, pitch=n.pitch - 24) for n in notes], seconds, rate)


@pytest.mark.req("REQ-REN-14")
def test_a_patch_plays_at_the_note_where_it_comes_closest(lab: ModuleType, tmp_path: Path) -> None:
    # The lab played every drum at middle C: Dean's 808 sat above BM-LTDJ-01's
    # kick, and two pitched patches played a clap and a ride near 300 Hz (2026-12-05).
    synth = FakeSynth()
    synth.load(surge.Patch(SONG_KICK))
    low = synth.play([lab.Note(lab.HIT - 14, 0.0, 0.1, lab.PROBE_VELOCITY)], 0.5, SONG_RATE)
    audio.write_float(tmp_path / "kick.wav", low, SONG_RATE)
    ear = lab.Ear.hearing(config.load(), synth, heard_as(lab, tmp_path / "kick.wav", ["C2"]),
                          drum=True)  # fmt: skip
    shift, raw = lab.closest_shift(ear)
    assert shift == -14  # an octave apart first, then the semitones near the closest
    assert raw["pitch"] < 50  # within half a semitone of the reference
    tried = {n.pitch - lab.HIT for notes, _ in synth.plays for n in notes}
    assert {-36, -24, -12, 0, 12, 24} <= tried <= set(range(-36, 25))

    synth.load(surge.Patch(PATCHES["patches_factory/Basses/Sine Bass.fxp"]))
    bass = synth.play([lab.Note(36, 0.0, 0.1, lab.PROBE_VELOCITY)], 0.5, SONG_RATE)
    audio.write_float(tmp_path / "bass.wav", bass, SONG_RATE)
    deep = OctavesDownSynth()
    deep.load(surge.Patch(PATCHES["patches_factory/Basses/Sine Bass.fxp"]))
    ear = lab.Ear.hearing(config.load(), deep, heard_as(lab, tmp_path / "bass.wav", ["C2"]))
    assert lab.closest_shift(ear)[0] == 24  # by octaves, so it stays in the key
    played = {n.pitch + 24 - 36 for notes, _ in deep.plays for n in notes}  # as it was asked
    assert played == {-24, -12, 0, 12, 24}
    assert lab.shifted([lab.Note(120, 0.0, 0.1, 100)], 24)[0].pitch == 127  # on the keyboard


@pytest.mark.req("REQ-REN-14")
def test_a_patchs_note_is_weighed_on_the_scale_its_voice_is_shown_on(
    lab: ModuleType, surge_data: Path, horn_match: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Bass N4 at its keys came 30.99 from BM-LTDJ-01's bass on the page, and
    # 22.83 two octaves up; weighed on its own scale, where all its notes are
    # far off in pitch, its keys had looked closest (2026-12-06).
    def raw(pitch: float, spectrum: float) -> dict[str, float]:
        return {view: 1.0 for view in VIEWS} | {"pitch": pitch, "spectrum": spectrum}

    deep = {-12: raw(1200, 2.0), 0: raw(600, 1.0), 24: raw(10, 4.0)}
    synth, role = FakeSynth(), lab.ROLES["bass"]
    ear = lab.Ear.of(config.load(), synth, horn_match)
    found = lab.survey(synth, surge_data, {})
    pool = [f for f in found if f.heard and lab.suits(role, f)]
    assert len(pool) >= 2

    def heard_shifts(ear: Any) -> dict[int, dict[str, float]]:
        return deep if surge.name(ear.synth.patch()) == pool[0].name else {0: raw(30, 8.0)}

    monkeypatch.setattr(lab, "heard_shifts", heard_shifts)
    closeness, scales, shift_of = lab.closeness_to_reference(
        ear, role, found, patches=lambda path: surge.Patch(PATCHES[path])
    )
    assert lab.closest_of(ear, deep) == 0  # on its own scale, its keys
    assert shift_of[pool[0].path] == 24  # on its voice's, two octaves up
    assert closeness[pool[0].path] == pytest.approx(ear.total(deep[24], scales))
    synth.load(surge.Patch(PATCHES[pool[0].path]))
    assert lab.closest_shift(ear, scales)[0] == 24  # as the score's own sound is placed


TARGET_KICK = "ab" * 32  # a made-up catalogue hash
TARGET = TINY.replace(
    'sound = { synth = "mph_kick909" }',
    f'sound = {{ role = "kick", hash = "{TARGET_KICK}", why = "a test" }}',
).replace('id = "tiny-block"', 'id = "BM-TGT-00"')


@pytest.fixture
def target(lab: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A rendered target benchmark: a kick sample in the catalogue, and the
    bass's one-shot in its render, both played by the fake Surge XT."""
    settings = tmp_path / "mph.toml"
    settings.write_text(f'[paths]\ndata_dir = "{(tmp_path / "data").as_posix()}"\n', "utf-8")
    monkeypatch.setenv("MPH_CONFIG", str(settings))
    tiny, theirs = tiny_score(), tiny_score(TARGET)
    monkeypatch.setattr(lab.score, "load", lambda b: theirs if b == "BM-TGT-00" else tiny)
    monkeypatch.setattr(lab, "voice_match", lambda b, v: tmp_path / "absent" / f"{v}.toml")
    synth = FakeSynth()
    synth.load(surge.Patch(SONG_KICK))
    kick = tmp_path / "kick-sample.wav"
    hit = synth.play([lab.Note(lab.HIT - 12, 0.0, 0.1, 127)], 0.6, SONG_RATE)
    audio.write_float(kick, hit, SONG_RATE)
    monkeypatch.setattr(lab, "sample_file", lambda cfg, d: kick if d == TARGET_KICK else None)
    folder = tmp_path / "data" / "renders" / "BM-TGT-00" / "0123456789abcdef"
    (folder / "sounds").mkdir(parents=True)
    report = {"score_hash": folder.name, "rendered_at": "2026-12-05T12:00:00Z",
              "files": {"delivery": "BM-TGT-00.aiff"}}  # fmt: skip
    (folder / "report.json").write_text(json.dumps(report), "utf-8")
    synth.load(surge.Patch(patch_xml("Their Bass", "Basses", osc=0, filt=1, sub=1)))  # driven
    one = synth.play([lab.Note(36, 0.0, 0.125, 127)], 0.4, SONG_RATE)
    audio.write_float(folder / "sounds" / "bass.wav", one, SONG_RATE)
    return tmp_path


class Died(BaseException):
    """The fake Surge XT's process, ended by a bus error. It isn't an
    Exception, so serve() doesn't send it back: it ends the process."""


class Threads:
    """multiprocessing's Pipe and Process, with the process a thread: it gets
    its own copy of its end of the pipe, as a process does, and a crash ends
    the thread and closes that copy, as an ended process's is closed."""

    Pipe = staticmethod(multiprocessing.Pipe)

    class Process:
        def __init__(self, target: Any, args: tuple[Any, ...], daemon: bool) -> None:
            conn, *rest = args
            own = Connection(os.dup(conn.fileno()))
            self.exitcode: int | None = None
            self.thread = threading.Thread(
                target=self._run, args=(target, own, rest), daemon=daemon
            )

        def _run(self, target: Any, conn: Connection, rest: list[Any]) -> None:
            try:
                target(conn, *rest)
                self.exitcode = 0
            except Died:
                self.exitcode = -signal.SIGBUS

        def start(self) -> None:
            self.thread.start()

        def is_alive(self) -> bool:
            return self.thread.is_alive()

        def kill(self) -> None:
            raise AssertionError("the fake's crashes end its thread: nothing hangs to be killed")

        def join(self, timeout: float | None = None) -> None:
            self.thread.join(timeout)


@dataclass
class CrashingSynth(FakeSynth):
    """The fake Surge XT, killed by a patch named "Ring Crash" playing above
    middle C, as Surge XT 1.3.4's Ring Modulator killed the lab (Dean's Mac,
    2026-12-06), and by any patch with its filter cutoff turned past 0.9."""

    def play(self, notes: Sequence[Any], seconds: float, rate: int) -> np.ndarray:
        ring = "Ring Crash" in self.patch().xml and any(n.pitch > MIDDLE_C for n in notes)
        if ring or float(surge.values(self.patch())["a_filter1_cutoff"]) > 0.9:
            raise Died
        return super().play(notes, seconds, rate)


MIDDLE_C = 60  # the lab's HIT


@pytest.mark.req("REQ-REN-14")
def test_surge_xt_plays_in_a_process_of_its_own_that_a_crash_starts_again(
    lab: ModuleType,
) -> None:
    said: list[str] = []
    synth = lab.Isolated(lambda steps: CrashingSynth(), say=said.append, context=Threads)
    calm = surge.Patch(patch_xml("Calm", "Leads", osc=1))
    ring = surge.Patch(patch_xml("Ring Crash", "Percussion", osc=1))
    low, high = [lab.Note(48, 0.0, 0.1, 100)], [lab.Note(72, 0.0, 0.1, 100)]

    synth.load(ring)
    assert np.abs(synth.play(low, 0.2, RATE)).max() > 0  # under middle C, it plays
    first = synth.worker
    assert not np.any(synth.play(high, 0.2, RATE))  # it crashed Surge XT: silence
    assert said == [
        "  Surge XT crashed (SIGBUS) on Ring Crash, as it came, asked to play: started again, "
        "and the patch is left out"
    ]
    assert synth.worker is not first and not first.is_alive() and lab.crashed(synth)
    assert not np.any(synth.play(low, 0.2, RATE))  # silent until another patch loads
    assert synth.patch() == ring
    synth.load(calm)
    assert not lab.crashed(synth) and np.abs(synth.play(high, 0.2, RATE)).max() > 0
    synth.load(ring)  # left out: Surge XT doesn't get it again
    assert lab.crashed(synth) and not np.any(synth.play(low, 0.2, RATE)) and len(said) == 1

    # A turned state that crashes it plays silence too, and once its turned
    # states have crashed LEFT_OUT_AFTER times its knobs are left alone: it
    # still plays as it came, for any voice, but a turn plays silence.
    for n in range(1, lab.LEFT_OUT_AFTER + 1):
        synth.load(calm)
        assert not lab.crashed(synth)
        assert [k.name for k in synth.turn({"A Filter 1 Cutoff": 0.95})] == ["A Filter 1 Cutoff"]
        assert not np.any(synth.play(low, 0.2, RATE))
        last = n == lab.LEFT_OUT_AFTER
        assert said[-1].endswith(
            "its knobs turned, asked to play: started again"
            + (", and its knobs are left alone from now on" if last else "")
        )
    synth.load(calm)
    assert not lab.crashed(synth) and np.abs(synth.play(high, 0.2, RATE)).max() > 0
    turned = synth.turn({"A Filter 1 Cutoff": 0.2})  # as asked, unplayed: it's left alone
    assert [(k.name, k.raw, k.shows) for k in turned] == [("A Filter 1 Cutoff", 0.2, "")]
    assert lab.crashed(synth) and not np.any(synth.play(high, 0.2, RATE))
    assert len(said) == 1 + lab.LEFT_OUT_AFTER  # Surge XT never got the turn

    # An error in Surge XT's process is raised in the lab, as if made there.
    synth.load(surge.Patch(patch_xml("Other", "Leads")))
    with pytest.raises(KeyError, match="No Such Knob"):
        synth.turn({"No Such Knob": 0.5})
    assert not lab.crashed(synth) and len(said) == 1 + lab.LEFT_OUT_AFTER
    synth.close()
    assert not synth.worker.is_alive()


@pytest.mark.req("REQ-REN-14")
def test_a_patch_that_crashes_surge_xt_is_left_out_and_the_run_goes_on(
    lab: ModuleType, surge_data: Path, target: Path, ffmpeg: FakeRunner
) -> None:
    ring = surge_data / "patches_factory" / "Percussion" / "Ring Crash Kick.fxp"
    ring.write_bytes(fxp(patch_xml("Ring Crash Kick", "Percussion", osc=1, filt=1, decay=0.1)))
    cfg, said = config.load(), list[str]()
    synth = lab.Isolated(lambda steps: CrashingSynth(), say=said.append, context=Threads)
    out = lab.lab_folder(cfg, "tiny-block", "BM-TGT-00")
    made = lab.Lab(cfg, synth, ffmpeg, surge_data, out, "tiny-block", seeded(4),
                   say=said.append, fitting=lab.Fitting(40, 4, 1), target="BM-TGT-00")  # fmt: skip
    candidates = made.run(["kick"], 3, (0, 0), 0)
    synth.close()
    crashes = [line for line in said if "Surge XT crashed" in line]
    assert crashes[0].startswith("  Surge XT crashed (SIGBUS) on Ring Crash Kick, as it came")
    assert crashes[0].endswith(
        "and the patch is left out"
    )  # played above middle C to find its note
    survey = {f["name"]: f for f in json.loads((out.parent / "survey.json").read_text("utf-8"))}
    assert survey["Ring Crash Kick"]["error"] == ""  # its probe, under middle C, played
    assert candidates and all(c.closeness is not None for c in candidates)
    assert not any("Ring Crash" in c.patch for c in candidates)
    assert len(json.loads((out / "lab.json").read_text("utf-8"))) == len(candidates)


@dataclass
class FadingCrashingSynth(CrashingSynth, FadingSynth):
    """The fake Surge XT, killed by a filter cutoff past 0.9, and playing the
    song's horn 40 dB down with one past FADES."""


@pytest.mark.req("REQ-REN-14")
def test_a_fit_that_crashes_or_has_faded_when_heard_again_is_dropped(
    lab: ModuleType, surge_data: Path, horn_match: Path, ffmpeg: FakeRunner,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    # Fits of patches whose turned states had crashed Surge XT played silence
    # on Dean's page (2026-12-06), so each fit is heard again, as Surge XT
    # wrote it back and at its note, before it becomes a candidate.
    said: list[str] = []
    synth = lab.Isolated(lambda steps: FadingCrashingSynth(), say=said.append, context=Threads)
    ear = lab.Ear.of(config.load(), synth, horn_match)
    lead = by_name(lab.survey(FakeSynth(), surge_data, {}))["Bright Lead"]
    patch = surge.Patch(PATCHES[lead.path])
    synth.load(patch)
    raw, loudness = ear.hear()
    kept = lab.Fitted(lead, ["A Amp EG Decay"], 1.0, 2.0, dict(raw),
                      surge.set_values(patch, {"a_amp_eg_decay": 0.3}), {},
                      [("A Amp EG Decay", "0.30 ", 0.3)], loudness - lab.QUIETER_DB)  # fmt: skip
    faded = replace(kept, patch=surge.set_values(patch, {"a_filter1_cutoff": 0.8}))
    crashes = replace(kept, patch=surge.set_values(patch, {"a_filter1_cutoff": 0.95}))
    monkeypatch.setattr(lab, "fit_patch", lambda *args, **kwargs: [faded, crashes, kept])
    made = lab.Lab(config.load(), synth, ffmpeg, surge_data, surge_data.parent / "out",
                   "tiny-block", seeded(4), say=said.append,
                   fitting=lab.Fitting(40, 4, 1))  # fmt: skip
    found = made.fitted(ear, "horn", lab.ROLES["horn"], starts=[lab.Start(lead, patch)],
                        scales={view: 1.0 for view in raw}, first=7)  # fmt: skip
    synth.close()
    assert [(c.number, c.name) for c, _ in found] == [(7, "Bright Lead, fitted 1")]
    assert found[0][1] == kept.patch and found[0][0].closeness is not None
    assert "horn: a fit from Bright Lead, heard again, has faded: dropped" in said
    assert "horn: a fit from Bright Lead, heard again, crashed Surge XT: dropped" in said


@dataclass
class SleepingSynth(FakeSynth):
    """The fake Surge XT, on a Mac that goes to sleep once the bass plays."""

    def play(self, notes: Sequence[Any], seconds: float, rate: int) -> np.ndarray:
        if any(n.pitch < 45 for n in notes):  # the bass's C2 and G2, not the probe's C3
            raise RuntimeError("the Mac went to sleep")
        return super().play(notes, seconds, rate)


@pytest.mark.req("REQ-REN-14")
def test_a_run_that_stops_keeps_the_voices_it_finished(
    lab: ModuleType, surge_data: Path, tiny: score.Score, ffmpeg: FakeRunner,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    here = surge_data.parent
    monkeypatch.setattr(lab.score, "load", lambda block: tiny)
    monkeypatch.setattr(lab, "voice_match", lambda block, voice: here / "absent" / f"{voice}.toml")
    out = here / "surge-lab" / "tiny-block"
    made = lab.Lab(config.load(), SleepingSynth(), ffmpeg, surge_data, out, "tiny-block",
                   seeded(4), say=list[str]().append)  # fmt: skip
    with pytest.raises(RuntimeError, match="went to sleep"):
        made.run(["kick", "bass"], 2, (0, 0), 0)
    kept = json.loads((out / "lab.json").read_text("utf-8"))
    assert kept and {c["voice"] for c in kept} == {"kick"}
    assert "<h2>kick</h2>" in (out / "index.html").read_text("utf-8")


CUT_KIT = """
id = "BM-CUT-00"
bpm = 120
bars = 1

[voices.chh]
grid = "x x . x x x . x x x . x x x . x"
chokes = ["ohh"]
sound = { synth = "mph_hat909" }

[voices.ohh]
grid = ". . o . . . o . . . o . . . o ."
sound = { synth = "mph_hat909" }

[voices.ride]
grid = "x . x . x . x . x . x . x . x ."
seconds = 0.24
sound = { synth = "mph_ride909" }
"""


@pytest.mark.req("REQ-REN-14")
def test_a_target_drum_is_heard_for_as_long_as_its_score_lets_a_hit_sound(
    lab: ModuleType,
) -> None:
    # BM-LTDJ-01 cuts its ride at 0.24 s, and its closed hat chokes its open
    # hat a sixteenth after each (2026-12-05).
    kit = score.parse(tomllib.loads(CUT_KIT))
    assert lab.heard_for(kit, kit.voice("ohh")) == pytest.approx(0.125)  # until the next chh
    assert lab.heard_for(kit, kit.voice("ride")) == pytest.approx(0.24)  # its length limit
    assert lab.heard_for(kit, kit.voice("chh")) == float("inf")  # nothing cuts it


@pytest.mark.req("REQ-REN-14")
def test_each_voice_is_aimed_at_its_sound_in_a_target_benchmark(
    lab: ModuleType, surge_data: Path, target: Path, ffmpeg: FakeRunner
) -> None:
    cfg = config.load()
    kick = lab.target_match(cfg, "BM-TGT-00", "tiny-block", "kick")
    assert Path(kick.reference.path) == target / "kick-sample.wav"
    assert kick.reference.what.startswith("BM-TGT-00's kick, the sample abababababab")
    assert kick.play.notes == (lab.sc.hz(lab.HIT),) and dict(kick.weights) == {"pitch": 0.0}
    assert kick.reference.end_s == pytest.approx(0.6)  # the whole sample, up to a second
    assert kick.play.length_s == pytest.approx(0.125)  # held a sixteenth, as the take holds a hit
    bass = lab.target_match(cfg, "BM-TGT-00", "tiny-block", "bass")
    assert bass.reference.path.endswith("0123456789abcdef/sounds/bass.wav")
    assert bass.play.notes == (lab.sc.hz(36),)  # its first note, C2, as the one-shot plays it
    assert lab.target_match(cfg, "BM-TGT-00", "tiny-block", "horn") is None  # it has no horn
    assert lab.lab_folder(cfg, "BM-LTFS-01", "BM-LTDJ-01").name == "BM-LTFS-01-BM-LTDJ-01"

    out, said = lab.lab_folder(cfg, "tiny-block", "BM-TGT-00"), list[str]()
    made = lab.Lab(cfg, FakeSynth(), ffmpeg, surge_data, out, "tiny-block", seeded(4),
                   say=said.append, fitting=lab.Fitting(40, 4, 1), target="BM-TGT-00")  # fmt: skip
    candidates = made.run(["kick", "bass"], 2, (0, 0), 0)
    assert any(line.startswith("kick: aimed at BM-TGT-00's kick, the sample") for line in said)
    assert any(
        line.startswith("bass: aimed at BM-TGT-00's bass, mph_acid's one-shot") for line in said
    )
    assert all(c.closeness is not None for c in candidates)
    fitted = [c for c in candidates if c.how.startswith("fitted")]
    assert {c.voice for c in fitted} == {"kick", "bass"}
    assert all(c.how.startswith(f"fitted to BM-TGT-00's {c.voice}, ") for c in fitted)
    assert any(c.voice == "kick" and c.transpose for c in candidates)  # played where it fits
    assert "aimed at BM-TGT-00" in (out / "index.html").read_text("utf-8")

    args = lab.arguments(["--target", "BM-LTDJ-01"])
    assert lab.varied(args) == (0, 0)  # aimed at a target, nothing is varied unless asked
    assert lab.varied(lab.arguments([])) == (4, 2)
    assert lab.varied(lab.arguments(["--target", "BM-LTDJ-01", "--wild", "1"])) == (0, 1)


SCORED_KICK = """
[voices.kick.renoise]
plugin = "Surge XT"
patch = "patches_factory/Percussion/Hat.fxp"
turn = [["A Amp EG Decay", "0.30 ", 0.3]]
transpose = -12
"""


@pytest.mark.req("REQ-REN-14")
@pytest.mark.req("REQ-REN-15")
@pytest.mark.usefixtures("target")
def test_the_scores_own_sound_is_heard_first_and_fitted_without_new_models(
    lab: ModuleType, surge_data: Path, ffmpeg: FakeRunner, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:  # fmt: skip
    theirs, mine = tiny_score(TARGET), tiny_score(TINY + SCORED_KICK)
    monkeypatch.setattr(lab.score, "load", lambda b: theirs if b == "BM-TGT-00" else mine)
    cfg = config.load()
    out = lab.lab_folder(cfg, "tiny-block", "BM-TGT-00")
    made = lab.Lab(cfg, FakeSynth(), ffmpeg, surge_data, out, "tiny-block", seeded(4),
                   say=lambda line: None, fitting=lab.Fitting(40, 4, 0),
                   target="BM-TGT-00")  # fmt: skip
    kicks = made.run(["kick"], 1, (0, 0), 0)
    now = kicks[0]
    assert (now.number, now.name, now.how) == (
        1,
        "Hat, as the score plays it",
        "as the score plays it now",
    )
    assert (now.transpose, now.turned) == (-12, [("A Amp EG Decay", "0.30 ", 0.3)])
    assert now.closeness is not None
    moved = [c for c in kicks if c.how == "as the score plays it, where it comes closest"]
    assert all(c.transpose != -12 and "semitone" in c.name for c in moved)
    fitted = [c for c in kicks if c.how.startswith("fitted")]  # fit starts: the score's only
    assert fitted and all(
        c.name.startswith("Hat, fitted") and c.source == "the score" for c in fitted
    )
    closest = moved[0].transpose if moved else -12
    for c in fitted:
        assert c.transpose == closest
        names = [name for name, _, _ in c.turned]
        assert not any(name.endswith(" Type") for name in names)  # its models stay
        decay = [knob for knob in c.turned if knob[0] == "A Amp EG Decay"]
        assert len(decay) == 1  # the score's knob, or the fit's value in its place
        if decay[0] == ("A Amp EG Decay", "0.30 ", 0.3):
            assert c.turned[0] == decay[0]  # the score's knob first

    assert lab.main(["--block", "tiny-block", "--target", "BM-TGT-00", "--picks", "kick 1"]) == 0
    printed = capsys.readouterr().out
    assert "# tiny-block's Surge XT lab aimed at BM-TGT-00, kick 1: Hat" in printed
    table = tiny_score(TINY + printed).voice("kick").renoise
    assert table is not None and (table.transpose, table.turn[0].raw) == (-12, 0.3)


@pytest.mark.req("REQ-REN-14")
@pytest.mark.usefixtures("target")
def test_the_scores_own_sound_keeps_its_note_unless_another_comes_closer(
    lab: ModuleType, surge_data: Path, ffmpeg: FakeRunner, monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    # The target's kick sounds an octave under the lab's hit (the fixture), so
    # a sine played an octave over it comes closer an octave or two down.
    theirs, cfg = tiny_score(TARGET), config.load()

    def kicks(transpose: int) -> list[Any]:
        out = surge_data.parent / f"lab{transpose}" / "tiny-block"  # a survey of its own
        scored = SCORED_KICK.replace("Percussion/Hat", "Basses/Sine Bass").replace(
            "transpose = -12", f"transpose = {transpose}"
        )
        mine = tiny_score(TINY + scored)
        monkeypatch.setattr(lab.score, "load", lambda b: theirs if b == "BM-TGT-00" else mine)
        made = lab.Lab(cfg, FakeSynth(), ffmpeg, surge_data, out, "tiny-block", seeded(4),
                       say=lambda line: None, fitting=lab.Fitting(40, 4, 0),
                       target="BM-TGT-00")  # fmt: skip
        candidates: list[Any] = made.run(["kick"], 1, (0, 0), 0)
        return candidates

    high = kicks(12)
    now, moved = high[0], [c for c in high if c.how.endswith("where it comes closest")]
    assert len(moved) == 1 and moved[0].closeness < now.closeness and moved[0].transpose < 12
    fitted = [c for c in high if c.how.startswith("fitted")]
    assert fitted and all(c.transpose == moved[0].transpose for c in fitted)

    # Where the note found isn't closer on the scale the page shows, the score's stays.
    def far(ear: Any, scales: Any = None) -> tuple[int, dict[str, float]]:
        return 36, ear.raw(36)  # three octaves up, as a patch's own scale might pick

    monkeypatch.setattr(lab, "closest_shift", far)
    low = kicks(-12)
    assert not [c for c in low if c.how.endswith("where it comes closest")]
    fitted = [c for c in low if c.how.startswith("fitted")]
    assert fitted and all(c.transpose == -12 for c in fitted)


@dataclass
class StaleSynth(FakeSynth):
    """The fake Surge XT, read as pedalboard 0.9.26 reads Surge XT (#81): a
    patch loaded through its state leaves every knob showing what it showed
    before, Init's values at first; a knob shows its own value once turned."""

    shown: dict[str, float] = field(default_factory=dict)

    def knobs(self) -> list[Any]:
        found = []
        for knob in super().knobs():
            raw = self.shown.get(knob.name, 0.0)
            found.append(replace(knob, raw=raw, shows=f"{raw:.2f} "))
        return found

    def turn(self, values: Mapping[str, float]) -> list[Any]:
        self.shown.update(values)
        super().turn(values)
        now = {k.name: k for k in self.knobs()}
        return [now[name] for name in sorted(values, key=lambda n: not n.endswith(" Type"))]


@pytest.mark.req("REQ-REN-14")
def test_a_fits_recipe_is_the_knobs_as_it_turned_them_not_a_stale_readout(
    lab: ModuleType, surge_data: Path, horn_match: Path
) -> None:
    synth = StaleSynth()
    ear = lab.Ear.of(config.load(), synth, horn_match)
    lead = by_name(lab.survey(synth, surge_data, {}))["Bright Lead"]
    start = surge.Patch(PATCHES[lead.path])
    fits = lab.fit_patch(ear, lead, start, count=4, budget=60, seed=3, say=lambda line: None)
    assert fits
    for fitted in fits:  # its knobs, replayed on its patch, make it again
        again = FakeSynth()
        again.load(start)
        again.turn({name: raw for name, _, raw in fitted.knobs})
        assert surge.changes(fitted.patch, again.patch()) == {}
        assert [name for name, _, _ in fitted.knobs] == fitted.turned
