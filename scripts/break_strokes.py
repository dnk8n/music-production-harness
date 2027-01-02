"""The strokes of a break, to cut it to a sampler's pads (spec/components/benchmarks.md:
REQ-BEN-27).

    uv run python scripts/break_strokes.py HASH
    uv run python scripts/break_strokes.py FILE --bpm 170
    uv run python scripts/break_strokes.py HASH --score examples/projects/.../BM-ID.toml

It reads a break, a sound in your catalogue by its hash or any file, and prints every
stroke in it: where it falls in its bar, where it starts and ends, how loud it is, its low
end (30 to 110 Hz), middle (250 Hz to 2.5 kHz) and top under the loudest of each, and what
that makes it: a kick, a snare, a soft one or a hat. That is a guess, so listen to a stroke
before you build on it. Then it prints ``cuts`` for a score or a part: sixteen pads in the
order every break is numbered in here (parts/README.md), those of a kind it has too few of
listed again. A stroke starts about half a millisecond before its hit, and ends where it
doesn't click if a chop plays it backwards. With ``--score``, a score or a part that cuts
this break, it says instead how far into its stroke each of its pads starts, since one that
starts late has lost its attack, and which pads end in the next stroke or click.
Only numbers are printed, and nothing is written, the catalogue included.
"""

from __future__ import annotations

import argparse
import sys
import tomllib
from collections.abc import Iterator, Mapping, Sequence
from contextlib import closing
from dataclasses import dataclass
from itertools import cycle
from pathlib import Path
from typing import Any

import numpy as np

from mph import config
from mph.bench import audio, checks
from mph.catalogue import db, provenance
from mph.query import Unanswerable, readonly

LOW, MIDDLE, TOP = (30.0, 110.0), (250.0, 2500.0), (2500.0, 16000.0)
LOOK_S = 0.08  # what of a stroke tells what it is
FFT = 8192
KICK, SNARE, SOFT, HAT = "kick", "snare", "soft snare", "hat"
# What each pad of a sampler holds, 1 to 16: two bars of eighths, so that any chop plays on
# any break (parts/README.md).
PADS = (
    *(KICK, HAT, SNARE, SOFT, HAT, KICK, SNARE, HAT),
    *(KICK, SOFT, SNARE, SOFT, HAT, KICK, SNARE, SOFT),
)
INSTEAD = {KICK: SNARE, SNARE: KICK, SOFT: HAT, HAT: SOFT}  # for a break with none of a kind
# A stroke's bands against the loudest in each, and its low end against its middle, in dB,
# as they are in four breaks: two of Dean's and the two live ones of BM-RAVE-01 and -02.
KICK_LOW, KICK_WEIGHT = -9, -4
SNARE_MIDDLE, SOFT_MIDDLE = -6, -20
UNDER_TOP = -6  # a soft snare's middle under its top, at most: a hat is nearly all top
LATE_MS = 3.0  # a pad that starts this far into its stroke has lost some of its attack
OVER_MS = 2.0  # and one that ends this far into the next has some of that in it
STEPS = 16  # sixteenths in a bar


@dataclass(frozen=True, slots=True)
class Stroke:
    start_s: float
    end_s: float
    level_db: float  # under the recording's peak
    low: float  # each band in dB under the recording's loudest stroke in that band
    middle: float
    top: float
    kind: str


def _bands(piece: np.ndarray, rate: int) -> list[float]:
    """A stroke's level in each band, in dB, over as much of it as is there."""
    fade = np.hanning(2 * len(piece))[len(piece) :]
    power = np.abs(np.fft.rfft(piece * fade, FFT)) ** 2
    at = np.fft.rfftfreq(FFT, 1 / rate)
    return [
        10 * float(np.log10(power[(at >= low) & (at < high)].sum() + 1e-12))
        for low, high in (LOW, MIDDLE, TOP)
    ]


def _kind(low: float, middle: float, top: float, weight: float) -> str:
    """What a stroke is from its bands, and ``weight``: its low end over its middle, in dB."""
    if low >= KICK_LOW and weight >= KICK_WEIGHT:
        return KICK
    if middle >= SNARE_MIDDLE:
        return SNARE
    return SOFT if middle >= SOFT_MIDDLE and middle - top >= UNDER_TOP else HAT


def strokes(signal: np.ndarray, rate: int) -> list[Stroke]:
    found = audio.strokes(signal, rate)
    if not found:
        return []
    look = round(LOOK_S * rate)
    pieces = [signal[start : start + min(frames, look)] for start, frames in found]
    bands = np.array([_bands(piece, rate) for piece in pieces])
    under = bands - bands.max(axis=0)
    peak = float(np.abs(signal).max())
    return [
        Stroke(
            start / rate,
            (start + frames) / rate,
            audio.db(audio.rms(piece) / peak),
            *(float(v) for v in row),
            _kind(*(float(v) for v in row), weight=float(own[0] - own[1])),
        )
        for (start, frames), piece, row, own in zip(found, pieces, under, bands, strict=True)
    ]


def pads(found: Sequence[Stroke]) -> list[Stroke]:
    """A stroke for each of the sixteen pads: the loudest of its kind, in the order they
    are played in, and the same ones again where there are too few."""
    chosen: dict[str, Iterator[Stroke]] = {}
    for kind in (KICK, SNARE, SOFT, HAT):
        mine = [s for s in found if s.kind == kind] or [s for s in found if s.kind == INSTEAD[kind]]
        loudest = sorted(mine or found, key=lambda s: -s.level_db)[: PADS.count(kind)]
        chosen[kind] = cycle(sorted(loudest, key=lambda s: s.start_s))
    return [next(chosen[kind]) for kind in PADS]


def cuts_of(table: Any) -> Iterator[tuple[str, list[list[float]]]]:
    """Every ``cuts`` in a score or a part, with the hash it cuts."""
    if isinstance(table, Mapping):
        if "cuts" in table and "hash" in table:
            yield str(table["hash"]), list(table["cuts"])
        for value in table.values():
            yield from cuts_of(value)


def _table(found: Sequence[Stroke], bpm: float) -> None:
    sixteenth = 60 / bpm / 4 if bpm else 0.0
    print("  n  bar.step   start     end   level    low middle    top  sounds like")
    for n, s in enumerate(found, start=1):
        step = round(s.start_s / sixteenth) if sixteenth else 0
        where = f"{step // STEPS + 1}.{step % STEPS + 1}" if sixteenth else ""
        levels = f"{s.level_db:7.1f} {s.low:6.0f} {s.middle:6.0f} {s.top:6.0f}"
        print(f"{n:3d} {where:>9s} {s.start_s:7.4f} {s.end_s:7.4f} {levels}  {s.kind}")


def _check(
    signal: np.ndarray, rate: int, found: Sequence[Stroke], cuts: Sequence[Sequence[float]]
) -> None:
    peak = float(np.abs(signal).max())
    for pad, (start, end) in enumerate(cuts, start=1):
        near = min(found, key=lambda s: abs(s.start_s - start))
        off = (start - near.start_s) * 1000
        over = min((end - s.start_s) * 1000 for s in found if s.start_s < end)
        piece = signal[round(start * rate) : round(end * rate)]
        forwards, backwards = (audio.cut_click(p, rate, peak) for p in (piece, piece[::-1]))
        wrong = {
            "late: its attack is gone": off > LATE_MS,
            f"it ends {over:.0f} ms into the next": OVER_MS < over < audio.STROKE_GAP_MS,
            "it clicks": forwards > checks.EDGE_LIMIT,
            "it clicks if played backwards": backwards > checks.EDGE_LIMIT,
        }
        said = "; ".join(what for what, so in wrong.items() if so)
        print(f"pad {pad:2d}  {start:8.5f} to {end:8.5f}  {off:+6.1f} ms  {near.kind:10s}  {said}")


def _read(ref: str) -> tuple[Path, str, float]:
    """The file a hash or a path names, its hash and its tempo where the catalogue has them."""
    if Path(ref).is_file():
        return Path(ref), "", 0.0
    cfg = config.load()
    with closing(readonly.connect(cfg.data_dir / db.FILENAME)) as conn:
        digest = provenance.resolve(conn, ref)
        path = provenance.locate(conn, cfg.data_dir, digest)
        said = conn.execute(
            "SELECT value FROM tag WHERE asset_hash = ? AND name = 'bpm' "
            "ORDER BY confidence DESC LIMIT 1",
            (digest,),
        ).fetchone()
    if path is None:
        raise provenance.ProvenanceError(f"{ref} isn't on disk")
    return path, digest, float(said[0]) if said else 0.0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").partition("\n\n")[0])
    parser.add_argument("sound", help="a hash in your catalogue, or a file")
    parser.add_argument("--bpm", type=float, default=0.0, help="its tempo, to count its bars by")
    parser.add_argument("--score", type=Path, help="a score or a part whose cuts to check")
    asked = parser.parse_args(argv)
    try:
        path, digest, bpm = _read(asked.sound)
    except (config.ConfigError, provenance.ProvenanceError, Unanswerable) as exc:
        print(exc, file=sys.stderr)
        return 1
    data, rate = audio.read(path)
    found = strokes(audio.mono(data), rate)
    if asked.score:
        tables = tomllib.loads(asked.score.read_text("utf-8"))
        mine = [cuts for cut, cuts in cuts_of(tables) if not digest or cut == digest]
        if not mine:
            print(f"{asked.score} has no cuts of {asked.sound}", file=sys.stderr)
            return 1
        _check(audio.mono(data), rate, found, mine[0])
        return 0
    bpm = asked.bpm or bpm
    print(f"{path.name}: {len(data) / rate:.3f} s, {len(found)} strokes, {bpm:g} BPM")
    _table(found, bpm)
    # To a hundredth of a millisecond: two samples on, a stroke can start with a click.
    pieces = ", ".join(f"[{s.start_s:.5f}, {s.end_s:.5f}]" for s in pads(found))
    print(f"\ncuts = [{pieces}]")
    return 0


if __name__ == "__main__":
    sys.exit(main())
