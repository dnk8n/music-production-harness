"""A stand-in for Renoise and the bridge tool, so render tests never run Renoise.

It acts as the clock ``bridge.wait`` sleeps on: the first time mph waits, it
reads the job mph wrote (through LuaJIT or Lua 5.1, so the job is checked to
be valid Lua), plays each song the way Renoise would, and writes the result file.
Playing a song means: every note starts at its line plus delay, at its
volume times the sample's gain; a later note or a note-off in the same track
cuts it; slices play from their marker to the next one, on the copy of the
instrument a chopped break's note names (REQ-REN-16); a clip voice's note
plays that clip's sample (REQ-TRK-02); the pitch change resamples the sound.
A sampled synth (REQ-REN-09) plays the zone its note falls in, from the
instrument the note names (accented, or for its syllable), transposed from
the zone's own note; a glide plays on the note before it; a cut or note-off fades over the
synth's release. Any other sample fades OFF_DB_MS a millisecond after a note-off, as
Renoise's do (measured 2027-01-02), so what follows a slice in its sample is heard if its
end isn't marked; a new note stops it dead. A plug-in instrument (REQ-REN-13) is a fake Surge XT,
whatever its patch: each note a decaying sine at its pitch, faded over
PLUGIN_RELEASE_S after its note-off. A patch whose first oscillator isn't
retriggered starts each note at a random point in its cycle, a new one in
every render, as Surge XT does: it seeds its chance from the clock
(REQ-REN-15). A plug-in loses the notes that start in a render's first
WAKE_S, as Surge XT in Renoise did on Dean's Mac (2026-12-05); a song with a
plug-in plays its lead-in first (REQ-REN-13), an empty stretch every render
starts with. A render applies each track's Choke and Duck automation
(REQ-REN-13, REQ-REN-11) where the plan's modes leave them on, as the tool
switches devices by role; the fake has no other mixer, so a mix's master is
its tracks' sum, without the tracks a render mutes, unless a test asks for its
Bus Compressor and Maximizer too (``masters``).
Its result lists one device kind's parameters, and each mixed song (with no
devices shown), as the real tool's does, and each plug-in's preset data: the
patch it was given, or its own state framed as an Audio Unit's (REQ-REN-15).
"""

from __future__ import annotations

import base64
import itertools
import json
import plistlib
import zipfile
from collections.abc import Callable
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

import numpy as np
import soundfile
import soxr

from mph.bench import audio, mix
from mph.renoise import bridge, mixplan, surge
from tests.renoise import lua

FULL = 0x80
FLOAT_BITS = 32
GAINER = "Audio/Effects/Native/Gainer"
PLUGIN_LEVEL = 0.25  # the fake Surge XT's peak at full velocity and unit volume
PLUGIN_DECAY = 3.0  # per second
PLUGIN_RELEASE_S = 0.3
OFF_DB_MS, OFF_S = 6.0, 0.012  # how a sample fades after a note-off, until it is 72 dB down
WAKE_S = 0.4  # a plug-in loses the notes that start this soon in a render (REQ-REN-13)
# The fake Surge XT's own state, as Renoise frames an Audio Unit's: a property
# list holding the patch under JUCE's key.
OWN_PATCH = '<patch revision="21"><meta name="Init Saw" /><parameters /></patch>'
OWN_STATE = base64.b64encode(
    plistlib.dumps({"jucePluginState": surge.Patch(OWN_PATCH).state(), "name": "Untitled"})
).decode()
CHANCE = itertools.count(1)  # each render's own chance, as Surge XT seeds its own from the clock


def _played(path: str, track: dict[str, Any], rate: int) -> tuple[np.ndarray, float]:
    """A sample as the song plays it: stereo, at the render rate, at its gain.
    A float sample is clipped at full scale as it loads, as Renoise 3.5.4
    clips one (REQ-REN-09, measured 2026-11-22)."""
    data, native = soundfile.read(path, dtype="float32", always_2d=True)
    data = np.clip(data, -1.0, 1.0)
    if data.shape[1] == 1:
        data = np.repeat(data, 2, axis=1)
    pitch = 2 ** ((track["transpose"] + track["fine_tune"] / 128) / 12)
    factor = rate / native / pitch
    played = soxr.resample(data, native, round(native * factor)) if factor != 1 else data
    return played.astype(np.float32) * float(track["volume"]), factor


def _sound(track: dict[str, Any], rate: int) -> tuple[np.ndarray, list[tuple[int, int]]]:
    played, factor = _played(track["sample"], track, rate)
    markers = [round(m * factor) for m in track["slices"]]
    bounds = list(zip(markers, [*markers[1:], len(played)][: len(markers)], strict=True))
    return played, bounds


def _synth(track: dict[str, Any], rate: int) -> Callable[[dict[str, Any]], np.ndarray]:
    """What a sampled synth's note plays: its zone's sample, transposed."""
    cache: dict[tuple[str, int], np.ndarray] = {}

    def piece(note: dict[str, Any]) -> np.ndarray:
        zones = track["more"][note["sound"] - 1]["zones"] if "sound" in note else track["zones"]
        zone = next(z for z in zones if z["low"] <= note["note"] <= z["high"])
        shift = note["note"] - zone["note"]
        if (zone["file"], shift) not in cache:
            shifted = {**track, "transpose": shift, "fine_tune": 0}
            cache[zone["file"], shift] = _played(zone["file"], shifted, rate)[0]
        return cache[zone["file"], shift]

    return piece


def by_chance(track: dict[str, Any]) -> bool:
    """Whether a track's fake Surge XT plays by chance: its patch's first
    oscillator isn't retriggered."""
    chunk = track.get("plugin", {}).get("chunk")
    return bool(chunk) and surge.value(surge.find(chunk).patch, "a_osc1_retrigger") == "0"


def _plugin(
    track: dict[str, Any], rate: int, chance: np.random.Generator | None = None
) -> Callable[[dict[str, Any]], np.ndarray]:
    """What the fake Surge XT plays for a note: a decaying sine at its pitch
    (its value as its MIDI note number, as Renoise sends it, and C-4 where it
    has none, as the tool writes it), at the instrument's volume, from a random
    point in its cycle when it plays by ``chance``."""
    seconds = np.arange(rate * 2) / rate

    def piece(note: dict[str, Any]) -> np.ndarray:
        hz = 440 * 2 ** ((note.get("note", 48) - 69) / 12)
        phase = chance.uniform(0, 2 * np.pi) if chance is not None else 0.0
        decay = PLUGIN_LEVEL * np.exp(-PLUGIN_DECAY * seconds)
        tone = decay * np.sin(2 * np.pi * hz * seconds + phase)
        return np.repeat(tone[:, None], 2, axis=1).astype(np.float32) * float(track["volume"])

    return piece


def _player(
    track: dict[str, Any], rate: int, chance: np.random.Generator | None = None
) -> Callable[[dict[str, Any]], np.ndarray]:
    """What each note of a track plays: its plug-in, its clip, its slice, its
    synth's zone, or the whole sound."""
    if "plugin" in track:
        return _plugin(track, rate, chance)
    if "zones" in track:
        return _synth(track, rate)
    if "clips" in track:
        clips = [_played(clip["file"], track, rate)[0] for clip in track["clips"]]
        return lambda note: clips[note["clip"] - 1]
    sounds: list[tuple[np.ndarray, list[tuple[int, int]]]] = [_sound(track, rate)]
    sounds += [_sound(copy, rate) for copy in track.get("more", ())]

    def piece(note: dict[str, Any]) -> np.ndarray:
        sound, bounds = sounds[int(note.get("sound", 0))]
        if "slice" in note:
            first, last = bounds[note["slice"] - 1]
            return sound[first:last]
        return sound

    return piece


def _lead_in(song: dict[str, Any]) -> int:
    """How many frames of a render the song's lead-in takes (REQ-REN-13)."""
    line_s = 60.0 / float(song["bpm"]) / float(song["lpb"])
    lines = float(song.get("lead", {}).get("lines", 0))
    return round(lines * line_s * float(song["rate"]))


def _track(
    song: dict[str, Any],
    track: dict[str, Any],
    frames: int,
    chance: np.random.Generator | None = None,
) -> np.ndarray:
    rate = song["rate"]
    line_s = 60.0 / song["bpm"] / song["lpb"]
    play = _player(track, rate, chance)
    release_s = PLUGIN_RELEASE_S if "plugin" in track else track.get("release", 0.0)
    release = round(float(release_s) * rate)
    fade = 10 ** (-OFF_DB_MS * np.arange(round(OFF_S * rate)) / rate * 1000 / 20)
    out = np.zeros((frames, 2), np.float32)
    notes = [n for n in track["notes"] if "glide" not in n]  # a glide bends the note before it
    lead = _lead_in(song)
    starts = [lead + round((n["line"] + n["delay"] / 256) * line_s * rate) for n in notes]
    for n, note in enumerate(notes):
        if note.get("off"):
            continue
        if "plugin" in track and starts[n] < round(WAKE_S * rate):
            continue  # lost: the plug-in wasn't awake yet
        start = starts[n]
        end = min(starts[n + 1] if n + 1 < len(starts) else frames, frames)
        sound = play(note) * (note["volume"] / FULL)
        held = max(0, end - start)
        cut_off = n + 1 < len(notes) and notes[n + 1].get("off")
        down = fade if cut_off and not release else np.linspace(1, 0, release, endpoint=False)
        tail = sound[held : held + len(down)]
        tail = tail * down[: len(tail), None]
        piece = np.concatenate([sound[:held], tail])[: frames - start]
        out[start : start + len(piece)] += piece
    return out


def _automated(song: dict[str, Any], index: int, frames: int) -> dict[str, np.ndarray]:
    """The gain each of a track's automated Gainers (its Choke, its Duck) is
    automated to, sample by sample, by role. Silence is the Gainer's lowest
    value, as the tool sets it."""
    mixer = song.get("mix")
    if mixer is None:
        return {}
    planned = mixer["tracks"][index]
    line_s = 60.0 / song["bpm"] / song["lpb"]
    starts = np.cumsum([0] + [p["lines"] for p in song["patterns"]])
    lead_in_s = _lead_in(song) / song["rate"]
    seconds = np.arange(frames) / song["rate"]
    found = {}
    for lane in planned["automation"]:
        device = planned["devices"][lane["device"] - 1]
        if device["path"] != GAINER or device["role"] not in ("choke", "duck"):
            continue
        times, gains = [], []
        for part in lane["patterns"]:
            for time, db in part["points"]:
                times.append(lead_in_s + (starts[part["pattern"] - 1] + time - 1) * line_s)
                gains.append(0.0 if db <= mix.SILENT_DB else 10 ** (db / 20))
        found[device["role"]] = np.interp(seconds, times, gains).astype(np.float32)[:, None]
    return found


def _heard(
    track: np.ndarray, gains: dict[str, np.ndarray], song: dict[str, Any], mode: str | None
) -> np.ndarray:
    """A track through its automated Gainers that the render's mode leaves on."""
    on = song.get("modes", {}).get(mode or "mix", ())
    for role, gain in gains.items():
        if role in on:
            track = track * gain
    return track


def _steady(song: dict[str, Any]) -> tuple[int, list[np.ndarray | None], list[dict[str, Any]]]:
    """How long a render of the song is, its tracks that play the same every time, and
    each track's automated gains."""
    line_s = 60.0 / song["bpm"] / song["lpb"]
    frames = _lead_in(song) + round(song["lines"] * line_s * song["rate"])
    steady = [None if by_chance(t) else _track(song, t, frames) for t in song["tracks"]]
    return frames, steady, [_automated(song, n, frames) for n in range(len(steady))]


def _write(path: Path, data: np.ndarray, rate: int, bits: int) -> None:
    """A render's file: 32-bit float, or whole numbers of fewer bits."""
    if bits == FLOAT_BITS:
        audio.write_float(path, data, rate)
    else:
        soundfile.write(str(path), data, rate, subtype=f"PCM_{bits}")


def _mastered(master: np.ndarray, song: dict[str, Any], mode: str | None) -> np.ndarray:
    """The master through its Bus Compressor and Maximizer where the render's mode leaves
    them on: the first turns the whole of it down by what is over its threshold, at its
    ratio, and the second turns it up, cuts it off at full scale and turns all of it down
    to its ceiling, as the real one does (REQ-MST-01)."""
    on = song["modes"][mode or "mix"]
    for device in song["mix"]["master"]["devices"]:
        value = {p["names"][0]: p["value"] for p in device["params"]}
        if device["role"] not in on:
            continue
        if device["path"] == mixplan.COMPRESSOR:
            over = 20 * np.log10(np.sqrt((master**2).mean())) - value["Threshold"]
            master = master * 10 ** (-max(over, 0.0) * (1 - 1 / value["Ratio"]) / 20)
        elif device["path"] == mixplan.MAXIMIZER:
            master = np.clip(master * 10 ** (value["Boost"] / 20), -1.0, 1.0)
            master = master * 10 ** (value["Ceiling"] / 20)
    return master


def _saved(song: dict[str, Any]) -> None:
    """The song's file, as Renoise writes one: a zip of its text, which says where on this
    computer each sample was loaded from, and of the samples."""
    files = [
        file
        for track in song["tracks"]
        for file in (
            track.get("sample"),
            *(clip["file"] for clip in track.get("clips", ())),
            *(zone["file"] for t in (track, *track.get("more", ())) for zone in t.get("zones", ())),
        )
        if file
    ]
    said = "".join(f"<FileName>//File:{escape(file)}</FileName>" for file in files)
    with zipfile.ZipFile(song["save"], "w") as saved:
        saved.writestr("Song.xml", f"<RenoiseSong>{said}</RenoiseSong>")
        for n, file in enumerate(files):
            saved.writestr(f"SampleData/Instrument{n:02} ({Path(file).stem})/Sample00.flac", "fLaC")


def perform(job: dict[str, Any], *, masters: bool = False) -> list[str]:
    files = []
    for built in job["songs"]:
        _saved(built)
        played = {built["rate"]: _steady(built)}
        for wanted in built["renders"]:
            song = {**built, "rate": wanted.get("rate", built["rate"])}  # its own, if it names one
            if song["rate"] not in played:
                played[song["rate"]] = _steady(song)
            frames, steady, automated = played[song["rate"]]
            chance = np.random.default_rng(next(CHANCE))
            tracks = [
                _heard(
                    _track(song, t, frames, chance) if s is None else s,
                    gains,
                    song,
                    wanted.get("mode"),
                )
                for s, t, gains in zip(steady, song["tracks"], automated, strict=True)
            ]
            solo, muted = wanted.get("solo"), set(wanted.get("mute", ()))
            heard = [
                t for n, t in enumerate(tracks, start=1) if n not in muted and solo in (None, n)
            ]
            master = np.sum(heard, axis=0) if heard else np.zeros((frames, 2), np.float32)
            if masters:
                master = _mastered(master, song, wanted.get("mode"))
            _write(Path(wanted["file"]), master, song["rate"], wanted.get("bits", FLOAT_BITS))
            files.append(wanted["file"])
    return files


DESCRIBED = {GAINER: [{"name": "Gain", "shows": ["-INF dB", "0.000 dB"]}]}


def _preset(plugin: dict[str, Any]) -> str:
    """A plug-in's preset data: the patch it was given, else its own state."""
    chunk = plugin.get("chunk") or OWN_STATE
    return f"<ParameterChunk><![CDATA[{chunk}]]></ParameterChunk>"


def _shown(job: dict[str, Any]) -> list[dict[str, Any]]:
    """What the tool reports of each song with a mixer or a plug-in."""
    return [
        {
            "song": Path(song["save"]).stem,
            "tracks": [],
            "envelopes": [],
            "plugins": [
                {"track": t["name"], "preset": _preset(t["plugin"])}
                for t in song["tracks"]
                if "plugin" in t
            ],
        }
        for song in job["songs"]
        if "mix" in song or any("plugin" in t for t in song["tracks"])
    ]


class FakeRenoise:
    """The clock mph waits on, doing the tool's work when first asked to sleep."""

    def __init__(self, jobs: Path, *, broken: bool = False, masters: bool = False) -> None:
        self.jobs = jobs
        self.broken = broken
        self.masters = masters
        self.performed: list[dict[str, Any]] = []
        self.waited = 0.0

    def now(self) -> float:
        return self.waited

    def sleep(self, seconds: float) -> None:
        self.waited += seconds
        for job_file in sorted(self.jobs.glob("*.job.lua")):
            job = lua.run("data", str(job_file))
            job_file.unlink()
            result: dict[str, Any] = {"ok": False, "error": "could not load the kick"}
            if not self.broken:
                files = perform(job, masters=self.masters)
                result = {"ok": True, "renoise": "3.5.4 (fake)", "files": files}
                if any("mix" in song for song in job["songs"]):
                    result["devices"] = DESCRIBED
                if shown := _shown(job):
                    result["shown"] = shown
                self.performed.append(job)
            (self.jobs / job_file.name.replace(".job.lua", ".result.json")).write_text(
                json.dumps(result), "utf-8"
            )

    def clock(self) -> bridge.Clock:
        return bridge.Clock(now=self.now, sleep=self.sleep)
