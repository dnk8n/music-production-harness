"""A check of the bridge tool in the real Renoise, for scripts/renoise-check (REQ-REN-08).

    python scripts/renoise_check.py

Run it on Dean's Mac with Renoise closed. It installs this checkout's bridge
tool, then, in one Renoise that mph starts:

1. a job builds, renders and saves two tiny throwaway songs, A and B, each
   with a named section and a track that plays a clip (REQ-TRK-02, REQ-TRK-04);
2. A is opened the way "Open in Renoise" opens a render's song, and a second
   job must keep it as a copy in mph's scratch folder before it builds C;
3. a third job builds M, a song with a mix and sampled synths (REQ-REN-09 to
   REQ-REN-11), one of them sung, with an instrument for each syllable
   (REQ-BEN-19), its master ending in Renoise's Bus Compressor and its
   Maximizer (REQ-MST-01):
   every planned parameter must show what the plan asks for,
   the duck (the remix's own: 24 dB in 2 ms, back over 430 ms) must pass
   REQ-BEN-12's own checks at every kick on a steady tone and on the bass,
   rendered in a take's order and measured as a render's report measures it,
   the stab must still sound on its own track
   while it sends (its #Send keeps its source), the stab's echo must come
   back a dotted eighth after the note thrown into it, and the stab muted
   must be silent, its sends too (a take mutes the voices whose plug-in
   plays by chance, REQ-REN-15). It prints each kind of
   device's parameters as Renoise names and shows them, the optional settings
   Renoise doesn't have or didn't take, the other settings in those devices'
   preset data, how far apart in samples each ducked render and its dry
   render are, the duck's real shape around a kick on the steady tone, where
   each part's worst moments fall, and each part's first two milliseconds,
   where a part that starts with the song starts from silence;
4. a fourth job builds P, a song that plays Surge XT as an Audio Unit and,
   where it's installed, as a VST3 (REQ-REN-13), each its own instrument
   playing chords and a legato pair, with no patch of mph's: it prints how
   Renoise lists the plug-in, what each of its parameters shows across its
   range, and how Renoise frames Surge XT's state in each format's preset
   data. Each of P's first chords must start on its line, after the lead-in;
5. a fifth job builds Q from what P showed: Surge XT given a patch edited from
   its own (its first oscillator a sine, the patch renamed), as each format,
   beside one with the oscillator set as a parameter and one given its own
   state back. Each patched instrument must show the sine and the new name,
   sound like a sine (its root's second harmonic far under a saw's) at the
   pitch its notes say (its chord's root at C3) and render the same twice,
   with every oscillator retriggered and no drift;
6. a sixth job builds R, a score voice that plays Surge XT as the Renoise
   take does (REQ-REN-15): a factory patch whose first oscillator is a
   saw ("Init Saw"), read from Surge XT's data folder and put in the Audio
   Unit's state as P showed it, then a recipe that turns the oscillator to
   a sine and its unison detune all the way up, the detune listed first,
   and steadies the voice as job 5 steadies its patches (every oscillator
   retriggered, no drift: Surge XT seeds its chance from the clock). The
   bridge must turn the type first, and every knob must show what the
   recipe says, after the build and again after the renders (the bridge
   fails the job otherwise). The voice must sound like a sine, at the pitch
   its notes say, and render the same twice after a warm-up, as a take
   renders;
7. the song of a take in Booth's demo, which mph writes itself, with no
   Renoise to vouch for it (REQ-APP-25), is opened like A. Renoise must stay
   open, and the copy that a seventh job keeps must have the same notes and
   sounds;
8. B is opened the same way, and Renoise is asked to quit.

P, Q and R start with a lead-in, a bar of nothing, as every song with a
plug-in does (REQ-REN-13): Surge XT loses the notes that start in a render's
first moments. Each of their renders is read after it, and the first chord of
each, on the music's first line, must start there.

If a step fails, the check still asks the Renoise it started to quit.

Renoise has to do all of that without asking to save anything: a question
would hold up a job, or keep Renoise open after it was asked to quit. The
songs live in a temporary folder inside mph's scratch folder and are deleted
at the end, with A's copy. The bridge tool that was installed before is put
back. Sources, renders and the catalogue aren't touched.
"""

from __future__ import annotations

import io
import json
import math
import re
import shutil
import sys
import tempfile
import zipfile
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

import numpy as np
import soundfile

from mph import config, proc, xrns
from mph.app import demo
from mph.bench import audio, checks, render, sampling, score
from mph.config import Config
from mph.proc import Runner
from mph.renoise import bridge, luadata, surge
from mph.renoise import plan as song_plan

RATE = 48000
JOB_TIMEOUT_S = 300.0  # longer than the tool waits for a new song, so its own error shows
LOAD_S = 5.0  # time for Renoise to open a song
QUIT_S = bridge.QUIT_S  # time for Renoise to quit
QUIT = bridge.QUIT
LAG_LIMIT = 2400  # samples: how far apart two renders are looked for
FIRST_WINDOWS = 4  # the half-millisecond windows printed from the song's start
SHAPE_MS = (-30, -25, -20, -15, -10, -5, -2.5, 0, 2.5, 5, 10, 20, 50, 100, 200, 300, 400, 430, 440)
SHOWN_SLACK = {"Hz": 0.03, "ms": 0.03, "ratio": 0.01}  # a share of the value asked for
SHOWN_SLACK_DB = 0.25
SHOWN_SLACK_PERCENT = 0.5
UNITS = {  # what may follow a number in each unit, and its scale, as mixer.lua reads them
    "Hz": {"hz": 1.0, "khz": 1000.0},
    "ms": {"ms": 1.0, "s": 1000.0, "sec": 1000.0, "secs": 1000.0},
    "dB": {"db": 1.0},
    "%": {"%": 1.0},
    "ratio": {":1": 1.0},
    "number": {"": 1.0},
}
ON, OFF = {"on", "enabled", "yes", "true"}, {"off", "disabled", "no", "false"}  # as mixer.lua
# The stab in M: its first note, and the one note thrown into the echo (its
# echo send opens from bar 1.5 to 1.75), which comes back a dotted eighth later.
STAB_NOTE_S = 0.25
THROWN_S, ECHO_S = 1.25, 0.375
ONSET_WINDOW_S = (0.005, 0.025)  # after a note starts
KEPT_DB = 10.0  # the stab with its strip and sends on, at most this much under it dry
ECHO_SEARCH_S = (1.36, 1.74)  # after the thrown note has died away, before the next note
ECHO_SLACK_S = 0.015
ECHO_FLOOR_DB = 20.0  # the echo, at most this much under the thrown note
SILENT_DB = -120.0  # a muted track's render, sends and all, peaks under this (REQ-AUD-05's null)
# The tone in M: one steady sine through both bars, ducked like the bass, so
# the duck's shape can be read without notes starting under it. A little noise
# in the sample tells one cycle of the sine from the next, so the renders'
# offset can be measured.
TONE_S, TONE_HZ, TONE_NOISE = 4.5, 1000.0, 0.005

# Every kind of device the mixer uses, and every kind of synth note: plain, accented
# and sung (REQ-REN-09 to 11, REQ-BEN-19). The sung voice comes last, so the
# solo renders of the others keep their track numbers.
MIXED = """
id = "RC-MIX"
bpm = 120
bars = 2

[voices.kick]
grid = "X . . . X . . . X . . . X . . ."
sound = { role = "kick" }

[voices.kick.mix]
level = -2

[voices.bass]
notes  = "C2 C2 C3 C2 C2 C2 C3 C2 F1 F1 F2 F1 F1 F2 G1 G1"
gate   = "x  x  x  x  x  x  x  x  x  x  x  x  x  x  x  x"
accent = ".  .  X  .  .  .  X  .  .  .  X  .  .  .  .  ."
slide  = ".  .  .  .  .  .  .  .  .  .  .  .  .  S  .  ."
sound = { synth = "mph_bass" }

[voices.bass.mix]
highpass = 30
lowpass = 400
resonance = 0.3

[voices.bass.automate]
lowpass = [[1, 400], [2, 2000]]

[voices.stab]
gate  = ". . x - . . x - . . x - . . x -"
notes = "C4 C4 C4 C4 C4 C4 C4 C4 C4 C4 C4 C4 C4 C4 C4 C4"
sound = { synth = "mph_stab" }

[voices.stab.mix]
highpass = 200
pan = -0.5
send = { echo = -8, hall = -14 }

[voices.stab.automate]
echo = [[1, -inf], [1.5, -inf], [1.5, 0], [1.75, 0], [1.75, -inf]]

[voices.tone]
grid = "X . . . . . . . . . . . . . . . | . . . . . . . . . . . . . . . ."
sound = { role = "pad" }

[voices.vox]
notes     = "-  -  -  -  E4 -  -  -  G4 -  -  -  -  -  -  -"
gate      = ".  .  .  .  x  .  .  .  x  -  -  -  .  .  .  ."
accent    = ".  .  .  .  .  .  .  .  X  .  .  .  .  .  .  ."
syllables = "-  -  -  -  ye -  -  -  a  -  -  -  -  -  -  -"
sound = { synth = "mph_singer" }

[sends.echo]
kind = "delay"
beats = 0.75
feedback = 0.5
lowpass = 2500
pingpong = true
send = { hall = -12 }

[sends.hall]
kind = "reverb"
decay_s = 1.5
level = -3

[master]
highpass = 25
maximizer = { boost = 1.5, ceiling = -1.5 }
compressor = { threshold = -12, ratio = 2.5, attack_ms = 40, makeup = 1 }

[master.automate]
level = [[2, 0], [3, -6]]

[sidechain]
trigger = "kick"
targets = ["bass", "tone"]
depth_db = 24
attack_ms = 2
release_ms = 430
"""

# Surge XT in Renoise (REQ-REN-13): each plug-in track plays a C major chord,
# held, then a slid pair (legato, in the other note columns) and two short
# chords, in each of two bars.
PLUGGED = """
[voices.{name}]
notes = "C3 C3 C3 C3 C3 C3 C3 C3 F3 G3 G3 G3 C3 C3 C3 C3"
gate  = "x  -  -  -  -  -  -  .  x  x  -  .  x  .  x  ."
slide = ".  .  .  .  .  .  .  .  S  .  .  .  .  .  .  ."
chord = [0, 4, 7]
sound = {{ synth = "mph_stab" }}
"""
SURGE = "Surge XT"
SYSTEM = Path("/")  # where the system's own plug-in folders are; the tests' is a temporary one
VST3_FOLDERS = ("/Library/Audio/Plug-Ins/VST3", "~/Library/Audio/Plug-Ins/VST3")
HELD_S = (0.1, 0.6)  # inside the first chord, held for 0.875 s from where it starts
ONSET_DB = 20.0  # the first chord starts where the level first comes this close to its loudest
ON_LINE_S = 0.05  # a first chord that starts later than this, after the lead-in, was lost
STEADY = 10  # ... and stays there for this many 10 ms frames: a click before it doesn't
QUARTERS = 8  # the report gives a render's level every quarter second for its first 2 s
ROOT_HZ = 130.81  # its root, C3
PITCH_SLACK = 0.03  # a root this close to C3's, as a share (half a semitone), is on its note
LOWEST_DB = 12.0  # a chord's root is its lowest peak within this much of its loudest
LOWEST_HZ = 20.0
SINE = 1  # Surge XT numbers its oscillator types from Classic, 0
PATCH_NAME = "mph renoise-check"
SAW_GAP_DB = 15.0  # a sine's second harmonic is at least this much further down than a saw's
SAME_LIMIT = 1e-6  # two renders this close, against their peak, are the same
DIFFERENCES_SHOWN = 10
RECIPE_PATCH = "patches_factory/Templates/Init Saw.fxp"  # a saw, so the sine after it is heard
SINE_RAW = 1 / 11  # Surge XT 1.3's twelve oscillator types, from Classic: the Sine's raw value
RECIPE = """
[voices.recipe.renoise]
plugin = "Surge XT"
kind = "AU"
patch = "{patch}"
turn = [{turns}]
"""


class CheckFailed(RuntimeError):
    pass


@contextmanager
def tool_put_back(home: Path) -> Iterator[None]:
    """Whatever bridge tool was installed before is installed again afterwards."""
    tools = bridge.tools_folder(home)
    installed = tools / bridge.TOOL_FOLDER if tools else None
    with tempfile.TemporaryDirectory(prefix="mph-tool-") as spare:
        before = Path(spare) / bridge.TOOL_FOLDER
        if installed and installed.is_dir():
            shutil.copytree(installed, before)
        try:
            yield
        finally:
            if installed:
                shutil.rmtree(installed, ignore_errors=True)
                if before.is_dir():
                    shutil.copytree(before, installed)


def blip(path: Path) -> Path:
    """A tenth of a second of decaying sine to build songs from."""
    t = np.arange(RATE // 10) / RATE
    audio.write_float(path, 0.5 * np.sin(2 * np.pi * 440 * t) * np.exp(-30 * t), RATE)
    return path


def tone(path: Path) -> Path:
    """A steady sine with a little noise, longer than song M."""
    t = np.arange(round(TONE_S * RATE)) / RATE
    noise = np.random.default_rng(7).standard_normal(len(t))
    audio.write_float(path, 0.5 * np.sin(2 * np.pi * TONE_HZ * t) + TONE_NOISE * noise, RATE)
    return path


def song(folder: Path, sample: Path, name: str) -> dict[str, luadata.Data]:
    """One bar at 120 BPM, a section named after the song: a blip on each beat,
    and the blip as a clip on the first. Rendered as a mix and then solo."""
    notes: list[luadata.Data] = [
        {"line": line, "delay": 0, "volume": 0x80} for line in (0, 4, 8, 12)
    ]
    track: dict[str, luadata.Data] = {
        "name": "blip",
        "sample": str(sample),
        "volume": 1.0,
        "transpose": 0,
        "fine_tune": 0,
        "slices": [],
        "notes": notes,
    }
    clip: dict[str, luadata.Data] = {
        **track,
        "name": "clip",
        "sample": "",
        "clips": [{"file": str(sample), "name": "blip"}],
        "notes": [{"line": 0, "delay": 0, "volume": 0x80, "clip": 1}],
    }
    return {
        "bpm": 120,
        "lpb": 4,
        "patterns": [{"lines": 16, "section": name}],
        "lines": 16,
        "rate": RATE,
        "save": str(folder / f"{name}.xrns"),
        "tracks": [track, clip],
        "renders": [
            {"file": str(folder / f"{name}.wav")},
            {"file": str(folder / f"{name} solo.wav"), "solo": 1},
        ],
    }


def in_song(path: Path) -> tuple[list[tuple[str | None, ...]], list[bytes]]:
    """A song's notes, and its sounds as they play, whatever kind of file they are in."""
    with zipfile.ZipFile(path) as opened:
        whole = ElementTree.fromstring(opened.read(xrns.TEXT))  # noqa: S314 - mph's or Renoise's
        files = [opened.read(name) for name in sorted(opened.namelist()) if name != xrns.TEXT]
    says = ("Note", "Instrument", "Volume")
    notes = [
        (str(n), line.get("index"), *(line.findtext(f"NoteColumns/NoteColumn/{x}") for x in says))
        for n, track in enumerate(whole.iterfind("PatternPool/Patterns/Pattern/Tracks/*"))
        for line in track.iterfind("Lines/Line")
    ]
    return notes, [soundfile.read(io.BytesIO(file), dtype="int16")[0].tobytes() for file in files]


def mixed_song(folder: Path, sample: Path) -> dict[str, luadata.Data]:
    """Song M: the mixed score, its synths sampled from the blip, and a steady
    tone. Rendered in a take's order (bench.render): a warm-up and the mix,
    then stems, the kick's first, then the ducked parts dry. A take's first
    stem follows the switch from the mix, and in Renoise 3.5.4 the bass's
    first 0.6 ms came out about 6 dB quieter when its stem did. Last, the
    stab with its sends, the stab muted (so its sends must go quiet too), and
    the stab without its sends."""
    loaded = score.load_text(MIXED)
    events = score.events(loaded)

    def synth(voice: str) -> song_plan.Synth:
        own = [e for e in events if e.voice == voice]
        sung = list(dict.fromkeys(e.syllable for e in own))
        zones: dict[tuple[str, bool], list[song_plan.Zone]] = {}
        for pitch, accent, syllable in sorted(sampling.sounds(own)):
            zone = song_plan.Zone(str(sample), song_plan.renoise_note(pitch))
            zones.setdefault((syllable, accent), []).append(zone)
        families = tuple(
            song_plan.Family(tuple(zones[key]), key[1], key[0])
            for key in sorted(zones, key=lambda k: (sung.index(k[0]), k[1]))
        )
        made = loaded.voice(voice).sound.synth
        release, glide = sampling.release_s(made, {}), sampling.glide_s(made, {})
        return song_plan.Synth(families, release, glide)

    tracks = [
        song_plan.Track("kick", str(sample), 1.0),
        song_plan.Track("bass", "", 1.0, synth=synth("bass")),
        song_plan.Track("stab", "", 1.0, synth=synth("stab")),
        song_plan.Track("tone", str(tone(folder / "tone.wav")), 1.0),
        song_plan.Track("vox", "", 1.0, synth=synth("vox")),
    ]
    renders: list[luadata.Data] = [
        {"file": str(folder / "M warm-up.wav")},
        {"file": str(folder / "M.wav")},
        {"file": str(folder / "M kick stem.wav"), "solo": 1, "mode": "stem"},
        {"file": str(folder / "M stem.wav"), "solo": 2, "mode": "stem"},
        {"file": str(folder / "M tone stem.wav"), "solo": 4, "mode": "stem"},
        {"file": str(folder / "M dry.wav"), "solo": 2, "mode": "dry"},
        {"file": str(folder / "M tone dry.wav"), "solo": 4, "mode": "dry"},
        {"file": str(folder / "M stab.wav"), "solo": 3},  # with its strip, sends and their effects
        {"file": str(folder / "M stab muted.wav"), "solo": 3, "mute": [3]},
        {"file": str(folder / "M stab dry.wav"), "solo": 3, "mode": "dry"},
    ]
    save = str(folder / "M.xrns")
    return song_plan.song(loaded, events, tracks, rate=RATE, save=save, renders=renders)


def shown_number(text: str, unit: str) -> float | None:
    """A shown value as a number in the plan's unit, read as the tool reads it:
    only in that unit, so "40.000 %" is no level."""
    shown = text.strip().lower().replace(",", ".")
    if "inf" in shown:
        if unit != "dB":
            return None
        return -float("inf") if shown.startswith("-") else float("inf")
    number, _, rest = shown.partition(" ")
    scale = UNITS.get(unit, UNITS["number"]).get(rest.strip())
    try:
        return None if scale is None else float(number) * scale
    except ValueError:
        return None


def resolution(text: str, unit: str) -> float:
    """Half the step between two values as Renoise shows them, in the plan's
    unit: a filter shows "0.03 kHz", so 25 Hz shows as 20 or 30."""
    number, _, rest = text.strip().lower().partition(" ")
    places = len(number.partition(".")[2])
    return 0.5 * 10.0**-places * UNITS.get(unit, UNITS["number"]).get(rest.strip(), 1.0)


def same_choice(wanted: str, shown: str) -> bool:
    """Whether a choice shows what was asked: the same words, or on and off in
    any of their spellings, as the tool matches them."""
    want, text = wanted.strip().lower(), shown.strip().lower()
    for words in (ON, OFF):
        if want in words:
            return text in words
    return want == text or want in text


def mismatch(setting: dict[str, Any], shows: dict[str, str]) -> str:
    """Why a planned parameter doesn't show what was asked, or ""."""
    names, value, unit = setting["names"], setting["value"], setting["unit"]
    text = next((shows[n] for n in shows if n.lower() in (m.lower() for m in names)), None)
    if text is None:
        return "" if setting.get("optional") else f"{names[0]} isn't there"
    wanted = value["name"] if unit == "send" else value
    if unit in ("choice", "preset"):
        ok = same_choice(str(wanted), text)
    elif unit == "send":  # Renoise shows the send track's number, from 0
        ok = same_choice(str(wanted), text) or text.strip() == str(value["index"])
    elif unit in ("Hz", "ms", "%", "ratio", "number"):
        found = shown_number(text, unit)
        slack = max(
            SHOWN_SLACK.get(unit, 0.0) * abs(value),
            SHOWN_SLACK_PERCENT if unit == "%" else 0.0,
            resolution(text, unit),
        )
        ok = found is not None and abs(found - value) <= slack
    elif unit == "dB":
        found = shown_number(text, unit)
        silent = value <= song_plan.mixplan.SILENT_DB and found is not None and found <= value
        ok = found is not None and (silent or abs(found - value) <= SHOWN_SLACK_DB)
    else:
        ok = True  # a raw value or a share of the range: shown however Renoise likes
    return "" if ok else f"{names[0]} shows {text!r}, not {wanted}"


def devices_wrong(planned: dict[str, Any], outcome: dict[str, Any]) -> tuple[list[str], list[str]]:
    """Each planned parameter that doesn't show what the plan asks for; and,
    once for each kind of device, each optional preset setting that Renoise
    didn't take, which keeps Renoise's own value (the tool lets it)."""
    mix = planned["mix"]
    built = {t["track"]: t["devices"] for s in outcome.get("shown", []) for t in s["tracks"]}
    tracks = [*mix["tracks"], mix["master"], *mix["sends"]]  # in the order the tool lists them
    wrong, kept = [], set()
    for label, entry in zip(built, tracks, strict=False):
        for device, plan in zip(built[label], entry["devices"], strict=False):
            for setting in plan["params"]:
                problem = mismatch(setting, device["shows"] or {})
                if problem and setting.get("optional") and setting["unit"] == "preset":
                    kept.add(f"{device.get('path', device['name'])}: {problem}")
                elif problem:
                    wrong.append(f"{label}, {device['name']}: {problem}")
    return wrong, sorted(kept)


def released_wrong(planned: dict[str, Any], outcome: dict[str, Any]) -> list[str]:
    """Each synth envelope whose release doesn't show its synth's release time."""
    releases = {t["name"]: 1000 * t["release"] for t in planned["tracks"] if "zones" in t}
    wrong = []
    for song in outcome.get("shown", []):
        for envelope in song.get("envelopes", []):
            name, text = envelope["instrument"], envelope["release"]
            wanted = releases[name.split()[0]]  # "vox ye accent" is the vox's
            found = shown_number(text, "ms")
            if found is None or abs(found - wanted) > SHOWN_SLACK["ms"] * wanted:
                wrong.append(f"{name}, its envelope: Release shows {text!r}, not {wanted:g} ms")
    if not any(song.get("envelopes") for song in outcome.get("shown", [])):
        wrong.append("no synth envelope was reported")
    return wrong


def report_devices(outcome: dict[str, Any]) -> None:
    """Each kind of device's parameters as Renoise names and shows them."""
    for path, parameters in sorted((outcome.get("devices") or {}).items()):
        print(f"  {path}:")
        for p in parameters:
            low, default, high = (p.get("shows") or ["?", "?", "?"])[:3]
            print(f"    {p['name']}: {low} | {default} | {high} (quantum {p.get('quantum')})")


def report_settings(outcome: dict[str, Any]) -> None:
    """The optional settings Renoise doesn't have, which keep Renoise's own
    values, and the other settings in those devices' preset data, once per kind."""
    missing, presets = set(), {}
    for song in outcome.get("shown", []):
        for track in song["tracks"]:
            for device in track["devices"]:
                kind = device.get("path", device["name"])
                missing |= {(kind, name) for name in device.get("missing", [])}
                if device.get("preset"):
                    presets.setdefault(kind, device["preset"])
    for kind, name in sorted(missing):
        print(f"  {kind} has no {name} (optional: it keeps its own)")
    for kind, tags in sorted(presets.items()):
        print(f"  {kind} preset data: {', '.join(tags)}")


def level_db(data: np.ndarray, rate: int, window: tuple[float, float]) -> float:
    first, last = (round(s * rate) for s in window)
    part = data[first:last]
    return float(10 * np.log10(np.mean(part**2) + 1e-20))


def envelope_db(data: np.ndarray, rate: int, window: tuple[float, float]) -> np.ndarray:
    """The level in 2 ms frames, a millisecond apart, from the window's start."""
    mono = data.mean(axis=1) if data.ndim > 1 else data
    frame, hop = round(0.002 * rate), round(0.001 * rate)
    first, last = (round(s * rate) for s in window)
    starts = range(first, last - frame, hop)
    return np.array([10 * np.log10(np.mean(mono[k : k + frame] ** 2) + 1e-20) for k in starts])


def mono(data: np.ndarray) -> np.ndarray:
    flat: np.ndarray = (data.mean(axis=1) if data.ndim > 1 else data).astype(np.float64)
    return flat


def lag_samples(late: np.ndarray, early: np.ndarray, limit: int = LAG_LIMIT) -> int:
    """How many samples ``late`` runs behind ``early`` (negative: ahead), where
    the two line up best, by cross-correlation."""
    a, b = mono(late), mono(early)
    n = min(len(a), len(b))
    size = 1 << (2 * n - 1).bit_length()
    corr = np.fft.irfft(np.fft.rfft(a[:n], size) * np.conj(np.fft.rfft(b[:n], size)), size)
    near = np.concatenate([corr[-limit:], corr[: limit + 1]])  # lags -limit .. limit
    return int(np.argmax(near)) - limit


def envelope(data: np.ndarray) -> np.ndarray:
    """A signal's amplitude at every sample (the analytic signal's size), so
    a steady tone's level can be read between its zero crossings."""
    flat = mono(data)
    n = len(flat)
    weights = np.zeros(n)
    weights[0] = 1.0
    weights[1 : (n + 1) // 2] = 2.0
    if n % 2 == 0:
        weights[n // 2] = 1.0
    size: np.ndarray = np.abs(np.fft.ifft(np.fft.fft(flat) * weights))
    return size


def duck_shape(
    stem: np.ndarray, dry: np.ndarray, rate: int, kicks: Sequence[float]
) -> list[tuple[float, float]]:
    """The duck's gain (dB) at each of SHAPE_MS around a kick, the median over
    every kick but the first (which starts the song already dipped)."""
    ratio = envelope(stem) / np.maximum(envelope(dry), 1e-9)
    found = []
    for ms in SHAPE_MS:
        at = [round((kick + ms / 1000) * rate) for kick in kicks[1:]]
        gains = [20 * math.log10(max(ratio[k], 1e-9)) for k in at if 0 <= k < len(ratio)]
        found.append((ms, float(np.median(gains)) if gains else math.nan))
    return found


def worst_places(
    stem: np.ndarray, dry: np.ndarray, rate: int, chain: score.Sidechain, kicks: Sequence[float]
) -> str:
    """Where a target's deepest moment and its biggest step on the way back
    fall, in ms after their kick, looked for where REQ-BEN-12's checks look,
    in the same half-millisecond windows."""
    frames = round(checks.DUCK_WINDOW_S * rate)
    gain = audio.gain_curve(stem, dry, frames)
    window = frames / rate
    search = math.ceil((chain.attack_ms / 1000 + checks.DUCK_DIP_SEARCH_S) / window)
    course = chain.attack_ms + chain.hold_ms + chain.release_ms
    recover = round((course / 1000 + checks.DUCK_RECOVER_AFTER_S) / window)
    deep, step = (0.0, 0.0, 0.0), (0.0, 0.0, 0.0)  # (dB, kick, ms after it)
    for n, kick in enumerate(kicks):
        start = int(kick / window)
        near = gain[start : start + search]
        if near.size == 0 or np.isnan(near).all():
            continue
        deepest = start + int(np.nanargmin(near))
        following = int(kicks[n + 1] / window) - 1 if n + 1 < len(kicks) else len(gain)
        end = min(start + recover, following)
        back = np.abs(np.diff(gain[deepest : end + 1]))
        if -gain[deepest] > deep[0]:
            deep = (-float(gain[deepest]), kick, 1000 * (deepest * window - kick))
        if back.size and not np.isnan(back).all() and np.nanmax(back) > step[0]:
            at = deepest + 1 + int(np.nanargmax(back))
            step = (float(np.nanmax(back)), kick, 1000 * (at * window - kick))
    return (
        f"deepest {deep[0]:.1f} dB down, {deep[2]:+.1f} ms after the kick at {deep[1]:g} s; "
        f"biggest step on the way back {step[0]:.2f} dB, {step[2]:+.1f} ms after the kick "
        f"at {step[1]:g} s"
    )


def first_windows(stem: np.ndarray, dry: np.ndarray, rate: int) -> str:
    """A target's first FIRST_WINDOWS half-millisecond windows: its level
    against its dry render (dB), then the dry render's own level (dBFS)."""
    frames = round(checks.DUCK_WINDOW_S * rate)
    gain = audio.gain_curve(stem, dry, frames)[:FIRST_WINDOWS]
    alone = mono(dry)[: FIRST_WINDOWS * frames].astype(np.float64).reshape(-1, frames)
    level = 10 * np.log10(np.maximum((alone**2).mean(axis=1), 1e-30))
    return ", ".join(f"{g:.1f} | {d:.1f}" for g, d in zip(gain, level, strict=False))


def mixed_chain() -> tuple[score.Sidechain, list[float]]:
    """M's sidechain and its kicks."""
    loaded = score.load_text(MIXED)
    chain = loaded.sidechain
    if chain is None:
        raise CheckFailed("M's score has no sidechain")
    return chain, [e.time_s for e in score.events(loaded) if e.voice == chain.trigger]


def duck_checks(stem: np.ndarray, dry: np.ndarray, rate: int, target: str) -> list[checks.Check]:
    """REQ-BEN-12's checks of a target's duck at every kick, as a render's
    report makes them, from the target rendered with its duck and without."""
    chain, kicks = mixed_chain()
    return checks.sidechain(chain, target, stem, dry, kicks, rate=rate)


def report_checks(title: str, found: Sequence[checks.Check]) -> list[str]:
    """Prints a target's checks; returns the ones that failed."""
    print(title)
    for check in found:
        note = f" ({check.note})" if check.note else ""
        verdict = "" if check.passed else "  FAILED"
        print(f"  {check.name}: {check.value + 0.0:g}, limit {check.limit}{note}{verdict}")
    return [f"{c.name} is {c.value + 0.0:g}, not {c.limit}" for c in found if not c.passed]


def sends_wrong(mixed: np.ndarray, dry: np.ndarray, rate: int) -> list[str]:
    """What's wrong with the stab's sends, from the stab rendered with its
    strip, sends and their effects (``mixed``) and dry: whether it still
    sounds on its own track, and where its echo comes back."""
    wrong = []
    window = (STAB_NOTE_S + ONSET_WINDOW_S[0], STAB_NOTE_S + ONSET_WINDOW_S[1])
    lost = level_db(dry, rate, window) - level_db(mixed, rate, window)
    if lost > KEPT_DB:
        wrong.append(f"the stab is {lost:.1f} dB quieter while it sends: its #Send mutes it")
    levels = envelope_db(mixed, rate, ECHO_SEARCH_S)
    if not len(levels):
        return [*wrong, "M stab is too short to hear the echo"]
    peak_s = ECHO_SEARCH_S[0] + 0.001 * int(np.argmax(levels))
    thrown = level_db(dry, rate, (THROWN_S + ONSET_WINDOW_S[0], THROWN_S + ONSET_WINDOW_S[1]))
    if abs(peak_s - (THROWN_S + ECHO_S)) > ECHO_SLACK_S or levels.max() < thrown - ECHO_FLOOR_DB:
        wrong.append(
            f"the stab's echo should come back at {THROWN_S + ECHO_S:.3f} s, a dotted eighth "
            f"after the note thrown into it, but the loudest sound then is at {peak_s:.3f} s, "
            f"{thrown - levels.max():.1f} dB under the note"
        )
    return wrong


def listen_to_duck(folder: Path) -> list[str]:
    """What the ducked renders say, printed in full before any verdict: how
    far apart each pair of renders is, the duck's shape on the steady tone,
    and REQ-BEN-12's checks on the tone and the bass. Returns what failed."""
    chain, kicks = mixed_chain()
    failed = []
    for target, name in (("tone", "M tone"), ("bass", "M")):
        stem, rate = audio.read(folder / f"{name} stem.wav")
        dry, _ = audio.read(folder / f"{name} dry.wav")
        print(f"{name} stem runs {lag_samples(stem, dry)} samples behind {name} dry")
        if target == "tone":
            shape = ", ".join(f"{ms:+g}: {db:.1f}" for ms, db in duck_shape(stem, dry, rate, kicks))
            print(f"the duck on the steady tone, around a kick (ms: dB): {shape}")
        print(f"the {target}, ducked: {worst_places(stem, dry, rate, chain, kicks)}")
        print(
            f"the {target}'s first 2 ms, in 0.5 ms windows (ducked against dry, dB | "
            f"dry, dBFS): {first_windows(stem, dry, rate)}"
        )
        found = duck_checks(stem, dry, rate, target)
        failed += report_checks(f"the {target}'s duck, by REQ-BEN-12's checks:", found)
    return failed


def listen(folder: Path) -> None:
    """What M's renders say: whether the duck passes REQ-BEN-12 on a steady
    tone and on the bass, and the stab's sends."""
    failed = listen_to_duck(folder)
    if failed:
        raise CheckFailed("the duck fails REQ-BEN-12: " + "; ".join(failed))
    mixed, rate = audio.read(folder / "M stab.wav")
    alone, _ = audio.read(folder / "M stab dry.wav")
    wrong = sends_wrong(mixed, alone, rate)
    muted, _ = audio.read(folder / "M stab muted.wav")
    peak = float(np.abs(muted).max()) if muted.size else 0.0
    print(f"M stab muted: its peak is {audio.db(peak) if peak else -math.inf:.1f} dBFS")
    if peak > 10 ** (SILENT_DB / 20):
        wrong.append(f"the stab, muted, still sounds: its sends go on ({audio.db(peak):.1f} dBFS)")
    if wrong:
        raise CheckFailed("; ".join(wrong))
    print(
        "the stab keeps sounding while it sends, its echo comes back on time, "
        "and muted it is silent, its sends too"
    )


def has_vst3(home: Path) -> bool:
    """Whether Surge XT is installed as a VST3 as well as an Audio Unit, for
    everyone (under SYSTEM) or for the user (under ``home``)."""
    return any(
        (home / folder[2:] if folder.startswith("~/") else SYSTEM / folder.lstrip("/"))
        .joinpath(f"{SURGE}.vst3")
        .exists()
        for folder in VST3_FOLDERS
    )


def plugged_song(
    folder: Path,
    name: str,
    tracks: Sequence[tuple[str, song_plan.Plugin]],
    renders: Sequence[tuple[str, int]],
) -> dict[str, luadata.Data]:
    """A song of plug-in tracks, each playing PLUGGED; each render, (name, the
    track it solos), goes to "<song> <name>.wav"."""
    voices = "".join(PLUGGED.format(name=track) for track, _ in tracks)
    loaded = score.load_text(f'id = "RC-PLUG"\nbpm = 120\nbars = 2\ntail_s = 0.5\n{voices}')
    planned = [song_plan.Track(track, "", 1.0, plugin=plugin) for track, plugin in tracks]
    files: list[luadata.Data] = [
        {"file": str(folder / f"{name} {render}.wav"), "solo": solo} for render, solo in renders
    ]
    save = str(folder / f"{name}.xrns")
    return song_plan.song(
        loaded, score.events(loaded), planned, rate=RATE, save=save, renders=files
    )


def lead_in_s() -> float:
    """How long the lead-in of P, Q and R lasts (REQ-REN-13): a bar at 120 BPM."""
    loaded = score.load_text(f'id = "RC-PLUG"\nbpm = 120\nbars = 2\n{PLUGGED.format(name="x")}')
    return float(song_plan.lead_in_bars(loaded) * loaded.bar_s)


def read_plugged(path: Path) -> tuple[np.ndarray, int]:
    """A render of P, Q or R, from the music's first line: after the lead-in
    every render of a song with a plug-in starts with (REQ-REN-13)."""
    data, rate = audio.read(path)
    return data[round(lead_in_s() * rate) :], rate


def on_its_line(path: Path) -> list[str]:
    """A problem if a render of a song of Surge XT tracks doesn't start with
    its first chord, after the lead-in."""
    data, rate = read_plugged(path)
    _, start = harmonic_db(data, rate)
    return late_start(path.stem, start)


def late_start(name: str, start: float) -> list[str]:
    """A problem if a render's first chord, on the music's first line, started
    later: Surge XT lost the notes it started with, as it did in every render
    before songs had a lead-in (Dean's Mac, 2026-11-29 to 2026-12-05)."""
    if math.isnan(start) or start <= ON_LINE_S:
        return []
    return [f"{name}'s first chord starts {start:.2f} s in, not on its line: Surge XT lost it"]


def found_song(folder: Path, vst3: bool) -> dict[str, luadata.Data]:
    """Song P: Surge XT as it comes, and a third instrument of its own whose
    Audio Unit has its parameters described. Describing turns every knob, and
    Surge XT takes a knob's change on its own time, so a described Surge XT can
    keep a value it was swept through (renoise-check, 2026-11-29): job 5 reuses
    only the states of instruments nobody turned."""
    tracks = [("au", song_plan.Plugin(SURGE, "AU"))]
    renders = [("au", 1)]
    if vst3:
        tracks.append(("vst3", song_plan.Plugin(SURGE, "VST3")))
        renders += [("vst3", 2), ("vst3 again", 2)]
    tracks.append(("described", song_plan.Plugin(SURGE, "AU", describe=True)))
    return plugged_song(folder, "P", tracks, renders)


def chunk_of(preset: str) -> str:
    """A plug-in's own state in its preset data: the base64, out of the CDATA
    section Renoise keeps it in."""
    try:
        return surge.preset_chunk(preset)
    except surge.SurgeError as missing:
        raise CheckFailed(str(missing)) from None


def words(name: str) -> set[str]:
    return set(re.findall(r"\w+", name.lower()))


def named(described: Sequence[dict[str, Any]], *wanted: str) -> list[str]:
    """The described parameters whose names have all of ``wanted``'s words."""
    return [p["name"] for p in described if set(wanted) <= words(p["name"])]


def steadying(described: Sequence[dict[str, Any]]) -> list[song_plan.Setting]:
    """Settings that take chance out of Surge XT's render: every oscillator
    retriggered, and no drift (as on Dean's Mac, 2026-11-22)."""
    found = [song_plan.Setting(n, "On") for n in named(described, "retrigger")]
    return found + [song_plan.Setting(n, 0.0, "fraction") for n in named(described, "osc", "drift")]


def to_sine(patch: surge.Patch) -> surge.Patch:
    """The patch with its first oscillator a sine, with the sine's own
    settings: a type changed alone kept a Classic's width as the sine's
    feedback, as rich as a saw (renoise-check, Dean's Mac, 2026-11-29)."""
    return surge.renamed(surge.set_osc_type(patch, "a_osc1", SINE), PATCH_NAME)


def steadied(patch: surge.Patch) -> surge.Patch:
    """The patch with chance taken out in its own XML, as ``steadying`` does
    with settings: every oscillator retriggered, and no drift."""
    retriggered = surge.set_matching(patch, r"[ab]_osc\d_retrigger", 1)
    return surge.set_matching(retriggered, r"[ab]_\w*drift", 0.0)


def sine_and_steady(patch: surge.Patch) -> surge.Patch:
    return steadied(to_sine(patch))


def patched_song(
    folder: Path, found: dict[str, dict[str, Any]], described: Sequence[dict[str, Any]]
) -> tuple[dict[str, luadata.Data], str, list[str]]:
    """Song Q, from what P showed: the Audio Unit with its first oscillator set
    to a sine as a parameter, each format given a patch edited from its own
    to do the same (and steadied in its XML, so no knob is turned after it),
    and the Audio Unit given its own state back. Returns the song, that
    oscillator's parameter, and the patches that couldn't be made."""
    osc = sorted(named(described, "a", "osc", "1", "type"), key=len)
    if not osc:
        raise CheckFailed(f"{SURGE} has no parameter like 'A Osc 1 Type' to compare a patch with")
    steady = tuple(steadying(described))
    sine = song_plan.Setting(osc[0], "Sine")
    tracks = [("set", song_plan.Plugin(SURGE, "AU", settings=(sine, *steady)))]
    problems = []
    for track, shown, kind in (("patch", "au", "AU"), ("vstpatch", "vst3", "VST3")):
        if shown not in found:
            continue
        try:
            edited = surge.with_patch(chunk_of(found[shown]["preset"]), sine_and_steady)
        except surge.SurgeError as exc:
            problems.append(f"the {kind}'s state couldn't be edited: {exc}")
            continue
        tracks.append((track, song_plan.Plugin(SURGE, kind, edited)))
    tracks.append(("same", song_plan.Plugin(SURGE, "AU", chunk_of(found["au"]["preset"]))))
    renders = [(track, n) for n, (track, _) in enumerate(tracks, start=1)]
    renders += [(f"{track} again", n) for track, n in renders if track == "patch"]
    return plugged_song(folder, "Q", tracks, renders), osc[0], problems


def saw_patch() -> str:
    """A factory patch whose first oscillator is a Classic (a saw), by its path
    in Surge XT's data folder: "Init Saw", else the first such patch."""
    if (surge.DATA / RECIPE_PATCH).is_file():
        return RECIPE_PATCH
    for path in sorted((surge.DATA / "patches_factory").rglob("*.fxp")):
        try:
            _, patch = surge.read_fxp(path.read_bytes())
        except surge.SurgeError:
            continue
        if surge.value(patch, "a_osc1_type") == "0":
            return str(path.relative_to(surge.DATA))
    raise CheckFailed(f"no factory patch with a saw in {surge.DATA / 'patches_factory'}")


def recipe_turns(
    described: Sequence[dict[str, Any]], osc: str, detune: str
) -> list[tuple[str, str, float]]:
    """R's recipe, each knob with what it shows at its raw value: the detune all
    the way up, listed before the type it belongs to, the type a sine, then
    every oscillator retriggered and no drift, so that Surge XT's chance
    doesn't change the voice between two renders (as ``steadying`` does)."""
    shown = {p["name"]: [str(s).strip() for s in p["shows"]] for p in described}
    turns = [(detune, shown[detune][-1], 1.0), (osc, "Sine", SINE_RAW)]
    turns += [(name, shown[name][-1], 1.0) for name in named(described, "retrigger")]
    return turns + [(name, shown[name][0], 0.0) for name in named(described, "osc", "drift")]


def recipe_song(
    folder: Path, found: dict[str, dict[str, Any]], described: Sequence[dict[str, Any]]
) -> tuple[dict[str, luadata.Data], str, str]:
    """Song R: a score voice with a Renoise table, as a lab pick reaches the
    Renoise take (REQ-REN-15), made by the render's own code: its patch read
    from Surge XT's data folder and put in the Audio Unit's state as P showed
    it, and its recipe's knobs turned by raw value. The recipe lists the
    detune before the type, so the bridge must put the type first. Returns
    the song, and the type's and the detune's parameters."""
    osc = sorted(named(described, "a", "osc", "1", "type"), key=len)
    detune = sorted(named(described, "a", "osc", "1", "detune"), key=len)
    if not osc or not detune:
        raise CheckFailed(f"{SURGE} has no parameters like 'A Osc 1 Type' and 'A Osc 1 Detune'")
    turns = ", ".join(
        f"[{json.dumps(name)}, {json.dumps(shows)}, {raw!r}]"
        for name, shows, raw in recipe_turns(described, osc[0], detune[0])
    )
    table = RECIPE.format(patch=saw_patch(), turns=turns)
    voice = PLUGGED.format(name="recipe") + table
    loaded = score.load_text(f'id = "RC-RECIPE"\nbpm = 120\nbars = 2\n{voice}')
    voices = [loaded.voice("recipe")]
    framed = {(SURGE, "AU"): chunk_of(found["au"]["preset"])}
    plugin = render.plugin_instruments(voices, render.patches(voices), framed)["recipe"]
    # Rendered as a take renders: a warm-up first. Rendered first, R parted from
    # its second render at its very start (0.049 of its peak; Dean's Mac, 2026-12-05).
    renders = [("warm-up", 1), ("recipe", 1), ("recipe again", 1)]
    return plugged_song(folder, "R", [("recipe", plugin)], renders), osc[0], detune[0]


def recipe_wrong(folder: Path, made: dict[str, dict[str, Any]], osc: str, detune: str) -> list[str]:
    """What's wrong with R: its state must hold the sine, it must sound like
    one (against P's saw), and it must render the same twice."""
    shows = shows_of(made["recipe"])
    print(f"  recipe: {osc} shows {shows.get(osc)!r}, {detune} shows {shows.get(detune)!r}")
    wrong = []
    if (held := held_in(made["recipe"], "a_osc1_type")) != str(SINE):
        wrong.append(f"recipe: its state holds a_osc1_type={held}, not {SINE} (the sine)")
    saw, rate = read_plugged(folder / "P au.wav")
    gap, _ = harmonic_db(saw, rate)
    sound, _ = read_plugged(folder / "R recipe.wav")
    found, start = harmonic_db(sound, rate)
    root = root_hz(sound, rate)
    print(
        f"R recipe: from {start:.2f} s, its root's second harmonic is {found:.1f} dB down;"
        f" its lowest note is at {root:.1f} Hz"
    )
    wrong += late_start("R recipe", start)
    if math.isnan(found):
        wrong.append("R recipe is silent")
    elif not math.isnan(gap) and found < gap + SAW_GAP_DB:
        wrong.append(f"R recipe doesn't sound like a sine ({found:.1f} dB, a saw {gap:.1f})")
    wrong += pitch_wrong("R recipe", root)
    again, _ = read_plugged(folder / "R recipe again.wav")
    apart, where = difference(sound, again), where_apart(sound, again, rate)
    print(f"R recipe, twice: the largest difference is {apart:.2g} of its peak{where}")
    if apart > SAME_LIMIT:
        wrong.append(f"R recipe doesn't render the same twice ({apart:.2g} of its peak apart)")
    return wrong


def onset_s(flat: np.ndarray, rate: int) -> float:
    """Where a render's first chord starts: the first STEADY frames of 10 ms
    that all stay within ONSET_DB of the loudest such stretch, so a click is
    too short to count. Before songs had a lead-in (REQ-REN-13), some of
    Surge XT's renders clicked once at the very start and then lost the
    notes they started with: their first steady sound was the next note, a
    second in (renoise-check, 2026-11-29 to 2026-12-05)."""
    frame = round(0.01 * rate)
    count = len(flat) // frame
    if count < STEADY:
        return 0.0
    levels = np.sqrt(np.mean(flat[: count * frame].reshape(count, frame) ** 2, axis=1))
    steady = np.lib.stride_tricks.sliding_window_view(levels, STEADY).min(axis=1)
    loud = np.nonzero(steady >= steady.max() * 10 ** (-ONSET_DB / 20))[0]
    return float(loud[0] * frame / rate) if loud.size else 0.0


def quarters(flat: np.ndarray, rate: int) -> str:
    """A render's level in each quarter second of its first 2 s, in dBFS."""
    step = round(0.25 * rate)
    found = [audio.db(audio.rms(flat[k * step : (k + 1) * step])) for k in range(QUARTERS)]
    return " ".join(f"{level:.0f}" for level in found)


def held_spectrum(data: np.ndarray, rate: int) -> tuple[np.ndarray, np.ndarray, float] | None:
    """The first chord's spectrum, inside the chord from where it starts: its
    frequencies, their levels and where it starts. None for a silent render."""
    flat = mono(data)
    if not flat.size or float(np.abs(flat).max()) <= audio.SILENCE:
        return None
    start = onset_s(flat, rate)
    first, last = (round((start + s) * rate) for s in HELD_S)
    part = flat[first:last]
    spectrum = np.abs(np.fft.rfft(part * np.hanning(len(part))))
    return np.fft.rfftfreq(len(part), 1 / rate), spectrum, start


def harmonic_db(data: np.ndarray, rate: int) -> tuple[float, float]:
    """How far under the first chord's root its second harmonic is (dB):
    about 6 for a saw, far more for a sine. Measured inside the chord, from
    where it starts, which is given too (NaN for a silent render)."""
    held = held_spectrum(data, rate)
    if held is None:
        return math.nan, math.nan
    freqs, spectrum, start = held

    def level(hz: float) -> float:
        near = (freqs > hz * 0.97) & (freqs < hz * 1.03)
        return float(20 * np.log10(spectrum[near].max() + 1e-12))

    return level(ROOT_HZ) - level(2 * ROOT_HZ), start


def root_hz(data: np.ndarray, rate: int) -> float:
    """The first chord's lowest note (Hz): the lowest peak in its spectrum,
    inside the chord, within LOWEST_DB of its loudest (NaN for a silent render)."""
    held = held_spectrum(data, rate)
    if held is None:
        return math.nan
    freqs, spectrum, _ = held
    heard = freqs >= LOWEST_HZ
    loud = spectrum >= spectrum[heard].max() * 10 ** (-LOWEST_DB / 20)
    inner = spectrum[1:-1]
    peak = np.r_[False, (inner >= spectrum[:-2]) & (inner >= spectrum[2:]), False]
    found = np.nonzero(heard & loud & peak)[0]
    return float(freqs[found[0]]) if found.size else math.nan


def pitch_wrong(name: str, found_hz: float) -> list[str]:
    """A problem if a render's first chord doesn't sound at the notes it was
    given, its root at C3. Until 2026-12-06 the bridge wrote a plug-in's notes
    as a sample's, an octave under their MIDI numbers, and every Surge XT
    voice played an octave low (REQ-REN-13)."""
    if math.isnan(found_hz) or abs(found_hz / ROOT_HZ - 1) <= PITCH_SLACK:
        return []
    return [f"{name} plays its first chord's root at {found_hz:.1f} Hz, not at C3's {ROOT_HZ} Hz"]


def heard(data: np.ndarray, rate: int) -> str:
    """A render's level for the report: its peak and RMS, and when it's heard."""
    flat = mono(data)
    peak = float(np.abs(flat).max()) if flat.size else 0.0
    if peak <= audio.SILENCE:
        return "silent"
    loud = np.nonzero(np.abs(flat) > audio.SILENCE)[0]
    return (
        f"peak {audio.db(peak):.1f} dBFS, RMS {audio.db(audio.rms(flat)):.1f} dBFS, "
        f"heard from {loud[0] / rate:.3f} to {loud[-1] / rate:.3f} s"
    )


def difference(a: np.ndarray, b: np.ndarray) -> float:
    """The largest difference between two renders, against their peak."""
    if a.shape != b.shape:
        return math.inf
    peak = max(float(np.abs(a).max()), float(np.abs(b).max()), 1e-12)
    return float(np.abs(a - b).max()) / peak


def where_apart(a: np.ndarray, b: np.ndarray, rate: int) -> str:
    """Where two renders part, for the record: from when their difference
    passes SAME_LIMIT of their peak, and where it is largest ("" if never)."""
    if a.shape != b.shape or not a.size:
        return ""
    peak = max(float(np.abs(a).max()), float(np.abs(b).max()), 1e-12)
    gap = np.abs(a - b).reshape(len(a), -1).max(axis=1) / peak
    over = np.nonzero(gap > SAME_LIMIT)[0]
    if not over.size:
        return ""
    return f" (apart from {over[0] / rate:.3f} s, most at {int(gap.argmax()) / rate:.3f} s)"


def shows_of(plugin: dict[str, Any]) -> dict[str, str]:
    """What each parameter shows, without the space Renoise 3.5.4 ends every
    plug-in value with ("Sine "; renoise-check, 2026-11-29)."""
    return {p["name"]: str(p["shows"]).strip() for p in plugin["parameters"]}


def held_in(plugin: dict[str, Any], storage: str) -> str:
    """A parameter's value as the plug-in's own state holds it, by its storage name."""
    try:
        return surge.value(surge.find(chunk_of(plugin["preset"])).patch, storage) or "missing"
    except surge.SurgeError as exc:
        return f"unreadable ({exc})"


def report_states(made: dict[str, dict[str, Any]], osc: str) -> None:
    """What each of Q's Surge XTs shows for its first oscillator, and what its
    own state holds: Renoise's display and the plug-in's state can disagree."""
    for track, plugin in made.items():
        print(
            f"  {track}: {osc} shows {shows_of(plugin).get(osc)!r}; its state holds "
            f"a_osc1_type={held_in(plugin, 'a_osc1_type')}, and effects {effects_in(plugin)}"
        )


def effects_in(plugin: dict[str, Any]) -> str:
    """The effect slots the plug-in's own state turns on, by storage name."""
    try:
        held = surge.values(surge.find(chunk_of(plugin["preset"])).patch)
    except surge.SurgeError as exc:
        return f"unreadable ({exc})"
    on = {k: v for k, v in held.items() if re.fullmatch(r"\w*fx\w*_type", k) and v != "0"}
    return ", ".join(f"{k}={v}" for k, v in on.items()) or "none on"


def report_plugins(plugins: dict[str, dict[str, Any]]) -> None:
    """How Renoise lists each plug-in, and how it frames its state."""
    for track, plugin in plugins.items():
        listed = plugin.get("listed") or {}
        print(
            f"  {track}: {plugin['path']}, named {plugin['name']!r}, listed as "
            f"{listed.get('name')!r} ({listed.get('short_name')!r}); "
            f"{len(plugin['parameters'])} parameters, {plugin['presets']} presets; "
            f"its instrument is named {plugin['instrument']!r}"
        )
        chunk = chunk_of(plugin["preset"])
        around = plugin["preset"].replace(chunk, f"[{len(chunk)} characters of base64]")
        print("    its preset data: " + " ".join(around.split()))
        for line in surge.framing(chunk):
            print(f"    {line}")


def patches_wrong(
    found: dict[str, dict[str, Any]], made: dict[str, dict[str, Any]], osc: str
) -> list[str]:
    """What's wrong with Q's plug-ins: each instrument keeps its voice's name,
    each patched one must show the sine and the new name, and the one given
    its own state back must show what P did."""
    wrong = [
        f"{track}: its instrument is named {plugin['instrument']!r}, not after its voice"
        for track, plugin in {**found, **made}.items()
        if plugin["instrument"] != track
    ]
    wrong += sines_wrong(made, osc)
    for track in ("patch", "vstpatch"):
        if track not in made:
            continue
        try:
            kept = surge.name(surge.find(chunk_of(made[track]["preset"])).patch)
        except surge.SurgeError as exc:
            kept = f"unreadable ({exc})"
        if kept != PATCH_NAME:
            wrong.append(f"{track}: its patch is named {kept!r}, not {PATCH_NAME!r}")
    before, after = shows_of(found["au"]), shows_of(made["same"])
    changed = [
        f"{n}: {before[n]!r} to {after.get(n)!r}" for n in before if after.get(n) != before[n]
    ]
    if changed:
        listed = "; ".join(changed[:DIFFERENCES_SHOWN])
        wrong.append(f"same: {len(changed)} parameters changed with its own state back ({listed})")
    return wrong


def sines_wrong(made: dict[str, dict[str, Any]], osc: str) -> list[str]:
    """Whether each Surge XT given the sine has it: the one whose knob was set
    shows it, and a patched one holds it in its state. Renoise 3.5.4 doesn't
    redraw a VST3's knobs after it takes a new state (renoise-check,
    2026-11-29), so a patched one's display is only reported."""
    wrong = []
    for track in ("set", "patch", "vstpatch"):
        if track not in made:
            continue
        shown, held = shows_of(made[track]).get(osc), held_in(made[track], "a_osc1_type")
        if track == "set" and shown != "Sine":
            wrong.append(f"set: {osc} shows {shown!r}, not Sine")
        elif held != str(SINE):
            wrong.append(f"{track}: its state holds a_osc1_type={held}, not {SINE} (the sine)")
        elif shown != "Sine":
            print(f"  {track}: Renoise still shows {osc} as {shown!r}; its state holds the sine")
    return wrong


def sounds_wrong(folder: Path, made: dict[str, dict[str, Any]]) -> list[str]:
    """What Q's renders say: each starts on its line (after the lead-in), each
    sine is a sine at the pitch its notes say, and the patch renders the same
    twice. P's VST3 is compared with itself too, for the record."""
    for path in sorted(folder.glob("[PQ] *.wav")):
        data, rate = read_plugged(path)
        print(
            f"{path.stem}: {heard(data, rate)}; each quarter second: {quarters(mono(data), rate)}"
        )
    saw, rate = read_plugged(folder / "P au.wav")
    gap, start = harmonic_db(saw, rate)
    print(f"P au, as it comes: from {start:.2f} s, its root's second harmonic is {gap:.1f} dB down")
    wrong = ["P au is silent"] if math.isnan(gap) else late_start("P au", start)
    for track in ("set", "patch", "vstpatch"):
        if track not in made:
            continue
        sound, _ = read_plugged(folder / f"Q {track}.wav")
        found, start = harmonic_db(sound, rate)
        root = root_hz(sound, rate)
        print(
            f"Q {track}: from {start:.2f} s, its root's second harmonic is {found:.1f} dB down;"
            f" its lowest note is at {root:.1f} Hz"
        )
        wrong += late_start(f"Q {track}", start)
        if math.isnan(found):
            wrong.append(f"Q {track} is silent")
        elif not math.isnan(gap) and found < gap + SAW_GAP_DB:
            wrong.append(f"Q {track} doesn't sound like a sine ({found:.1f} dB, a saw {gap:.1f})")
        wrong += pitch_wrong(f"Q {track}", root)
    return wrong + twice_wrong(folder)


def twice_wrong(folder: Path) -> list[str]:
    """Whether the patch rendered twice renders the same; P's VST3 too, for the record."""
    wrong = []
    for first, second in (("P vst3", "P vst3 again"), ("Q patch", "Q patch again")):
        if not (folder / f"{second}.wav").exists():
            continue
        (one, rate), (other, _) = (read_plugged(folder / f"{n}.wav") for n in (first, second))
        apart, where = difference(one, other), where_apart(one, other, rate)
        print(f"{first}, twice: the largest difference is {apart:.2g} of its peak{where}")
        if first.startswith("Q") and apart > SAME_LIMIT:
            wrong.append(f"{first} doesn't render the same twice ({apart:.2g} of its peak apart)")
    return wrong


class Check:
    def __init__(self, cfg: Config, runner: Runner, home: Path, clock: bridge.Clock) -> None:
        self.cfg, self.runner, self.home, self.clock = cfg, runner, home, clock
        self.session = bridge.Session()
        self.asked_to_quit = False

    def job(self, name: str, songs: Sequence[luadata.Data]) -> dict[str, Any]:
        return bridge.run_job(
            self.cfg,
            self.runner,
            self.home,
            name,
            {"songs": list(songs)},
            timeout_s=JOB_TIMEOUT_S,
            clock=self.clock,
            session=self.session,
        )

    def open(self, path: Path) -> None:
        bridge.open_song(self.runner, path)
        self.clock.sleep(LOAD_S)

    def run(self, folder: Path) -> None:
        sample = blip(folder / "blip.wav")
        self.job("renoise-check-1", [song(folder, sample, "A"), song(folder, sample, "B")])
        print("job 1: built, rendered and saved A and B")
        self.open(folder / "A.xrns")
        print('opened A, as "Open in Renoise" does')
        self.job("renoise-check-2", [song(folder, sample, "C")])
        if [kept.song.name for kept in self.session.kept] != ["A.xrns"]:
            raise CheckFailed("job 2 didn't keep a copy of A, the song opened by hand")
        copy = self.session.kept[0].copy
        if not copy.is_file():
            raise CheckFailed(f"job 2 said it kept A as {copy}, but that file isn't there")
        print(f"job 2: kept A as {copy.name}, then built, rendered and saved C")
        self.mixer(folder, sample)
        self.plugins(folder)
        self.demo(folder, sample)
        self.open(folder / "B.xrns")
        print("opened B")
        self.quit()

    def mixer(self, folder: Path, sample: Path) -> None:
        planned = mixed_song(folder, sample)
        try:
            outcome = self.job("renoise-check-3", [planned])
        except bridge.BridgeError as failed:
            print("job 3 failed. What Renoise has:")
            report_devices(failed.outcome)
            report_settings(failed.outcome)
            raise
        print("job 3: built, rendered and saved M, a song with a mix and sampled synths")
        print("what each kind of device has (lowest | default | highest):")
        report_devices(outcome)
        report_settings(outcome)
        refused = sum(song.get("refused_ends", 0) for song in outcome.get("shown", []))
        if refused:
            print(
                f"Renoise refused points after the start of a pattern's last line in {refused} "
                "automations: they were kept to that line"
            )
        wrong, kept = devices_wrong(planned, outcome)
        for line in kept:
            print(f"  {line} (optional: it keeps its own)")
        wrong += released_wrong(planned, outcome)
        if wrong:
            raise CheckFailed("M's devices don't show what was planned:\n  " + "\n  ".join(wrong))
        print("every planned parameter shows what was asked")
        listen(folder)

    def plugins(self, folder: Path) -> None:
        vst3 = has_vst3(self.home)
        outcome = self.job("renoise-check-4", [found_song(folder, vst3)])
        formats = "as an Audio Unit and as a VST3" if vst3 else "as an Audio Unit (no VST3 here)"
        print(f"job 4: built, rendered and saved P, {SURGE} {formats}, as it comes")
        found = {p["track"]: p for s in outcome.get("shown", []) for p in s["plugins"]}
        report_plugins(found)
        late = [line for path in sorted(folder.glob("P *.wav")) for line in on_its_line(path)]
        if late:
            raise CheckFailed(
                f"{SURGE} lost the notes its renders start with, after a {lead_in_s():g} s "
                "lead-in:\n  " + "\n  ".join(late)
            )
        print(f"P's first chords start on their line, after a {lead_in_s():g} s lead-in")
        print(f"what {SURGE}'s parameters show (lowest | default | highest):")
        report_devices(outcome)
        path = found["au"]["path"]
        described: list[dict[str, Any]] = (outcome.get("devices") or {}).get(path, [])
        planned, osc, problems = patched_song(folder, found, described)
        steady = ", ".join(setting.name for setting in steadying(described)) or "nothing"
        print(f"job 5: patches compared by {osc}, and steadied by {steady}")
        outcome = self.job("renoise-check-5", [planned])
        made = {p["track"]: p for s in outcome.get("shown", []) for p in s["plugins"]}
        print(f"job 5: built, rendered and saved Q, {SURGE} given patches")
        if "patch" in made:
            print("  the Audio Unit's patch, as Renoise keeps it once loaded:")
            for line in surge.framing(chunk_of(made["patch"]["preset"])):
                print(f"    {line}")
        report_states(made, osc)
        wrong = problems + patches_wrong(found, made, osc) + sounds_wrong(folder, made)
        if wrong:
            raise CheckFailed(
                f"{SURGE} didn't play its patches as planned:\n  " + "\n  ".join(wrong)
            )
        print(f"{SURGE} took its patches and plays them at their notes' pitch, the same way twice")
        self.recipe(folder, found, described)

    def recipe(
        self, folder: Path, found: dict[str, dict[str, Any]], described: Sequence[dict[str, Any]]
    ) -> None:
        planned, osc, detune = recipe_song(folder, found, described)
        settings = planned["tracks"][0]["plugin"]["settings"]
        turned = " then ".join(f"{s['name']} to {s['shows']!r}" for s in settings[:2])
        steady = ", ".join(f"{s['name']} to {s['shows']!r}" for s in settings[2:])
        print(f"job 6: a score voice from {saw_patch()}, its recipe turning {turned}")
        print(f"  and steadying it: {steady}")
        outcome = self.job("renoise-check-6", [planned])
        made = {p["track"]: p for s in outcome.get("shown", []) for p in s["plugins"]}
        print("job 6: built, rendered and saved R; its knobs showed the recipe's after both")
        wrong = recipe_wrong(folder, made, osc, detune)
        if wrong:
            raise CheckFailed(f"{SURGE} didn't play the recipe:\n  " + "\n  ".join(wrong))
        print(
            f"{SURGE} played the recipe at its notes' pitch: the type first, the knob after it kept"
        )

    def demo(self, folder: Path, sample: Path) -> None:
        made = demo.make(folder / "demo")
        opened = folder / "demo.xrns"
        shutil.copyfile(min(made.lib.renders.rglob("*.xrns")), opened)
        self.open(opened)
        if not bridge.running(self.runner):
            raise CheckFailed("Renoise went away when it opened the demo's song: it crashed")
        self.job("renoise-check-7", [song(folder, sample, "D")])
        kept = [kept.copy for kept in self.session.kept if kept.song.name == opened.name]
        if not kept or in_song(kept[0]) != in_song(opened):
            raise CheckFailed("Renoise didn't read the demo's song as mph wrote it")
        print("job 7: opened the demo's song, and its copy has the same notes and sounds")

    def quit(self) -> None:
        self.asked_to_quit = True
        asked = self.runner.run(QUIT)
        if not asked.ok:
            raise CheckFailed(
                f"couldn't ask Renoise to quit ({(asked.stderr or asked.stdout).strip()}). "
                "Quit it by hand: if it asks to save, the check failed"
            )
        deadline = self.clock.now() + QUIT_S
        while bridge.running(self.runner):
            if self.clock.now() > deadline:
                raise CheckFailed(
                    "Renoise is still open after being asked to quit, so it's asking "
                    "whether to save. Answer it, then say what it asked"
                )
            self.clock.sleep(1.0)
        print("asked Renoise to quit: it quit without asking to save")

    def close(self) -> None:
        """After a failure, even a bug in the check, asks the Renoise the check
        started to quit, so the next check or render finds it closed. Renoise
        was closed when the check began, so this is never someone's own session."""
        if self.asked_to_quit or not bridge.running(self.runner):
            return
        try:
            self.quit()
        except CheckFailed as exc:
            print(f"also: {exc}")


def check(cfg: Config, runner: Runner, home: Path, clock: bridge.Clock) -> int:
    if bridge.running(runner):
        print("Renoise is open. Save your work and quit it, then run the check again.")
        return 2
    scratch = bridge.scratch_dir(cfg)
    scratch.mkdir(parents=True, exist_ok=True)
    run = Check(cfg, runner, home, clock)
    with (
        tool_put_back(home),
        tempfile.TemporaryDirectory(prefix="renoise-check-", dir=scratch) as folder,
    ):
        try:
            bridge.install(cfg, home)
            run.run(Path(folder))
        except (bridge.BridgeError, CheckFailed) as exc:
            print(f"FAIL: {exc}")
            return 1
        finally:  # whatever went wrong, even a bug in the check, Renoise is asked to quit
            run.close()
            for kept in run.session.kept:
                kept.copy.unlink(missing_ok=True)
    print("PASS: Renoise never asked to save")
    return 0


def main() -> int:
    return check(config.load(), proc.SubprocessRunner(), Path.home(), bridge.Clock())


if __name__ == "__main__":
    sys.exit(main())
