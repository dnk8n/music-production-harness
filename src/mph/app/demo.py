"""The demo library (spec/components/companion-app.md, REQ-APP-25): a made-up
library for `mph app --demo`, the tests and the pictures in the docs.

``make`` writes it into a folder it is given: two projects with scores, takes
with reports and audio, sounds in a catalogue (``demo_sounds`` adds what the
sound views show), ratings and ideas, and one benchmark only "another branch"
rendered. Everything is made up, the audio
included, and lives under that folder, so the demo never reads or writes the
real catalogue, data folder or sources. Its runner only pretends: a take's
stems are made up like the rest, and what a release needs is stood in for
(``demo_release``), but for the tools of a person who tries it. A take's song is
a small one that Renoise opens (``demo_song``).
"""

from __future__ import annotations

import array
import functools
import hashlib
import io
import json
import math
import random
import sqlite3
import wave
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import closing, contextmanager
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from functools import partial
from pathlib import Path
from typing import Any

from mph import config, doctor, jpeg, retention
from mph.app import demo_song, demo_sounds, health, views
from mph.app.demo_release import Tools
from mph.bench import feedback, projects, releases, render, score
from mph.bench.kit import OWN
from mph.catalogue import db
from mph.proc import Result, Runner
from mph.renoise import bridge

RATE = 22050  # the demo's audio: small, and plays everywhere
SOURCE = "demo"
LICENCE = OWN  # its sounds are made up here
COMMIT = "5eed0dd5eed0dd5eed0dd5eed0dd5eed0dd5eed"
WHEN = "2026-12-18T09:{:02d}:00Z"  # renders, a minute apart
AGAIN = 50  # the minute of a render again
DRUMS = "Demo drums"
TRACK = "Demo track"
ARTIST = "The Made-Ups"  # in the demo's config, for every track
MASTER = """
[master]
maximizer = { boost = 6, ceiling = -1 }
loudness = -9
"""
RELEASE = """
[release]
genre = "House"
"""
GRIDS = {  # what each voice plays in a bar (REQ-BEN-01)
    "kick": "X . . . X . . . X . . . X . . .",
    "clap": ". . . . x . . . . . . . x . . .",
    "chh": "x x x x x x x x x x x x x x x x",
    "ohh": ". . o . . . o . . . o . . . o .",
    "rim": ". . . x . . x . . x . . . . x .",
}
ROLES = {"kick": "kick", "clap": "clap", "chh": "hat", "ohh": "hat_open", "rim": "rim"}
VELOCITY = {"X": 1.0, "x": 0.8, "o": 0.8, "g": 0.45}
HIT = 0.5  # the peak of a sound in the demo kit, of full scale
CLAP = (300, 1800)  # a clap's hands: samples between them, and where its tail starts
MADE = ".made-up.json"  # beside a take's report: what it was made up from, to make it again
RENOISE = "V3.5.4"  # the version whose preferences the demo's home has


@dataclass(slots=True)
class DemoRunner:
    """A runner that runs nothing (mph.proc.Runner): Renoise "opens" a song, and ``tools``
    stand in for the rest."""

    tools: Tools | None = None
    calls: list[tuple[str, ...]] = field(default_factory=list)

    def run(
        self, argv: Sequence[str], *, interactive: bool = False, stdin: str | None = None
    ) -> Result:
        self.calls.append(tuple(argv))
        return self.tools.run(self, argv) if self.tools else Result(0)

    def capture(self, argv: Sequence[str]) -> Result:
        self.calls.append(tuple(argv))
        if self.tools and jpeg.QUALITY in argv:
            return self.tools.capture(argv)
        return Result(1, stderr="the demo decodes nothing: its audio is WAV")

    def follow(self, argv: Sequence[str], said: Callable[[str], None]) -> Result:
        self.calls.append(tuple(argv))
        return self.tools.follow(self, argv, said) if self.tools else Result(0)

    def which(self, name: str) -> str | None:
        return self.tools.which(name) if self.tools else None


@dataclass(frozen=True, slots=True)
class Demo:
    """A demo library: where it is, the settings that turn its projects on, and a config
    and a home of its own, so that nothing of the user's is read or written."""

    root: Path
    lib: views.Library
    settings: projects.Settings
    runner: DemoRunner
    cfg: config.Config
    home: Path

    def sounds(self) -> demo_sounds.Sounds:
        """Its loops, download, song, stems, trims and moved sample."""
        with self.lib.connect() as conn:
            return demo_sounds.found(conn)


# --- made-up sounds --------------------------------------------------------------------


def _noise(name: str) -> Callable[[], float]:
    chance = random.Random(sum(map(ord, name)))  # noqa: S311 - made-up noise, the same every time
    return lambda: chance.uniform(-1.0, 1.0)


@functools.cache
def _drum(voice: str, tone: float = 1.0) -> tuple[float, ...]:
    """One hit of a made-up drum. ``tone`` shifts it, so each take sounds its own.
    Made once for each voice and tone: a big library plays the same few hits."""
    noise = _noise(voice)
    if voice == "kick":
        length, phase, out = int(0.3 * RATE), 0.0, []
        for i in range(length):
            t = i / RATE
            phase += 2 * math.pi * (45 + 90 * tone * math.exp(-t * 30)) / RATE
            out.append(math.sin(phase) * math.exp(-t * 9))
        return tuple(out)
    if voice == "rim":
        return tuple(
            (0.6 * math.sin(2 * math.pi * 820 * tone * i / RATE) + 0.4 * noise())
            * math.exp(-i / RATE * 60)
            for i in range(int(0.06 * RATE))
        )
    decay = {"clap": 18.0, "chh": 70.0, "ohh": 9.0}[voice] / tone
    flutter, tail = CLAP
    seconds = {"clap": 0.25, "chh": 0.06, "ohh": 0.35}[voice]
    out, last = [], 0.0
    for i in range(int(seconds * RATE)):
        sample = noise()
        bright, last = sample - last, sample  # the hats hiss: a first difference
        burst = 1.0 if voice != "clap" or (i // flutter) % 2 == 0 or i > tail else 0.3
        out.append((bright if voice != "clap" else sample) * burst * math.exp(-i / RATE * decay))
    return tuple(out)


def _loudest(samples: Sequence[float]) -> float:
    return max((abs(s) for s in samples), default=0.0) or 1.0


def _wave(samples: Sequence[float], peak: float | None = None) -> bytes:
    """Mono 16-bit audio as a WAV file, scaled to ``peak`` if given."""
    scale = 1.0 if peak is None else peak / _loudest(samples)
    pcm = array.array("h", (round(32767 * max(-1.0, min(1.0, scale * s))) for s in samples))
    file = io.BytesIO()
    with wave.open(file, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(RATE)
        out.writeframes(pcm.tobytes())
    return file.getvalue()


def _wav(path: Path, samples: Sequence[float], peak: float | None = None) -> bytes:
    """Writes such a file, and returns its bytes."""
    data = _wave(samples, peak)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return data


def _sample(voice: str) -> str:
    """Where a voice's sound is, in the demo's sample folder."""
    return f"Demo Kit/demo {ROLES[voice].replace('_', ' ')}.wav"


def _sounds(root: Path, conn: sqlite3.Connection) -> dict[str, str]:
    """The demo kit, scanned into the catalogue: voice -> hash."""
    folder = root / "sounds"
    conn.execute(
        "INSERT INTO source (id, kind, location, licence, last_scan_at) "
        "VALUES (?, 'local', ?, ?, ?)",
        (SOURCE, str(folder), LICENCE, WHEN.format(0)),
    )
    conn.execute(
        "INSERT INTO scan (id, source_id, started_at, finished_at) VALUES (1, ?, ?, ?)",
        (SOURCE, WHEN.format(0), WHEN.format(0)),
    )
    found = {}
    for voice in GRIDS:
        rel = _sample(voice)
        data = _wav(folder / rel, _drum(voice), HIT)
        digest = _add_sound(conn, rel, data, len(data) // 2 / RATE)
        conn.execute(
            "INSERT INTO tag (asset_hash, name, value, origin, confidence) "
            "VALUES (?, 'role', ?, 'folder', 1.0)",
            (digest, ROLES[voice]),
        )
        found[voice] = digest
    return found


def _add_sound(conn: sqlite3.Connection, rel: str, data: bytes, seconds: float) -> str:
    digest = hashlib.blake2b(data, digest_size=32).hexdigest()
    conn.execute(
        "INSERT INTO asset (hash, bytes, container, codec, sample_rate, bit_depth, channels, "
        "duration_s, origin) VALUES (?, ?, 'wav', 'pcm_s16le', ?, 16, 1, ?, 'source')",
        (digest, len(data), RATE, seconds),
    )
    conn.execute(
        "INSERT INTO source_file (source_id, rel_path, size, mtime_ns, asset_hash, scan_id) "
        "VALUES (?, ?, ?, 0, ?, 1)",
        (SOURCE, rel, len(data), digest),
    )
    return digest


def _more_sounds(conn: sqlite3.Connection, count: int) -> None:
    """Catalogue rows with no file behind them, for timing a big library (REQ-APP-15)."""
    for n in range(count):
        digest = hashlib.blake2b(f"extra {n}".encode(), digest_size=32).hexdigest()
        role = list(ROLES.values())[n % len(ROLES)]
        conn.execute(
            "INSERT INTO asset (hash, bytes, container, codec, sample_rate, bit_depth, "
            "channels, duration_s, origin) VALUES (?, 1000, 'wav', 'pcm_s16le', ?, 16, 1, 0.5, "
            "'source')",
            (digest, RATE),
        )
        conn.execute(
            "INSERT INTO source_file (source_id, rel_path, size, mtime_ns, asset_hash, scan_id) "
            "VALUES (?, ?, 1000, 0, ?, 1)",
            (SOURCE, f"Extras/{role} {n:05d}.wav", digest),
        )
        conn.execute(
            "INSERT INTO tag (asset_hash, name, value, origin, confidence) "
            "VALUES (?, 'role', ?, 'folder', 1.0)",
            (digest, role),
        )


# --- made-up projects --------------------------------------------------------------------


def _toml(value: Any) -> str:
    if isinstance(value, str):
        return json.dumps(value)  # a TOML basic string is a JSON string
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, list | tuple):
        return "[" + ", ".join(_toml(v) for v in value) + "]"
    if isinstance(value, dict):
        return "{ " + ", ".join(f"{k} = {_toml(v)}" for k, v in value.items()) + " }"
    return str(value)


def _project(folder: Path, name: str, about: str, more: str = "") -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / projects.PROJECT_FILE).write_text(
        f"# Made up for Booth's demo (REQ-APP-25).\nname = {_toml(name)}\n"
        f"about = {_toml(about)}\nneeds = {_toml('Nothing: it is all made up.')}\n{more}",
        "utf-8",
    )


def _score(
    folder: Path,
    benchmark_id: str,
    head: Mapping[str, Any],
    voices: Sequence[str] = (),
    pinned: Mapping[str, str] | None = None,
) -> None:
    lines = [f"{key} = {_toml(value)}" for key, value in {"id": benchmark_id, **head}.items()]
    for voice in voices:
        lines += ["", f"[voices.{voice}]", f"grid = {_toml(GRIDS[voice])}"]
        lines.append(f"sound = {_toml({'role': ROLES[voice]})}")
    if pinned:
        lines += [
            "",
            "[variants.fresh-take]",
            'title = "sounds an agent picked from the catalogue"',
        ]
        for voice, digest in pinned.items():
            lines += [
                "",
                f"[variants.fresh-take.voices.{voice}.sound]",
                f"hash = {_toml(digest)}",
                f"why = {_toml(f'The demo kit {ROLES[voice]}: the only one there is.')}",
            ]
    (folder / f"{benchmark_id}.toml").write_text("\n".join(lines) + "\n", "utf-8")


# --- made-up renders ---------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Take:
    """A take to render for the demo, and how it comes out."""

    variant: str
    title: str
    engine: str
    loudness: float  # how loud it is made, as a share of full scale
    tone: float = 1.0
    minute: int = 0  # when it was rendered, after 09:00
    failing: bool = False  # its timing misses the limit
    pruned: bool = False  # its audio was pruned since (REQ-RET-02)
    trial: bool = False  # its master alone (REQ-BEN-26)
    song: bool = False  # it saved a Renoise song
    older: bool = False  # what shapes the take has changed since (REQ-BEN-14)
    plugged: tuple[str, ...] = ()  # voices that play a plug-in's patch (REQ-REN-15)
    at: str = ""  # when it was rendered, unless ``minute`` says so

    @property
    def synths(self) -> bool:
        """Every voice is a SuperCollider synth: the SuperCollider takes that
        don't pick their sounds from the catalogue."""
        return self.engine == "supercollider" and self.variant != "fresh-take"


def _hash(*parts: object) -> str:
    return hashlib.blake2b(" ".join(map(str, parts)).encode(), digest_size=8).hexdigest()


def _mix(
    voices: Sequence[str], bars: int, bpm: float, tone: float, seconds: float | None = None
) -> dict[str, list[float]]:
    """Each voice's part, as the take plays it: a stem per voice."""
    step = 60 / bpm / 4
    length = int((seconds or bars * 16 * step + 0.4) * RATE)
    stems = {}
    for voice in voices:
        part = [0.0] * length
        hit = _drum(voice, tone)
        marks = GRIDS[voice].split()
        for n in range(bars * 16):
            mark = marks[n % 16]
            if mark == ".":
                continue
            start = int(n * step * RATE)
            for i, sample in enumerate(hit[: max(0, length - start)]):
                part[start + i] += VELOCITY.get(mark, 0.8) * sample
        stems[voice] = part
    return stems


def _part(voice: str, take: Take, bars: int, gain: float, folder: Path) -> demo_song.Part:
    """A voice in the Renoise song of a take that is rendered into ``folder``, as loud as
    ``_mix`` makes it with ``gain``. In place of a plug-in it has the hit that the render keeps."""
    came_from = folder.parents[3] / "sounds" / _sample(voice)
    name = came_from.stem
    if voice in take.plugged:
        came_from, name = folder / feedback.made_sound(voice), f"{name}, for Surge XT"
    marks = GRIDS[voice].split() * bars
    hits = [0.0 if mark == "." else VELOCITY.get(mark, 0.8) for mark in marks]
    hit = _drum(voice, take.tone)
    return demo_song.Part(name, _wave(hit, HIT), came_from, gain * _loudest(hit) / HIT, hits)


def _lufs(samples: Sequence[float]) -> float:
    """About the loudness of ``samples``: enough to tell takes apart."""
    power = sum(s * s for s in samples) / max(1, len(samples))
    return round(10 * math.log10(power or 1e-12) - 0.7, 1)


def _render(
    renders: Path,
    benchmark_id: str,
    title: str,
    take: Take,
    *,
    voices: Sequence[str],
    kit: Mapping[str, str],
    bars: int = 2,
    bpm: float = 124.0,
    seconds: float | None = None,
) -> bool:
    """Write one take's render: its delivered file, stems and report. Returns whether it
    passes its checks."""
    render_hash = _hash(benchmark_id, take.variant)
    folder = renders / benchmark_id / render_hash
    alone = () if take.trial else voices
    stems = _mix(voices, bars, bpm, take.tone, seconds)
    length = len(next(iter(stems.values())))
    master = [sum(part[i] for part in stems.values()) for i in range(length)]
    gain = take.loudness / _loudest(master)
    master = [gain * s for s in master]
    delivery = f"{benchmark_id}.wav"
    if not take.pruned:
        _wav(folder / delivery, master)
        for voice in alone:
            _wav(folder / "stems" / f"{voice}.wav", [gain * s for s in stems[voice]])
        for voice in voices:  # a synth's one-shot or a plug-in's hit, as a render keeps it
            if take.synths or voice in take.plugged:
                _wav(folder / feedback.made_sound(voice), _drum(voice, take.tone), HIT)
    files: dict[str, Any] = {
        "master": "master.wav",
        "stems": [f"stems/{v}.wav" for v in alone],
        "delivery": delivery,
    }
    if take.song:
        files["project"] = f"{benchmark_id}.xrns"
        parts = [_part(voice, take, bars, gain, folder) for voice in voices]
        demo_song.write(folder / files["project"], demo_song.Song(title, ARTIST, bpm, parts))
    measured = _measurements(take)
    passed = all(check["passed"] for check in measured)
    report = {
        "id": benchmark_id,
        "title": title,
        "variant": take.variant,
        "variant_title": take.title,
        "score_hash": render_hash,
        "production_rate": RATE,
        "inputs": _hash(benchmark_id, take.variant),  # until _brought_up_to_date
        "rendered_at": take.at or WHEN.format(take.minute),
        "engine": take.engine,
        "tools": {"mph": "demo"},
        "checkout": {"commit": COMMIT, "branch": "main", "uncommitted": False},
        "bpm": bpm,
        "bars": bars,
        "kit": [_used(take, v, round(-1.5 * n, 1), kit) for n, v in enumerate(voices)],
        "measurements": measured,
        "passed": passed,
        "levels": {
            "integrated_lufs": _lufs(master),
            "true_peak_dbtp": -1.0,
            "seconds": round(length / RATE, 3),
        },
        "delivery_gain_db": 0.0,
        "licence_marker": "licence:clear",
        "files": files,
    }
    if take.trial:
        report["trial"] = True
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "report.json").write_text(json.dumps(report, indent=2) + "\n", "utf-8")
    how: dict[str, Any] = {"title": title, "take": asdict(take), "voices": voices}
    how |= {"kit": dict(kit), "bars": bars, "bpm": bpm, "seconds": seconds}
    (folder / MADE).write_text(json.dumps(how) + "\n", "utf-8")
    return passed


def _brought_up_to_date(cfg: config.Config, home: Path, report_file: Path) -> None:
    """Has a render say that it was made as its take is now, which a made-up digest never
    does (REQ-BEN-14)."""
    report = json.loads(report_file.read_text("utf-8"))
    found, _, engine = render.take(report["id"], report["variant"], "auto", home)
    report["inputs"] = render.take_inputs(cfg, found, engine)
    report_file.write_text(json.dumps(report, indent=2) + "\n", "utf-8")


def _again(
    cfg: config.Config, home: Path, benchmark_id: str, variant: str, stems: bool, *, at: str = ""
) -> bool:
    """Makes a take up as `mph bench render` renders one: its master alone, or all of it.
    Returns whether it passes its checks."""
    renders = cfg.data_dir / retention.RENDERS
    folder = renders / benchmark_id / _hash(benchmark_id, variant)
    if (folder / MADE).is_file():
        how = json.loads((folder / MADE).read_text("utf-8"))
    else:
        how = _first(cfg, home, benchmark_id, variant)
    before = how.pop("take")
    now = datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")
    changed = {"at": at or now, "trial": not stems, "pruned": False, "older": False}
    take = Take(**before | changed | {"plugged": tuple(before["plugged"])})
    passed = _render(renders, benchmark_id, how.pop("title"), take, **how)
    _brought_up_to_date(cfg, home, folder / "report.json")
    return passed


def _first(cfg: config.Config, home: Path, benchmark_id: str, variant: str) -> dict[str, Any]:
    """What a take that was never rendered is made up from: its score, and the demo kit."""
    found, chosen, engine = render.take(benchmark_id, variant, "auto", home)
    with closing(db.connect(cfg.data_dir / db.FILENAME)) as conn:
        files = conn.execute(
            "SELECT rel_path, asset_hash FROM source_file WHERE source_id = ?", (SOURCE,)
        )
        there = {str(rel): str(digest) for rel, digest in files}
    voices = [voice.name for voice in found.voices]
    return {
        "title": found.title,
        "take": asdict(Take(variant, chosen.title, engine, 0.8)),
        "voices": voices,
        "kit": {voice: there[_sample(voice)] for voice in voices},
        "bars": min(found.bars, 4),
        "bpm": found.bpm,
    }


def _used(take: Take, voice: str, gain_db: float, kit: Mapping[str, str]) -> dict[str, Any]:
    """What a take's report says played a voice: a sample from the catalogue,
    a SuperCollider synth, or a plug-in's patch, whose hash is the patch's and
    not a sound the catalogue has (REQ-REN-15)."""
    role = ROLES[voice].replace("_", " ")
    used: dict[str, Any] = {
        "voice": voice,
        "sound": f"demo {role}",
        "hash": kit[voice],
        "licence": LICENCE,
        "why": f"The demo kit's {role}.",
        "request": {"role": ROLES[voice]},
        "gain_db": gain_db,
    }
    if take.synths:
        used |= {"sound": f"mph_{voice} (a SuperCollider synth)", "hash": ""}
    if voice in take.plugged:
        used |= {
            "sound": f"Surge XT: patches_demo/Demo {role}.fxp",
            "turned": [],
            "routed": [],
            "formulae": [],
            "transpose": 0,
            "ducked": False,
            "hash": _hash("patch", voice),
            "why": f"A made-up Surge XT patch for the {role}.",
            "chance": False,
        }
    return used


def _measurements(take: Take) -> list[dict[str, Any]]:
    timing = 7.9 if take.failing else 1.2 + take.tone / 10
    every = [
        {
            "name": "timing: worst hit error (ms)",
            "value": round(timing, 3),
            "limit": "<= 5.0",
            "passed": not take.failing,
            "note": "32 hits checked" + ("; furthest off: chh step 6" if take.failing else ""),
        },
        {
            "name": "velocity: worst level error",
            "value": 0.04,
            "limit": "<= 0.1",
            "passed": True,
            "note": "",
        },
        {
            "name": "lead-in before the first sound (ms)",
            "value": 0.0,
            "limit": "<= 5.0",
            "passed": True,
            "note": "",
        },
    ]
    return every[-1:] if take.trial else every  # what a master alone can answer


# --- the library ---------------------------------------------------------------------------


@contextmanager
def _turned_on(settings: projects.Settings) -> Iterator[None]:
    """The demo's projects, while ratings and ideas are saved through mph's own rules."""
    before = projects.chosen()
    projects.use(settings)
    try:
        yield
    finally:
        projects.use(before)


def make(
    root: Path,
    *,
    benchmarks: int = 0,
    sounds: int = 0,
    pace: Callable[[], object] = lambda: None,
    mac: Runner | None = None,
) -> Demo:
    """Write the demo library into ``root``, an empty folder. ``benchmarks`` and
    ``sounds`` add made-up extras, to time the views with a big library
    (REQ-APP-15), long work waits for ``pace`` between its steps, and ``mac`` opens
    the windows of the person who tries it. Call ``projects.use(demo.settings)`` to
    serve it."""
    root.mkdir(parents=True, exist_ok=True)
    made = opened(root, pace, mac)
    lib, settings = made.lib, made.settings
    with lib.connect() as conn:
        kit = _sounds(root, conn)
        more = demo_sounds.add(
            conn,
            kit,
            folder=root / "sounds",
            data_dir=lib.data_dir,
            source=SOURCE,
            rate=RATE,
            wav=_wav,
            hit=_drum,
        )
        _more_sounds(conn, sounds)
        conn.commit()
    _drums(root / "projects" / "demo-drums", lib.renders, kit)
    _track(root / "projects" / "demo-track", lib.renders, kit | {"ohh": more.cut})
    earlier = releases.Release({"label": "Demo Records"}, to="~/Downloads")
    releases.save(lib.data_dir, "BM-DEMOY-01", earlier)  # what the next one starts with
    _elsewhere(lib.renders, kit)
    _many(root / "projects" / "demo-many", lib.renders, kit, benchmarks)
    (made.home / bridge.PREFERENCE_ROOTS[0] / RENOISE).mkdir(parents=True)
    bridge.install(made.cfg, made.home)
    with _turned_on(settings), lib.connect() as conn:
        for benchmark_id in score.available():  # what another branch rendered stays as it was
            for how in (lib.renders / benchmark_id).glob(f"*/{MADE}"):
                if not json.loads(how.read_text("utf-8"))["take"]["older"]:
                    _brought_up_to_date(made.cfg, made.home, how.with_name("report.json"))
        _rate(conn, lib.renders)
        again = WHEN.format(AGAIN)  # since it was rated
        _again(made.cfg, made.home, "BM-DEMO-01", "supercollider", stems=True, at=again)
        _ideas(conn, lib.renders)
    return made


def opened(
    root: Path, pace: Callable[[], object] = lambda: None, mac: Runner | None = None
) -> Demo:
    """The demo library ``make`` wrote into ``root``, or a copy of it: its
    projects are the only ones on, Dean's examples stay off, and its sounds
    are the ones in ``root``, wherever it was made."""
    library = views.Library(root / "data" / db.FILENAME, root / "data")
    with library.connect() as conn, conn:
        conn.execute("UPDATE source SET location = ? WHERE id = ?", (str(root / "sounds"), SOURCE))
        demo_sounds.reopened(conn, library.data_dir)
    own = {"paths": {"data_dir": str(root / "data")}, "release": {"artist": ARTIST}}
    cfg, home = config.parse(config.deep_merge(config.defaults(), own)), root / "home"
    return Demo(
        root,
        library,
        projects.Settings(examples=False, folders=(root / "projects",), root=root / "no-examples"),
        DemoRunner(Tools(root, cfg, home, partial(_again, cfg, home), pace, mac)),
        cfg,
        home,
    )


def _drums(folder: Path, renders: Path, kit: Mapping[str, str]) -> None:
    _project(
        folder,
        DRUMS,
        "Three made-up drum patterns, to show how Booth lists takes, plays them and takes ratings.",
    )
    four = ["kick", "clap", "chh", "ohh"]
    _score(
        folder,
        "BM-DEMO-01",
        {
            "title": "Four on the floor",
            "hear": "a kick on every beat, claps on two and four, and open hats on the offbeat.",
            "bpm": 124,
            "bars": 2,
        },
        four,
        pinned={v: kit[v] for v in four},
    )
    for take in (
        Take("renoise", "in Renoise", "renoise", 0.9, minute=10, song=True, plugged=("ohh",)),
        Take(
            "supercollider",
            "in SuperCollider",
            "supercollider",
            0.6,
            tone=1.2,
            minute=11,
            older=True,
        ),
        Take(
            "synth-kit",
            "every part a SuperCollider synth",
            "supercollider",
            0.75,
            tone=0.85,
            minute=12,
            failing=True,
            older=True,
        ),
    ):
        _render(renders, "BM-DEMO-01", "Four on the floor", take, voices=four, kit=kit)
    _score(
        folder,
        "BM-DEMO-02",
        {
            "title": "Shuffled garage hats",
            "hear": "every second 16th hat arrives late, so the hats skip and bounce.",
            "bpm": 122,
            "bars": 2,
            "swing": 0.58,
        },
        ["kick", "chh", "ohh"],
    )
    for take in (
        Take("renoise", "in Renoise", "renoise", 0.7, minute=20, pruned=True),
        Take(
            "supercollider",
            "in SuperCollider",
            "supercollider",
            0.8,
            tone=1.1,
            minute=21,
            trial=True,
        ),
    ):
        _render(
            renders,
            "BM-DEMO-02",
            "Shuffled garage hats",
            take,
            voices=["kick", "chh", "ohh"],
            kit=kit,
            bpm=122,
        )
    _score(
        folder,
        "BM-DEMO-03",
        {
            "title": "Rim shots, not rendered yet",
            "hear": "a rim shot that answers the kick, and nothing else.",
            "bpm": 120,
            "bars": 2,
        },
        ["kick", "rim"],
    )


def _track(folder: Path, renders: Path, kit: Mapping[str, str]) -> None:
    _project(folder, TRACK, "A made-up 16-bar track, and the two blocks cut from it.", RELEASE)
    voices = ["kick", "clap", "chh", "ohh"]
    title = "Demo track, the whole track"
    head: dict[str, Any] = {
        "title": title,
        "hear": "eight bars of kick and hats, then the claps and open hats come in.",
        "bpm": 120,
        "bars": 16,
    }
    _score(folder, "BM-DEMOT-05", head, voices)
    sections = (
        '\nsections = [\n  { name = "Intro", bars = [1, 8], play = ["kick", "chh"] },\n'
        '  { name = "Drop", bars = [9, 16], play = ["kick", "clap", "chh", "ohh"] },\n]\n'
    )
    path = folder / "BM-DEMOT-05.toml"
    text = path.read_text("utf-8")
    first_voice = text.index("\n[voices.")
    path.write_text(text[:first_voice] + "\n" + sections + text[first_voice:] + MASTER, "utf-8")
    for block, bars, called in (
        ("BM-DEMOT-02", [9, 16], "Demo track, bars 9-16: the drop"),
        ("BM-DEMOT-01", [1, 8], "Demo track, bars 1-8: the intro"),
    ):
        (folder / f"{block}.toml").write_text(
            f'id = "{block}"\ntitle = {_toml(called)}\n'
            f'hear = "the same as the track, in these bars."\n'
            f'excerpt = {{ of = "BM-DEMOT-05", bars = {_toml(bars)} }}\n',
            "utf-8",
        )
    _render(
        renders,
        "BM-DEMOT-05",
        title,
        Take("renoise", "in Renoise", "renoise", 0.85, minute=30, song=True, plugged=("chh",)),
        voices=voices,
        kit=kit,
        bars=4,
        bpm=120,
    )


def _elsewhere(renders: Path, kit: Mapping[str, str]) -> None:
    """A benchmark only another branch has a score for (REQ-QRY-09)."""
    _render(
        renders,
        "BM-DEMOX-01",
        "A pattern from another branch",
        Take("renoise", "in Renoise", "renoise", 0.7, minute=40),
        voices=["kick", "chh"],
        kit=kit,
    )


def _many(folder: Path, renders: Path, kit: Mapping[str, str], count: int) -> None:
    """``count`` more benchmarks of four takes each, with tiny renders (REQ-APP-15)."""
    if not count:
        return
    _project(folder, "Demo, many benchmarks", "Made-up benchmarks, to time the views.")
    for n in range(count):
        benchmark_id = f"BM-DEMO{'AB'[n // 50]}-{n % 50 + 1:02d}"
        title = f"Made-up pattern {n + 1}"
        _score(
            folder,
            benchmark_id,
            {"title": title, "hear": "made-up drums.", "bpm": 124, "bars": 1},
            ["kick", "chh"],
            pinned={"kick": kit["kick"]},
        )
        for m, (variant, engine) in enumerate(
            (
                ("renoise", "renoise"),
                ("supercollider", "supercollider"),
                ("synth-kit", "supercollider"),
                ("fresh-take", "renoise"),
            )
        ):
            take = Take(variant, variant, engine, 0.5 + m / 10, minute=m)
            _render(
                renders,
                benchmark_id,
                title,
                take,
                voices=["kick", "chh"],
                kit=kit,
                bars=1,
                seconds=0.05,
            )


def _rate(conn: sqlite3.Connection, renders: Path) -> None:
    """Ratings through mph's own rules (REQ-FBK-02): some resolved, some not,
    one rendered again since it was rated, and one for every take."""

    def rate(benchmark_id: str, variant: str, stars: int, status: str | None, notes: str) -> None:
        made = feedback.latest(renders, benchmark_id, variant)
        if made is None:
            raise RuntimeError(f"the demo has no {variant} take of {benchmark_id}")
        feedback.rate(
            conn,
            renders,
            {
                "id": benchmark_id,
                "scope": "take",
                "score_hash": made["score_hash"],
                "stars": stars,
                "status": status,
                "notes": notes,
            },
        )

    rate("BM-DEMO-01", "renoise", 4, None, "Tight. The open hat could be a touch quieter.")
    rate("BM-DEMO-01", "supercollider", 2, None, "0:03 the clap is thin and the hats hiss.")
    feedback.rate(
        conn,
        renders,
        {
            "id": "BM-DEMOT-05",
            "scope": "all",
            "stars": 3,
            "status": "unresolved",
            "notes": "The drop needs more lift: the claps come in too politely.",
        },
    )


def _ideas(conn: sqlite3.Connection, renders: Path) -> None:
    for payload in (
        {
            "kind": "project",
            "title": "Demo breaks",
            "notes": "Chopped breakbeats, as on jungle records.",
        },
        {
            "kind": "benchmark",
            "parent": "demo-drums",
            "title": "Half-time shuffle",
            "notes": "The kick on one and the clap on three.",
        },
        {
            "kind": "variant",
            "parent": "BM-DEMO-01",
            "title": "Dub chords on the offbeat",
            "notes": "A chord stab in the echo, as on the Basic Channel records.",
        },
    ):
        feedback.add_idea(conn, renders, payload)


FINDINGS = (  # what Health shows for the demo: as on a Mac without Renoise or a Freesound key
    doctor.Finding("data_dir", doctor.Status.OK, "the demo's own folder, made for it"),
    doctor.Finding("projects", doctor.Status.OK, f"2 projects on: {DRUMS}, {TRACK}"),
    doctor.Finding(
        "component:renoise",
        doctor.Status.FAIL,
        "Renoise not found (renders, mixes, and songs to change by hand)",
        "mph install renoise",
    ),
    doctor.Finding(
        "component:supercollider",
        doctor.Status.OK,
        "SuperCollider 3.14.0 at /Applications/SuperCollider.app",
    ),
    doctor.Finding("component:ffmpeg", doctor.Status.OK, "ffmpeg 8.0 at /opt/homebrew/bin/ffmpeg"),
    doctor.Finding(
        "secret:freesound",
        doctor.Status.WARN,
        "Freesound: no key in the Keychain, so mph can't download sounds from it",
        "mph secrets set freesound",
    ),
)


def check(made: Demo) -> health.Check:
    """What Health checks in the demo (REQ-UX-15): made-up findings, and the disk that the
    demo's renders really use."""

    def checked() -> tuple[doctor.Report, int, int]:
        tidy = retention.plan(made.cfg.data_dir, made.cfg.retention)
        return doctor.Report(FINDINGS), tidy.renders_size, tidy.size

    return checked


def size_of(root: Path) -> int:
    """Bytes under ``root``: the demo stays small."""
    return sum(p.stat().st_size for p in root.rglob("*") if p.is_file())
