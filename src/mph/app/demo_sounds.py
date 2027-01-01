"""The demo library's sounds beyond its kit (spec/components/companion-app.md,
REQ-APP-25): what Sounds, a sound's page and Made by mph show (REQ-UX-11 to
REQ-UX-14).

Loops labelled by their names, by what the file says about itself (REQ-CAT-12) and
by analysis; a sound fetched from a made-up page, with its licence and its maker; a
song, the four stems mph made of it and trims of a stem and of a loop, one kept in a
stash, and a stem whose cache was emptied; a trim of the kit's open hat, which the
demo's track plays; and a sample that isn't where the catalogue last saw it.
Everything is made up, the audio included, and written only into the demo's own
folders. Analysis is written as `mph catalogue analyse` writes it, without loading
what it analyses with, which takes seconds to start.
"""

from __future__ import annotations

import hashlib
import json
import math
import random
import shutil
import sqlite3
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from mph.catalogue import embedded, provenance
from mph.catalogue.chunks import Acid, Chunks, Loop, Sampler

Wav = Callable[[Path, Sequence[float], float | None], bytes]  # writes a file, gives its bytes
Hit = Callable[[str], Sequence[float]]  # one hit of a demo drum, by its voice

BPM = 124.0
BAR = 4 * 60 / BPM  # seconds
BEAT = BAR / 4
ANALYSED = "2026-12-17T15:{:02d}:00Z"  # a minute apart, before mph made anything of them
MADE = "2026-12-17T16:{:02d}:00Z"  # what mph made, a minute apart
FETCHED = "2026-12-17T14:30:00Z"
KEPT = "2026-12-17T16:30:00Z"
DOWNLOADS = "freesound"  # the demo's download store, as `mph catalogue fetch` names it
PICKS = "demo-picks"  # the stash that keeps the stem's first beat
MODEL = provenance.DEFAULT_MODEL
PARTS = ("drums", "bass", "other", "vocals")
EMPTIED = "vocals"  # the stem whose cache was emptied, and no stash keeps
GROOVE = "Demo Loops/Drums/demo groove 124.wav"
BASS = "Demo Loops/Bass/demo bass 124 Am.wav"
SONG = "Demo Songs/The Made-Ups - Demo song.wav"
RAIN = "4321/rain on a tin roof.wav"  # in the download store
SHAKER = "Demo Kit/demo shaker.wav"  # moved after the last scan
OPEN_HAT = "Demo Kit/demo hat open.wav"
CUT = 0.2  # seconds of it that the demo's track plays
GROOVE_GRID = {"kick": "X...", "clap": "....X...", "chh": "..x."}  # sixteenths, a bar
DROPS = 1709  # samples between drops of rain
BASS_LINE = (110.0, 110.0, 130.81, 110.0, 82.41, 110.0, 98.0, 82.41)  # A, C, E and G
# Analysis (REQ-CAT-04): what it measured of each kit sound, beside its length.
KIT = {
    "kick": {"lufs": -13.9, "centroid_hz": 160.0, "low_ratio": 0.91, "percussive_ratio": 0.83},
    "clap": {"lufs": -17.2, "centroid_hz": 2350.0, "low_ratio": 0.04, "percussive_ratio": 0.94},
    "chh": {"lufs": -24.6, "centroid_hz": 8900.0, "low_ratio": 0.01, "percussive_ratio": 0.97},
    "ohh": {"lufs": -19.8, "centroid_hz": 7600.0, "low_ratio": 0.01, "percussive_ratio": 0.9},
    "rim": {"lufs": -21.5, "centroid_hz": 1450.0, "low_ratio": 0.06, "percussive_ratio": 0.92},
}
PERCUSSIVE_SPLIT = 0.5  # as analysis splits percussive from tonal
BPM_TAG_MIN_CONFIDENCE = 0.6  # and when its tempo and key become labels
KEY_TAG_MIN_MARGIN = 0.05


@dataclass(frozen=True, slots=True)
class Sounds:
    """The demo's extra sounds, by their hashes, for the tests."""

    groove: str  # a drum loop, labelled by its name and analysis
    bass: str  # a bass loop, labelled by its name, inside the file and analysis
    rain: str  # fetched from a made-up page, with a licence and its maker
    song: str  # a made-up song with its tags, which the stems were made of
    stems: Mapping[str, str]  # part -> the stem mph made of the song
    beat: str  # the drums stem's first beat, kept in a stash
    half: str  # the groove's first half, in the cache
    cut: str  # the first part of the kit's open hat, which the demo's track plays
    shaker: str  # a sample that isn't where the catalogue last saw it


@dataclass(frozen=True, slots=True)
class _Writer:
    conn: sqlite3.Connection
    folder: Path  # the demo's sample folder, a source
    data_dir: Path
    source: str
    rate: int
    wav: Wav

    def asset(self, data: bytes, seconds: float, origin: str) -> str:
        digest = hashlib.blake2b(data, digest_size=32).hexdigest()
        self.conn.execute(
            "INSERT INTO asset (hash, bytes, container, codec, sample_rate, bit_depth, "
            "channels, duration_s, origin) VALUES (?, ?, 'wav', 'pcm_s16le', ?, 16, 1, ?, ?)",
            (digest, len(data), self.rate, seconds, origin),
        )
        return digest

    def sample(self, rel: str, samples: Sequence[float], store: Path | None = None) -> str:
        """A file found by a scan of the demo's source or, given its ``store``, fetched."""
        data = self.wav((store or self.folder) / rel, samples, 0.5)
        origin = "download" if store else "source"
        digest = self.asset(data, len(samples) / self.rate, origin)
        self.conn.execute(
            "INSERT INTO source_file (source_id, rel_path, size, mtime_ns, asset_hash, scan_id) "
            "VALUES (?, ?, ?, 0, ?, ?)",
            (DOWNLOADS if store else self.source, rel, len(data), digest, 0 if store else 1),
        )
        return digest

    def tag(self, digest: str, *labels: tuple[str, str, str, float]) -> None:
        self.conn.executemany(
            "INSERT OR IGNORE INTO tag (asset_hash, name, value, origin, confidence) "
            "VALUES (?, ?, ?, ?, ?)",
            [(digest, *label) for label in labels],
        )

    def analysed(self, digest: str, minute: int, **measured: Any) -> None:
        """An analysis, and the labels it gives, as `mph catalogue analyse` keeps them."""
        features: dict[str, Any] = {"bpm": None, "bpm_confidence": 0.0, "key": None}
        features |= {"key_confidence": 0.0, "peak_dbfs": -6.02, "beat_s": None, "drift_ms": None}
        features |= measured
        self.conn.execute(
            "INSERT INTO analysis (asset_hash, analyser, version, analysed_at, result_json, "
            "error) VALUES (?, 'core', 3, ?, ?, NULL)",
            (digest, ANALYSED.format(minute), json.dumps(features, sort_keys=True)),
        )
        tonal = features["percussive_ratio"] < PERCUSSIVE_SPLIT
        labels: list[tuple[str, str, str, float]] = [
            ("form", features["form"], "analysis", 0.7),
            ("character", "tonal" if tonal else "percussive", "analysis", 0.7),
        ]
        if features["bpm"] and features["bpm_confidence"] >= BPM_TAG_MIN_CONFIDENCE:
            labels.append(("bpm", f"{features['bpm']:g}", "analysis", features["bpm_confidence"]))
        if features["key"] and features["key_confidence"] >= KEY_TAG_MIN_MARGIN:
            sure = min(0.4 + features["key_confidence"] * 2, 0.9)
            labels.append(("key", features["key"], "analysis", sure))
        self.tag(digest, *labels)

    def made(
        self,
        made_by: provenance.Recipe,
        inputs: Sequence[str],
        samples: Sequence[float],
        minute: int,
        *,
        cached: bool = True,
    ) -> str:
        """A sound mph made, recorded as `mph catalogue derive` records one, and in the
        cache unless it was emptied since."""
        work = self.data_dir / "work" / "demo.wav"
        data = self.wav(work, samples, 0.5)
        digest = self.asset(data, len(samples) / self.rate, "derivative")
        if cached:
            kept = provenance.cache_path(self.data_dir, digest)
            kept.parent.mkdir(parents=True, exist_ok=True)
            work.replace(kept)
        else:
            work.unlink()
        self.conn.execute(
            "INSERT OR IGNORE INTO recipe (id, kind, version, params_json) VALUES (?, ?, ?, ?)",
            (made_by.id, made_by.kind.name, made_by.kind.version, json.dumps(made_by.params)),
        )
        self.conn.execute(
            "INSERT INTO derivation (output_hash, recipe_id, inputs_json, created_at) "
            "VALUES (?, ?, ?, ?)",
            (digest, made_by.id, json.dumps(list(inputs)), MADE.format(minute)),
        )
        return digest

    def stash(self, digest: str, name: str) -> None:
        """Keep a sound mph made, as `mph catalogue stash` keeps one."""
        kept = provenance.stash_path(self.data_dir, name, digest)
        kept.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(provenance.cache_path(self.data_dir, digest), kept)
        self.conn.execute(
            "INSERT INTO stash (name, asset_hash, created_at) VALUES (?, ?, ?)",
            (name, digest, KEPT),
        )


def add(
    conn: sqlite3.Connection,
    kit: Mapping[str, str],
    *,
    folder: Path,
    data_dir: Path,
    source: str,
    rate: int,
    wav: Wav,
    hit: Hit,
) -> Sounds:
    """Catalogue the demo's sounds beyond its kit, and analyse the kit (voice -> hash),
    whose sounds are in ``folder``, the source ``source``. ``wav`` writes audio at
    ``rate`` and ``hit`` plays a kit sound, so that the loops play the kit."""
    write = _Writer(conn, folder, data_dir, source, rate, wav)
    for minute, (voice, digest) in enumerate(kit.items()):
        (seconds,) = conn.execute(
            "SELECT duration_s FROM asset WHERE hash = ?", (digest,)
        ).fetchone()
        write.analysed(digest, minute, duration_s=round(seconds, 3), form="oneshot", **_kit(voice))
    loop = _pattern(hit, rate, GROOVE_GRID, 1)
    groove = _groove(write, loop)
    bass = _bass(write)
    song, stems, parts = _song(write, hit)
    first_beat = provenance.recipe("trim", {"start": 0, "end": round(BEAT, 3)})
    beat = write.made(first_beat, [stems["drums"]], parts["drums"][: int(BEAT * rate)], 5)
    write.stash(beat, PICKS)
    first_half = provenance.recipe("trim", {"start": 0, "end": round(BAR / 2, 3)})
    half = write.made(first_half, [groove], loop[: int(BAR / 2 * rate)], 6)
    first_part = provenance.recipe("trim", {"start": 0, "end": CUT})
    cut = write.made(first_part, [kit["ohh"]], hit("ohh")[: int(CUT * rate)], 7)
    return Sounds(groove, bass, _rain(write), song, stems, beat, half, cut, _moved(write))


def found(conn: sqlite3.Connection) -> Sounds:
    """The demo's extra sounds in its catalogue, or in a copy of it."""

    def file(rel: str) -> str:
        (digest,) = conn.execute(
            "SELECT asset_hash FROM source_file WHERE rel_path = ?", (rel,)
        ).fetchone()
        return str(digest)

    def made_of(digest: str) -> dict[str, str]:
        rows = conn.execute(
            "SELECT d.output_hash, r.params_json FROM derivation d "
            "JOIN recipe r ON r.id = d.recipe_id WHERE d.inputs_json = ?",
            (json.dumps([digest]),),
        )
        return {str(json.loads(params).get("part", "")): str(out) for out, params in rows}

    groove, song = file(GROOVE), file(SONG)
    stems = made_of(song)
    return Sounds(
        groove,
        file(BASS),
        file(RAIN),
        song,
        stems,
        made_of(stems["drums"])[""],
        made_of(groove)[""],
        made_of(file(OPEN_HAT))[""],
        file(SHAKER),
    )


def reopened(conn: sqlite3.Connection, data_dir: Path) -> None:
    """A copy of the demo finds its downloads in its own data folder."""
    conn.execute(
        "UPDATE source SET location = ? WHERE id = ?",
        (str(store(data_dir)), DOWNLOADS),
    )


def store(data_dir: Path) -> Path:
    """Where the demo's downloads are, as `mph catalogue fetch` keeps them."""
    return data_dir / "downloads" / DOWNLOADS


# --- the sounds -------------------------------------------------------------------------


def _kit(voice: str) -> dict[str, Any]:
    measured = KIT[voice]
    return {"rms_dbfs": round(measured["lufs"] - 3.1, 1), "onsets": 1, **measured}


def _pattern(hit: Hit, rate: int, grid: Mapping[str, str], bars: int) -> list[float]:
    """Drums at the demo's tempo. Each voice plays on a grid of sixteenths, written as
    ``X`` (loud), ``x`` (softer) or ``.`` (rest) and repeated to fill the bars."""
    length = int(bars * BAR * rate)
    out = [0.0] * length
    for voice, marks in grid.items():
        sound = hit(voice)
        for step in range(bars * 16):
            mark = marks[step % len(marks)]
            if mark == ".":
                continue
            start, level = int(step * BAR / 16 * rate), 1.0 if mark == "X" else 0.7
            for i, sample in enumerate(sound[: max(0, length - start)]):
                out[start + i] += level * sample
    return out


def _notes(rate: int, pitches: Sequence[float], bars: int, decay: float) -> list[float]:
    """Eighth notes at these pitches (Hz), over and over, each dying away."""
    eighth = int(BAR / 8 * rate)
    return [
        math.sin(2 * math.pi * pitches[n % len(pitches)] * i / rate) * math.exp(-i / rate * decay)
        for n in range(bars * 8)
        for i in range(eighth)
    ]


def _tone(rate: int, seconds: float, voice: Callable[[float], float]) -> list[float]:
    return [voice(i / rate) for i in range(int(seconds * rate))]


def _groove(write: _Writer, loop: Sequence[float]) -> str:
    digest = write.sample(GROOVE, loop)
    write.tag(digest, ("role", "drums", "filename", 0.6), ("bpm", "124", "filename", 0.6))
    write.analysed(
        digest,
        10,
        duration_s=round(BAR, 3),
        rms_dbfs=-19.4,
        lufs=-15.8,
        onsets=12,
        bpm=BPM,
        bpm_confidence=0.82,
        form="loop",
        centroid_hz=3100.0,
        low_ratio=0.38,
        percussive_ratio=0.86,
    )
    return digest


def _bass(write: _Writer) -> str:
    samples = _notes(write.rate, BASS_LINE, 1, 7.0)
    digest = write.sample(BASS, samples)
    write.tag(
        digest,
        ("role", "bass", "folder", 0.5),
        ("bpm", "124", "filename", 0.6),
        ("key", "A:minor", "filename", 0.6),
    )
    acid = Acid(one_shot=False, root_note=45, beats=4, meter=(4, 4), tempo=BPM)
    sampler = Sampler(unity_note=45, cents=0.0, loops=(Loop(0, len(samples), "forward"),))
    found = embedded.Found(
        tags={"title": "Demo bass in A minor", "comment": "Made up for Booth's demo"},
        chunks=Chunks(acid=acid, smpl=sampler),
        duration_s=len(samples) / write.rate,
    )
    embedded.store(write.conn, digest, found, ANALYSED.format(0))
    write.analysed(
        digest,
        11,
        duration_s=round(BAR, 3),
        rms_dbfs=-15.1,
        lufs=-12.7,
        onsets=8,
        bpm=BPM,
        bpm_confidence=0.77,
        key="A:minor",
        key_confidence=0.21,
        form="loop",
        centroid_hz=240.0,
        low_ratio=0.86,
        percussive_ratio=0.21,
    )
    return digest


def _parts(rate: int, hit: Hit) -> dict[str, list[float]]:
    """The song's parts, two bars of each, as Demucs would part them."""
    seconds = 2 * BAR
    return {
        "drums": _pattern(hit, rate, {**GROOVE_GRID, "ohh": "......x."}, 2),
        "bass": _notes(rate, BASS_LINE, 2, 6.0),
        "other": _tone(rate, seconds, lambda t: 0.3 * math.sin(2 * math.pi * 220.0 * t)),
        "vocals": _tone(
            rate,
            seconds,
            lambda t: 0.2 * math.sin(2 * math.pi * (330.0 + 4 * math.sin(30 * t)) * t),
        ),
    }


def _song(write: _Writer, hit: Hit) -> tuple[str, dict[str, str], dict[str, list[float]]]:
    parts = _parts(write.rate, hit)
    length = min(len(part) for part in parts.values())
    parts = {name: part[:length] for name, part in parts.items()}
    mix = [sum(sample) for sample in zip(*parts.values(), strict=True)]
    song = write.sample(SONG, mix)
    found = embedded.Found(
        tags={"title": "Demo song", "artist": "The Made-Ups", "album": "Demo album"},
        duration_s=length / write.rate,
    )
    embedded.store(write.conn, song, found, ANALYSED.format(1))
    write.analysed(
        song,
        12,
        duration_s=round(length / write.rate, 3),
        rms_dbfs=-14.0,
        lufs=-11.6,
        onsets=26,
        bpm=BPM,
        bpm_confidence=0.9,
        key="A:minor",
        key_confidence=0.15,
        form="phrase",
        centroid_hz=1850.0,
        low_ratio=0.52,
        percussive_ratio=0.58,
        beat_s=0.0,
        drift_ms=0.4,
    )
    stems = {}
    for minute, part in enumerate(PARTS):
        made_by = provenance.recipe("stems", {"model": MODEL, "part": part})
        stems[part] = write.made(made_by, [song], parts[part], minute, cached=part != EMPTIED)
    return song, stems, parts


def _rain(write: _Writer) -> str:
    """A field recording fetched from a made-up page, with its own licence (REQ-CAT-07)."""
    chance = random.Random(4321)  # noqa: S311 - made-up noise, the same every time
    samples, hiss = [], 0.0
    for i in range(int(1.5 * write.rate)):
        hiss = 0.85 * hiss + 0.15 * chance.uniform(-1.0, 1.0)
        since = i % DROPS  # a drop on the roof, every so often
        samples.append(hiss + 0.8 * math.exp(-since / 40) * chance.uniform(-1.0, 1.0))
    write.conn.execute(
        "INSERT INTO source (id, kind, location, licence) VALUES (?, 'remote', ?, 'varies')",
        (DOWNLOADS, str(store(write.data_dir))),
    )
    digest = write.sample(RAIN, samples, store(write.data_dir))
    write.conn.execute(
        "INSERT INTO download VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            DOWNLOADS,
            "4321",
            digest,
            RAIN,
            "https://example.org/sounds/4321/download",
            "https://example.org/sounds/4321",
            "Rain on a tin roof",
            "A Made-Up Recordist",
            "cc-by",
            "https://creativecommons.org/licenses/by/4.0/",
            FETCHED,
        ),
    )
    write.tag(digest, ("pack", DOWNLOADS, "folder", 1.0), ("role", "fx", "filename", 0.4))
    embedded.store(write.conn, digest, embedded.Found(duration_s=1.5), FETCHED)
    write.analysed(
        digest,
        13,
        duration_s=1.5,
        rms_dbfs=-22.3,
        lufs=-24.1,
        onsets=3,
        form="loop",
        centroid_hz=5200.0,
        low_ratio=0.03,
        percussive_ratio=0.62,
    )
    return digest


def _moved(write: _Writer) -> str:
    """A sample the catalogue knows, whose file was moved after the last scan."""
    shake = _tone(write.rate, 0.1, lambda t: math.sin(7000 * t) * math.exp(-t * 40))
    digest = write.sample(SHAKER, shake)
    (write.folder / SHAKER).unlink()
    write.tag(digest, ("role", "shaker", "folder", 1.0))
    return digest
