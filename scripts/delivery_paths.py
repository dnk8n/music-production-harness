"""One song out of Renoise two ways (spec/components/benchmarks.md: BM-MST-03, ADR-0003).

    uv run python scripts/delivery_paths.py
    uv run python scripts/delivery_paths.py BM-MST-01 --variant streaming --pair ~/Documents/ab

Run it where Renoise is, with Renoise closed. It builds a benchmark's song as
its Renoise take does and renders its master, devices and all:

- **through mph**: at the production rate in 32-bit float, then through mph's
  one delivery step (libsoxr, then dither) to the delivery's rate and bits;
- **direct**: by Renoise straight to the delivery's rate and bits;
- the first of them again, to see what two renders of one song differ by;
- at the delivery's rate in float, twice, to see what Renoise's 24 bits add.

It prints how loud each file is and how high its true peaks go, octave by
octave how far apart the two are and what is left when one is taken from the
other, and what the step to 24 bits adds. mph's own part in a Renoise master (its
low end summed to mono, its wave centred, the trim to its true-peak limit) is left
out of all of them. The numbers are kept in ``paths.json`` in the take's render
folder, and the renders are deleted.

``--pair`` writes both files to a folder for a blind listen, ``one.aiff`` and
``two.aiff`` in an order drawn by chance and at the same loudness, with
``which-is-which.txt`` to open last.
"""

from __future__ import annotations

import argparse
import json
import math
import secrets
import sys
from collections.abc import Mapping, Sequence
from contextlib import closing, nullcontext
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import numpy as np
import soundfile

from mph import config, proc
from mph.bench import audio, kit, render, sc
from mph.bench.score import ScoreError
from mph.catalogue import db
from mph.deliver import deliver
from mph.renoise import bridge, plan

# The renders asked of Renoise after the warm-up (REQ-REN-03), by what they are for.
HIGH, AGAIN, DIRECT, FLOAT, REPEAT = "high", "again", "direct", "float", "repeat"
OCTAVES_HZ = (31.5, 63.0, 125.0, 250.0, 500.0, 1000.0, 2000.0, 4000.0, 8000.0, 16000.0)
HEARD_TO_HZ = 20000.0  # an octave's top edge goes no higher
FFT = 1 << 14  # a third of a second at 48 kHz: an octave from 22 Hz up has bins of its own
PHASE_HZ = (200.0, 4000.0)  # where the lag between two files is read: loud and unwrapped
SILENCE_DB = -300.0
STEREO = 2
CUT, DITHERED = 12**-0.5, 0.5  # the rms error of rounding to a step, and with TPDF dither


class PathsError(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class Here:
    """What the comparison runs with; a test brings its own."""

    cfg: config.Config
    runner: proc.Runner
    home: Path
    clock: bridge.Clock | None = None


@dataclass(frozen=True, slots=True)
class File:
    """What a delivered file measures."""

    integrated_lufs: float
    loudest_3s_lufs: float
    true_peak_dbtp: float


@dataclass(frozen=True, slots=True)
class Band:
    """An octave of both files: levels in dB, and what is left of the first when the
    other is taken from it, against the first."""

    hz: float
    through: float
    direct: float
    left: float
    left_twice: float  # the same between two renders of the first

    @property
    def apart(self) -> float:
        return self.direct - self.through


@dataclass(frozen=True, slots=True)
class Compared:
    through: File
    direct: File
    lag_us: float  # how much later the direct file plays
    bands: tuple[Band, ...]
    left: float  # over the whole file, dB against the first
    left_twice: float
    step_error: float  # rms, in steps of the delivery's bits: 0.29 cut off, 0.5 dithered
    step_twice: float  # the same between two renders in float

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


# --- measuring ------------------------------------------------------------------------


def _db(power: float) -> float:
    return 10 * math.log10(power) if power > 0 else SILENCE_DB


def spectra(a: np.ndarray, b: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """The power of two sounds as long as each other, both channels added, and the phase
    between them: Hann frames, half overlapped."""
    window = np.hanning(FFT)[:, None]
    short = max(FFT - len(a), 0)
    a, b = (np.pad(x, ((0, short), (0, 0))) for x in (a, b))
    own = np.zeros(FFT // 2 + 1)
    other, cross = np.zeros_like(own), np.zeros(len(own), dtype=np.complex128)
    for start in range(0, len(a) - FFT + 1, FFT // 2):
        x, y = (np.fft.rfft(s[start : start + FFT] * window, axis=0) for s in (a, b))
        own += (np.abs(x) ** 2).sum(axis=1)
        other += (np.abs(y) ** 2).sum(axis=1)
        cross += (np.conj(x) * y).sum(axis=1)
    return own, other, cross


def lag_s(a: np.ndarray, b: np.ndarray, rate: int) -> float:
    """How much later ``b`` plays than ``a``, to a fraction of a sample: whole samples
    by where they match best, and the rest from how the phase between them grows."""
    _, _, cross = spectra(a, b)
    match = np.fft.irfft(cross, FFT)
    whole = int(np.argmax(match))
    whole -= FFT if whole > FFT // 2 else 0
    hz = np.fft.rfftfreq(FFT, 1 / rate)
    turned = cross * np.exp(2j * np.pi * hz * whole / rate)
    used = (hz >= PHASE_HZ[0]) & (hz <= PHASE_HZ[1])
    weight, phase, at = np.abs(turned[used]), np.angle(turned[used]), hz[used]
    steep = float((weight * at * at).sum())
    rest = -float((weight * at * phase).sum()) / (2 * math.pi * steep) if steep > 0 else 0.0
    return whole / rate + rest


def moved(data: np.ndarray, seconds: float, rate: int) -> np.ndarray:
    """``data`` played ``seconds`` earlier, by any fraction of a sample."""
    padded = len(data) + FFT
    turn = np.exp(2j * np.pi * np.fft.rfftfreq(padded, 1 / rate) * seconds)[:, None]
    return np.asarray(np.fft.irfft(np.fft.rfft(data, padded, axis=0) * turn, padded, axis=0))[
        : len(data)
    ]


def measured(data: np.ndarray, rate: int) -> File:
    levels = audio.levels(data, rate)
    return File(levels["integrated_lufs"], levels["max_short_term_lufs"], levels["true_peak_dbtp"])


def _in_octaves(power: np.ndarray, rate: int) -> list[float]:
    hz = np.fft.rfftfreq(FFT, 1 / rate)
    edges = [(f / 2**0.5, min(f * 2**0.5, HEARD_TO_HZ)) for f in OCTAVES_HZ]
    return [float(power[(hz >= low) & (hz < high)].sum()) for low, high in edges]


def compared(files: Mapping[str, np.ndarray], rate: int, bits: int) -> Compared:
    """The two files at the delivery's rate, beside the first one rendered again and the
    direct one in float, so chance and what the bits add can be told apart."""
    frames = min(len(x) for x in files.values())
    through, again, direct, plain, repeat = (
        files[way][:frames].astype(np.float64) for way in (HIGH, AGAIN, DIRECT, FLOAT, REPEAT)
    )
    lag = lag_s(through, direct, rate)
    rest = moved(direct, lag, rate) - through
    twice = again - through
    own, other, _ = spectra(through, direct)
    left, left_twice, _ = spectra(rest, twice)
    rows = zip(
        OCTAVES_HZ, *(_in_octaves(p, rate) for p in (own, other, left, left_twice)), strict=True
    )
    level = _db(max(_in_octaves(own, rate)))
    bit, by_chance = (
        float(np.sqrt(((x - plain) ** 2).mean())) * 2.0 ** (bits - 1) for x in (direct, repeat)
    )
    energy = float((through**2).sum()) or 1.0
    return Compared(
        measured(through, rate),
        measured(direct, rate),
        1e6 * lag,
        tuple(
            Band(
                hz,
                _db(a) - level,
                _db(b) - level,
                _db(c / a) if a else SILENCE_DB,
                _db(d / a) if a else SILENCE_DB,
            )
            for hz, a, b, c, d in rows
        ),
        _db(float((rest**2).sum()) / energy),
        _db(float((twice**2).sum()) / energy),
        bit,
        by_chance,
    )


# --- rendering ------------------------------------------------------------------------


def wanted(work: Path, delivery: config.AudioPolicy) -> dict[str, dict[str, Any]]:
    """The renders of the take's song, each named for what it is for."""
    out = {"rate": delivery.delivery_sample_rate}
    return {
        HIGH: {"file": str(work / "high.wav")},
        AGAIN: {"file": str(work / "again-high.wav")},
        DIRECT: {"file": str(work / "direct.wav"), "bits": delivery.delivery_bit_depth, **out},
        FLOAT: {"file": str(work / "direct-float.wav"), **out},
        REPEAT: {"file": str(work / "again-float.wav"), **out},
    }


def rendered(here: Here, setup: render.Setup, tools: sc.Tools | None) -> dict[str, np.ndarray]:
    """The take's song built once and rendered each way, in one Renoise that is asked to
    quit when it is done. Each comes back at its own rate, the song's lead-in cut off."""
    session = bridge.Session()
    work, score = setup.folder / "work", setup.score
    ways = wanted(work, here.cfg.audio)
    try:
        _, job, _ = render.renoise_build(
            here.cfg,
            here.runner,
            here.home,
            setup,
            tools,
            clock=here.clock,
            session=session,
            stems=False,
        )
        song = job["songs"][0]
        song["renders"] = [song["renders"][0], *ways.values()]  # its warm-up first
        bridge.run_job(
            here.cfg,
            here.runner,
            here.home,
            f"{score.id}-paths",
            job,
            timeout_s=render.renoise_timeout_s(job),
            clock=here.clock,
            session=session,
        )
    finally:
        still_open = bridge.finish(here.runner, session, here.clock)
        if still_open:
            print(still_open, file=sys.stderr)
    lead_s = plan.lead_in_s(song)
    found = {}
    for way, one in ways.items():
        data, rate = audio.read(Path(one["file"]))
        found[way] = data[round(lead_s * rate) :]
    for one in song["renders"]:
        Path(str(one["file"])).unlink(missing_ok=True)
    return found


# --- saying it ------------------------------------------------------------------------


def said_step(found: Compared, bits: int) -> str:
    """What Renoise's own step from float to whole numbers adds, in words."""
    error, chance = found.step_error, found.step_twice
    level = 20 * math.log10(error or 1e-9) - 20 * math.log10(2.0 ** (bits - 1))
    if 2 * chance > error:
        how = f"but two files in float differ by {chance:.2f}, so that may be chance"
    elif error > 1:
        how = f"an error of its own, where a plain dither adds {DITHERED:.2f}"
    else:
        how = "cut off" if abs(error - CUT) < abs(error - DITHERED) else "dithered"
    return f"  the direct file's {bits} bits add {error:.2f} of a step ({level:.0f} dBFS): {how}"


def said(found: Compared, bits: int) -> str:
    a, b = found.through, found.direct
    lines = [
        "                   through mph    direct",
        f"  loudness, LUFS   {a.integrated_lufs:11.2f} {b.integrated_lufs:9.2f}",
        f"  loudest 3 s      {a.loudest_3s_lufs:11.2f} {b.loudest_3s_lufs:9.2f}",
        f"  true peak, dBTP  {a.true_peak_dbtp:11.2f} {b.true_peak_dbtp:9.2f}",
        f"  the direct file plays {found.lag_us:+.1f} us later",
        "",
        "  octave   through mph   direct    apart   left   left between two renders",
    ]
    for band in found.bands:
        levels = f"{band.through:11.2f} {band.direct:8.2f} {band.apart:+8.2f}"
        lines.append(f"  {band.hz:6g}   {levels} {band.left:6.1f} {band.left_twice:8.1f}")
    return "\n".join(
        [
            *lines,
            f"  all of it {'':29}{found.left:6.1f} {found.left_twice:8.1f}",
            "",
            said_step(found, bits),
        ]
    )


def pair(
    folder: Path, through: np.ndarray, direct: np.ndarray, rate: int, out: config.AudioPolicy
) -> Path:
    """Both files for a blind listen, in an order drawn by chance: the one through mph
    turned to the direct one's loudness, and the direct one as Renoise wrote it."""
    names = ["one.aiff", "two.aiff"]
    first = names.pop(secrets.randbelow(2))
    to_rate, bits = out.delivery_sample_rate, out.delivery_bit_depth
    here = audio.resample(through, rate, to_rate)
    apart_db = audio.integrated_lufs(direct, to_rate) - audio.integrated_lufs(here, to_rate)
    folder.mkdir(parents=True, exist_ok=True)
    louder = through * 10 ** (apart_db / 20)
    deliver(louder, rate, folder / first, to_rate=to_rate, bits=bits)
    whole = np.round(direct.astype(np.float64) * 2**31).clip(-(2**31), 2**31 - 1).astype(np.int32)
    subtype = {16: "PCM_16", 24: "PCM_24"}[bits]
    soundfile.write(str(folder / names[0]), whole, to_rate, subtype=subtype, format="AIFF")
    key = folder / "which-is-which.txt"
    key.write_text(f"{first}: through mph\n{names[0]}: straight from Renoise\n", "utf-8")
    return key


def arguments(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="One song out of Renoise two ways, compared.")
    parser.add_argument("benchmark", nargs="?", default="BM-MST-01", help="(BM-MST-01)")
    parser.add_argument("--variant", default="renoise", help="one of its Renoise takes (renoise)")
    parser.add_argument("--pair", type=Path, help="a folder for both files, to hear blind")
    return parser.parse_args(argv)


def compare(args: argparse.Namespace, here: Here) -> str:
    cfg = here.cfg
    score, variant, engine = render.take(args.benchmark, args.variant, "renoise", here.home)
    if engine != "renoise":
        raise PathsError(f"{score.id}'s {variant.name} take doesn't render in Renoise")
    catalogue = cfg.data_dir / db.FILENAME
    with closing(db.connect(catalogue)) if catalogue.is_file() else nullcontext() as conn:
        choices = kit.choose(score, conn, cfg.data_dir)
    setup, tools, _ = render.prepare(cfg, here.runner, score, choices, engine)
    out = cfg.audio
    rate, bits = out.delivery_sample_rate, out.delivery_bit_depth
    files = rendered(here, setup, tools)
    high = files[HIGH]
    for way in (HIGH, AGAIN):
        made = deliver(
            files[way], setup.rate, setup.folder / "work" / "way.aiff", to_rate=rate, bits=bits
        )
        files[way] = audio.read(made)[0]
        made.unlink()
    found = compared(files, rate, bits)
    kept = setup.folder / "paths.json"
    kept.write_text(json.dumps(found.to_dict(), indent=2) + "\n", "utf-8")
    lines = [
        f"{score.id}: Renoise's {setup.rate} Hz float through mph, and its {rate} Hz, "
        f"{bits} bits direct",
        said(found, bits),
        f"  kept in {kept}",
    ]
    if args.pair is not None:
        key = pair(args.pair.expanduser(), high, files[DIRECT], setup.rate, out)
        lines.append(f"  one.aiff and two.aiff are in {key.parent}; {key.name} says which is which")
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    args = arguments(sys.argv[1:] if argv is None else argv)
    try:
        print(compare(args, Here(config.load(), proc.SubprocessRunner(), Path.home())))
    except (PathsError, ScoreError, kit.KitError, sc.RenderError, bridge.BridgeError) as exc:
        print(exc, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
