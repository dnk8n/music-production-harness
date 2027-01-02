"""scripts/renoise_check.py, the real-Renoise check of the bridge tool (REQ-REN-08)."""

from __future__ import annotations

import importlib.util
import json
import shutil
from collections.abc import Sequence
from pathlib import Path
from types import ModuleType
from typing import Any

import numpy as np
import pytest

from mph import config
from mph.bench import audio
from mph.proc import Result
from mph.renoise import bridge, luadata, surge
from mph.renoise import plan as song_plan
from tests.fakes import FakeRunner
from tests.renoise import lua
from tests.renoise.test_surge import fxp

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "renoise_check.py"
# Surge XT's "Init Saw", as its patch file holds it: the first oscillator a
# Classic, with the Classic's own settings.
INIT_SAW = '<patch revision="21"><meta name="Init Saw" /><parameters>'
INIT_SAW += '<a_osc1_type type="0" value="0" />' + "".join(
    f'<a_osc1_param{n} type="2" value="{v}" />'
    for n, v in enumerate(("0.0", "0.5", "0.5", "0.0", "0.0", "0.1"))
)
INIT_SAW += '<a_osc1_param6 type="0" value="1" /></parameters></patch>'


@pytest.fixture(scope="module")
def renoise_check() -> ModuleType:
    spec = importlib.util.spec_from_file_location("renoise_check", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(autouse=True)
def surge_data(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """Surge XT's data folder, with its "Init Saw" for job 6 (REQ-REN-15)."""
    data = tmp_path / "Surge XT"
    patch = data / "patches_factory" / "Templates" / "Init Saw.fxp"
    patch.parent.mkdir(parents=True)
    patch.write_bytes(fxp(surge.Patch(INIT_SAW), b"Init Saw"))
    monkeypatch.setattr(surge, "DATA", data)
    return data


@pytest.fixture(autouse=True)
def system_root(renoise_check: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """The system's plug-in folders, empty, never the Mac's own: Dean's has
    Surge XT's VST3 installed for everyone (mac-check, 2026-12-04; REQ-ENG-03)."""
    root = tmp_path / "root"
    root.mkdir()
    monkeypatch.setattr(renoise_check, "SYSTEM", root)
    return root


KICKS = [0.5 * beat for beat in range(8)]  # the mixed song's kicks: every beat for 2 bars
LONG = np.arange(4 * 48000) / 48000  # the mixed song's 2 bars, in seconds


def ducked(dry: np.ndarray, depth_db: float, late_s: float) -> np.ndarray:
    """``dry`` ducked at every kick as the check's score asks (down over 2 ms,
    back along a half cosine over 430 ms), ``late_s`` late."""
    depth = 1 - 10 ** (-depth_db / 20)
    taken = np.zeros_like(LONG)
    for kick in KICKS:
        after = LONG - kick - late_s
        down = np.clip(after / 0.002, 0, 1)
        back = (1 + np.cos(np.pi * np.clip((after - 0.002) / 0.43, 0, 1))) / 2
        taken += depth * np.where(after < 0.002, down, back)
    found: np.ndarray = dry * (1 - np.minimum(taken, depth))[:, None]
    return found


class Renoise:
    """Renoise and the bridge tool as the check sees them: a process that
    starts and quits, and jobs answered as soon as mph waits for them. The
    mixed song is built by the tool in the fake Renoise (tests/renoise). Its
    bass and tone stems are their dry renders ducked ``duck_db`` at every
    kick, ``duck_late_s`` late (the tone's ``lag`` samples later still); and
    its stab, rendered with its sends, is the dry stab (unless ``muted``)
    plus the thrown note's echo, ``echo_s`` later; muted, it is silent unless
    its sends ``leak``. Its Surge XT tracks lose the notes that start in a
    render's first ``lost_s``, as Surge XT in Renoise does (REQ-REN-13), and
    play their notes ``shift`` semitones off (an octave down, -12, as every
    Surge XT voice played until 2026-12-06). It may crash on the demo's song,
    as it did on one with no mixers (2026-12-30), or read ``another``."""

    def __init__(
        self,
        cfg: config.Config,
        *,
        keeps: bool = True,
        quits: bool = True,
        duck_db: float = 24.0,
        duck_late_s: float = 0.0,
        lag: int = 0,
        echo_s: float = 0.375,
        muted: bool = False,
        leak: bool = False,
        patches_ignored: bool = False,
        lost_s: float = 0.4,
        shift: int = 0,
        crashes: bool = False,
        another: bool = False,
    ) -> None:
        self.cfg, self.keeps, self.quits = cfg, keeps, quits
        self.duck_db, self.duck_late_s, self.lag = duck_db, duck_late_s, lag
        self.echo_s, self.muted, self.patches_ignored = echo_s, muted, patches_ignored
        self.leak, self.lost_s, self.shift = leak, lost_s, shift
        self.crashes, self.another = crashes, another
        self.open = False
        self.opened: list[str] = []
        self.waited = 0.0

    def runner(self) -> FakeRunner:
        def pgrep(_argv: Sequence[str]) -> Result:
            return Result(0 if self.open else 1)

        def open_app(argv: Sequence[str]) -> Result:
            self.open = True
            if argv[-1].endswith(".xrns"):
                self.opened.append(Path(argv[-1]).name)
                self.open = not (self.crashes and self.opened[-1] == "demo.xrns")
            return Result(0)

        def osascript(_argv: Sequence[str]) -> Result:
            self.open = not self.quits
            return Result(0)

        return FakeRunner(responses={"pgrep": pgrep, "open": open_app, "osascript": osascript})

    def clock(self) -> bridge.Clock:
        return bridge.Clock(now=lambda: self.waited, sleep=self.sleep)

    def sleep(self, seconds: float) -> None:
        self.waited += seconds
        for job in sorted(bridge.jobs_dir(self.cfg).glob("*.job.lua")):
            for saved in saves(job):
                Path(saved).write_text("xrns", "utf-8")
            result: dict[str, Any] = {"ok": True, "files": [], "kept": []}
            if job.name.startswith("renoise-check-3"):
                result.update(self.mixed(job))
            if job.name.startswith(("renoise-check-4", "renoise-check-5", "renoise-check-6")):
                result.update(self.plugged(job))
            job.unlink()
            by_hand = {"renoise-check-2": "A.xrns", "renoise-check-7": "demo.xrns"}
            if (name := by_hand.get(job.name[:15])) and self.keeps:
                opened = next(bridge.scratch_dir(self.cfg).glob(f"renoise-check-*/{name}"))
                copy = bridge.scratch_dir(self.cfg) / f"20261113-081500 {name}"
                others = opened.parent.glob("demo/**/BM-DEMOT-05.xrns")
                another = self.another and name == "demo.xrns"
                shutil.copyfile(next(others) if another else opened, copy)
                result["kept"] = [{"from": str(opened), "to": str(copy)}]
            job.with_name(job.name.replace(".job.lua", ".result.json")).write_text(
                json.dumps(result), "utf-8"
            )

    def mixed(self, job: Path) -> dict[str, Any]:
        (song,) = lua.run("data", str(job))["songs"]
        plan = job.with_name("mixed.plan.lua")
        plan.write_text(luadata.document(song), "utf-8")
        built = lua.run("build", str(plan))
        plan.unlink()
        assert built.get("error") is None, built["error"]
        renders = {Path(r["file"]).name: Path(r["file"]) for r in song["renders"]}
        dry = (0.5 * np.sin(2 * np.pi * 440 * LONG))[:, None]
        audio.write_float(renders["M dry.wav"], dry, 48000)
        audio.write_float(renders["M stem.wav"], ducked(dry, self.duck_db, self.duck_late_s), 48000)
        noise = np.random.default_rng(7).standard_normal(len(LONG))
        steady = (0.5 * np.sin(2 * np.pi * 1000 * LONG) + 0.005 * noise)[:, None]
        tone = np.roll(ducked(steady, self.duck_db, self.duck_late_s), self.lag, axis=0)
        audio.write_float(renders["M tone dry.wav"], steady, 48000)
        audio.write_float(renders["M tone stem.wav"], tone, 48000)
        t = np.arange(4800) / 48000
        stab = np.zeros((5 * 48000, 2), dtype=np.float32)  # two bars and the tail
        blip = 0.5 * np.sin(2 * np.pi * 440 * t) * np.exp(-30 * t)
        for start in (0.25, 0.75, 1.25, 1.75, 2.25, 2.75, 3.25, 3.75):  # the stab's notes
            stab[round(start * 48000) : round(start * 48000) + len(t)] += blip[:, None]
        sent = stab * (0.0 if self.muted else 0.7)  # its pan and high-pass cost a little
        at = round((1.25 + self.echo_s) * 48000)
        sent[at : at + len(t), 0] += 0.6 * blip  # the echo, on the left
        audio.write_float(renders["M stab dry.wav"], stab, 48000)
        audio.write_float(renders["M stab.wav"], sent, 48000)
        echo = sent - stab * (0.0 if self.muted else 0.7)  # the echo alone
        audio.write_float(renders["M stab muted.wav"], echo if self.leak else 0 * echo, 48000)
        return {"devices": built["described"], "shown": [{"song": "M", **built["shown"]}]}

    def plugged(self, job: Path) -> dict[str, Any]:
        """A song of Surge XT tracks, built by the tool with the fake Surge XT.
        Each track renders its first chord: a sine's where its state holds a
        sine with the sine's own settings, else a saw's. With
        ``patches_ignored``, Renoise drops every patch."""
        (song,) = lua.run("data", str(job))["songs"]
        for track in song["tracks"]:
            if self.patches_ignored:
                track["plugin"].pop("chunk", None)
        plan = job.with_name("plugged.plan.lua")
        plan.write_text(luadata.document(song), "utf-8")
        built = lua.run("build", str(plan))
        plan.unlink()
        assert built.get("error") is None, built["error"]
        plugins = built["shown"]["plugins"]
        lead_in_s = song_plan.lead_in_s(song)
        for n, render in enumerate(song["renders"]):
            solo = render["solo"] - 1
            notes = first_chord_hz(song["tracks"][solo], self.shift)
            sound = chord(sine_held(plugins[solo]["preset"]), lead_in_s, self.lost_s, notes)
            if n == 0:  # a fresh song's first render starts ~30 samples late (REQ-REN-03)
                sound = np.concatenate([np.zeros((30, 1)), sound])[: len(sound)]
            audio.write_float(Path(render["file"]), sound, 48000)
        return {"devices": built["described"], "shown": [{"song": "P", **built["shown"]}]}


def sine_held(preset: str) -> bool:
    """Whether a Surge XT's state holds a sine as Surge XT plays one: its
    first oscillator a Sine with no feedback. A type changed in the patch
    alone keeps a Classic's width of 0.5 as the sine's feedback, and that
    sounds as rich as a saw (renoise-check, Dean's Mac, 2026-11-29)."""
    chunk = preset.partition("<ParameterChunk>")[2].partition("</ParameterChunk>")[0]
    patch = surge.find(surge.bare(chunk)).patch
    feedback = surge.value(patch, "a_osc1_param1")
    return surge.value(patch, "a_osc1_type") == "1" and float(feedback or 0) == 0


def first_chord_hz(track: dict[str, Any], shift: int) -> list[float]:
    """The pitches the fake Surge XT plays for a track's first chord: each
    note's value as its MIDI note number, as Renoise sends a plug-in its
    notes, moved ``shift`` semitones."""
    played = [n for n in track["notes"] if not n.get("off")]
    first = min(n["line"] for n in played)
    return [440 * 2 ** ((n["note"] + shift - 69) / 12) for n in played if n["line"] == first]


def chord(sine: bool, lead_in_s: float, lost_s: float, notes: Sequence[float]) -> np.ndarray:
    """A render of a song of Surge XT tracks: a loud click at the very start,
    as some of Surge XT's renders have (renoise-check, 2026-11-29), and then
    the ``notes`` (Hz) as sines or as saws (ten harmonics) from the music's
    first line, after the song's lead-in, to the end of two bars and the tail.
    A chord that starts in the render's first ``lost_s`` is lost until the
    next one, a second into the music (Dean's Mac, 2026-11-29 to 2026-12-05)."""
    rate = 48000
    first = 1.0 if lead_in_s < lost_s else 0.0
    t = np.arange(round((3 - first) * rate)) / rate
    harmonics = range(1, 2) if sine else range(1, 11)
    found = sum(np.sin(2 * np.pi * hz * k * t) / k for hz in notes for k in harmonics)
    before = np.zeros(round((lead_in_s + first) * rate))
    before[:200] = 0.8  # 4 ms, louder than the chord
    return np.concatenate([before, 0.1 * np.asarray(found)])[:, None]


def saves(job: Path) -> list[str]:
    """Where a job's songs are saved, read from its Lua text."""
    return [
        line.split('"')[1]
        for line in job.read_text("utf-8").splitlines()
        if line.strip().startswith("save = ")
    ]


def setup(tmp_path: Path) -> tuple[config.Config, Path, Path]:
    raw = config.deep_merge(config.defaults(), {"paths": {"data_dir": str(tmp_path / "data")}})
    cfg = config.parse(raw)
    home = tmp_path / "home"
    tools = home / "Library/Preferences/Renoise/V3.5.4/Scripts/Tools"
    installed = tools / bridge.TOOL_FOLDER
    installed.mkdir(parents=True)
    (installed / "main.lua").write_text("-- the tool from main", "utf-8")
    (home / "Library/Audio/Plug-Ins/VST3/Surge XT.vst3").mkdir(parents=True)
    return cfg, home, installed


@pytest.mark.lua
@pytest.mark.req("REQ-REN-08")
def test_the_check_passes_when_renoise_never_asks(
    renoise_check: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    cfg, home, installed = setup(tmp_path)
    renoise = Renoise(cfg)
    assert renoise_check.check(cfg, renoise.runner(), home, renoise.clock()) == 0
    out = capsys.readouterr().out
    assert "job 2: kept A as 20261113-081500 A.xrns" in out
    assert "    Cutoff: 0.02 kHz | 20.00 kHz | 20.00 kHz (quantum 0)" in out  # the filter's
    assert "  Audio/Effects/Native/mpReverb 2 has no High Cut (optional: it keeps its own)" in out
    assert (
        "  Audio/Effects/Native/#Send preset data: MuteSource=false, "
        "SmoothParameterChanges=true, ApplyPostVolume=true"
    ) in out
    assert (
        "  Audio/Effects/Native/Digital Filter preset data: IsMaximized=true, "
        "OversamplingFactor=2x, Model=Butterworth 4n, ShowResponseView=true, "
        "ResponseViewMaxGain=18"
    ) in out
    # The Duck steps once a tick: its smoothing is off (REQ-REN-11).
    assert "  Audio/Effects/Native/Gainer preset data: SmoothParameterChanges=false" in out
    assert "every planned parameter shows what was asked" in out
    # The duck, the remix's own (24 dB in 2 ms, back over 430 ms): how far
    # apart each pair of renders is, its shape on the steady tone, where the
    # worst moments fall, and REQ-BEN-12's checks on the tone and the bass.
    assert "M tone stem runs 0 samples behind M tone dry" in out
    assert (
        "the duck on the steady tone, around a kick (ms: dB): -30: -0.0, -25: -0.0, "
        "-20: -0.0, -15: -0.0, -10: -0.0, -5: -0.0, -2.5: 0.0, +0: -0.2, +2.5: -24.4, "
        "+5: -24.0, +10: -23.9, +20: -23.5, +50: -20.8"
    ) in out
    assert "the tone, ducked: deepest 24.0 dB down, +2.0 ms after the kick" in out
    assert "  sidechain: tone dip reached (ms): 2.5, limit <= 5" in out
    assert "M stem runs 0 samples behind M dry" in out
    assert (
        "the bass, ducked: deepest 24.0 dB down, +2.0 ms after the kick at 0 s; "
        "biggest step on the way back 0.08 dB, +70.5 ms after the kick at 0 s"
    ) in out
    # The bass's first moments, where a part that starts with the song starts
    # from silence: against its dry render, and the dry render's own level.
    assert (
        "the bass's first 2 ms, in 0.5 ms windows (ducked against dry, dB | dry, dBFS): "
        "-1.5 | -9.9, -3.3 | -7.5, -8.8 | -13.0, -14.0 | -6.7"
    ) in out
    assert "  sidechain: bass dip (dB): 24, limit 24 ± 1 (8 of 8 hits measured)" in out
    assert "  sidechain: bass dip reached (ms): 2.5, limit <= 5" in out
    assert "FAILED" not in out
    assert "M stab muted: its peak is -inf dBFS" in out
    assert (
        "the stab keeps sounding while it sends, its echo comes back on time, "
        "and muted it is silent, its sends too"
    ) in out
    # Surge XT (REQ-REN-13): how Renoise lists it and frames its state, and its patches.
    assert "job 4: built, rendered and saved P, Surge XT as an Audio Unit and as a VST3" in out
    assert "P's first chords start on their line, after a 2 s lead-in" in out  # REQ-REN-13
    assert (
        "  au: Audio/Generators/AU/aumu:SgXT:VmbA, named 'Surge XT', listed as "
        "'AU: Surge Synth Team: Surge XT' ('Surge XT'); 40 parameters, 0 presets"
    ) in out
    assert "    A Osc 1 Type: Classic | Classic | Alias (quantum 0)" in out  # described
    assert (
        "<ParameterChunkType>Chunk</ParameterChunkType> <ParameterChunk><![CDATA[["
    ) in out  # the base64, shortened, in the CDATA section Renoise keeps it in
    assert "Surge XT's patch is in an XML property list's jucePluginState (keys: " in out
    assert (
        "Surge XT's patch is in a VST3 preset's Comp chunk (chunks: Comp (2665 bytes), "
        "Cont (0 bytes)): XML of 2595 bytes"
    ) in out  # the VST3's, framed as Renoise frames it (renoise-check, 2026-11-29)
    assert "40 parameters, 0 presets; its instrument is named 'vst3'" in out
    assert (
        "job 5: patches compared by A Osc 1 Type, and steadied by A Osc 1 Retrigger, "
        "A Osc 2 Retrigger, A Osc 3 Retrigger, B Osc 1 Retrigger"
    ) in out
    assert "    its XML: <patch revision=\"21\">, named 'mph renoise-check'" in out
    assert "P au, as it comes: from 0.00 s, its root's second harmonic is 5.3 dB down" in out
    assert "Q patch, twice: the largest difference is 0 of its peak" in out
    assert (
        "Q vstpatch: from 0.00 s, its root's second harmonic is 111.0 dB down; "
        "its lowest note is at 130.0 Hz"
    ) in out  # C3: Renoise sends a plug-in a note's value as its MIDI number
    assert (
        "Surge XT took its patches and plays them at their notes' pitch, the same way twice" in out
    )
    # A score voice plays a lab recipe as the Renoise take does (REQ-REN-15): the
    # detune is listed first, and the type is turned first.
    assert (
        "job 6: a score voice from patches_factory/Templates/Init Saw.fxp, its recipe turning "
        "A Osc 1 Type to 'Sine' then A Osc 1 Unison Detune to '100.00 cents'"
    ) in out
    assert (
        "  and steadying it: A Osc 1 Retrigger to 'On', A Osc 2 Retrigger to 'On', "
        "A Osc 3 Retrigger to 'On', B Osc 1 Retrigger to 'On', B Osc 2 Retrigger to 'On', "
        "B Osc 3 Retrigger to 'On', A Osc Drift to '0.000 %', B Osc Drift to '0.000 %'"
    ) in out  # Surge XT seeds its chance from the clock, so R is steadied to render the same
    assert "  recipe: A Osc 1 Type shows 'Sine', A Osc 1 Unison Detune shows '100.00 cents'" in out
    assert (
        "R recipe: from 0.00 s, its root's second harmonic is 111.0 dB down; "
        "its lowest note is at 130.0 Hz"
    ) in out
    assert "R recipe, twice: the largest difference is 0 of its peak" in out
    assert (
        "Surge XT played the recipe at its notes' pitch: the type first, the knob after it kept"
        in out
    )
    assert "job 7: opened the demo's song, and its copy has the same notes and sounds" in out
    assert out.strip().endswith("PASS: Renoise never asked to save")
    assert renoise.opened == ["A.xrns", "demo.xrns", "B.xrns"] and not renoise.open
    # The tool from before is back, and the check's songs and A's copy are gone.
    assert (installed / "main.lua").read_text("utf-8") == "-- the tool from main"
    assert list(bridge.scratch_dir(cfg).iterdir()) == []
    blip = renoise_check.blip(tmp_path / "blip.wav")
    assert blip.stat().st_size > renoise_check.RATE // 10 * 4  # a tenth of a second, float


@pytest.mark.lua
@pytest.mark.req("REQ-REN-08")
def test_the_check_fails_when_renoise_asks_or_keeps_nothing(
    renoise_check: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    cfg, home, installed = setup(tmp_path)
    stuck = Renoise(cfg, quits=False)
    assert renoise_check.check(cfg, stuck.runner(), home, stuck.clock()) == 1
    assert "FAIL: Renoise is still open after being asked to quit" in capsys.readouterr().out
    assert (installed / "main.lua").read_text("utf-8") == "-- the tool from main"

    forgetful = Renoise(cfg, keeps=False)
    assert renoise_check.check(cfg, forgetful.runner(), home, forgetful.clock()) == 1
    assert "didn't keep a copy of A" in capsys.readouterr().out

    refused = Renoise(cfg)
    runner = refused.runner()
    runner.responses["osascript"] = Result(1, stderr="not allowed to send Apple events")
    assert renoise_check.check(cfg, runner, home, refused.clock()) == 1
    assert "couldn't ask Renoise to quit (not allowed" in capsys.readouterr().out

    already = Renoise(cfg)
    already.open = True
    assert renoise_check.check(cfg, already.runner(), home, already.clock()) == 2
    assert "Renoise is open" in capsys.readouterr().out


@pytest.mark.req("REQ-APP-25")
@pytest.mark.req("REQ-ENG-08")
def test_the_check_fails_when_renoise_cant_use_the_demos_song(
    renoise_check: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:  # fmt: skip
    for step in ("mixer", "plugins"):  # the steps before it have tests of their own
        monkeypatch.setattr(renoise_check.Check, step, lambda *_: None)
    cfg, home, _ = setup(tmp_path)
    cant = {  # Dean's Renoise crashed on a song whose tracks had no mixers (2026-12-30)
        Renoise(cfg, crashes=True): "went away when it opened the demo's song: it crashed",
        Renoise(cfg, another=True): "didn't read the demo's song as mph wrote it",
    }
    for renoise, why in cant.items():
        assert renoise_check.check(cfg, renoise.runner(), home, renoise.clock()) == 1
        assert f"FAIL: Renoise {why}" in capsys.readouterr().out.splitlines()
        assert renoise.opened == ["A.xrns", "demo.xrns"] and not renoise.open


@pytest.mark.lua
@pytest.mark.req("REQ-REN-13")
def test_the_check_fails_when_surge_xt_drops_its_patches(
    renoise_check: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str],
    system_root: Path,
) -> None:  # fmt: skip
    cfg, home, _ = setup(tmp_path)
    dropped = Renoise(cfg, patches_ignored=True)
    assert renoise_check.check(cfg, dropped.runner(), home, dropped.clock()) == 1
    out = capsys.readouterr().out
    failure = out[out.index("FAIL: ") :].splitlines()
    assert failure[:7] == [
        "FAIL: Surge XT didn't play its patches as planned:",
        "  patch: its state holds a_osc1_type=0, not 1 (the sine)",
        "  vstpatch: its state holds a_osc1_type=0, not 1 (the sine)",
        "  patch: its patch is named 'Init Saw', not 'mph renoise-check'",
        "  vstpatch: its patch is named 'Init Saw', not 'mph renoise-check'",
        "  Q patch doesn't sound like a sine (5.3 dB, a saw 5.3)",
        "  Q vstpatch doesn't sound like a sine (5.3 dB, a saw 5.3)",
    ]
    assert not dropped.open  # and Renoise was asked to quit

    # Where Surge XT is only an Audio Unit, only the Audio Unit is checked.
    (home / "Library/Audio/Plug-Ins/VST3/Surge XT.vst3").rmdir()
    alone = Renoise(cfg)
    assert renoise_check.check(cfg, alone.runner(), home, alone.clock()) == 0
    out = capsys.readouterr().out
    assert "Surge XT as an Audio Unit (no VST3 here), as it comes" in out
    assert "vst3" not in out.lower().replace("no vst3 here", "")
    (system_root / "Library/Audio/Plug-Ins/VST3/Surge XT.vst3").mkdir(parents=True)
    assert renoise_check.has_vst3(home)  # installed for everyone, as on Dean's Mac


@pytest.mark.lua
@pytest.mark.req("REQ-REN-13")
def test_the_check_fails_when_surge_xt_loses_the_notes_a_render_starts_with(
    renoise_check: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str],
    system_root: Path,
) -> None:  # fmt: skip
    # Surge XT lost the notes that started in a render's first moments on Dean's
    # Mac (2026-12-05): a lead-in shorter than that would lose the first chord.
    cfg, home, _ = setup(tmp_path)
    slow = Renoise(cfg, lost_s=3.0)
    assert renoise_check.check(cfg, slow.runner(), home, slow.clock()) == 1
    out = capsys.readouterr().out
    failure = out[out.index("FAIL: ") :].splitlines()
    assert failure[:4] == [
        "FAIL: Surge XT lost the notes its renders start with, after a 2 s lead-in:",
        "  P au's first chord starts 1.00 s in, not on its line: Surge XT lost it",
        "  P vst3 again's first chord starts 1.00 s in, not on its line: Surge XT lost it",
        "  P vst3's first chord starts 1.00 s in, not on its line: Surge XT lost it",
    ]
    assert not slow.open  # and Renoise was asked to quit


@pytest.mark.lua
@pytest.mark.req("REQ-REN-13")
def test_the_check_fails_when_surge_xt_plays_off_its_notes(
    renoise_check: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str],
    system_root: Path,
) -> None:  # fmt: skip
    # Until 2026-12-06 every Surge XT voice in Renoise played an octave under its
    # notes: the bridge wrote them as a sample's, and Renoise sends a plug-in a
    # note's value as its MIDI number. The sines' roots show it.
    cfg, home, _ = setup(tmp_path)
    low = Renoise(cfg, shift=-12)
    assert renoise_check.check(cfg, low.runner(), home, low.clock()) == 1
    out = capsys.readouterr().out
    failure = out[out.index("FAIL: ") :].splitlines()
    assert failure[:4] == [
        "FAIL: Surge XT didn't play its patches as planned:",
        "  Q set plays its first chord's root at 66.0 Hz, not at C3's 130.81 Hz",
        "  Q patch plays its first chord's root at 66.0 Hz, not at C3's 130.81 Hz",
        "  Q vstpatch plays its first chord's root at 66.0 Hz, not at C3's 130.81 Hz",
    ]
    assert not low.open  # and Renoise was asked to quit


@pytest.mark.req("REQ-REN-13")
def test_the_check_steadies_surge_xt_and_compares_renders(renoise_check: ModuleType) -> None:
    described = [{"name": n} for n in ("A Osc 1 Type", "A Osc Drift", "B Osc 2 Retrigger", "Drive")]
    steady = renoise_check.steadying(described)
    assert [(s.name, s.value, s.unit) for s in steady] == [
        ("B Osc 2 Retrigger", "On", "choice"),
        ("A Osc Drift", 0.0, "fraction"),
    ]
    one = np.zeros((10, 2))
    assert renoise_check.difference(one, one) == 0.0
    assert renoise_check.difference(one, np.zeros((11, 2))) == float("inf")
    # Where two renders part, for the record: Surge XT kept playing parted a hair (2026-12-04).
    sine = np.sin(np.arange(48000) / 48000 * 2 * np.pi * 131)[:, None].repeat(2, axis=1)
    off = sine.copy()
    off[4800:, 1] += 2e-6
    off[9600, 0] += 1e-4
    assert renoise_check.where_apart(sine, sine, 48000) == ""
    assert renoise_check.where_apart(sine, off, 48000) == " (apart from 0.100 s, most at 0.200 s)"
    assert renoise_check.where_apart(sine, off[:-1], 48000) == ""  # difference() says so
    with pytest.raises(renoise_check.CheckFailed, match="no <ParameterChunk>"):
        renoise_check.chunk_of("<FilterDevicePreset/>")
    held = "<ParameterChunk><![CDATA[c3ViMw==]]></ParameterChunk>"  # as Renoise keeps it
    assert renoise_check.chunk_of(held) == "c3ViMw=="
    with pytest.raises(renoise_check.CheckFailed, match="no parameter like 'A Osc 1 Type'"):
        renoise_check.patched_song(Path("x"), {}, described[1:])


@pytest.mark.req("REQ-REN-08")
def test_the_check_reports_a_job_that_fails(
    renoise_check: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    cfg, home, installed = setup(tmp_path)

    class Broken(Renoise):
        def sleep(self, seconds: float) -> None:
            self.waited += seconds
            for job in bridge.jobs_dir(self.cfg).glob("*.job.lua"):
                job.with_name(job.name.replace(".job.lua", ".result.json")).write_text(
                    json.dumps({"ok": False, "error": "Renoise didn't start a new song"}), "utf-8"
                )
                job.unlink()

    broken = Broken(cfg)
    assert renoise_check.check(cfg, broken.runner(), home, broken.clock()) == 1
    assert "FAIL: Renoise: Renoise didn't start a new song" in capsys.readouterr().out
    assert (installed / "main.lua").read_text("utf-8") == "-- the tool from main"

    nowhere = tmp_path / "nobody"
    nowhere.mkdir()
    fresh = Renoise(cfg)
    assert renoise_check.check(cfg, fresh.runner(), nowhere, fresh.clock()) == 1
    assert "open Renoise once" in capsys.readouterr().out


@pytest.mark.lua
@pytest.mark.req("REQ-REN-03")
def test_the_check_quits_its_renoise_even_when_the_check_itself_breaks(
    renoise_check: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # On Dean's Mac (2026-11-29) a KeyError in the check left its Renoise open,
    # and the next render refused to start.
    cfg, home, _ = setup(tmp_path)
    renoise = Renoise(cfg)

    def broken(_self: Any, _folder: Path) -> None:
        raise KeyError("au")

    monkeypatch.setattr(renoise_check.Check, "plugins", broken)
    with pytest.raises(KeyError):
        renoise_check.check(cfg, renoise.runner(), home, renoise.clock())
    assert not renoise.open


@pytest.mark.lua
@pytest.mark.req("REQ-TRK-04")
def test_the_checks_songs_build_with_the_tool(renoise_check: ModuleType, tmp_path: Path) -> None:
    # The check builds its songs by hand, so they must keep up with the plan the
    # tool reads, or the real-Renoise check fails for the wrong reason.
    sample = renoise_check.blip(tmp_path / "blip.wav")
    plan = tmp_path / "plan.lua"
    plan.write_text(luadata.document(renoise_check.song(tmp_path, sample, "A")), "utf-8")
    built = lua.run("build", str(plan))
    assert built["sections"] == [{"position": 1, "line": 0, "name": "A"}]
    assert [t["name"] for t in built["tracks"]] == ["blip", "clip"]
    zone = built["tracks"][1]["zones"][0]
    assert (zone["name"], zone["base_note"], zone["autoseek"]) == ("blip", 48, True)


@pytest.mark.lua
@pytest.mark.req("REQ-REN-10")
@pytest.mark.req("REQ-REN-11")
def test_the_check_fails_when_the_mixer_isnt_as_planned(
    renoise_check: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    cfg, home, _ = setup(tmp_path)
    flat = Renoise(cfg, duck_db=0.0)
    assert renoise_check.check(cfg, flat.runner(), home, flat.clock()) == 1
    out = capsys.readouterr().out
    assert "FAIL: the duck fails REQ-BEN-12: sidechain: tone dip (dB) is 0, not 24 ± 1" in out
    # A duck that lands late, as one drawn at the kick did in Renoise
    # (2026-11-20), dips too slowly. The check still quits the Renoise it started.
    late = Renoise(cfg, duck_late_s=0.0104)
    assert renoise_check.check(cfg, late.runner(), home, late.clock()) == 1
    out = capsys.readouterr().out
    assert "  sidechain: tone dip reached (ms): 13, limit <= 5  FAILED" in out
    assert "  sidechain: bass dip reached (ms): 13, limit <= 5  FAILED" in out
    assert "FAIL: the duck fails REQ-BEN-12: sidechain: tone dip reached (ms) is 13" in out
    assert out.strip().endswith("asked Renoise to quit: it quit without asking to save")
    assert not late.open
    # Renders that don't line up are named, in samples.
    apart = Renoise(cfg, lag=30)
    assert renoise_check.check(cfg, apart.runner(), home, apart.clock()) == 0
    assert "M tone stem runs 30 samples behind M tone dry" in capsys.readouterr().out
    # A #Send that mutes its source, and an echo at a sixteenth's delay with
    # its first repeat at 1.625 s: both are caught.
    wrong = Renoise(cfg, echo_s=0.125, muted=True)
    assert renoise_check.check(cfg, wrong.runner(), home, wrong.clock()) == 1
    out = capsys.readouterr().out
    assert "FAIL: the stab is " in out and "while it sends: its #Send mutes it" in out
    assert "the stab's echo should come back at 1.625 s" in out
    assert "the loudest sound then is at 1.375 s" in out
    # A muted track whose sends go on would leave a voice that plays by chance
    # in a take's null test (REQ-REN-15).
    leaky = Renoise(cfg, leak=True)
    assert renoise_check.check(cfg, leaky.runner(), home, leaky.clock()) == 1
    out = capsys.readouterr().out
    assert "FAIL: the stab, muted, still sounds: its sends go on (-10.6 dBFS)" in out


@pytest.mark.req("REQ-REN-10")
def test_the_check_reads_what_renoise_shows_as_the_tool_does(renoise_check: ModuleType) -> None:
    # What a device shows is read the way the tool reads it, in its own unit only.
    shown, mismatch = renoise_check.shown_number, renoise_check.mismatch
    assert (shown("2.50 kHz", "Hz"), shown("1.5 s", "ms"), shown("-INF dB", "dB")) == (
        2500.0,
        1500.0,
        -float("inf"),
    )
    assert (shown("40.000 %", "%"), shown("6", "number")) == (40.0, 6.0)
    assert (shown("2.500 :1", "ratio"), shown("2.500 :1", "number")) == (2.5, None)
    assert shown("Lowpass", "Hz") is None
    assert shown("40.000 %", "dB") is None  # a share is no level
    assert shown("-INF dB", "%") is None
    assert shown("6 lines", "number") is None
    assert renoise_check.resolution("0.03 kHz", "Hz") == pytest.approx(5.0)
    low = {"names": ["Cutoff"], "value": 25.0, "unit": "Hz"}
    assert mismatch(low, {"Cutoff": "0.03 kHz"}) == ""  # as near as Renoise shows it
    assert mismatch(low, {"Cutoff": "0.04 kHz"}) == "Cutoff shows '0.04 kHz', not 25.0"
    wet = {"names": ["Wet Mix"], "value": 100.0, "unit": "%"}
    assert mismatch(wet, {"Wet Mix": "100.000 %"}) == ""
    assert mismatch(wet, {"Wet Mix": "40.000 %"}) == "Wet Mix shows '40.000 %', not 100.0"
    lines = {"names": ["T1 L Sync Time"], "value": 6, "unit": "number"}
    assert mismatch(lines, {"T1 L Sync Time": "6"}) == ""
    assert mismatch(lines, {"T1 L Sync Time": "-1"}) == "T1 L Sync Time shows '-1', not 6"
    ratio = {"names": ["Ratio"], "value": 2.5, "unit": "ratio"}
    assert mismatch(ratio, {"Ratio": "2.500 :1"}) == mismatch(ratio, {"Ratio": "2.499 :1"}) == ""
    assert mismatch(ratio, {"Ratio": "1.250 :1"}) == "Ratio shows '1.250 :1', not 2.5"
    model = {"names": ["Model"], "value": "Butterworth 4n", "unit": "preset", "optional": True}
    assert mismatch(model, {"Model": "Butterworth 4n"}) == mismatch(model, {}) == ""
    assert mismatch(model, {"Model": "Biquad"}) == "Model shows 'Biquad', not Butterworth 4n"
    # An optional preset setting Renoise didn't take keeps its own, as the
    # tool lets it: a note once for each kind of device, not a failure.
    keep = {"names": ["MuteSource"], "value": "false", "unit": "preset"}
    filtered = {"params": [model]}
    planned_mix = {"tracks": [{"devices": [filtered, filtered, {"params": [keep]}]}]}
    shown_devices = [
        {"name": "Highpass", "path": "Filter", "shows": {"Model": "Biquad"}},
        {"name": "Lowpass", "path": "Filter", "shows": {"Model": "Biquad"}},
        {"name": "Send to echo", "path": "#Send", "shows": {"MuteSource": "true"}},
    ]
    assert renoise_check.devices_wrong(
        {"mix": {**planned_mix, "master": {"devices": []}, "sends": []}},
        {"shown": [{"tracks": [{"track": "bass", "devices": shown_devices}]}]},
    ) == (
        ["bass, Send to echo: MuteSource shows 'true', not false"],
        ["Filter: Model shows 'Biquad', not Butterworth 4n"],
    )
    cutoff = {"names": ["Cutoff", "Frequency"], "value": 400.0, "unit": "Hz"}
    assert mismatch(cutoff, {"Frequency": "405.0 Hz"}) == ""
    assert mismatch(cutoff, {"Cutoff": "1.20 kHz"}) == "Cutoff shows '1.20 kHz', not 400.0"
    assert mismatch(cutoff, {"Gain": "0 dB"}) == "Cutoff isn't there"
    assert mismatch({**cutoff, "optional": True}, {}) == ""
    silent = {"names": ["Amount"], "value": -90.0, "unit": "dB"}
    assert mismatch(silent, {"Amount": "-INF dB"}) == ""
    assert mismatch(silent, {"Amount": "-60.0 dB"}) == "Amount shows '-60.0 dB', not -90.0"
    planned = {"tracks": [{"name": "bass", "zones": [], "release": 0.02}]}
    envelopes = [{"instrument": "bass accent", "release": "45.0 ms"}]
    assert renoise_check.released_wrong(planned, {"shown": [{"envelopes": envelopes}]}) == [
        "bass accent, its envelope: Release shows '45.0 ms', not 20 ms"
    ]
    assert renoise_check.released_wrong(planned, {"shown": []}) == [
        "no synth envelope was reported"
    ]
    send = {"names": ["Receiver"], "value": {"name": "hall", "index": 1}, "unit": "send"}
    assert mismatch(send, {"Receiver": "02: hall"}) == mismatch(send, {"Receiver": "1"}) == ""
    assert mismatch(send, {"Receiver": "0"}) == "Receiver shows '0', not hall"
    mute = {"names": ["Mute Dry"], "value": "On", "unit": "choice"}
    assert mismatch(mute, {"Mute Dry": "Enabled"}) == ""
    assert mismatch(mute, {"Mute Dry": "Off"}) == "Mute Dry shows 'Off', not On"


@pytest.mark.lua
@pytest.mark.req("REQ-REN-09")
def test_the_checks_mixed_song_builds_with_the_tool(
    renoise_check: ModuleType, tmp_path: Path
) -> None:
    sample = renoise_check.blip(tmp_path / "blip.wav")
    plan = tmp_path / "plan.lua"
    plan.write_text(luadata.document(renoise_check.mixed_song(tmp_path, sample)), "utf-8")
    built = lua.run("build", str(plan))
    assert built.get("error") is None
    assert [t["name"] for t in built["mixer"]] == [
        "kick",
        "bass",
        "stab",
        "tone",
        "vox",
        "Master",
        "echo",
        "hall",
    ]
    # The bass's accents get their own, and the vox one for each syllable (REQ-BEN-19).
    names = [state["name"] for state in built["instrument_states"]]
    assert names[4:] == ["vox ye", "bass accent", "vox a", "vox a accent"]
